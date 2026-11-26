"""Customer 360 page: type a customer id (or its first 6+ hex characters) and see everything the warehouse knows."""
from __future__ import annotations

import re
from datetime import date

import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as ds
import streamlit as st

from hm_demo_data import ProjectRuns, model_context, predict_customer, read_json
from hm_ui import hero, kpis, product_cards, product_strip, product_thumbnail, section

DATA_END = date(2020, 9, 22)
WEEKDAYS = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
CLUB = {"ACTIVE": "Thành viên đang hoạt động", "PRE-CREATE": "Mới tạo, chưa kích hoạt", "LEFT CLUB": "Đã rời club"}
NEWS = {"NONE": "Không nhận", "Regularly": "Nhận thường xuyên", "Monthly": "Nhận hằng tháng"}
SOURCES = {"als": "ALS tính điểm", "recent_repeat": "Mua lại gần đây",
           "popularity": "Phổ biến", "popularity_fill": "Phổ biến bổ sung"}


def _num(x: float, digits: int = 0) -> str:
    s = f"{x:,.{digits}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def _d(x) -> str:
    return pd.Timestamp(x).strftime("%d/%m/%Y")


def _text(value, default: str = "Chưa có thông tin") -> str:
    return default if value is None or pd.isna(value) or str(value) == "" else str(value)


def _flag(value) -> str:
    if value is None or pd.isna(value):
        return "Chưa có thông tin"
    return "Có" if value == 1 else "Không"


def prepare_customer_filters(state, identity, first: date, last: date, groups: list[str], trip_count: int) -> None:
    """Keep widgets within the selected customer's bounds before creating them."""
    changed = state.get("cx_filter_identity") != identity
    current = state.get("cx_range")
    valid_dates = (isinstance(current, (tuple, list)) and len(current) <= 2
                   and all(isinstance(day, date) and first <= day <= last for day in current))
    if changed or not valid_dates:
        state["cx_range"] = (first, last)
    selected = state.get("cx_groups", [])
    state["cx_groups"] = [] if changed else [group for group in selected if group in groups]
    upper = max(1, min(trip_count, 40))
    previous = state.get("cx_trips", min(upper, 6))
    state["cx_trips"] = min(upper, 6) if changed else max(1, min(upper, int(previous)))
    if changed:
        state.pop("cx_prediction", None)
    state["cx_filter_identity"] = identity


def filter_customer_history(history: pd.DataFrame, dates, groups: list[str]) -> pd.DataFrame:
    """Use the same complete scope for the table and its CSV download."""
    if not isinstance(dates, (tuple, list)) or len(dates) != 2:
        raise ValueError("Chọn đủ ngày bắt đầu và ngày kết thúc để xem bảng giao dịch.")
    start, end = dates
    if start > end:
        raise ValueError("Ngày bắt đầu phải không lớn hơn ngày kết thúc.")
    view = history[history["t_dat"].dt.date.between(start, end)]
    if groups:
        view = view[view["product_group_name"].isin(groups)]
    return view


def _open_recommendations(customer: str) -> None:
    # Button callbacks execute before the next script run and navigation widget.
    st.session_state["navigation_page"] = "Gợi ý sản phẩm"
    st.session_state["customer_mode"] = "Nhập mã khách cụ thể"
    st.session_state["manual_customer"] = customer


def customer_search_key(typed: str) -> str:
    key = re.sub(r"[\s\"'`]", "", typed or "").lower()
    if not key:
        return ""
    if not re.fullmatch(r"[0-9a-f]+", key):
        raise ValueError("Mã khách chỉ gồm chữ số 0–9 và chữ a–f. Kiểm tra lại ký tự vừa nhập.")
    if not 6 <= len(key) <= 64:
        raise ValueError("Nhập từ 6 đến 64 ký tự của mã khách; mã đầy đủ có đúng 64 ký tự.")
    return key


@st.cache_data(show_spinner=False)
def _articles(path: str) -> pd.DataFrame:
    cols = ["article_id", "prod_name", "product_type_name", "product_group_name", "colour_group_name",
            "index_group_name", "department_name", "garment_group_name", "detail_desc"]
    return pd.read_parquet(path, columns=cols)


@st.cache_data(show_spinner=False, max_entries=64)
def _resolve(user_map: str, key: str) -> list[str]:
    users = ds.dataset(user_map, format="parquet")
    if len(key) == 64:
        found = users.to_table(filter=ds.field("customer_id") == key, columns=["customer_id"])
    else:
        found = users.to_table(filter=pc.starts_with(ds.field("customer_id"), pattern=key), columns=["customer_id"])
    return sorted(found.column("customer_id").to_pylist())[:20]


@st.cache_data(show_spinner=False, max_entries=32)
def _profile(customers: str, customer_id: str) -> dict | None:
    rows = ds.dataset(customers, format="parquet").to_table(filter=ds.field("customer_id") == customer_id).to_pylist()
    return rows[0] if rows else None


@st.cache_data(show_spinner=False, max_entries=32)
def _purchases(transactions: str, customer_id: str) -> pd.DataFrame:
    data = ds.dataset(transactions, format="parquet", partitioning="hive")
    h = data.to_table(filter=ds.field("customer_id") == customer_id,
                      columns=["t_dat", "article_id", "price", "sales_channel_id"]).to_pandas()
    h["t_dat"] = pd.to_datetime(h["t_dat"])
    return h.sort_values(["t_dat", "article_id"], ascending=[False, True]).reset_index(drop=True)


def _search(runs: ProjectRuns, demo_customers: list[str]) -> str | None:
    with st.container(border=True):
        left, right = st.columns([1.6, 1])
        with left:
            typed = st.text_input("Mã khách hàng", key="cx_query",
                                  placeholder="Dán customer_id đầy đủ, hoặc chỉ 6 ký tự đầu, ví dụ 000172a9c3",
                                  help="Mã khách trong customers.csv là chuỗi hex 64 ký tự. "
                                       "Nhập từ 6 ký tự đầu trở lên là đủ để tìm.")
        with right:
            sample = st.selectbox("Hoặc chọn nhanh khách mẫu", ["—"] + demo_customers, key="cx_sample",
                                  format_func=lambda u: u if u == "—" else f"Khách {demo_customers.index(u) + 1:02d} · {u[:16]}…")
    try:
        key = customer_search_key(typed)
    except ValueError as error:
        st.warning(str(error))
        return None
    if not key:
        return None if sample == "—" else sample
    with st.spinner("Đang tìm khách…"):
        ids = _resolve(str(runs.nb1_artifact("user_map")), key)
    if not ids:
        st.error(f"Không có khách nào có mã bắt đầu bằng **{key}**.")
        return None
    if len(ids) > 1:
        more = " (hiện 20 mã đầu)" if len(ids) == 20 else ""
        pick_scope = (str(runs.root), runs.nb1["run_id"], key)
        if st.session_state.get("cx_pick_scope") != pick_scope:
            st.session_state.pop("cx_pick", None)
            st.session_state["cx_pick_scope"] = pick_scope
        return st.radio(f"Có {len(ids)} khách khớp{more}, chọn một:", ids, key="cx_pick")
    return ids[0]


def _profile_block(profile: dict | None, customer_id: str) -> None:
    if not profile:
        st.info("Khách không có dòng thông tin trong customers.parquet.")
        return
    age = profile.get("age")
    club = _text(profile.get("club_member_status"))
    news = _text(profile.get("fashion_news_frequency"))
    kpis([
        ("Tuổi", "—" if age is None or pd.isna(age) else str(int(age)), None),
        ("Câu lạc bộ thành viên", CLUB.get(club, club), club),
        ("Nhận tin thời trang", NEWS.get(news, news), news),
        ("Đăng ký nhận tin (FN)", _flag(profile.get("FN")), "Active: " + _flag(profile.get("Active"))),
    ])
    st.caption(f"Mã khách đầy đủ: `{customer_id}`")
    with st.expander("Thông tin bổ sung trong danh mục"):
        st.caption("Mã bưu chính được giữ nguyên dạng đã ẩn danh của nguồn: " + _text(profile.get("postal_code")))


def render_customer(runs: ProjectRuns, lookup: pd.DataFrame, demo_customers: list[str], image_source: str | None) -> None:
    hero("Tra cứu khách hàng · Kho giao dịch NB1",
         "Tra cứu khách hàng",
         "Nhập mã khách để xem hồ sơ, thói quen mua sắm theo thời gian, những món đã mua kèm ảnh và từng ngày "
         "mua hàng. Toàn bộ số liệu đọc trực tiếp từ 31,8 triệu dòng giao dịch đã kiểm tra chất lượng.",
         [("Dữ liệu", "20/09/2018 → 22/09/2020"), ("Tìm theo", "mã đầy đủ hoặc 6 ký tự đầu")])

    section("01", "Tìm khách hàng")
    customer = _search(runs, demo_customers)
    if not customer:
        st.info("Nhập mã khách hoặc chọn một khách mẫu để xem hồ sơ.")
        return

    with st.spinner("Đang đọc toàn bộ giao dịch của khách…"):
        profile = _profile(str(runs.nb1_artifact("customers")), customer)
        h = _purchases(str(runs.nb1_artifact("transactions")), customer)
        arts = _articles(str(runs.nb1_artifact("articles")))

    section("02", "Hồ sơ khách hàng", f"khách {customer[:12]}…")
    _profile_block(profile, customer)
    st.button("Mở gợi ý cho khách này →", key="cx_open_recommendations",
              on_click=_open_recommendations, args=(customer,), width="stretch")
    if h.empty:
        st.warning("Khách có trong danh mục nhưng chưa có giao dịch nào trong kho (20/09/2018 – 22/09/2020).")
        return
    h = h.merge(arts, on="article_id", how="left", validate="many_to_one")

    # ------------------------------------------------------------- overview
    overview = read_json(runs.nb1_run / "overview_metrics.json")
    avg_rows = overview["accepted_rows"] / overview["transaction_customers"]
    days = h["t_dat"].drop_duplicates().sort_values()
    first, last = days.iloc[0], days.iloc[-1]
    available_groups = sorted(h["product_group_name"].dropna().unique())
    prepare_customer_filters(st.session_state, (str(runs.root), runs.nb1["run_id"], customer),
                             first.date(), last.date(), available_groups, len(days))
    gap = days.diff().dt.days.dropna()
    channels = h["sales_channel_id"].value_counts()
    repeat_items = int((h["article_id"].value_counts() > 1).sum())
    section("03", "Tổng quan mua sắm")
    kpis([
        ("Tổng lượt mua", _num(len(h)), f"trung bình mọi khách: {_num(avg_rows, 1)}"),
        ("Ngày có mua hàng", _num(len(days)), f"{_num(len(h) / len(days), 1)} lượt mua/ngày có mua"),
        ("Sản phẩm khác nhau", _num(h["article_id"].nunique()), f"{repeat_items} món mua lặp lại"),
        ("Tổng giá trị (thang gốc)", _num(h["price"].sum(), 4),
         f"trung bình {_num(h['price'].mean(), 4)}/món · cao nhất {_num(h['price'].max(), 4)}"),
    ], accent_first=True)
    kpis([
        ("Lần mua đầu tiên", _d(first), None),
        ("Lần mua gần nhất", _d(last), f"cách 22/09/2020 {(pd.Timestamp(DATA_END) - last).days} ngày"),
        ("Khoảng cách giữa các ngày mua", f"{_num(gap.mean(), 0)} ngày" if len(gap) else "—",
         f"trung vị {_num(gap.median(), 0)} ngày" if len(gap) else "chỉ có 1 ngày mua"),
        ("Kênh mua chính", f"Kênh {int(channels.index[0])}",
         " · ".join(f"kênh {int(k)}: {v / len(h):.0%}" for k, v in channels.items())),
    ])
    st.caption("Price giữ nguyên thang giá của nguồn, chưa xác định đơn vị tiền; không quy đổi ra VND/USD. "
               "Một dòng là một lượt mua; dữ liệu không có mã đơn hàng hoặc giờ mua. "
               "Kênh 1 và kênh 2 là mã kênh bán của bộ dữ liệu.")

    # ------------------------------------------------------------- when
    section("04", "Khách mua vào lúc nào", "dữ liệu chỉ ghi ngày mua, không có giờ")
    monthly = (h.assign(Tháng=h["t_dat"].dt.to_period("M").astype(str))
                 .groupby("Tháng").agg(**{"Lượt mua": ("article_id", "size")}))
    all_months = pd.period_range(first.to_period("M"), last.to_period("M"), freq="M").astype(str)
    monthly = monthly.reindex(all_months, fill_value=0)
    st.markdown("**Số món mua mỗi tháng**")
    st.bar_chart(monthly, height=240, y_label="Lượt mua", x_label="")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Theo thứ trong tuần** (số ngày có mua hàng)")
        trips = h.drop_duplicates("t_dat")
        wd = trips["t_dat"].dt.dayofweek.value_counts().reindex(range(7), fill_value=0)
        wd.index = WEEKDAYS
        st.bar_chart(wd.rename("Ngày có mua"), horizontal=True, sort=False, height=260, x_label="", y_label="Ngày có mua")
    with c2:
        st.markdown("**Theo năm và quý**")
        q = h.assign(Quý=h["t_dat"].dt.to_period("Q").astype(str).str.replace("Q", " · Quý ")).groupby("Quý").agg(
            **{"Lượt mua": ("article_id", "size"), "Giá trị (thang gốc)": ("price", "sum")})
        q["Giá trị (thang gốc)"] = q["Giá trị (thang gốc)"].round(4)
        st.dataframe(q, width="stretch", column_config={"Giá trị (thang gốc)": st.column_config.NumberColumn(format="%.4f")})

    # ------------------------------------------------------------- what
    section("05", "Khách mua những gì")
    c1, c2, c3 = st.columns(3)
    for col, field, title in [(c1, "product_group_name", "Nhóm sản phẩm"), (c2, "index_group_name", "Dòng hàng"),
                              (c3, "colour_group_name", "Màu sắc")]:
        with col:
            st.markdown(f"**{title}**")
            top = h[field].fillna("Không rõ").value_counts().head(6)
            st.bar_chart(top.rename("Lượt mua"), horizontal=True, sort=False, height=240, x_label="", y_label="Lượt")
    fav = (h.groupby("article_id").agg(n=("t_dat", "size"), last=("t_dat", "max")).reset_index()
             .merge(arts, on="article_id", how="left").sort_values(["n", "last"], ascending=[False, False]).head(8))
    st.markdown('<div class="hm-compare"><b>Mua nhiều nhất</b> · các món khách chọn nhiều lần nhất</div>',
                unsafe_allow_html=True)
    product_strip([{"article_id": r.article_id, "name": r.prod_name or "Sản phẩm", "group": r.product_group_name or "",
                    "tag": f"×{r.n}", "meta": f"{r.colour_group_name or '—'} · gần nhất {_d(r.last)}"}
                   for r in fav.itertuples()], image_source)

    # ------------------------------------------------------------- diary
    section("06", "Nhật ký theo ngày mua", "mới nhất trước")
    trips = (h.groupby("t_dat").agg(n=("article_id", "size"), spend=("price", "sum"),
                                    ch=("sales_channel_id", lambda s: ", ".join(f"kênh {int(c)}" for c in sorted(s.unique()))))
               .sort_index(ascending=False))
    show = st.slider("Số ngày mua hiển thị", 1, max(1, min(len(trips), 40)), key="cx_trips") \
        if len(trips) > 1 else 1
    for day, t in trips.head(show).iterrows():
        items = (h[h["t_dat"] == day].groupby("article_id", sort=False)
                   .agg(n=("price", "size"), price=("price", "mean"), prod_name=("prod_name", "first"),
                        product_group_name=("product_group_name", "first"),
                        colour_group_name=("colour_group_name", "first")).reset_index())
        weekday = WEEKDAYS[day.dayofweek]
        with st.expander(f"{weekday}, {_d(day)} · {t.n} lượt mua · giá trị {_num(t.spend, 4)} · {t.ch}",
                         expanded=day == trips.index[0]):
            product_strip([{"article_id": r.article_id, "name": r.prod_name or "Sản phẩm",
                            "group": r.product_group_name or "", "tag": f"×{r.n}" if r.n > 1 else None,
                            "meta": f"{r.colour_group_name or '—'} · giá {_num(r.price, 4)}"}
                           for r in items.itertuples()], image_source)

    # ------------------------------------------------------------- full table
    section("07", "Toàn bộ giao dịch", f"{_num(len(h))} dòng")
    f1, f2 = st.columns(2)
    with f1:
        rng = st.date_input("Khoảng ngày", min_value=first.date(),
                            max_value=last.date(), key="cx_range", format="DD/MM/YYYY")
    with f2:
        pick = st.multiselect("Nhóm sản phẩm", available_groups, key="cx_groups", placeholder="Tất cả nhóm")
    filter_complete = True
    try:
        view = filter_customer_history(h, rng, pick)
    except ValueError as error:
        filter_complete = False
        st.info(str(error))
        view = h.iloc[0:0]
    table = view.assign(Ngày=view["t_dat"].dt.strftime("%d/%m/%Y"), Thứ=view["t_dat"].dt.dayofweek.map(dict(enumerate(WEEKDAYS))))[
        ["Ngày", "Thứ", "article_id", "prod_name", "product_type_name", "product_group_name", "colour_group_name",
         "index_group_name", "sales_channel_id", "price"]].rename(columns={
        "article_id": "Mã sản phẩm", "prod_name": "Tên", "product_type_name": "Loại", "product_group_name": "Nhóm",
        "colour_group_name": "Màu", "index_group_name": "Dòng hàng", "sales_channel_id": "Kênh", "price": "Giá (thang gốc)"})
    st.caption(f"{_num(len(view))} dòng khớp bộ lọc · tổng giá trị {_num(view['price'].sum(), 4)} (thang gốc)")
    st.dataframe(table, hide_index=True, width="stretch", height=360,
                 column_config={"Giá (thang gốc)": st.column_config.NumberColumn(format="%.4f")})
    st.download_button("Tải giao dịch của khách (CSV)", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"giao_dich_{customer[:12]}.csv", mime="text/csv", key="cx_csv",
                       disabled=not filter_complete, on_click="ignore")

    # ------------------------------------------------------------- next purchase
    section("08", "Lần mua tiếp theo, khách có thể thích gì?")
    windows = ["F", "T", "V"] if runs.serving else ["T", "V"]
    context = model_context(runs, windows[0])
    label = f"{_d(context['cutoff'])}–{_d(context['target_end'])} (học đến {_d(context['history_end'])})"
    key = ("cx_pred", str(runs.root), customer, windows[0], context["run_id"])
    if st.button(f"▶ Dự đoán 12 sản phẩm (Lai phân tầng A5) cho {label}", key="cx_predict", type="primary"):
        with st.spinner("Đang tính gợi ý Lai phân tầng A5…"):
            try:
                st.session_state["cx_prediction"] = (key, predict_customer(runs, lookup, customer, windows[0], "recent_repeat_als_popularity", False))
            except (OSError, ValueError, KeyError) as exc:
                st.session_state.pop("cx_prediction", None)
                st.error(str(exc))
    saved = st.session_state.get("cx_prediction")
    if saved and saved[0] == key:
        recs = saved[1]["recommendations"]
        mx = recs["als_score"].max() if recs["als_score"].notna().any() else None
        product_cards([{
            "rank": int(r["rank"]), "article_id": str(r["article_id"]), "name": r.get("prod_name") or "Sản phẩm",
            "colour": r.get("colour_group_name") or "—", "group": r.get("product_group_name") or "Sản phẩm",
            "source_label": SOURCES.get(r["source"], r["source"]),
            "source_kind": {"als": "als", "recent_repeat": "repeat"}.get(r["source"], ""),
            "seen": bool(r["purchased_before"]),
            "score": None if pd.isna(r["als_score"]) else float(r["als_score"]),
            "score_ratio": float(r["als_score"]) / mx if mx and pd.notna(r["als_score"]) else 0,
            "image": product_thumbnail(image_source, str(r["article_id"])),
        } for _, r in recs.iterrows()])
        if not saved[1]["has_factor"]:
            st.caption("Khách chưa có factor ALS ở mốc này nên danh sách dùng sản phẩm phổ biến bổ sung.")
