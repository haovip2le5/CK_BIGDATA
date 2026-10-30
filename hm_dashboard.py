"""Local read-only dashboard for the saved H&M PySpark project outputs."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from hm_demo_data import infer_als, load_project, load_tables




METHODS = {
    "popularity": "Popularity",
    "recent_repeat_popularity": "Mua lại gần đây + Popularity",
    "als": "ALS + fallback",
    "recent_repeat_als_popularity": "Mua lại gần đây + ALS + Popularity",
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


def show_table(frame: pd.DataFrame, *, height: int | None = None) -> None:
    options = {"width": "stretch", "hide_index": True}
    if height is not None:
        options["height"] = height
    st.dataframe(frame, **options)


@st.cache_data(show_spinner="Đang đọc output NB1/NB2…")
def get_data(root_path: str, nb1_run_id: str, nb2_run_id: str) -> dict:
    # IDs are cache keys. The caller validates the current LATEST files first.
    return load_tables(load_project(root_path))



def render_report(runs):
    data = get_data(str(runs.root), runs.nb1["run_id"], runs.nb2["run_id"])
    overview = data["overview"]
    demo = data["demo"]
    metrics = data["metrics"]
    scopes = data["scopes"]
    selection = data["selection"]
    demo_customers = sorted(demo["customer_id"].dropna().unique().tolist())

    st.title("Quản lý dữ liệu và gợi ý sản phẩm H&M")
    st.caption(
        "Dữ liệu mua hàng lịch sử 2018–2020 · NB1 quản lý dữ liệu · NB2 đánh giá gợi ý top-12 · "
        "Mọi chỉ số và gợi ý hiển thị từ các lần chạy đã lưu"
    )

    with st.sidebar:
        st.subheader("Phiên bản đang xem")
        st.success("NB1 và NB2: ready")
        st.text("NB1: " + runs.nb1["run_id"])
        st.text("NB2: " + runs.nb2["run_id"])
        st.caption("NB2 tham chiếu đúng data_version, mapping_version và protocol của NB1.")
        st.divider()
        st.caption("Demo offline theo mốc validation/test năm 2020. Không phải dịch vụ gợi ý mua hàng hiện tại.")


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
            st.bar_chart(channels)
        with right:
            st.subheader("Nhóm sản phẩm có nhiều lượt mua")
            groups = data["groups"].nlargest(8, "purchase_rows")
            groups = groups.set_index("product_group_name")[["purchase_rows"]].rename(columns={"purchase_rows": "Dòng mua"})
            st.bar_chart(groups)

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
        show_table(management[["case_id", "is_fixture", "passed"]], height=430)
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
            chosen_dates = st.date_input(
                "Lọc ngày mua", value=(minimum, maximum), min_value=minimum, max_value=maximum,
                key="history_dates"
            )
            if isinstance(chosen_dates, tuple) and len(chosen_dates) == 2:
                start, end = chosen_dates
                history = history[history["t_dat"].dt.date.between(start, end)]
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


    with tab_recommend:
        st.header("Gợi ý top-12 và đánh giá")
        st.caption("NB2 chấm trên khách có nhãn ở từng cửa sổ; cả bốn phương pháp dùng cùng cohort và quy tắc thời gian.")
        all_metrics = metrics[
            (metrics["cohort"] == "all") & metrics["metric"].isin(["map_at_12", "recall_at_12"])
        ].copy()
        all_metrics["Phương pháp"] = all_metrics["model"].map(METHODS)
        all_metrics["Cửa sổ"] = all_metrics["window"].map({"V": "Validation", "T": "Test"})
        all_metrics["Giá trị (%)"] = all_metrics["value"] * 100
        metric_table = all_metrics.pivot_table(
            index="Phương pháp", columns=["Cửa sổ", "metric"], values="Giá trị (%)"
        ).reindex(METHODS.values())
        metric_table.columns = [
            f"{window} · {'MAP@12' if metric == 'map_at_12' else 'Recall@12'} (%)"
            for window, metric in metric_table.columns
        ]
        show_table(metric_table.round(3).reset_index())

        left, right = st.columns(2)
        with left:
            chart = all_metrics[all_metrics["metric"] == "map_at_12"].pivot(
                index="Phương pháp", columns="Cửa sổ", values="Giá trị (%)"
            ).reindex(METHODS.values())
            st.subheader("MAP@12")
            st.bar_chart(chart, y_label="%")
        with right:
            chart = all_metrics[all_metrics["metric"] == "recall_at_12"].pivot(
                index="Phương pháp", columns="Cửa sổ", values="Giá trị (%)"
            ).reindex(METHODS.values())
            st.subheader("Recall@12")
            st.bar_chart(chart, y_label="%")

        st.info(
            "Phương pháp chính đã khóa trên validation: " + METHODS[selection["selected_method"]] +
            ". Test chỉ dùng để đánh giá lựa chọn đã khóa; kết quả test không thay đổi lựa chọn đó."
        )
        test_map = all_metrics[(all_metrics["window"] == "T") & (all_metrics["metric"] == "map_at_12")]
        test_best = test_map.sort_values("value", ascending=False).iloc[0]
        if test_best["model"] != selection["selected_method"]:
            st.caption(
                "Kết quả quan sát trên test: " + METHODS[test_best["model"]] +
                " có MAP@12 cao nhất. Đây là kết quả đối chiếu, không phải lựa chọn lại mô hình."
            )
        st.subheader("Xem gợi ý cho khách demo")
        c1, c2, c3 = st.columns(3)
        with c1:
            window = st.selectbox("Cửa sổ", ["V", "T"], index=1, format_func=lambda x: "Validation" if x == "V" else "Test")
        with c2:
            model = st.selectbox("Phương pháp", list(METHODS), index=list(METHODS).index(selection["selected_method"]), format_func=METHODS.get)
        with c3:
            customer = st.selectbox("Khách demo", demo_customers, key="rec_customer", format_func=lambda value: value[:16] + "…")

        chosen = demo[
            (demo["window"] == window) & (demo["model"] == model) & (demo["customer_id"] == customer)
        ].sort_values("rank")
        if len(chosen) != int(runs.nb2["protocol"]["k"]):
            st.error("Danh sách gợi ý của khách này không đủ 12 sản phẩm. Kiểm tra output NB2.")
        else:
            target_start = chosen["target_window_start"].iloc[0]
            target_end = chosen["target_window_end"].iloc[0]
            st.caption(f"Mốc mục tiêu: {target_start} đến {target_end}. Score ALS là điểm xếp hạng, không phải xác suất mua.")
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
                saved_als = demo[
                    (demo["window"] == window) & (demo["model"] == "als") & (demo["customer_id"] == customer)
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
            st.write("Hai cấu hình ALS được thử trên validation; cấu hình thắng được fit lại trước test.")
            show_table(data["trials"].round(4))
            bootstrap = data["bootstrap"].copy()
            bootstrap = bootstrap[(bootstrap["window"] == window) & (
                (bootstrap["left"] == "recent_repeat_als_popularity") &
                (bootstrap["right"] == "recent_repeat_popularity")
            )]
            bootstrap = bootstrap[["metric", "observed_difference", "ci_low", "ci_high", "n_users"]].copy()
            bootstrap[["observed_difference", "ci_low", "ci_high"]] *= 100
            show_table(bootstrap.rename(columns={
                "metric": "Chỉ số", "observed_difference": "Hybrid − Repeat + Popularity (điểm %)",
                "ci_low": "Cận dưới (điểm %)", "ci_high": "Cận trên (điểm %)", "n_users": "Số khách"
            }).round(3))
            st.caption("Khoảng bootstrap lấy mẫu lại khách trên một lần fit; không đo biến động giữa nhiều seed huấn luyện.")

    st.divider()
    st.caption("Nguồn: output NB1/NB2 đã lưu trong thư mục dự án. UI chỉ đọc dữ liệu; nút ALS chỉ suy luận từ factor đã huấn luyện, không fit lại mô hình.")
