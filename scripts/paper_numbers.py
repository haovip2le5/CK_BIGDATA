"""Tính lại từ các thư mục kết quả thực nghiệm mọi con số dùng trong bài báo.

Mỗi giá trị đều đọc từ tệp kết quả đã lưu (CSV, JSON, Parquet). Không có số nhập tay.
Hàm facts() trả về từ điển; build_hm_paper.py dùng nó để kiểm tra từng số trong bài.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import pandas as pd
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[1]


def _run_dir(name: str) -> Path:
    latest = json.loads((ROOT / name / "LATEST.json").read_text(encoding="utf-8"))
    return (ROOT / name / latest["manifest"]).parent


def signal_ablation_dir() -> Path:
    candidates = [
        ROOT / "hm_nb2-20261125T072523Z-1-001" / "hm_nb2" / "runs" / "20261101T055222Z_a08c74cf",
        ROOT / "hm_nb2_goc" / "runs" / "20261101T055222Z_a08c74cf",
        ROOT / "hm_nb2" / "runs" / "20261101T055222Z_a08c74cf",
    ]
    for path in candidates:
        if (path / "als_validation_trials.csv").exists() and (
            (path / "experiments" / "candidate_summary.csv").exists() or (path / "candidate_summary.csv").exists()
        ):
            return path
    raise FileNotFoundError("Không tìm thấy dữ liệu khảo sát 5 tín hiệu (run 20261101T055222Z_a08c74cf).")


def load_signal_ablation() -> dict:
    sig_dir = signal_ablation_dir()
    man = json.loads((sig_dir / "manifest.json").read_text(encoding="utf-8"))
    assert man.get("status") == "ready", f"Run khảo sát tín hiệu chưa sẵn sàng: {man.get('status')}"
    chk_raw = json.loads((sig_dir / "checks.json").read_text(encoding="utf-8"))
    if isinstance(chk_raw, list):
        checks_total = len(chk_raw)
        checks_passed = sum(1 for item in chk_raw if item.get("passed"))
    else:
        checks_total = int(chk_raw.get("total", 0))
        checks_passed = int(chk_raw.get("passed", 0))
    assert checks_total > 0 and checks_passed == checks_total, f"Kiểm tra không đạt ở {sig_dir}: {checks_passed}/{checks_total}"

    trials = pd.read_csv(sig_dir / "als_validation_trials.csv")
    cs_path = sig_dir / "experiments" / "candidate_summary.csv"
    if not cs_path.exists():
        cs_path = sig_dir / "candidate_summary.csv"
    cand = pd.read_csv(cs_path).set_index("signal_id")

    spec = [
        ("raw", "Đếm thô"),
        ("log", "log(1+n)"),
        ("time30", "Time30"),
        ("time90", "Time90"),
        ("time180", "Time180"),
    ]
    ordered = []
    by_signal = {}
    for sid, label in spec:
        row = cand.loc[sid]
        cid = str(row["candidate_id"])
        sub = trials[trials["config_id"] == cid].set_index("window")
        cv2 = float(sub.loc["CV_2", "map_at_12"])
        cv1 = float(sub.loc["CV_1", "map_at_12"])
        cv0 = float(sub.loc["CV_0", "map_at_12"])
        mean_map = float(row["mean_map_at_12"])
        mean_rec = float(row["mean_recall_at_12"])
        assert abs((cv2 + cv1 + cv0) / 3.0 - mean_map) < 1e-12, f"Lệch trung bình MAP@12 ở tín hiệu {sid}"
        rec_calc = float((sub.loc["CV_2", "recall_at_12"] + sub.loc["CV_1", "recall_at_12"] + sub.loc["CV_0", "recall_at_12"]) / 3.0)
        assert abs(rec_calc - mean_rec) < 1e-12, f"Lệch trung bình Recall@12 ở tín hiệu {sid}"
        info = {
            "signal_id": sid,
            "config_id": cid,
            "label": label,
            "cv2": cv2,
            "cv1": cv1,
            "cv0": cv0,
            "mean_map": mean_map,
            "mean_recall": mean_rec,
            "half_life_days": None if pd.isna(row["half_life_days"]) else int(float(row["half_life_days"])),
            "evaluations_total": int(row["evaluations_total"]),
        }
        ordered.append(info)
        by_signal[sid] = info

    return {
        "dir": sig_dir,
        "run_id": str(man["run_id"]),
        "nb1_run_id": str(man["nb1_run_id"]),
        "checks_passed": checks_passed,
        "checks_total": checks_total,
        "test_metrics_computed": bool(man.get("protocol", {}).get("test_metrics_computed", False)),
        "ordered": ordered,
        "by_signal": by_signal,
        "time30_gain_pct": 100.0 * (by_signal["time30"]["mean_map"] / by_signal["raw"]["mean_map"] - 1.0),
    }


def facts() -> dict:
    nb1, nb1b, nb2, lg, sv = (_run_dir(n) for n in ("hm_nb1", "hm_nb1b", "hm_nb2", "hm_lgbm_standalone", "hm_serving"))
    F: dict = {}

    # ---- dữ liệu và kiểm định
    ov = json.loads((nb1 / "overview_metrics.json").read_text(encoding="utf-8"))
    F["rows"] = ov["purchase_rows"]
    F["customers_catalog"] = ov["catalogs"]["customers"]["rows"]
    F["articles_catalog"] = ov["catalogs"]["articles"]["rows"]
    F["customers_tx"] = ov["transaction_customers"]
    F["articles_tx"] = ov["transaction_articles"]
    F["min_date"], F["max_date"] = ov["min_date"], ov["max_date"]
    F["quarantined"] = ov["quarantined_rows"]
    F["dup_rows"] = ov["duplicates"]["extra_identical_rows"]
    ch = {c["sales_channel_id"]: c["count"] for c in ov["channels"]}
    F["ch1_pct"] = 100 * ch[1] / F["rows"]
    F["ch2_pct"] = 100 * ch[2] / F["rows"]
    F["q7"] = {r["activity_group"]: r["customers"] for r in json.loads((nb1 / "queries/Q7_customer_activity.json").read_text(encoding="utf-8"))}
    F["weeks"] = len(pd.read_parquet(nb1 / "weekly_summary.parquet"))

    # ---- lưu trữ và truy vấn (Kaggle)
    st = pd.read_csv(nb1 / "storage_stats.csv").set_index("format")
    F["mb"] = {k: st.loc[k, "data_bytes"] / 1e6 for k in st.index}
    F["files"] = {k: int(st.loc[k, "data_file_count"]) for k in st.index}
    F["ratio_week"] = float(st.loc["parquet_week", "csv_bytes_over_variant_bytes"])
    qm = pd.read_csv(nb1 / "query_benchmark_medians.csv")
    F["q"] = {(r.query_id, r.format): float(r.median_seconds) for r in qm.itertuples()}
    F["speedup_A"] = (F["q"][("A", "csv")] / F["q"][("A", "parquet_week")], F["q"][("A", "csv")] / F["q"][("A", "parquet")])

    # ---- nạp tăng dần và bố cục sắp xếp (Windows)
    lm = pd.read_csv(nb1b / "layout_benchmark_medians.csv")
    F["layout"] = {(r.workload, r.layout): (float(r.median_seconds), float(r.median_input_records)) for r in lm.itertuples()}
    ls_ = pd.read_csv(nb1b / "layout_storage.csv").set_index("layout")
    F["sorted_mb"] = ls_.loc["customer_sorted", "data_bytes"] / 1e6
    F["sorted_files"] = int(ls_.loc["customer_sorted", "data_file_count"])
    inc = pd.read_csv(nb1b / "incremental_vs_full.csv")
    daily = inc[inc.label != "full_rewrite"]
    F["daily_median_s"] = float(daily.seconds.median())
    F["full_rewrite_s"] = float(inc[inc.label == "full_rewrite"].seconds.iloc[0])
    il = pd.read_csv(nb1b / "ingest_log.csv")
    F["ingest"] = il[["label", "action", "version_before", "version_after", "rows_written", "quarantined_rows", "seconds"]].to_dict("records")
    F["nb1b_versions"] = int(il.version_after.max())

    # ---- cohort và cửa sổ
    sc = pd.read_csv(nb2 / "data_scopes.csv").set_index("window")
    F["cohort_users"] = int(sc.loc["V", "cohort_catalog_users"])
    F["eval_users"] = {w: int(sc.loc[w, "evaluation_users"]) for w in sc.index}
    F["windows"] = {w: (sc.loc[w, "target_window_start"], sc.loc[w, "target_window_end"]) for w in sc.index}
    cw = pd.read_csv(nb1 / "cohort_window_stats.csv").set_index("window")
    F["T_warm"] = int(cw.loc["test", "users_with_any_prior_history"])
    F["T_cold"] = int(cw.loc["test", "users_without_any_prior_history"])

    # ---- chỉ số gợi ý
    comp = pd.read_csv(lg / "final_method_comparison.csv")
    F["metrics"] = {(r.window, r.method): (float(r.map_at_12), float(r.recall_at_12)) for r in comp.itertuples()}
    ab = pd.read_csv(nb2 / "paired_bootstrap.csv")
    F["boot_a5"] = {(r.window, r.left, r.right, r.metric): (float(r.observed_difference), float(r.ci_low), float(r.ci_high)) for r in ab.itertuples()}
    lb = pd.read_csv(lg / "paired_bootstrap.csv")
    F["boot_lg"] = {(r.window, r.contrast, r.metric): (float(r.observed_difference), float(r.ci_low), float(r.ci_high)) for r in lb.itertuples()}
    rs = pd.read_csv(nb2 / "results_summary.csv")
    lr = pd.read_csv(lg / "results_summary.csv")
    def pick(df, **kw):
        m = df
        for k, v in kw.items():
            m = m[m[k] == v]
        return float(m.iloc[0].map_at_12)
    F["T_cohort_map"] = {
        "popularity": (pick(rs, window="T", method="popularity", cohort="warm_history"), pick(rs, window="T", method="popularity", cohort="cold_history")),
        "repeat": (pick(rs, window="T", method="recent_repeat_popularity", cohort="warm_history"), pick(rs, window="T", method="recent_repeat_popularity", cohort="cold_history")),
        "als": (pick(rs, window="T", method="als_a4_ctrl_r64_i5_reg0p2_a10", cohort="warm_history"), pick(rs, window="T", method="als_a4_ctrl_r64_i5_reg0p2_a10", cohort="cold_history")),
        "hybrid": (pick(rs, window="T", method="hybrid_a4_ctrl_r64_i5_reg0p2_a10", cohort="warm_history"), pick(rs, window="T", method="hybrid_a4_ctrl_r64_i5_reg0p2_a10", cohort="cold_history")),
        "lgbm13": (pick(lr, window="T", method="lgbm_standalone_sources", cohort="has_history"), pick(lr, window="T", method="lgbm_standalone_sources", cohort="cold_history")),
        "lgbm37": (pick(lr, window="T", method="lgbm_standalone_full", cohort="has_history"), pick(lr, window="T", method="lgbm_standalone_full", cohort="cold_history")),
    }
    b0 = rs[(rs.window == "T") & (rs.cohort == "all")].set_index("method").map_at_12
    F["T_b0_als"] = float(b0["als_b0_time30_alpha10"])
    F["T_b0_hybrid"] = float(b0["hybrid_b0_time30_alpha10"])
    pum = pd.read_csv(nb2 / "per_user_metrics.csv")
    lum = pd.read_csv(lg / "per_user_metrics.csv")
    def hit(df, m):
        x = df[(df.window == "T") & (df.method == m)]
        return int((x.ap_at_12 > 0).sum()), 100 * float((x.ap_at_12 > 0).mean())
    F["hit"] = {"popularity": hit(pum, "popularity"), "repeat": hit(pum, "recent_repeat_popularity"),
                "als": hit(pum, "als_a4_ctrl_r64_i5_reg0p2_a10"), "hybrid": hit(pum, "hybrid_a4_ctrl_r64_i5_reg0p2_a10"),
                "lgbm13": hit(lum, "lgbm_standalone_sources"), "lgbm37": hit(lum, "lgbm_standalone_full")}
    vs = pd.read_csv(nb2 / "validation_summary.csv")
    F["val"] = {r.variant: (r.rank, r.regParam, r.alpha, r.maxIter, float(r.als_mean_map_at_12), float(r.hybrid_mean_map_at_12)) for r in vs.itertuples()}
    F["selected"] = vs[vs.selected_primary].variant.iloc[0]

    # ---- sản phẩm mới trong tuần T (chưa từng được mua trước 16/09/2020)
    acc = glob.glob(str(ROOT / "hm_nb1/ingestion/versions/*/accepted"))[0]
    d = ds.dataset(acc, format="parquet", partitioning="hive")
    cohort = pd.read_parquet(nb1 / "cohort.parquet")
    ccol = "customer_id" if "customer_id" in cohort.columns else cohort.columns[0]
    eval_ids = set(pum[(pum.window == "T") & (pum.method == "popularity")].customer_id)
    first = d.to_table(columns=["article_id", "t_dat"]).to_pandas()
    first["t_dat"] = pd.to_datetime(first.t_dat)
    first_seen = first.groupby("article_id").t_dat.min()
    tx_week = d.to_table(filter=ds.field("customer_id").isin(list(eval_ids))).to_pandas()
    tx_week["t_dat"] = pd.to_datetime(tx_week.t_dat)
    wk = tx_week[(tx_week.t_dat >= "2020-09-16") & (tx_week.t_dat <= "2020-09-22")]
    pairs = wk[["customer_id", "article_id"]].drop_duplicates()
    F["T_pairs"] = len(pairs)
    pairs = pairs.assign(first=pairs.article_id.map(first_seen))
    F["T_new_pairs"] = int((pairs["first"] >= "2020-09-16").sum())
    F["T_new_pct"] = 100 * F["T_new_pairs"] / F["T_pairs"]

    # ---- huấn luyện lại mô hình cuối
    ts = json.loads((sv / "training_scope.json").read_text(encoding="utf-8"))
    F["final"] = {k: ts[k] for k in ("rows", "users", "items", "training_pairs", "prediction_start", "prediction_end")}
    fm = json.loads((sv / "manifest.json").read_text(encoding="utf-8"))
    F["final"]["fit_seconds"] = float(fm["fit_seconds"])
    F["final"]["als_params"] = fm["selected_als_params"]
    tm = pd.read_csv(sv / "timings.csv") if (sv / "timings.csv").exists() else None
    F["final_timings"] = tm.to_dict("records") if tm is not None else None
    F["sig"] = load_signal_ablation()
    return F


if __name__ == "__main__":
    import pprint
    f = facts()
    for k in ("T_pairs", "T_new_pairs", "T_new_pct", "hit", "T_cohort_map", "T_warm", "T_cold", "eval_users", "speedup_A", "final", "T_b0_als", "T_b0_hybrid"):
        print(k, "=", end=" ")
        pprint.pprint(f[k], width=140)
