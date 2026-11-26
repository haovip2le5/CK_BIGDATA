"""Local read-only dashboard for the saved H&M PySpark project outputs."""

from __future__ import annotations

import json
from datetime import date

import pandas as pd
import streamlit as st

from hm_demo_data import infer_als, load_lightgbm_comparison, load_nb1b, load_project, load_tables
from hm_ui import default_image_source, hero, kpis, product_strip, side_label

SOURCE_LABELS = {"als": "ALS", "recent_repeat": "Mua lại", "popularity": "Phổ biến",
                 "popularity_fill": "Phổ biến bổ sung", "lightgbm": "LightGBM"}




METHODS = {
    # Unified method names matching the evaluation comparison table.
    "popularity": "Phổ biến",
    "recent_repeat_popularity": "Mua lại + phổ biến",
    "als": "ALS A5",
    "recent_repeat_als_popularity": "Lai A5",
}
REPORT_METHODS = {
    "popularity": "Phổ biến",
    "recent_repeat_popularity": "Mua lại + phổ biến",
    "als": "ALS A5",
    "recent_repeat_als_popularity": "Lai A5",
    "lgbm_standalone_sources": "LightGBM 13 đặc trưng",
    "lgbm_standalone_full": "LightGBM 37 đặc trưng",
}
REPORT_WINDOWS = {"V": "Validation", "T": "Test"}
REPORT_METRICS = {"map_at_12": "MAP@12", "recall_at_12": "Recall@12"}
MANAGEMENT_CASES = {
    "fixture_first_ingest": "Nạp lần đầu thành công",
    "fixture_wrong_width_quarantined": "Dòng sai số cột bị đưa vào vùng cách ly",
    "fixture_multiline_fails_explicitly": "File có dòng bị xuống dòng: dừng và báo lỗi, không âm thầm mất dữ liệu",
    "fixture_invalid_quote_fails_explicitly": "File sai dấu ngoặc kép: dừng và báo lỗi, không âm thầm mất dữ liệu",
    "fixture_multiset_preserves_duplicates": "Giữ đủ các lượt mua giống hệt nhau (mua lặp)",
    "fixture_repeat": "Nạp lại cùng file: dùng lại kết quả cũ, không nạp trùng",
    "fixture_renamed_file_same_content": "Đổi tên file nhưng nội dung giống: vẫn nhận ra, không nạp trùng",
    "fixture_recover_before_publish": "Hỏng giữa chừng trước khi công bố: phục hồi, bản cũ vẫn đọc được",
    "fixture_recover_after_publish": "Hỏng sau khi công bố: phục hồi, bản cũ vẫn đọc được",
    "fixture_rule_version_new_job": "Đổi quy tắc kiểm tra: tạo lần nạp mới có mã riêng",
    "fixture_attempt_history_retained": "Giữ nhật ký mọi lần nạp thử",
    "full_source_repeat": "Nạp lại toàn bộ dữ liệu thật: dùng lại kết quả cũ, không nạp trùng",
}
FORMATS = {
    "csv": "CSV",
    "parquet": "Parquet",
    "parquet_week": "Parquet phân vùng tuần",
}
QUERY_DESCRIPTIONS = {
    "A": "Lọc một tuần, tổng hợp theo ngày và kênh",
    "B": "Tổng hợp toàn bộ dữ liệu theo tuần",
    "C": "Nối danh mục sản phẩm, tổng hợp theo nhóm hàng",
}


def fmt_int(value: int | float) -> str:
    return f"{int(value):,}".replace(",", ".")


def percent(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%".replace(".", ",")


def prepare_history_dates(state, identity, minimum, maximum) -> None:
    """Reset the demo-history widget when its customer's valid range changes."""
    previous = state.get("history_dates")
    valid = (isinstance(previous, (list, tuple)) and len(previous) <= 2
             and all(isinstance(day, date) and minimum <= day <= maximum for day in previous))
    if state.get("history_dates_identity") != identity or not valid:
        state["history_dates"] = (minimum, maximum)
    state["history_dates_identity"] = identity


def model_summary(selection: dict, serving: dict | None) -> dict:
    """Describe saved model choices without treating the observed best method as selected."""
    params = selection.get("selected_als_params", {})
    signal = selection.get("interaction_signal", {})
    mode = signal.get("mode", "")
    half_life = signal.get("half_life_days")
    if mode == "time_decay" and half_life is not None:
        name = f"ALS Time{float(half_life):g}"
    elif mode == "time_decay_log" and half_life is not None:
        name = f"ALS Time{float(half_life):g} + log"
    else:
        name = "Implicit ALS"
    return {
        "name": name,
        "parameters": " · ".join(f"{key}={params[key]}" for key in ("rank", "maxIter", "regParam", "alpha") if key in params),
        "candidate": selection.get("selected_candidate_id", selection.get("selected_als_config_id", "—")),
        "method": METHODS.get(selection.get("selected_method"), selection.get("selected_method", "—")),
        "final_status": "Sẵn sàng" if serving else "Chưa có mô hình final hợp lệ",
    }


def show_table(frame: pd.DataFrame, *, height: int | None = None) -> None:
    options = {"width": "stretch", "hide_index": True}
    if height is not None:
        options["height"] = height
    st.dataframe(frame, **options)


@st.cache_data(show_spinner="Đang đọc output NB1/NB2…")
def get_data(root_path: str, nb1_run_id: str, nb2_run_id: str) -> dict:
    # IDs are cache keys. The caller validates the current LATEST files first.
    return load_tables(load_project(root_path))


@st.cache_data(show_spinner="Đang đọc output NB1B…")
def get_nb1b(root_path: str, nb1_run_id: str, nb1b_latest: str) -> dict | None:
    # nb1b_latest is the LATEST.json text, so a new NB1B run invalidates the cache.
    return load_nb1b(load_project(root_path))


NB1B_LAYOUTS = {
    "parquet_week": "Parquet phân vùng tuần",
    "parquet": "Parquet thường",
    "customer_sorted": "Parquet sắp theo khách",
}
NB1B_WORKLOADS = {
    "A": "A · lọc một tuần",
    "B": "B · tổng hợp theo tuần",
    "lookup": "Tra cứu lịch sử 1 khách",
}
NB1B_SCENARIOS = {
    "day1": "Ngày 16/09: nạp lô đầu",
    "day1_replay": "Gửi lại đúng file ngày 16/09",
    "day1_renamed": "Gửi lại cùng nội dung, đổi tên file",
    "day2": "Ngày 17/09",
    "day3_crash": "Ngày 18/09: giả lập sập sau khi ghi file",
    "day3_retry": "Ngày 18/09: chạy lại sau sự cố",
    "day4": "Ngày 19/09",
    "day5_writerA": "Ngày 20/09: writer A ghi trước",
    "day6_writerB_stale": "Ngày 21/09: writer B ghi đồng thời",
    "day6_writerB_retry": "Ngày 21/09: writer B thử lại",
    "day7": "Ngày 22/09",
    "correction_without_replace": "Lô sửa ngày 22/09 gửi nhầm chế độ append",
    "correction_replace": "Lô sửa ngày 22/09 (replace)",
    "restore_original_day": "Khôi phục ngày 22/09 gốc",
}
NB1B_ACTIONS = {
    "committed_append": "✅ Ghi thêm, tạo phiên bản mới",
    "committed_replace": "✅ Thay thế ngày, tạo phiên bản mới",
    "skipped_duplicate": "⏭️ Bỏ qua: lô đã nạp",
    "failed_before_commit": "⚠️ Lỗi trước commit: bảng không đổi",
    "conflict": "⛔ Xung đột phiên bản: từ chối",
    "rejected": "⛔ Từ chối: ngày đã có trong bảng",
}


def render_nb1b_management(nb1b: dict) -> None:
    summary = nb1b["summary"]["incremental"]
    checks = nb1b["checks"]
    st.subheader("Nạp tăng dần và nhật ký giao dịch (NB1B)")
    st.caption(
        "Bảng giao dịch được khởi tạo từ dữ liệu NB1 trước 16/09/2020, sau đó nhận 7 lô CSV hằng ngày "
        "(16–22/09/2020). Mỗi lần ghi thành công tạo một phiên bản mới trong nhật ký _txn_log; "
        "lô lỗi, lô trùng hoặc xung đột không làm thay đổi bảng."
    )
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Lô đã commit", summary["batches_committed"])
    c2.metric("Trung vị mỗi lô", f"{summary['median_batch_seconds']:.2f} s".replace(".", ","))
    c3.metric("Ghi lại toàn bộ bảng", f"{summary['full_rewrite_seconds']:.2f} s".replace(".", ","))
    c4.metric("Phiên bản bảng", summary["table_versions"])
    c5.metric("Kiểm tra NB1B đạt", f"{int(checks['passed'].sum())}/{len(checks)}")
    if summary.get("final_equals_nb1"):
        st.success("Sau 7 lô tăng dần, nội dung bảng khớp hoàn toàn với dữ liệu NB1 đã chấp nhận.")

    left, right = st.columns([3, 2])
    with left:
        incremental = nb1b["incremental"].copy()
        incremental["Lần ghi"] = incremental["label"].map(
            lambda x: "Ghi lại toàn bộ" if x == "full_rewrite" else NB1B_SCENARIOS.get(x, x).split(":")[0]
        )
        st.bar_chart(incremental, x="Lần ghi", y="seconds", y_label="Giây", sort=False)
    with right:
        show_table(incremental[["Lần ghi", "rows_written", "seconds"]].rename(columns={
            "rows_written": "Dòng ghi", "seconds": "Giây"
        }).round({"Giây": 2}))
    st.caption("Lô ngày 16/09 chậm hơn các lô sau vì là lần ghi đầu tiên của phiên Spark (khởi động JVM, nạp lớp).")

    st.markdown("**Kịch bản nạp và cách hệ thống xử lý**")
    log = nb1b["ingest_log"].copy()
    log["Kịch bản"] = log["label"].map(lambda x: NB1B_SCENARIOS.get(x, x))
    log["Kết quả"] = log["action"].map(lambda x: NB1B_ACTIONS.get(x, x))
    log["Phiên bản"] = log["version_before"].astype(int).astype(str) + " → " + log["version_after"].astype(int).astype(str)
    for column in ("accepted_rows", "quarantined_rows"):
        log[column] = log[column].map(lambda x: "–" if pd.isna(x) else fmt_int(x))
    log["Ghi chú"] = log["error"].fillna("")
    reasons = log["quarantine_reasons"].fillna("{}")
    log.loc[reasons != "{}", "Ghi chú"] = "Cách ly: " + reasons[reasons != "{}"]
    show_table(log[["Kịch bản", "source_name", "mode", "Kết quả", "Phiên bản", "accepted_rows",
                    "quarantined_rows", "Ghi chú"]].rename(columns={
        "source_name": "File", "mode": "Chế độ", "accepted_rows": "Dòng nhận", "quarantined_rows": "Dòng cách ly"
    }), height=530)

    st.markdown("**Nhật ký giao dịch của bảng (_txn_log)**")
    txn = nb1b["txn_log"].copy()
    show_table(txn[["version", "operation", "source_name", "accepted_rows", "quarantined_rows",
                    "read_version", "files_added", "files_removed", "committed_at"]].rename(columns={
        "version": "Phiên bản", "operation": "Thao tác", "source_name": "Nguồn", "accepted_rows": "Dòng nhận",
        "quarantined_rows": "Dòng cách ly", "read_version": "Đọc từ phiên bản",
        "files_added": "File thêm", "files_removed": "File gỡ", "committed_at": "Thời điểm commit",
    }), height=390)
    st.caption(
        "Có thể đọc lại bảng ở bất kỳ phiên bản nào trong nhật ký (time travel). Phiên bản 9 khôi phục "
        "ngày 22/09 gốc và được kiểm tra khớp với NB1."
    )
    with st.expander(f"Danh sách {len(checks)} kiểm tra tự động của NB1B"):
        show_table(checks[["check", "passed"]].rename(columns={"check": "Kiểm tra", "passed": "Đạt"}), height=420)
        st.caption("Run NB1B: " + nb1b["manifest"]["run_id"])


def render_nb1b_layouts(nb1b: dict) -> None:
    summary = nb1b["summary"]
    st.subheader("Bố cục lưu trữ cho tra cứu theo khách (NB1B)")
    st.caption(
        "So sánh ba cách sắp xếp cùng một bảng giao dịch: phân vùng theo tuần, Parquet thường, và "
        "Parquet sắp theo customer_id. Trung vị 3 lượt đo (tra cứu: 20 khách × 3 lượt). "
        + summary.get("environment_note", "")
    )
    lookup = summary["lookup"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tra cứu · sắp theo khách", f"{lookup['customer_sorted']['median_seconds']:.2f} s".replace(".", ","))
    c2.metric("Tra cứu · phân vùng tuần", f"{lookup['parquet_week']['median_seconds']:.2f} s".replace(".", ","))
    c3.metric("Dòng đọc vào · sắp theo khách", fmt_int(lookup["customer_sorted"]["median_input_records"]))
    c4.metric("Dòng đọc vào · phân vùng tuần", fmt_int(lookup["parquet_week"]["median_input_records"]))

    medians = nb1b["layout_medians"].copy()
    medians["Truy vấn"] = medians["workload"].map(NB1B_WORKLOADS)
    medians["Bố cục"] = medians["layout"].map(NB1B_LAYOUTS)
    medians["order"] = medians["layout"].map(list(NB1B_LAYOUTS).index)
    # One chart per workload: their scales differ ~10×, a shared axis would flatten A and lookup.
    for column, (workload, title) in zip(st.columns(3), NB1B_WORKLOADS.items()):
        with column:
            st.markdown(f"**{title}**")
            part = medians[medians["workload"] == workload].sort_values("order")
            part = part.assign(**{"Bố cục ": part["layout"].map(
                {"parquet_week": "Phân vùng tuần", "parquet": "Thường", "customer_sorted": "Sắp theo khách"})})
            st.bar_chart(part, x="Bố cục ", y="median_seconds", x_label="", y_label="Giây",
                         horizontal=True, sort=False, height=200)
    show_table(medians[["Truy vấn", "Bố cục", "median_seconds", "median_input_records"]].rename(columns={
        "median_seconds": "Trung vị (giây)", "median_input_records": "Dòng đọc vào"
    }).round({"Trung vị (giây)": 2}))

    left, right = st.columns(2)
    with left:
        st.markdown("**Dữ liệu có thể phải đọc khi tra cứu 1 khách**")
        footer = nb1b["lookup_footer"].copy()
        footer["Bố cục"] = footer["layout"].map(NB1B_LAYOUTS)
        footer["File"] = footer["files_may_read"].astype(str) + "/" + footer["files_total"].astype(str)
        footer["Row group"] = footer["row_groups_may_read"].astype(str) + "/" + footer["row_groups_total"].astype(str)
        footer["MiB chưa nén"] = footer["uncompressed_bytes_may_read"] / (1024**2)
        show_table(footer[["Bố cục", "File", "Row group", "MiB chưa nén"]].round({"MiB chưa nén": 1}))
        st.caption("Tính từ thống kê min/max trong footer Parquet: file nào chắc chắn không chứa khách thì được bỏ qua.")
    with right:
        st.markdown("**Dung lượng từng bố cục**")
        storage = nb1b["layout_storage"].copy()
        storage["Bố cục"] = storage["layout"].map(NB1B_LAYOUTS)
        storage["MiB"] = storage["data_bytes"] / (1024**2)
        show_table(storage[["Bố cục", "data_file_count", "MiB"]].rename(columns={
            "data_file_count": "Số file"
        }).round({"MiB": 1}))
    st.info(
        "Phân vùng theo tuần có lợi cho nạp tăng dần và lọc theo ngày; sắp theo khách có lợi cho tra cứu "
        "lịch sử từng khách. Không bố cục nào nhanh nhất cho mọi truy vấn, nên chọn theo truy vấn chính."
    )



def render_report(runs):
    data = get_data(str(runs.root), runs.nb1["run_id"], runs.nb2["run_id"])
    overview = data["overview"]
    demo = data["demo"]
    metrics = data["metrics"]
    scopes = data["scopes"]
    selection = data["selection"]
    demo_customers = sorted(demo["customer_id"].dropna().unique().tolist())
    nb1b_latest = runs.root / "hm_nb1b" / "LATEST.json"
    nb1b_error = None
    try:
        nb1b = get_nb1b(str(runs.root), runs.nb1["run_id"],
                        nb1b_latest.read_text(encoding="utf-8") if nb1b_latest.is_file() else "")
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        nb1b, nb1b_error = None, str(exc)

    # load_project / load_nb1b refuse any run whose all_checks_passed is not true.
    hero("Báo cáo & kiểm chứng · Đề tài 16",
         "Báo cáo & kiểm chứng",
         "Kho giao dịch H&M xây bằng PySpark: nạp và kiểm tra chất lượng, lưu Parquet phân vùng theo tuần, "
         "nạp tăng dần có nhật ký phiên bản, đo hiệu năng truy vấn, rồi dùng kho này để gợi ý sản phẩm bằng ALS.",
         [("Lượt mua", fmt_int(overview["accepted_rows"])), ("Khách", fmt_int(overview["transaction_customers"])),
          ("Khoảng ngày", f"{overview['min_date']} → {overview['max_date']}"),
          ("Kiểm tra tự động", "đạt toàn bộ")])

    summary = model_summary(selection, runs.serving)
    kpis([
        ("Mô hình nhóm chốt", summary["name"], "Cấu hình được A5 lựa chọn"),
        ("Phương pháp demo", REPORT_METHODS.get(selection.get("selected_method"), summary["method"]),
         "Popularity dự phòng khi thiếu factor"),
        ("Mô hình final", summary["final_status"], "Dùng cùng lựa chọn đã khóa của NB2"),
    ], accent_first=True)
    with st.expander("Cấu hình và phạm vi mô hình đang dùng"):
        st.write("**" + summary["candidate"] + "**")
        st.caption(summary["parameters"] or "Tham số đọc từ selection lock của NB2.")
        signal = selection.get("interaction_signal", {})
        if signal.get("all_prior_rows_retained"):
            st.write("Dùng toàn bộ lịch sử trước mốc dự đoán; giao dịch cũ có trọng số giảm theo thời gian.")
        if runs.serving:
            st.write(f"Final học đến **{runs.serving['training_max_date']}**, gợi ý cho "
                     f"**{runs.serving['prediction_start']} → {runs.serving['prediction_end']}**.")
            st.caption("Cửa sổ sau dữ liệu chưa có nhãn để tính MAP@12 hoặc Recall@12.")
        st.caption("Khách thiếu factor dùng sản phẩm phổ biến. Điểm ALS là điểm xếp hạng, không phải xác suất mua.")

    with st.sidebar:
        side_label("Phiên bản đang xem")
        lines = [("NB1", runs.nb1["run_id"]), ("NB2", runs.nb2["run_id"])]
        if nb1b is not None:
            lines.append(("NB1B", nb1b["manifest"]["run_id"]))
        st.markdown("".join(f"<div style='font-size:12.5px;margin:3px 0'><b>{k}</b> "
                            f"<code style='font-size:11.5px'>{v}</code></div>" for k, v in lines),
                    unsafe_allow_html=True)
        st.caption("Mọi run đều ở trạng thái ready và tham chiếu đúng data_version của NB1. "
                   "Demo offline theo mốc 2020, không phải dịch vụ gợi ý hiện tại.")


    tab_manage, tab_lookup, tab_recommend = st.tabs(
        ["01  Quản lý & chất lượng", "02  Tra cứu & hiệu năng", "03  Gợi ý & đánh giá"]
    )


    with tab_manage:
        st.header("Quản lý dữ liệu giao dịch")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Dòng mua được chấp nhận", fmt_int(overview["accepted_rows"]))
        c2.metric("Khách có giao dịch", fmt_int(overview["transaction_customers"]))
        c3.metric("Sản phẩm có giao dịch", fmt_int(overview["transaction_articles"]))
        c4.metric("Dòng cách ly", fmt_int(overview["quarantined_rows"]))
        st.caption(
            f"Khoảng ngày: {overview['min_date']} đến {overview['max_date']}. "
            f"Có {fmt_int(overview['duplicates']['extra_identical_rows'])} dòng giống nhau hoàn toàn "
            "được giữ theo quy tắc bảo toàn lượt mua lặp. Price giữ nguyên thang của nguồn; chưa xác định đơn vị tiền."
        )

        left, right = st.columns(2)
        with left:
            st.subheader("Phân bố theo kênh")
            channels = data["channels"].copy()
            channels["Kênh"] = channels["sales_channel_id"].map(lambda x: f"Kênh {x}")
            channels = channels.set_index("Kênh")[["purchase_rows"]].rename(columns={"purchase_rows": "Dòng mua"})
            st.bar_chart(channels, horizontal=True, height=220)
        with right:
            st.subheader("Nhóm sản phẩm có nhiều lượt mua")
            groups = data["groups"].nlargest(8, "purchase_rows")
            groups = groups.set_index("product_group_name")[["purchase_rows"]].rename(columns={"purchase_rows": "Dòng mua"})
            st.bar_chart(groups, horizontal=True, sort=False, height=320)

        st.subheader("Chất lượng dữ liệu")
        catalog = data["quality"]["catalogs"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Khách trong danh mục", fmt_int(catalog["customers"]["rows"]))
        c2.metric("Sản phẩm trong danh mục", fmt_int(catalog["articles"]["rows"]))
        c3.metric("Quy tắc tạo dòng cách ly", len(data["quality"]["rules"]))
        missing_kind = st.radio("Xem thuộc tính thiếu", ["Khách hàng", "Sản phẩm"], horizontal=True)
        missing = data["customer_missing"] if missing_kind == "Khách hàng" else data["article_missing"]
        nulls = pd.DataFrame(
            [{"Cột": name, "Số giá trị thiếu": count, "Tỷ lệ (%)": 100 * count / missing["rows"]}
             for name, count in missing["null_counts"].items()]
        ).sort_values("Số giá trị thiếu", ascending=False)
        show_table(nulls.round({"Tỷ lệ (%)": 2}), height=280)
        st.caption("Thiếu metadata được báo cáo riêng; không tự loại giao dịch chỉ vì thuộc tính mô tả bị thiếu.")

        st.subheader("Kiểm chứng nạp lại và phục hồi")
        management = data["management"].copy()
        readable = pd.DataFrame({
            "Kiểm chứng": management["case_id"].map(lambda c: MANAGEMENT_CASES.get(c, c)),
            "Chạy trên": management["is_fixture"].map({True: "Dữ liệu giả lập", False: "Dữ liệu thật H&M (31,8 triệu dòng)"}),
            "Kết quả": management["passed"].map({True: "✅ Đạt", False: "❌ Chưa đạt"}),
            "Mã kiểm chứng": management["case_id"],
        })
        show_table(readable, height=470)
        st.caption(f"{int(management['passed'].sum())}/{len(management)} kiểm chứng đạt. "
                   "Dữ liệu giả lập dùng để thử các tình huống lỗi mà không làm hỏng dữ liệu thật.")
        with st.expander("Chi tiết các trường hợp kiểm chứng"):
            show_table(management)
            st.caption("Fixture là dữ liệu tổng hợp để thử nạp lỗi, chạy lại và phục hồi; không phải giao dịch H&M thật.")
        with st.expander("Manifest và phiên bản"):
            st.json({
                "nb1_run_id": runs.nb1["run_id"],
                "data_version": runs.nb1["data_version"],
                "schema_version": runs.nb1["schema_version"],
                "mapping_version": runs.nb1["mapping_version"],
                "all_checks_passed": runs.nb1["all_checks_passed"],
            })

        st.divider()
        if nb1b is not None:
            render_nb1b_management(nb1b)
        elif nb1b_error:
            st.warning(f"Không đọc được output NB1B: {nb1b_error}")
        else:
            st.info("Chưa có thư mục hm_nb1b. Chạy NB1B_HM_Quan_ly_Giao_dich_Bo_sung.ipynb để xem nạp tăng dần và nhật ký giao dịch.")


    with tab_lookup:
        st.header("Tra cứu mẫu và hiệu năng hệ thống")
        st.caption("Lịch sử dưới đây chỉ thuộc 20 khách demo và tối đa 200 dòng/khách theo phạm vi NB1.")
        lookup_customer = st.selectbox(
            "Khách demo", demo_customers, key="lookup_customer",
            format_func=lambda value: value[:16] + "…"
        )
        history = data["history"].copy()
        history = history[history["customer_id"] == lookup_customer]
        history["t_dat"] = pd.to_datetime(history["t_dat"])
        if not history.empty:
            minimum = history["t_dat"].min().date()
            maximum = history["t_dat"].max().date()
            prepare_history_dates(st.session_state,
                                  (str(runs.root), runs.nb1["run_id"], lookup_customer), minimum, maximum)
            chosen_dates = st.date_input(
                "Lọc ngày mua", min_value=minimum, max_value=maximum,
                key="history_dates"
            )
            if isinstance(chosen_dates, tuple) and len(chosen_dates) == 2:
                start, end = chosen_dates
                history = history[history["t_dat"].dt.date.between(start, end)]
            else:
                st.info("Chọn đủ ngày bắt đầu và ngày kết thúc để xem lịch sử mẫu.")
                history = history.iloc[0:0]
            history = history.merge(data["article_lookup"], on="article_id", how="left", validate="many_to_one")
            history = history.sort_values("t_dat", ascending=False)
            st.metric("Dòng lịch sử đang xem", fmt_int(len(history)))
            show_table(history[["t_dat", "article_id", "prod_name", "product_group_name", "colour_group_name", "sales_channel_id"]], height=310)
        else:
            st.info("Khách này không có dòng lịch sử trong mẫu demo đã xuất.")

        st.divider()
        st.subheader("Benchmark định dạng")
        st.caption("Trung vị của 3 lượt đo cho mỗi truy vấn/định dạng trên lần chạy NB1; cache Spark được xóa, cache hệ điều hành không kiểm soát.")
        medians = data["query_medians"].copy()
        medians["Định dạng"] = medians["format"].map(FORMATS)
        median_chart = medians.pivot(index="query_id", columns="Định dạng", values="median_seconds")
        st.bar_chart(median_chart, x_label="Truy vấn", y_label="Giây")
        show_table(median_chart.reset_index().rename(columns={"query_id": "Truy vấn"}).round(2))
        st.caption("A: " + QUERY_DESCRIPTIONS["A"] + " · B: " + QUERY_DESCRIPTIONS["B"] + " · C: " + QUERY_DESCRIPTIONS["C"])

        left, right = st.columns(2)
        with left:
            st.subheader("Dung lượng dữ liệu")
            storage = data["storage"].copy()
            storage["Định dạng"] = storage["format"].map(FORMATS)
            storage["MiB"] = storage["data_bytes"] / (1024**2)
            st.bar_chart(storage.set_index("Định dạng")[["MiB"]], y_label="MiB")
            show_table(storage[["Định dạng", "row_count", "data_file_count", "MiB"]].rename(columns={
                "row_count": "Số dòng", "data_file_count": "Số file dữ liệu"
            }).round({"MiB": 1}))
        with right:
            st.subheader("Đường cong quy mô")
            scale = data["scale"].groupby("actual_rows", as_index=False)["seconds"].median()
            scale["Triệu dòng"] = scale["actual_rows"] / 1_000_000
            st.line_chart(scale.set_index("Triệu dòng")[["seconds"]].rename(columns={"seconds": "Giây"}), y_label="Giây")
            show_table(scale.rename(columns={"actual_rows": "Dòng thực", "seconds": "Trung vị (giây)"}).round(2))

        if nb1b is not None:
            st.divider()
            render_nb1b_layouts(nb1b)


    with tab_recommend:
        st.header("Gợi ý top-12 và đánh giá")
        st.caption("MAP@12 và Recall@12 là tỷ lệ từ 0 đến 1, hiển thị 5 chữ số thập phân như trong báo cáo. "
                   "Điểm được tính trên khách có nhãn trong từng cửa sổ.")
        nb2_metrics = metrics.loc[
            metrics["cohort"].eq("all") & metrics["window"].isin(REPORT_WINDOWS)
            & metrics["model"].isin(METHODS) & metrics["metric"].isin(REPORT_METRICS),
            ["window", "model", "metric", "n_users", "value"],
        ]
        try:
            lgbm_metrics = load_lightgbm_comparison(runs, nb2_metrics)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            st.warning(f"Không thể hiển thị kết quả đối chiếu LightGBM. {exc}")
            lgbm_metrics = None
        if lgbm_metrics is None:
            comparison = nb2_metrics
        else:
            comparison = pd.concat([nb2_metrics, lgbm_metrics], ignore_index=True)
            st.caption("Nguồn điểm: A5 và thí nghiệm LightGBM độc lập. LightGBM được đưa vào bảng để đối chiếu.")

        method_order = [method for method in REPORT_METHODS if method in set(comparison["model"])]
        column_order = [(window, metric) for window in REPORT_WINDOWS for metric in REPORT_METRICS]
        metric_table = comparison.pivot(index="model", columns=["window", "metric"], values="value")
        metric_table = metric_table.reindex(index=method_order, columns=column_order)
        metric_table.columns = [f"{REPORT_METRICS[metric]} ({window})" for window, metric in column_order]
        metric_table = metric_table.rename(index=REPORT_METHODS).rename_axis("Phương pháp")
        formatted_table = metric_table.map(lambda value: f"{value:.5f}".replace(".", ",") if pd.notna(value) else "—")
        show_table(formatted_table.reset_index())
        export = comparison[["window", "model", "metric", "n_users", "value"]].sort_values(
            "window", key=lambda column: column.map({"V": 0, "T": 1}), kind="stable"
        )
        st.download_button("Tải bảng đánh giá CSV", export.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"danh_gia_{runs.nb2['run_id']}.csv", mime="text/csv",
                           key="report_metrics_csv", on_click="ignore")

        for column, (metric, title) in zip(st.columns(2), REPORT_METRICS.items()):
            with column:
                chart = comparison[comparison["metric"].eq(metric)].pivot(index="model", columns="window", values="value")
                chart = chart.reindex(index=method_order, columns=REPORT_WINDOWS).rename(index=REPORT_METHODS, columns=REPORT_WINDOWS)
                chart.index.name = "Phương pháp"
                st.subheader(title)
                # Horizontal: x_label names the category axis, y_label the value axis.
                st.bar_chart(chart, x_label="", y_label="Tỷ lệ", horizontal=True, stack=False, sort=False, height=300)
        st.caption("ALS A5 dùng sản phẩm phổ biến dự phòng cho khách thiếu factor. Lai A5 ưu tiên mua lại trong 4 tuần, rồi ALS, rồi phổ biến.")

        st.info(
            "Phương pháp nhóm chốt: " + METHODS[selection["selected_method"]] +
            ". Cấu hình ALS được chọn từ các cửa sổ validation của A5; test dùng để đối chiếu và không chọn lại cấu hình."
        )
        if selection.get("primary_method_policy") == "fixed_als_by_user":
            st.caption("Nhóm giữ ALS làm phương pháp chính theo phạm vi đề tài. Các baseline và Hybrid vẫn được báo cáo đầy đủ; "
                       "việc chốt ALS không có nghĩa ALS luôn có chỉ số cao nhất trong bảng.")
        candidate = selection.get("selected_candidate_id")
        signal = selection.get("interaction_signal", {})
        if candidate:
            st.caption(
                f"Cấu hình ALS đang dùng: {candidate} · {signal.get('mode', 'không rõ tín hiệu')} "
                f"· half-life {signal.get('half_life_days', 'không áp dụng')} ngày "
                f"· run {runs.nb2['run_id']}."
            )
        test_map = nb2_metrics[nb2_metrics["window"].eq("T") & nb2_metrics["metric"].eq("map_at_12")]
        test_best = test_map.sort_values("value", ascending=False).iloc[0]
        if test_best["model"] != selection["selected_method"]:
            st.caption(
                f"{REPORT_METHODS[test_best['model']]} có MAP@12 cao nhất trên test trong bốn phương pháp của A5."
            )
        st.subheader("Xem gợi ý cho khách demo")
        demo_all = data.get("demo_all", demo)
        demo_methods = [m for m in REPORT_METHODS if m in set(demo_all["model"])]
        default_idx = demo_methods.index(selection["selected_method"]) if selection["selected_method"] in demo_methods else 0
        c1, c2, c3 = st.columns(3)
        with c1:
            window = st.selectbox("Cửa sổ", ["V", "T"], index=1, format_func=lambda x: "Validation" if x == "V" else "Test")
        with c2:
            model = st.selectbox("Phương pháp", demo_methods, index=default_idx, format_func=REPORT_METHODS.get)
        win_df = demo_all[demo_all["window"] == window]
        model_custs = set(win_df[win_df["model"] == model]["customer_id"].dropna().unique())
        cust_method_counts = win_df.groupby("customer_id")["model"].nunique()
        full6_custs = sorted(c for c, cnt in cust_method_counts.items() if cnt == len(demo_methods) and c in model_custs)
        other_custs = sorted(model_custs - set(full6_custs))
        rec_customer_options = full6_custs + other_custs
        with c3:
            customer = st.selectbox("Khách demo", rec_customer_options, key="rec_customer", format_func=lambda value: value[:16] + "…")

        chosen = demo_all[
            (demo_all["window"] == window) & (demo_all["model"] == model) & (demo_all["customer_id"] == customer)
        ].sort_values("rank")
        if len(chosen) != int(runs.nb2["protocol"]["k"]):
            st.error("Danh sách gợi ý của khách này không đủ 12 sản phẩm. Kiểm tra output đã lưu.")
        else:
            target_start = chosen["target_window_start"].iloc[0]
            target_end = chosen["target_window_end"].iloc[0]
            score_note = "Điểm LightGBM là điểm xếp hạng LambdaRank." if model.startswith("lgbm_") else "Score ALS là điểm xếp hạng, không phải xác suất mua."
            st.caption(f"Mốc mục tiêu: {target_start} đến {target_end}. {score_note}")
            image_source = st.session_state.get("image_root") or default_image_source(runs.root)
            product_strip([{
                "article_id": str(r.article_id), "name": str(r.prod_name) if pd.notna(r.prod_name) else "Sản phẩm",
                "meta": f"{r.colour_group_name} · {SOURCE_LABELS.get(r.source, r.source)}",
                "group": str(r.product_group_name or ""), "tag": f"#{int(r.rank)}",
            } for r in chosen.itertuples()], image_source)
            with st.expander("Bảng chi tiết và số sản phẩm theo nguồn"):
                visible = chosen[["rank", "article_id", "prod_name", "product_group_name", "colour_group_name", "source", "is_fallback"]].copy()
                show_table(visible.rename(columns={
                    "rank": "Hạng", "article_id": "Mã sản phẩm", "prod_name": "Tên sản phẩm",
                    "product_group_name": "Nhóm", "colour_group_name": "Màu",
                    "source": "Nguồn gợi ý", "is_fallback": "Fallback"
                }), height=470)
                source_counts = chosen["source"].value_counts().rename_axis("Nguồn").reset_index(name="Sản phẩm")
                show_table(source_counts)

        if st.button("Tính lại top-12 từ mô hình ALS đã lưu", type="primary"):
            with st.spinner("Đang đọc factor và tính điểm cho khách đã chọn…"):
                try:
                    live = infer_als(runs, data["article_lookup"], customer, window)
                except (FileNotFoundError, ValueError) as exc:
                    st.error(f"Không thể suy luận bằng ALS: {exc}")
                    live = None
            if live is None:
                st.warning("Khách này chưa có factor ALS. NB2 sử dụng gợi ý fallback trong output đã lưu.")
            else:
                show_table(live[["rank", "article_id", "prod_name", "product_group_name", "colour_group_name", "als_score"]].rename(columns={
                    "rank": "Hạng", "article_id": "Mã sản phẩm", "prod_name": "Tên sản phẩm",
                    "product_group_name": "Nhóm", "colour_group_name": "Màu", "als_score": "Điểm ALS"
                }))
                saved_als = demo_all[
                    (demo_all["window"] == window) & (demo_all["model"] == "als") & (demo_all["customer_id"] == customer)
                ].sort_values("rank")
                if live["article_id"].tolist() == saved_als["article_id"].tolist():
                    st.success("Top-12 tính mới từ mô hình khớp hoàn toàn với output ALS đã lưu.")
                else:
                    st.warning("Top-12 tính mới khác output đã lưu; kiểm tra phiên bản mô hình và quy tắc xếp hạng.")

        st.divider()
        st.subheader("Phạm vi và nhóm khách")
        scope = scopes[scopes["window"] == window].iloc[0]
        a, b, c, d = st.columns(4)
        a.metric("Khách được chấm", fmt_int(scope["evaluation_users"]))
        b.metric("Khách được gợi ý", fmt_int(scope["prediction_users"]))
        c.metric("Có lịch sử trước mốc", fmt_int(scope["eval_warm_history"]))
        d.metric("Chưa có lịch sử", fmt_int(scope["eval_cold_history"]))
        st.caption(
            f"Huấn luyện từ toàn bộ lịch sử trước {scope['target_window_start']}: "
            f"{fmt_int(scope['training_rows'])} dòng và {fmt_int(scope['training_pairs'])} cặp khách–sản phẩm. "
            "Phạm vi dự đoán gồm khách được chấm và khách demo, không phải mọi khách trong danh mục."
        )
        cohort_metrics = metrics[
            (metrics["window"] == window) & (metrics["model"] == model) &
            metrics["metric"].isin(["map_at_12", "recall_at_12", "popularity_fill_user_rate", "missing_als_factor_user_rate"])
        ].copy()
        cohort_metrics["Giá trị (%)"] = cohort_metrics["value"] * 100
        cohort_table = cohort_metrics.pivot_table(index=["cohort", "n_users"], columns="metric", values="Giá trị (%)").reset_index()
        show_table(cohort_table.round(2))

        with st.expander("Thử tham số ALS và khoảng bootstrap"):
            st.write("Các cấu hình ALS trong lần chạy đang chọn được so sánh trên validation; cấu hình thắng được fit lại trước test.")
            show_table(data["trials"].round(4))
            bootstrap = data["bootstrap"].copy()
            bootstrap = bootstrap[(bootstrap["window"] == window) & (
                (bootstrap["left"] == "recent_repeat_als_popularity") &
                (bootstrap["right"] == "recent_repeat_popularity")
            )]
            bootstrap = bootstrap[["metric", "observed_difference", "ci_low", "ci_high", "n_users"]].copy()
            bootstrap[["observed_difference", "ci_low", "ci_high"]] *= 100
            show_table(bootstrap.rename(columns={
                "metric": "Chỉ số", "observed_difference": "Hybrid − Mua lại + phổ biến (điểm %)",
                "ci_low": "Cận dưới (điểm %)", "ci_high": "Cận trên (điểm %)", "n_users": "Số khách"
            }).round(3))
            st.caption("Khoảng bootstrap lấy mẫu lại khách trên một lần fit; không đo biến động giữa nhiều seed huấn luyện.")

    st.divider()
    st.caption("Nguồn: output NB1/NB1B/NB2 đã lưu trong thư mục dự án. UI chỉ đọc dữ liệu; nút ALS chỉ suy luận từ factor đã huấn luyện, không fit lại mô hình.")
