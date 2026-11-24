"""Transaction analytics from the full NB1 store, with bounded-memory aggregation.

Aggregates include every row matching the applied scope. The transaction preview
is explicitly bounded and is never used to calculate KPIs or product rankings.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import io
import json
from pathlib import Path
import time
import zipfile

import altair as alt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import streamlit as st

from hm_demo_data import ProjectRuns, read_json
from hm_ui import ACCENT, hero, kpis, section

UNKNOWN_GROUP = "Chưa phân nhóm"
CHANNEL_LABELS = {"Tất cả": None, "Kênh 1": 1, "Kênh 2": 2}


def number(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def scope_label(start: str, end: str, channel: int | None, group: str | None) -> str:
    dates = f"{date.fromisoformat(start):%d/%m/%Y} – {date.fromisoformat(end):%d/%m/%Y}"
    return f"{dates} · {'Tất cả kênh' if channel is None else f'Kênh {channel}'} · {group or 'Tất cả nhóm'}"


@st.cache_data(show_spinner=False, max_entries=4)
def article_catalog(path: str, run_id: str) -> pd.DataFrame:
    frame = pd.read_parquet(path, columns=["article_id", "prod_name", "product_group_name", "colour_group_name"])
    if frame.article_id.isna().any() or frame.article_id.duplicated().any():
        raise ValueError("Danh mục NB1 phải có mã sản phẩm duy nhất, không rỗng.")
    frame["product_group_name"] = frame.product_group_name.fillna(UNKNOWN_GROUP)
    return frame


def transaction_filter(dataset: ds.Dataset, catalog: pd.DataFrame, start: str, end: str,
                       channel: int | None, group: str | None) -> ds.Expression:
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last:
        raise ValueError("Ngày bắt đầu phải không lớn hơn ngày kết thúc.")
    if channel is not None and (type(channel) is not int or channel not in (1, 2)):
        raise ValueError("Kênh bán chỉ nhận kênh 1 hoặc kênh 2.")
    expr = ((ds.field("t_dat") >= pa.scalar(first, pa.date32())) &
            (ds.field("t_dat") <= pa.scalar(last, pa.date32())))
    # The coarse partition predicate is paired with the exact day predicate.
    if "partition_week_start" in dataset.schema.names:
        field = dataset.schema.field("partition_week_start").type
        monday_first, monday_last = first - timedelta(days=first.weekday()), last - timedelta(days=last.weekday())
        if pa.types.is_string(field) or pa.types.is_large_string(field):
            expr &= ((ds.field("partition_week_start") >= monday_first.isoformat()) &
                     (ds.field("partition_week_start") <= monday_last.isoformat()))
        elif pa.types.is_date(field):
            expr &= ((ds.field("partition_week_start") >= pa.scalar(monday_first, field)) &
                     (ds.field("partition_week_start") <= pa.scalar(monday_last, field)))
    if channel is not None:
        expr &= ds.field("sales_channel_id") == channel
    if group is not None:
        valid = set(catalog.product_group_name) | {UNKNOWN_GROUP}
        if group not in valid:
            raise ValueError("Nhóm sản phẩm không có trong danh mục NB1.")
        if group == UNKNOWN_GROUP:
            known = catalog.loc[catalog.product_group_name != UNKNOWN_GROUP, "article_id"]
            expr &= ~ds.field("article_id").isin(pa.array(known.tolist(), type=pa.string()))
        else:
            ids = catalog.loc[catalog.product_group_name == group, "article_id"]
            expr &= ds.field("article_id").isin(pa.array(ids.tolist(), type=pa.string()))
    return expr


def aggregate_transactions(path: str, catalog: pd.DataFrame, start: str, end: str,
                           channel: int | None = None, group: str | None = None) -> dict:
    """Exact filtered row/distinct counts; pandas only receives batch aggregates."""
    started = time.perf_counter()
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    expr = transaction_filter(dataset, catalog, start, end, channel, group)
    daily, channels, articles = Counter(), Counter(), Counter()
    customers = set()
    rows = 0
    scanner = dataset.scanner(filter=expr, columns=["t_dat", "customer_id", "article_id", "sales_channel_id"],
                              batch_size=65536, batch_readahead=2, fragment_readahead=2)
    for batch in scanner.to_batches():
        if batch.num_rows == 0:
            continue
        rows += batch.num_rows
        customers.update(value for value in pc.unique(batch.column("customer_id")).to_pylist() if value is not None)
        table = pa.Table.from_batches([batch])
        by_day_channel = table.group_by(["t_dat", "sales_channel_id"]).aggregate([([], "count_all")])
        for record in by_day_channel.to_pylist():
            count = record["count_all"]
            daily[record["t_dat"]] += count
            channels[record["sales_channel_id"]] += count
        by_article = table.group_by("article_id").aggregate([([], "count_all")])
        articles.update({record["article_id"]: record["count_all"] for record in by_article.to_pylist()})
    # Never sum weekly distinct-customer counts: retain the exact union above.
    calendar = pd.date_range(start, end, freq="D")
    daily_frame = pd.DataFrame({"Ngày": calendar, "Lượt mua": [daily.get(day.date(), 0) for day in calendar]})
    channel_frame = pd.DataFrame([{"Kênh": f"Kênh {key}" if key is not None else "Chưa rõ kênh", "Lượt mua": count}
                                  for key, count in sorted(channels.items(), key=lambda item: str(item[0]))],
                                 columns=["Kênh", "Lượt mua"])
    channel_frame["Tỷ trọng (%)"] = channel_frame["Lượt mua"].div(rows).mul(100) if rows else 0.0
    product_frame = pd.DataFrame([{"article_id": item, "Lượt mua": count} for item, count in articles.items()],
                                 columns=["article_id", "Lượt mua"])
    product_frame = product_frame.merge(catalog, on="article_id", how="left", validate="one_to_one")
    product_frame["product_group_name"] = product_frame.product_group_name.fillna(UNKNOWN_GROUP)
    product_frame = product_frame.sort_values(["Lượt mua", "article_id"], ascending=[False, True], kind="stable").reset_index(drop=True)
    groups = (product_frame.groupby("product_group_name", as_index=False)["Lượt mua"].sum()
              .rename(columns={"product_group_name": "Nhóm sản phẩm"})
              .sort_values(["Lượt mua", "Nhóm sản phẩm"], ascending=[False, True]).reset_index(drop=True))
    if int(daily_frame["Lượt mua"].sum()) != rows or int(channel_frame["Lượt mua"].sum()) != rows or int(groups["Lượt mua"].sum()) != rows:
        raise ValueError("Tổng hợp không khớp số dòng giao dịch trong phạm vi lọc.")
    return {"rows": rows, "customers": len(customers), "articles": len(articles), "daily": daily_frame,
            "channels": channel_frame, "groups": groups, "products": product_frame,
            "scope": (start, end, channel, group), "seconds": time.perf_counter() - started}


@st.cache_data(show_spinner=False, max_entries=8, ttl=3600)
def aggregate_cached(path: str, metadata_path: str, run_id: str, data_version: str,
                     start: str, end: str, channel: int | None, group: str | None) -> dict:
    return aggregate_transactions(path, article_catalog(metadata_path, run_id), start, end, channel, group)


def preview_transactions(path: str, catalog: pd.DataFrame, start: str, end: str,
                         channel: int | None, group: str | None, limit: int = 200,
                         customer_query: str = "", article_query: str = "") -> tuple[pd.DataFrame, bool]:
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Bảng xem trước giới hạn từ 1 đến 1.000 dòng.")
    dataset = ds.dataset(path, format="parquet", partitioning="hive")
    expr = transaction_filter(dataset, catalog, start, end, channel, group)
    if customer_query:
        query = customer_query.strip().lower()
        import re
        if not re.fullmatch(r"[0-9a-f]{6,64}", query):
            raise ValueError("Mã khách cần từ 6 đến 64 ký tự hex (0–9, a–f).")
        expr &= pc.starts_with(ds.field("customer_id"), pattern=query)
    if article_query:
        import re
        query = article_query.strip()
        if not re.fullmatch(r"\d{10}", query):
            raise ValueError("Mã sản phẩm cần đủ 10 chữ số, gồm cả số 0 ở đầu.")
        expr &= ds.field("article_id") == query
    table = dataset.scanner(filter=expr, columns=["t_dat", "customer_id", "article_id", "sales_channel_id", "price"],
                            batch_size=8192, batch_readahead=1, fragment_readahead=1).head(limit + 1)
    truncated = table.num_rows > limit
    frame = table.slice(0, limit).to_pandas().merge(catalog, on="article_id", how="left", validate="many_to_one")
    frame["product_group_name"] = frame.product_group_name.fillna(UNKNOWN_GROUP)
    frame = frame.sort_values(["t_dat", "customer_id", "article_id"], ascending=[False, True, True], kind="stable")
    return frame.reset_index(drop=True), truncated


@st.cache_data(show_spinner=False, max_entries=8, ttl=3600)
def preview_cached(path: str, metadata_path: str, run_id: str, data_version: str,
                   start: str, end: str, channel: int | None, group: str | None,
                   limit: int, customer_query: str, article_query: str) -> tuple[pd.DataFrame, bool]:
    return preview_transactions(path, article_catalog(metadata_path, run_id), start, end, channel, group,
                                limit, customer_query, article_query)


def trend_frame(daily: pd.DataFrame, period: str) -> pd.DataFrame:
    rule = {"Ngày": "D", "Tuần": "W-MON", "Tháng": "MS"}[period]
    data = daily.set_index("Ngày")["Lượt mua"]
    if period == "Tuần":
        data = data.resample(rule, label="left", closed="left").sum()
    elif period == "Tháng":
        data = data.resample(rule).sum()
    return data.rename_axis("Bắt đầu kỳ").reset_index()


def summary_bundle(result: dict, run_id: str, period: str) -> bytes:
    buffer = io.BytesIO()
    scope = result["scope"]
    metadata = {"nb1_run_id": run_id, "start": scope[0], "end": scope[1], "channel": scope[2], "product_group": scope[3],
                "purchase_rows": result["rows"], "distinct_customers": result["customers"], "distinct_articles": result["articles"],
                "scope": "all_transactions_matching_applied_filters", "price_unit": "source_scale_unknown_currency"}
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("pham_vi.json", json.dumps(metadata, ensure_ascii=False, indent=2))
        for name, frame in [("xu_huong", trend_frame(result["daily"], period)), ("kenh_ban", result["channels"]),
                            ("nhom_hang", result["groups"]), ("san_pham", result["products"])]:
            archive.writestr(name + ".csv", frame.to_csv(index=False).encode("utf-8-sig"))
    return buffer.getvalue()


def render_analytics(runs: ProjectRuns, lookup: pd.DataFrame) -> None:
    overview = read_json(runs.nb1_run / "overview_metrics.json")
    minimum, maximum = date.fromisoformat(overview["min_date"]), date.fromisoformat(overview["max_date"])
    recent = (max(minimum, maximum - timedelta(days=6)).isoformat(), maximum.isoformat(), None, None)
    signature = (str(runs.root), runs.nb1["run_id"], runs.nb1["data_version"])
    if st.session_state.get("analytics_source") != signature:
        for key in list(st.session_state):
            if key.startswith("analytics_"):
                del st.session_state[key]
        st.session_state["analytics_source"] = signature
        st.session_state["analytics_applied"] = recent
    metadata_path, tx_path = str(runs.nb1_artifact("articles")), str(runs.nb1_artifact("transactions"))
    catalog = article_catalog(metadata_path, runs.nb1["run_id"])
    applied = tuple(st.session_state["analytics_applied"])
    # Streamlit removes widget keys when another page is rendered. Rehydrate
    # the visible form from its applied scope, never from unrelated defaults.
    st.session_state.setdefault("analytics_dates", (date.fromisoformat(applied[0]), date.fromisoformat(applied[1])))
    st.session_state.setdefault("analytics_channel", next(label for label, value in CHANNEL_LABELS.items() if value == applied[2]))
    st.session_state.setdefault("analytics_group", applied[3] or "Tất cả")
    hero("Phân tích giao dịch · Kho NB1", "Phân tích giao dịch",
         "Khám phá xu hướng mua sắm, kênh bán và sản phẩm từ kho giao dịch H&M.",
         [("Kho NB1", number(overview["accepted_rows"]) + " lượt mua"),
          ("Dữ liệu", f"{minimum:%d/%m/%Y} → {maximum:%d/%m/%Y}")])
    with st.form("analytics_filters"):
        dates_col, channel_col, group_col = st.columns([1.5, 1, 1.3])
        with dates_col:
            chosen_dates = st.date_input("Khoảng ngày", min_value=minimum, max_value=maximum,
                                         format="DD/MM/YYYY", key="analytics_dates")
        with channel_col:
            chosen_channel = st.selectbox("Kênh bán", list(CHANNEL_LABELS), key="analytics_channel")
        with group_col:
            chosen_group = st.selectbox("Nhóm sản phẩm", ["Tất cả"] + sorted(set(catalog.product_group_name) | {UNKNOWN_GROUP}), key="analytics_group")
        apply = st.form_submit_button("Áp dụng bộ lọc", type="primary", key="analytics_apply", width="stretch")
    if apply:
        if not isinstance(chosen_dates, (tuple, list)) or len(chosen_dates) != 2:
            st.warning("Chọn đủ ngày bắt đầu và ngày kết thúc rồi áp dụng bộ lọc.")
            return
        st.session_state["analytics_applied"] = (chosen_dates[0].isoformat(), chosen_dates[1].isoformat(),
                                                CHANNEL_LABELS[chosen_channel], None if chosen_group == "Tất cả" else chosen_group)
    scope = tuple(st.session_state["analytics_applied"])
    st.caption("Đang hiển thị: " + scope_label(*scope) + ". Mặc định tuần cuối; có thể chọn toàn bộ khoảng ngày của kho.")
    try:
        with st.spinner("Đang tổng hợp các giao dịch khớp bộ lọc…"):
            result = aggregate_cached(tx_path, metadata_path, runs.nb1["run_id"], runs.nb1["data_version"], *scope)
    except (OSError, ValueError, pa.ArrowException) as error:
        st.error(f"Không đọc được số liệu trong phạm vi đã chọn: {error}")
        return
    st.session_state["analytics_result"] = result
    kpis([("Lượt mua", number(result["rows"]), "Dòng giao dịch khớp bộ lọc"),
          ("Khách có giao dịch", number(result["customers"]), "Đếm khách khác nhau trong phạm vi"),
          ("Sản phẩm có giao dịch", number(result["articles"]), "Mã sản phẩm khác nhau"),
          ("Số ngày được chọn", number((date.fromisoformat(scope[1]) - date.fromisoformat(scope[0])).days + 1),
           f"{date.fromisoformat(scope[0]):%d/%m/%Y} – {date.fromisoformat(scope[1]):%d/%m/%Y}")], accent_first=True)
    st.caption("Một dòng là một lượt mua, không phải một đơn hàng. Tổng hợp trên toàn bộ dòng khớp bộ lọc; không tính từ bảng xem trước.")
    if result["rows"] == 0:
        st.info("Không có giao dịch khớp bộ lọc này. Thử khoảng ngày hoặc nhóm sản phẩm khác.")
    section("01", "Xu hướng và kênh bán")
    left, right = st.columns([1.7, 1])
    with left:
        period = st.radio("Tổng hợp theo", ["Ngày", "Tuần", "Tháng"], horizontal=True, key="analytics_period")
        trend = trend_frame(result["daily"], period)
        chart = (alt.Chart(trend).mark_area(line={"color": ACCENT}, color=alt.Gradient(gradient="linear",
                  stops=[alt.GradientStop(color="#A3192F", offset=0), alt.GradientStop(color="#FBEDEF", offset=1)], x1=1, x2=1, y1=1, y2=0))
                 .encode(x=alt.X("Bắt đầu kỳ:T", title=None), y=alt.Y("Lượt mua:Q", title="Lượt mua"),
                         tooltip=[alt.Tooltip("Bắt đầu kỳ:T", format="%d/%m/%Y"), alt.Tooltip("Lượt mua:Q", format=",")]).properties(height=265))
        st.altair_chart(chart, width="stretch")
        st.caption("Kỳ đầu/cuối có thể chưa đủ tuần hoặc tháng; chỉ tính những ngày nằm trong bộ lọc.")
    with right:
        st.markdown("**Phân bố kênh bán**")
        if result["rows"]:
            donut = (alt.Chart(result["channels"]).mark_arc(innerRadius=64).encode(
                theta=alt.Theta("Lượt mua:Q"), color=alt.Color("Kênh:N", scale=alt.Scale(range=[ACCENT, "#DC96A0"]), legend=alt.Legend(title=None)),
                tooltip=["Kênh:N", alt.Tooltip("Lượt mua:Q", format=","), alt.Tooltip("Tỷ trọng (%):Q", format=".2f")]).properties(height=245))
            st.altair_chart(donut, width="stretch")
        st.dataframe(result["channels"].round({"Tỷ trọng (%)": 2}), hide_index=True, width="stretch")
    section("02", "Nhóm hàng và sản phẩm")
    left, right = st.columns([1, 1.5])
    with left:
        st.markdown("**Nhóm sản phẩm có nhiều lượt mua**")
        groups = result["groups"].head(8)
        if len(groups):
            st.altair_chart(alt.Chart(groups).mark_bar(color=ACCENT, cornerRadiusEnd=4).encode(
                x=alt.X("Lượt mua:Q"), y=alt.Y("Nhóm sản phẩm:N", sort="-x", title=None),
                tooltip=["Nhóm sản phẩm:N", alt.Tooltip("Lượt mua:Q", format=",")]).properties(height=290), width="stretch")
    with right:
        top_n = st.selectbox("Số sản phẩm bán chạy", [10, 20, 50], key="analytics_top_n")
        products = result["products"].head(top_n).rename(columns={"article_id": "Mã sản phẩm", "prod_name": "Tên sản phẩm",
                     "product_group_name": "Nhóm", "colour_group_name": "Màu"})
        st.dataframe(products[["Mã sản phẩm", "Tên sản phẩm", "Nhóm", "Lượt mua"]], hide_index=True, width="stretch", height=320)
    st.download_button("Tải số liệu tổng hợp (ZIP)", summary_bundle(result, runs.nb1["run_id"], period),
                       file_name=f"phan_tich_{scope[0]}_{scope[1]}.zip", mime="application/zip", key="analytics_summary_download", on_click="ignore")
    section("03", "Tra cứu giao dịch", "Bảng xem trước có giới hạn")
    detail_scope = st.session_state.get("analytics_detail_applied", (200, "", ""))
    st.session_state.setdefault("analytics_detail_limit", detail_scope[0])
    st.session_state.setdefault("analytics_customer_query", detail_scope[1])
    st.session_state.setdefault("analytics_article_query", detail_scope[2])
    with st.form("analytics_details"):
        left, middle, right = st.columns([1.5, 1.2, 1])
        with left:
            customer_query = st.text_input("Mã khách (tùy chọn)", placeholder="Mã đầy đủ hoặc từ 6 ký tự đầu", key="analytics_customer_query")
        with middle:
            article_query = st.text_input("Mã sản phẩm (tùy chọn)", placeholder="10 chữ số", key="analytics_article_query")
        with right:
            limit = st.selectbox("Giới hạn dòng", [200, 500, 1000], key="analytics_detail_limit")
        detail_apply = st.form_submit_button("Tra cứu bảng", key="analytics_detail_apply")
    if detail_apply:
        st.session_state["analytics_detail_applied"] = (int(limit), customer_query.strip(), article_query.strip())
    detail_scope = st.session_state.get("analytics_detail_applied", (200, "", ""))
    st.caption("Bộ lọc ngày/kênh/nhóm ở trên áp dụng cho bảng này. Tìm mã khách/sản phẩm chỉ lọc bảng tra cứu, không thay đổi KPI và biểu đồ.")
    try:
        preview, truncated = preview_cached(tx_path, metadata_path, runs.nb1["run_id"], runs.nb1["data_version"], *scope, *detail_scope)
    except (OSError, ValueError, pa.ArrowException) as error:
        st.warning(str(error))
    else:
        st.session_state["analytics_preview"] = preview
        view = preview.rename(columns={"t_dat": "Ngày", "customer_id": "Mã khách", "article_id": "Mã sản phẩm",
                     "prod_name": "Tên sản phẩm", "product_group_name": "Nhóm", "sales_channel_id": "Kênh", "price": "Giá trị (thang gốc)"})
        cols = ["Ngày", "Mã khách", "Mã sản phẩm", "Tên sản phẩm", "Nhóm", "Kênh", "Giá trị (thang gốc)"]
        st.dataframe(view[cols], hide_index=True, width="stretch", height=320)
        st.caption(f"Hiển thị {number(len(view))} dòng khớp" + (f"; còn dữ liệu ngoài giới hạn {number(detail_scope[0])} dòng." if truncated else ".") +
                   " Đây là phần xem trước theo thứ tự đọc của kho, được sắp ngày trong phần đang xem; không đại diện cho toàn bộ kết quả. Price giữ thang gốc, chưa xác định đơn vị tiền.")
        st.download_button("Tải bảng đang xem (CSV)", view[cols].to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"giao_dich_xem_truoc_{scope[0]}_{scope[1]}.csv", mime="text/csv", key="analytics_preview_download", on_click="ignore")
    st.caption(f"Nguồn: NB1 · run {runs.nb1['run_id']}. Giao diện đọc kho Parquet đã có; không huấn luyện lại mô hình.")
