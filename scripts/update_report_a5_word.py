"""Refresh the final coursework DOCX from the verified A5, LightGBM and F outputs."""

from __future__ import annotations

from copy import deepcopy
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "report_source.docx"
OUTPUT = ROOT / "report_1_bo_sung_day_du_da_can_le_A5_LightGBM.docx"
QA = ROOT / ".report_qa"
QA.mkdir(exist_ok=True)


def load_output(name: str):
    root = ROOT / name
    latest = json.loads((root / "LATEST.json").read_text(encoding="utf-8"))
    assert latest["status"] == "ready"
    manifest_path = root / latest["manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "ready" and manifest["all_checks_passed"] is True
    run = manifest_path.parent
    checks = json.loads((run / "checks.json").read_text(encoding="utf-8"))
    assert checks and all(check["passed"] for check in checks)
    return manifest, run, len(checks)


def csv_artifact(manifest, run, key):
    record = manifest["artifacts"][key]
    path = run / (record["path"] if isinstance(record, dict) else record)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


nb1, _, c_nb1 = load_output("hm_nb1")
nb1b, _, c_nb1b = load_output("hm_nb1b")
a5, a5_run, c_a5 = load_output("hm_nb2")
lgbm, lgbm_run, c_lgbm = load_output("hm_lgbm_standalone")
final, _, c_final = load_output("hm_serving")
assert a5["nb1_run_id"] == lgbm["nb1_run_id"] == final["nb1_run_id"] == nb1["run_id"]
assert nb1b["nb1_reference"]["run_id"] == nb1["run_id"]
assert nb1b["nb1_reference"]["data_version"] == nb1["data_version"]
assert lgbm["optional_nb2_compare_run_id"] == final["nb2_run_id"] == a5["run_id"]
assert final["selection_lock_sha256"] == a5["selection_lock_sha256"]
assert a5["selected_candidate_id"] == final["selected_candidate_id"]
assert a5["selected_candidate_id"] == "a4_ctrl_r64_i5_reg0p2_a10"
assert lgbm["uses_als"] is False and lgbm["selected_trial"] == "LGBM_FULL"
assert len(lgbm["validation_models"]["LGBM_SOURCES"]["features"]) == 13
assert len(lgbm["validation_models"]["LGBM_FULL"]["features"]) == 37

comparison = {(r["window"], r["method"]): r for r in csv_artifact(lgbm, lgbm_run, "final_method_comparison.csv")}
a5_boot = {(r["window"], r["left"], r["right"], r["metric"]): r
           for r in csv_artifact(a5, a5_run, "paired_bootstrap")}
lgbm_boot = {(r["window"], r["contrast"], r["metric"]): r
             for r in csv_artifact(lgbm, lgbm_run, "paired_bootstrap.csv")}
for window in ("V", "T"):
    n_users = {int(comparison[(window, method)]["n_users"]) for method in (
        "popularity", "recent_repeat_popularity", "nb2_als_time30", "nb2_cascade_hybrid",
        "lgbm_standalone_sources", "lgbm_standalone_full")}
    assert len(n_users) == 1


def value(window, method, metric="map_at_12") -> float:
    return float(comparison[(window, method)][metric])


def vi(value_, digits=5) -> str:
    return f"{value_:.{digits}f}".replace(".", ",")


def signed(value_, digits=5) -> str:
    return ("+" if value_ >= 0 else "−") + vi(abs(value_), digits)


def ci(row) -> str:
    return f"[{signed(float(row['ci_low']))}; {signed(float(row['ci_high']))}]"


def set_paragraph(paragraph: Paragraph, content: str):
    if not paragraph.runs:
        paragraph.add_run(content)
    else:
        paragraph.runs[0].text = content
        for run in paragraph.runs[1:]:
            run.text = ""


def set_cell(cell, content: str):
    set_paragraph(cell.paragraphs[0], content)
    for paragraph in cell.paragraphs[1:]:
        set_paragraph(paragraph, "")


def set_rows(table: Table, rows: list[list[str]]):
    while len(table.rows) < len(rows):
        table._tbl.append(deepcopy(table.rows[-1]._tr))
    assert len(table.rows) == len(rows)
    for row, values in zip(table.rows, rows):
        assert len(row.cells) == len(values)
        for cell, content in zip(row.cells, values):
            set_cell(cell, content)


def change_caption(paragraph: Paragraph, old: str, new: str):
    changed = 0
    for text in paragraph._p.iter(qn("w:t")):
        if old in (text.text or ""):
            text.text = text.text.replace(old, new)
            changed += 1
    assert changed == 1, (old, changed)


doc = Document(SOURCE)
blocks = list(doc.element.body.iterchildren())


def p(index: int) -> Paragraph:
    assert blocks[index].tag == qn("w:p")
    return Paragraph(blocks[index], doc)


def t(index: int) -> Table:
    assert blocks[index].tag == qn("w:tbl")
    return Table(blocks[index], doc)


# Summary, introduction and reproducibility protocol.
replacements = {
    90: "Đồ án thiết kế và hiện thực hóa quy trình quản lý, cập nhật và khai thác dữ liệu giao dịch thương mại điện tử quy mô lớn bằng Apache Spark trên bộ dữ liệu H&M (31.788.324 giao dịch, 1.371.980 khách hàng và 105.542 sản phẩm). Kiến trúc gồm kiểm định chất lượng có cách ly dòng lỗi, lưu trữ Parquet phân vùng tuần, nhật ký giao dịch phiên bản hóa, gợi ý ALS suy giảm theo thời gian và thí nghiệm LightGBM độc lập.",
    92: ("Ở tầng gợi ý, A5 chọn ALS Time30 cấu hình rank 64, regParam 0,2, alpha 10 và 5 vòng lặp trên CV_2, CV_1 và V. Trên tuần kiểm tra T (1.402 khách), ALS A5 đạt MAP@12 = 0,01923 và Recall@12 = 0,04599; phương pháp Lai A5 đạt 0,02644 và 0,05743. LightGBM độc lập 37 đặc trưng đạt MAP@12 = 0,02671, gần với Lai A5; khoảng bootstrap 95% của chênh lệch chứa 0."),
    93: ("Trên T, Lai A5 cao hơn nền Mua lại gần đây + Phổ biến 0,00417 MAP@12, với khoảng bootstrap 95% [+0,00145; +0,00795]. Trong 1.402 khách đánh giá, 1.301 khách có lịch sử đạt MAP@12 = 0,02818 với Lai A5, còn 101 khách mới đạt 0,00404. Train_Final học lại ALS theo cấu hình A5 trên toàn bộ giao dịch đến 22/09/2020 để gợi ý tuần 23–29/09/2020; tuần này chưa có nhãn để chấm điểm."),
    187: ("Để giải quyết các thách thức trên, nhóm xây dựng năm quy trình thực nghiệm và một ứng dụng tương tác. NB1 nạp, kiểm tra và lưu kho giao dịch; NB1B bổ sung nạp tăng dần có nhật ký; A5 tinh chỉnh và đánh giá ALS cùng chiến lược Lai; LightGBM học xếp hạng độc lập từ NB1 để đối chiếu; Train_Final học lại ALS đã khóa trên toàn bộ dữ liệu. Ứng dụng Streamlit phục vụ tra cứu, gợi ý và hỏi đáp từ các output đã lưu."),
    189: ("Nghiên cứu giải đáp ba câu hỏi: (i) Parquet và phân vùng tuần cải thiện dung lượng và truy vấn trên 31.788.324 giao dịch ra sao; (ii) nhật ký phiên bản cục bộ bảo toàn dữ liệu như thế nào khi nạp tăng dần, nạp trùng, thay thế lô và có xung đột; và (iii) ALS Time30 đã tinh chỉnh, chiến lược Lai và LightGBM phi ALS khác nhau thế nào trên cùng cohort V/T, với lựa chọn mô hình được khóa trước khi xem test."),
    190: ("Đóng góp chính là quy trình quản lý và khai thác giao dịch có thể tái lập qua năm run với 464/464 kiểm tra tự động đạt (NB1: 85, NB1B: 29, A5: 188, LightGBM: 119, Train_Final: 43). Manifest, mã băm khóa lựa chọn và các bảng kết quả liên kết từng bước. Báo cáo phân biệt điểm backtest V/T với mô hình F cho tuần chưa có nhãn, đồng thời nêu giới hạn phần cứng Spark local và cold-start."),
    204: ("Đánh giá theo thời gian: mỗi tuần mục tiêu chỉ dùng lịch sử trước ngày bắt đầu tuần. A5 chọn cấu hình ALS bằng CV_2, CV_1 và V rồi khóa trước khi chấm T một lần; kết quả T không được dùng để chọn lại. LightGBM độc lập học từ NB1 với các ứng viên phi ALS, chọn biến thể trên V và cũng chỉ chấm T sau khi khóa. Train_Final đọc khóa A5 để huấn luyện mô hình F."),
    233: ("Kiến trúc tổng quát của hệ thống H&M được minh họa tại Hình 1.1. Luồng chính đi từ nạp và kiểm định chất lượng NB1 đến kho Parquet phân vùng, nhánh nạp tăng dần NB1B, nhánh gợi ý ALS và Lai A5, rồi Train_Final và ứng dụng Streamlit. Một nhánh LightGBM độc lập đọc NB1, tự sinh ứng viên phi ALS và chỉ dùng output A5 để đối chiếu điểm ở cuối thí nghiệm."),
    242: ("LightGBM độc lập học xếp hạng từ các ứng viên Mua lại, Co-occurrence, Phổ biến theo nhóm và Phổ biến toàn cục; 37 đặc trưng không chứa điểm hay thứ hạng ALS. Train_Final đọc cấu hình A5 đã khóa, học lại ALS trên toàn bộ lịch sử và xuất vector ẩn cho ứng dụng."),
    276: ("Train_Final kiểm tra khóa lựa chọn A5, dùng tín hiệu Time30 và tham số rank 64, regParam 0,2, alpha 10, maxIter 5 để học lại ALS trên giao dịch đến hết 22/09/2020. Gói hm_serving chứa factor khách và sản phẩm cho tuần F. Streamlit tính tích vô hướng bằng NumPy, đọc Parquet qua PyArrow và kiểm tra NB1, A5, Train_Final cùng tham chiếu đúng run trước khi dùng mô hình F."),
    278: ("Giao diện streamlit_app.py điều hướng đến bốn chức năng. Trang gợi ý nhận mã khách đầy đủ, chọn tuần V, T hoặc F khi có gói hm_serving, rồi chọn một trong bốn phương pháp. Ứng dụng tạo top-12 từ factor ALS và/hoặc lịch sử giao dịch, tùy phương pháp. Tùy chọn loại sản phẩm từng mua chỉ thay đổi bản trình diễn; các chỉ số MAP@12 và Recall@12 trong output A5 vẫn tính theo quy tắc cho phép mua lặp. Ảnh H&M, nếu người dùng cung cấp, chỉ dùng để hiển thị thẻ sản phẩm, không đi vào quá trình huấn luyện."),
    280: ("Dashboard hm_dashboard.py đọc output NB1, NB1B và A5 để trình bày chất lượng dữ liệu, benchmark, nhật ký nạp tăng dần và điểm MAP@12/Recall@12. Nút suy luận lại một danh sách ALS từ factor giúp đối chiếu với top-12 đã xuất cho khách demo. LightGBM được đối chiếu trong báo cáo này từ output thí nghiệm riêng; ứng dụng không dùng LightGBM để tạo gợi ý."),
    299: ("Nhóm chọn cohort bằng mã băm của seed và customer_id, giữ 20 trong 1.000 bucket, thu được 27.375 khách. ALS huấn luyện trên mọi giao dịch đủ điều kiện trước cutoff. Mỗi tuần chỉ chấm khách thuộc cohort có nhãn mua trong tuần đó. Tập sinh gợi ý của A5 còn gồm 20 khách demo, được hợp với tập khách chấm điểm."),
    308: ("Nhóm dùng Python, PySpark, Spark SQL và MLlib trên Kaggle cho NB1, A5, LightGBM độc lập và Train_Final. NB1B chạy trên Windows. Ứng dụng dùng Streamlit, NumPy, pandas và PyArrow. Phụ lục ghi phiên bản theo từng môi trường."),
    317: ("Recall@K của phương pháp là trung bình Recall@K của từng khách trong tập U. Khách không có sản phẩm đúng nhận điểm 0. A5 và LightGBM dùng bootstrap ghép cặp [13] với 300 lần lấy mẫu khách có hoàn lại, lấy phân vị 2,5% và 97,5% của chênh lệch điểm trung bình."),
    352: "Khảo sát tín hiệu Time30 và lựa chọn cấu hình ALS A5",
    356: ("Bảng 1.8 và Hình 1.6 ghi khảo sát tín hiệu ban đầu của cấu hình B0: Time30 đạt MAP@12 trung bình 0,01457 trên CV_2, CV_1 và CV_0 (CV_0 trùng V), cao hơn 54,2% so với đếm thô 0,00945. Đây là bằng chứng chọn họ tín hiệu, không phải điểm của cấu hình A5 cuối. A5 tiếp tục thử các tham số ALS trên CV_2, CV_1 và V; cấu hình A4_CTRL (rank 64, regParam 0,2, alpha 10, maxIter 5, Time30) được khóa trước khi chấm T. Hai nhánh ALS và Lai cùng dùng cấu hình này. Các ứng viên A5 mới không vượt A4_CTRL theo tiêu chí lựa chọn đã định."),
    359: "Kết quả gợi ý A5 và LightGBM độc lập trên cùng cohort",
    369: ("ALS sau tinh chỉnh: Trên T, ALS A5 đạt MAP@12 = 0,01923 và Recall@12 = 0,04599, cao hơn ALS B0 Time30 cũ (0,01616 và 0,04016). Mức tăng MAP@12 là 0,00307, tương đương 19,0%. So với Phổ biến (0,00884), ALS A5 tăng 0,01040 MAP@12; khoảng bootstrap 95% [+0,00491; +0,01682] nằm trên 0. ALS là phương pháp chính theo giao thức A5; điều này không đồng nghĩa ALS có điểm cao nhất trong mọi phương pháp."),
    370: ("Mua lặp và phương pháp Lai A5: Mua lại gần đây + Phổ biến đạt MAP@12 = 0,02227 trên T. Lai A5 ghép Mua lại, ALS đã tinh chỉnh và Phổ biến đạt MAP@12 = 0,02681 trên V; trên T đạt MAP@12 = 0,02644 và Recall@12 = 0,05743. So với Lai B0 cũ (MAP@12 = 0,02472), Lai A5 tăng 0,00172, tương đương 7,0%. Đây là kết quả trên cùng 1.402 khách được chấm ở T."),
    371: ("Bootstrap ghép cặp: Lai A5 hơn nền Mua lại gần đây 0,00417 MAP@12 trên T, khoảng tin cậy 95% [+0,00145; +0,00795] không chứa 0. ALS A5 thấp hơn nền Mua lại 0,00304 nhưng khoảng [−0,00837; +0,00264] chứa 0, nên không kết luận chênh lệch có ý nghĩa theo phép bootstrap này. Các khoảng lấy mẫu lại khách 300 lần và không đo biến động giữa nhiều seed huấn luyện."),
    372: ("Cold-start và sản phẩm mới: Trong 1.402 khách T, 1.301 khách có lịch sử đạt MAP@12 = 0,02818 với Lai A5 và 0,02041 với ALS A5. Có 101 khách thiếu lịch sử/factor (7,2%) được bổ sung Phổ biến, đạt MAP@12 = 0,00404. Ngoài ra, 158/4.213 cặp nhãn mua ở T (3,75%) thuộc mã sản phẩm chưa xuất hiện trước ngày 16/09/2020, nằm ngoài không gian ứng viên từ lịch sử."),
    374: ("Train_Final học lại ALS Time30 theo cấu hình A5 đã khóa trên 31.788.324 giao dịch đến 22/09/2020, tạo 27.306.439 cặp tương tác cho 1.362.281 khách và 104.547 sản phẩm. Lần fit mất 712,42 giây và run đạt 43/43 kiểm tra. Ứng dụng sinh 12 gợi ý từ factor hm_serving cho tuần F (23–29/09/2020), dùng Phổ biến khi khách thiếu factor. Tuần F nằm sau dữ liệu nguồn nên không có nhãn để tính MAP@12 hoặc Recall@12."),
    378: ("Những chức năng này nối phần quản lý, truy vấn và nạp tăng dần với gợi ý từ factor đã lưu. Bằng chứng định lượng của báo cáo gồm run NB1, NB1B, A5, LightGBM và Train_Final; phần giao diện minh họa sử dụng output. Điểm V/T thuộc backtest, còn mô hình F chỉ dùng cho tuần sau dữ liệu và chưa được chấm."),
    381: ("Ở tầng học máy, khảo sát ban đầu xác nhận tín hiệu Time30 cải thiện 54,2% MAP@12 trung bình của ALS B0 so với đếm thô. A5 sau tinh chỉnh nâng ALS trên T từ MAP@12 = 0,01616 lên 0,01923; Lai A5 đạt 0,02644 và cao hơn nền Mua lại gần đây theo bootstrap ghép cặp. LightGBM độc lập 37 đặc trưng đạt MAP@12 = 0,02671; chênh lệch với Lai A5 là +0,00027, nhưng khoảng 95% [−0,00376; +0,00364] chứa 0. Vì vậy chưa thể kết luận LightGBM hơn Lai A5 trên T."),
    382: ("Năm quy trình NB1, NB1B, A5, LightGBM và Train_Final đạt 464/464 kiểm tra tự động (85/85, 29/29, 188/188, 119/119 và 43/43). Run Train_Final tham chiếu đúng khóa A5, đã xuất factor cho ứng dụng Streamlit gợi ý tuần 23–29/09/2020. Tuần F không có nhãn; báo cáo không gán điểm MAP@12/Recall@12 của V/T cho mô hình cuối."),
    387: ("Các phép chấm V/T chỉ áp dụng trên khách có mua thuộc cohort đã công bố. Mô hình F chưa có nhãn tuần 23–29/09/2020; ứng dụng chỉ trình diễn top-12 từ factor đã huấn luyện. LightGBM là thí nghiệm độc lập để đối chiếu, không phải mô hình gợi ý đang chạy trong app."),
    388: ("Ở khảo sát B0, CV_0 trùng V nên không tính là một tuần kiểm định độc lập bổ sung. A5 chọn cấu hình trên CV_2, CV_1 và V, còn LightGBM chọn biến thể trên V; hai kết quả T chỉ dùng để đánh giá đã khóa. Khoảng bootstrap theo khách phản ánh biến thiên lấy mẫu trong một tuần, không thay thế kiểm định qua nhiều tuần hoặc nhiều seed huấn luyện."),
    390: ("Mở rộng thử nghiệm trên cụm Spark đa nút; đánh giá qua nhiều cửa sổ thời gian và nhiều seed; bổ sung đặc trưng nội dung, xử lý khách và sản phẩm mới; đồng thời nghiên cứu tầng xếp hạng kết hợp tín hiệu ALS với đặc trưng LightGBM. Thí nghiệm LightGBM hiện tại độc lập 0% ALS, chưa kiểm tra mô hình kết hợp này."),
    394: ("Cách thức làm việc nhóm. Các lần chạy NB1, NB1B, A5, LightGBM và Train_Final có mã run, manifest và phép kiểm tra riêng để đối chiếu với mã nguồn. Phần phối hợp, công cụ trao đổi và người kiểm tra chéo: ........ ........ ........ ........ ........ ........ ........ ........"),
    420: ("Mã nguồn ứng dụng và các notebook được quản lý trong kho lưu trữ CK_BIGDATA. Mỗi lần chạy thực nghiệm tạo một thư mục kết quả riêng kèm tệp LATEST.json và manifest.json để xác định phiên bản, tham số và kết quả kiểm tra tự động (Bảng 1.12)."),
    423: ("Nguồn số liệu: NB1 dùng storage_stats.csv, query_benchmark_medians.csv và scale_benchmarks.csv; NB1B dùng summary.json và layout_benchmark_medians.csv; A5 dùng validation_decision.json, results_summary.csv, data_scopes.csv, paired_bootstrap.csv và selection_lock.json; LightGBM dùng final_method_comparison.csv và paired_bootstrap.csv; Train_Final dùng manifest.json và checks.json trong hm_serving. Các bảng V/T lấy từ run A5 và LightGBM cùng tham chiếu NB1."),
    442: ("1) Môi trường chạy: NB1 dùng Kaggle Python 3.13.15, Spark 4.0.4, Java 21, local[4], driver 8 GB. A5 và LightGBM dùng Kaggle Python 3.13.18, Spark 4.0.4, Java 21, local[4], driver 12 GB; LightGBM 4.6.0. Train_Final dùng Python 3.13.18, Spark 4.0.4, local[4], driver 8 GB. NB1B chạy trên Windows với Python 3.12.10, Spark 4.2.0, Java 17."),
    443: ("2) Thứ tự chạy lại: (i) NB1 xuất hm_nb1; (ii) A5 dùng hm_nb1 và xuất hm_nb2; (iii) LightGBM độc lập dùng hm_nb1, chỉ đọc hm_nb2 để đối chiếu cuối và xuất hm_lgbm_standalone; (iv) Train_Final dùng cùng hm_nb1 và hm_nb2 để xuất hm_serving; (v) NB1B chạy độc lập từ hm_nb1 để xuất hm_nb1b. LightGBM không phải input của Train_Final."),
}
for index, content in replacements.items():
    set_paragraph(p(index), content)

# Preserve the original bold lead-in for this two-run paragraph.
method = p(241)
method.runs[0].text = "Gợi ý và đánh giá (A5):"
method.runs[1].text = " xây tín hiệu Time30, tinh chỉnh ALS theo CV_2/CV_1/V, khóa cấu hình rồi so sánh ALS, Lai và phương pháp nền trên T."

change_caption(p(360), "các phương pháp trên tuần V và tuần T",
               "A5, LightGBM và phương pháp nền trên tuần V và T")
change_caption(p(364), "trên tuần kiểm tra T (NB2)", "trên tuần kiểm tra T (A5 và LightGBM)")
change_caption(p(164), "trên tuần kiểm tra T (NB2)", "trên tuần kiểm tra T (A5 và LightGBM)")

method_rows = [
    ("Phổ biến", "popularity"),
    ("Mua lại + phổ biến", "recent_repeat_popularity"),
    ("ALS A5", "nb2_als_time30"),
    ("Lai A5", "nb2_cascade_hybrid"),
    ("LightGBM 13 đặc trưng", "lgbm_standalone_sources"),
    ("LightGBM 37 đặc trưng", "lgbm_standalone_full"),
]
set_rows(t(361), [["Phương pháp", "MAP@12 (V)", "Recall@12 (V)", "MAP@12 (T)", "Recall@12 (T)"]] + [
    [label, vi(value("V", key)), vi(value("V", key, "recall_at_12")),
     vi(value("T", key)), vi(value("T", key, "recall_at_12"))]
    for label, key in method_rows
])

a5_contrasts = [
    ("ALS A5 − Phổ biến", "als", "popularity", "ALS A5 cao hơn"),
    ("ALS A5 − Mua lại", "als", "recent_repeat_popularity", "Khoảng chứa 0"),
    ("ALS A5 − Lai A5", "als", "recent_repeat_als_popularity", "Lai A5 cao hơn"),
    ("Lai A5 − Mua lại", "recent_repeat_als_popularity", "recent_repeat_popularity", "Lai A5 cao hơn"),
]
contrast_rows = [["So sánh", "Chênh lệch", "Khoảng tin cậy 95%", "Diễn giải"]]
for label, left, right, conclusion in a5_contrasts:
    row = a5_boot[("T", left, right, "map_at_12")]
    contrast_rows.append([label, signed(float(row["observed_difference"])), ci(row), conclusion])
row = lgbm_boot[("T", "lgbm_full_vs_cascade_hybrid", "map_at_12")]
contrast_rows.append(["LightGBM37 − Lai A5", signed(float(row["observed_difference"])), ci(row), "Khoảng chứa 0"])
set_rows(t(366), contrast_rows)

# Add a short, source-backed LightGBM interpretation before the final-model section.
heading = deepcopy(p(373)._p)
p(373)._p.addprevious(heading)
set_paragraph(Paragraph(heading, doc), "Đối chiếu LightGBM độc lập")
body = deepcopy(p(374)._p)
p(373)._p.addprevious(body)
set_paragraph(Paragraph(body, doc),
              "LightGBM_FULL học từ 37 đặc trưng phi ALS trên ứng viên Mua lại, Co-occurrence và Phổ biến; "
              "run này không dùng điểm hay danh sách ứng viên ALS khi train. Trên T, LightGBM_FULL đạt "
              "MAP@12 = 0,02671 và Recall@12 = 0,05977; Lai A5 đạt 0,02644 và 0,05743. "
              "Chênh lệch MAP@12 là +0,00027 với khoảng bootstrap 95% [−0,00376; +0,00364], "
              "chưa đủ bằng chứng để kết luận LightGBM hơn Lai A5. So với nền Mua lại, "
              "LightGBM_FULL tăng +0,00444 MAP@12 với khoảng [+0,00127; +0,00813].")

run_table = t(422)
run_table.rows[4]._tr.addprevious(deepcopy(run_table.rows[3]._tr))
set_rows(run_table, [
    ["Quy trình / notebook", "Thư mục kết quả", "Mã lần chạy", "Kiểm tra"],
    ["NB1", "hm_nb1/", nb1["run_id"], f"{c_nb1}/{c_nb1}"],
    ["NB1B", "hm_nb1b/", nb1b["run_id"], f"{c_nb1b}/{c_nb1b}"],
    ["A5 ALS Time30", "hm_nb2/", a5["run_id"], f"{c_a5}/{c_a5}"],
    ["LightGBM độc lập", "hm_lgbm_standalone/", lgbm["run_id"], f"{c_lgbm}/{c_lgbm}"],
    ["Train_Final", "hm_serving/", final["run_id"], f"{c_final}/{c_final}"],
])

# Replace the stale test chart while keeping its original Word size and caption field.
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
labels = ["Phổ biến", "Mua lại + phổ biến", "ALS A5", "Lai A5", "LightGBM 13", "LightGBM 37"]
keys = [key for _, key in method_rows]
colors = ["#9AA5AF", "#7F8C8D", "#3978B9", "#1B5E9A", "#DD9341", "#C76B16"]
for ax, metric, title in zip(axes, ("map_at_12", "recall_at_12"), ("MAP@12", "Recall@12")):
    vals = [value("T", key, metric) for key in keys]
    bars = ax.barh(labels, vals, color=colors, height=0.66)
    ax.invert_yaxis()
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.set_xlim(0, max(vals) * 1.2)
    ax.grid(axis="x", color="#E5E7EB", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    for bar, val in zip(bars, vals):
        ax.text(val + max(vals) * 0.015, bar.get_y() + bar.get_height() / 2,
                vi(val, 4), va="center", fontsize=8)
axes[1].tick_params(labelleft=False)
fig.subplots_adjust(left=0.19, right=0.99, bottom=0.11, top=0.88, wspace=0.16)
chart = QA / "a5_lgbm_test_chart.png"
fig.savefig(chart, dpi=160, facecolor="white")
plt.close(fig)
image_p = p(363)
blip = next(image_p._p.iter(qn("a:blip")))
rid = blip.get(qn("r:embed"))
doc.part.related_parts[rid]._blob = chart.read_bytes()

doc.save(OUTPUT)
print(OUTPUT)
print(f"checks={sum((c_nb1, c_nb1b, c_a5, c_lgbm, c_final))}")
