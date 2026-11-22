"""Build a Word research article from the selected A5 hm_nb2 run.

The script only writes a DOCX when an A5 run is ready. PDF export is a separate step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


METHOD_LABELS = {
    "popularity": "Phổ biến",
    "recent_repeat_popularity": "Mua lại + phổ biến",
    "als": "ALS Time30 (A5)",
    "recent_repeat_als_popularity": "Cascade Hybrid (A5)",
    "lgbm_standalone_sources": "LightGBM độc lập, 13 đặc trưng",
    "lgbm_standalone_full": "LightGBM độc lập, 37 đặc trưng",
    "nb2_als_time30": "ALS Time30 (A5)",
    "nb2_cascade_hybrid": "Cascade Hybrid (A5)",
}
CANONICAL_METHODS = tuple(METHOD_LABELS)[:4]


def safe_path(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute():
        raise ValueError(f"Đường dẫn artifact phải là tương đối: {relative}")
    root = root.resolve()
    result = (root / path).resolve()
    if not result.is_relative_to(root) or not result.exists():
        raise ValueError(f"Artifact thiếu hoặc nằm ngoài output: {relative}")
    return result


def load_run(root: Path, schema: str) -> tuple[Path, dict]:
    latest = json.loads((root / "LATEST.json").read_text(encoding="utf-8"))
    manifest_path = safe_path(root, latest["manifest"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (latest.get("status") != "ready" or manifest.get("status") != "ready"
            or manifest.get("all_checks_passed") is not True
            or manifest.get("schema_version") != schema):
        raise ValueError(f"Output chưa ready hoặc sai schema: {root}")
    return manifest_path.parent, manifest


def artifact(run: Path, manifest: dict, name: str) -> Path:
    return safe_path(run, manifest["artifacts"][name]["path"])


def metric_table(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"window", "model", "cohort", "metric", "value", "n_users"}
    if not required.issubset(frame):
        raise ValueError("metrics.csv thiếu cột chuẩn của hm_nb2")
    selected = frame[
        frame.window.isin(["V", "T"])
        & frame.model.isin(CANONICAL_METHODS)
        & frame.cohort.eq("all")
        & frame.metric.isin(["map_at_12", "recall_at_12"])
    ].copy()
    if (len(selected) != 16 or selected.duplicated(["window", "model", "metric"]).any()
            or selected.value.isna().any() or not selected.value.between(0, 1).all()):
        raise ValueError("Kết quả V/T của bốn phương pháp không đầy đủ hoặc không hợp lệ")
    if (selected.groupby("window").n_users.nunique() != 1).any():
        raise ValueError("Các phương pháp không dùng cùng số khách trong một cửa sổ")
    return selected


def fmt(value: float) -> str:
    return f"{float(value):.5f}".replace(".", ",")


def put_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, headers):
        cell.text = label
        for run in cell.paragraphs[0].runs:
            run.bold = True
    repeat_header = OxmlElement("w:tblHeader")
    repeat_header.set(qn("w:val"), "true")
    table.rows[0]._tr.get_or_add_trPr().append(repeat_header)
    for values in rows:
        for cell, value in zip(table.add_row().cells, values):
            cell.text = str(value)
    doc.add_paragraph()


def build(root: Path, output: Path) -> None:
    nb1_run, nb1 = load_run(root / "hm_nb1", "hm_transactions_v1")
    a5_run, a5 = load_run(root / "hm_nb2", "hm_recommendations_v1")
    if not str(a5.get("experiment_variant", "")).startswith("A5_"):
        raise ValueError("hm_nb2 hiện chưa phải output A5; chưa thể tạo bài báo A5")
    if (a5.get("nb1_run_id") != nb1["run_id"]
            or any(a5.get(key) != nb1.get(key) for key in ("data_version", "mapping_version"))
            or not a5.get("test_executed") or set(a5.get("windows", [])) != {"V", "T"}):
        raise ValueError("A5 không khớp NB1 hoặc chưa chấm xong V/T")
    lock_path = artifact(a5_run, a5, "selection_lock")
    if hashlib.sha256(lock_path.read_bytes()).hexdigest() != a5["selection_lock_sha256"]:
        raise ValueError("selection_lock.json không khớp manifest")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if (lock.get("selected_candidate_id") != a5.get("selected_candidate_id")
            or lock.get("selected_als_params") != a5.get("selected_als_params")
            or lock.get("interaction_signal") != a5.get("interaction_signal")):
        raise ValueError("Cấu hình A5 trong selection lock và manifest không khớp")

    metrics = metric_table(pd.read_csv(artifact(a5_run, a5, "metrics")))
    trials = pd.read_csv(artifact(a5_run, a5, "validation_summary"))
    decision = json.loads(artifact(a5_run, a5, "validation_decision").read_text(encoding="utf-8"))
    if decision.get("selected_trial") != lock["selected_candidate_id"]:
        raise ValueError("Quyết định validation không khớp mô hình được đóng gói")
    bootstrap = pd.read_csv(artifact(a5_run, a5, "paired_bootstrap"))

    lgbm = None
    lgbm_root = root / "hm_lgbm_standalone"
    if (lgbm_root / "LATEST.json").exists():
        lgbm_latest = json.loads((lgbm_root / "LATEST.json").read_text(encoding="utf-8"))
        if lgbm_latest.get("status") == "ready":
            lgbm_run, lgbm_manifest = load_run(lgbm_root, "hm_lgbm_standalone_v1")
            if (lgbm_manifest.get("nb1_run_id") == nb1["run_id"]
                    and lgbm_manifest.get("optional_nb2_compare_run_id") == a5["run_id"]
                    and lgbm_manifest.get("uses_als") is False):
                lgbm = (lgbm_run, lgbm_manifest)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    sec.left_margin = sec.right_margin = Cm(2.3)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    for name in ("Title", "Heading 1", "Heading 2"):
        doc.styles[name].font.name = "Times New Roman"
    title_style = doc.styles["Title"]
    title_style.font.color.rgb = RGBColor(0, 0, 0)
    title_style.font.underline = False
    title_ppr = title_style.element.pPr
    if title_ppr is not None:
        border = title_ppr.find(qn("w:pBdr"))
        if border is not None:
            title_ppr.remove(border)
    header = sec.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.add_run("H&M · Big Data · ALS Time30 A5")
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"), "PAGE")
    footer._p.append(page)

    doc.add_heading("Tinh chỉnh ALS Time30 cho hệ gợi ý sản phẩm H&M", 0)
    doc.add_paragraph("Bài báo tổng hợp từ output A5 và dữ liệu NB1 đã kiểm chứng.")
    doc.add_heading("Tóm tắt", 1)
    params = lock["selected_als_params"]
    signal = lock["interaction_signal"]
    t_als = metrics[(metrics.window == "T") & (metrics.model == "als")]
    t_map = float(t_als[t_als.metric == "map_at_12"].value.iloc[0])
    t_recall = float(t_als[t_als.metric == "recall_at_12"].value.iloc[0])
    doc.add_paragraph(
        f"Nghiên cứu dùng tập giao dịch H&M đã chuẩn hóa trong NB1 và A5 để sàng lọc cấu hình ALS "
        f"trên V, xác nhận qua các cửa sổ CV và khóa mô hình trước khi đánh giá T. "
        f"Ứng viên được chọn là {lock['selected_candidate_id']} với tín hiệu {signal['mode']}, "
        f"half-life {signal.get('half_life_days')} ngày, rank {params['rank']}, "
        f"regParam {params['regParam']}. Trên T, ALS đạt MAP@12 {fmt(t_map)} "
        f"và Recall@12 {fmt(t_recall)}."
    )

    doc.add_heading("1. Dữ liệu và thiết kế thực nghiệm", 1)
    overview = json.loads((nb1_run / "overview_metrics.json").read_text(encoding="utf-8"))
    doc.add_paragraph(
        f"NB1 có {int(overview['accepted_rows']):,} giao dịch hợp lệ. "
        "A5 dùng toàn bộ lịch sử trước mỗi mốc dự đoán, chấm top 12 trên cùng tập khách "
        "và so sánh ALS với phổ biến, mua lại kết hợp phổ biến và Cascade Hybrid. "
        "V và các cửa sổ CV phục vụ chọn cấu hình; T chỉ dùng để báo cáo kết quả đã khóa."
    )
    doc.add_paragraph(
        f"Khóa lựa chọn ghi phương pháp {lock['selected_method']}, ứng viên "
        f"{lock['selected_candidate_id']}, tín hiệu {signal['mode']} và tham số {params}. "
        f"Run A5 là {a5['run_id']}; run NB1 là {nb1['run_id']}."
    )

    doc.add_heading("2. Kết quả chọn cấu hình", 1)
    columns = ["trial_id", "variant", "als_mean_map_at_12", "als_mean_recall_at_12"]
    if set(columns).issubset(trials):
        rows = [[str(r.trial_id), str(r.variant), fmt(r.als_mean_map_at_12),
                 fmt(r.als_mean_recall_at_12)] for r in trials.itertuples(index=False)]
        put_table(doc, ["Ứng viên", "Biến thể", "MAP@12 trung bình", "Recall@12 trung bình"], rows)
    else:
        doc.add_paragraph("Chi tiết từng ứng viên được lưu trong validation_summary.csv của A5.")
    doc.add_paragraph(
        "Việc chọn mô hình dùng kết quả validation ghi trong validation_decision.json. "
        "Tham số thắng được giữ cố định khi chấm tập T."
    )

    doc.add_heading("3. So sánh bốn phương pháp trên V và T", 1)
    rows = []
    for window in ("V", "T"):
        for method in CANONICAL_METHODS:
            part = metrics[(metrics.window == window) & (metrics.model == method)]
            vals = dict(zip(part.metric, part.value))
            rows.append([window, METHOD_LABELS[method], fmt(vals["map_at_12"]),
                         fmt(vals["recall_at_12"]), str(int(part.n_users.iloc[0]))])
    put_table(doc, ["Mốc", "Phương pháp", "MAP@12", "Recall@12", "Khách"], rows)
    contrast = bootstrap[
        (bootstrap.window == "T")
        & (bootstrap.left == "recent_repeat_als_popularity")
        & (bootstrap.right == "recent_repeat_popularity")
        & (bootstrap.metric == "map_at_12")
    ]
    if len(contrast) == 1:
        row = contrast.iloc[0]
        doc.add_paragraph(
            f"Chênh lệch MAP@12 của Cascade Hybrid so với mua lại + phổ biến trên T là "
            f"{fmt(row.observed_difference)}, khoảng bootstrap 95% "
            f"[{fmt(row.ci_low)}, {fmt(row.ci_high)}]."
        )

    if lgbm:
        doc.add_heading("4. Đối chiếu LightGBM độc lập", 1)
        lgbm_run, lgbm_manifest = lgbm
        combined = pd.read_csv(artifact(lgbm_run, lgbm_manifest, "final_method_comparison.csv"))
        if not {"window", "method", "map_at_12", "recall_at_12", "n_users"}.issubset(combined):
            raise ValueError("Bảng so sánh LightGBM thiếu cột")
        comparison_methods = ("nb2_cascade_hybrid", "lgbm_standalone_sources", "lgbm_standalone_full")
        combined = combined[combined.window.isin(("V", "T")) & combined.method.isin(comparison_methods)]
        if len(combined) != 6 or combined.duplicated(["window", "method"]).any():
            raise ValueError("Bảng đối chiếu LightGBM và A5 không đầy đủ")
        rows = [[str(r.window), METHOD_LABELS.get(str(r.method), str(r.method)),
                 fmt(r.map_at_12), fmt(r.recall_at_12), str(int(r.n_users))]
                for r in combined.itertuples(index=False)]
        put_table(doc, ["Mốc", "Phương pháp", "MAP@12", "Recall@12", "Khách"], rows)
        doc.add_paragraph(
            f"LightGBM được huấn luyện độc lập, không dùng factor ALS làm đặc trưng. "
            f"Run LightGBM {lgbm_manifest['run_id']} chỉ dùng output A5 ở bước đối chiếu sau huấn luyện."
        )

    doc.add_heading("Giới hạn và khả năng tái lập", 1)
    doc.add_paragraph(
        "Các số liệu trên lấy từ manifest và bảng kết quả của lần chạy đã lưu. "
        "T đã được xem trong các phân tích trước A5, nên cần diễn giải kết quả test trong bối cảnh đó. "
        "Bản thân gói A5 không chứa nhãn của tuần sau dữ liệu. Mô hình F phải được học lại "
        "từ tham số đã khóa bằng Train_Final_HM_Sau_Danh_Gia.ipynb."
    )
    doc.add_paragraph(
        "Nguồn kiểm chứng: hm_nb1/LATEST.json, hm_nb2/LATEST.json, selection_lock.json, "
        "validation_decision.json, metrics.csv và paired_bootstrap.csv."
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    destination = args.output or args.root / "Bai_bao_khoa_hoc_HM_Spark_ALS_A5.docx"
    build(args.root.resolve(), destination.resolve())
