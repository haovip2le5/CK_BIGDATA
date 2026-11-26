"""Question-answering assistant over the saved H&M transaction store.

Two ways to understand a question, one set of data tools:
- Claude (when an Anthropic credential is available) picks the tools and writes the answer.
- An offline Vietnamese rule parser does the same for the common question shapes.

Every number shown comes from a tool that scans the NB1 accepted Parquet store.
Prediction is never run here: the `propose_prediction` tool only returns an action that the
UI renders as a button, and the model runs when the user clicks it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
import json
import os
import re
import unicodedata

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from hm_demo_data import ProjectRuns, read_json

DATA_START = date(2018, 9, 20)
DATA_END = date(2020, 9, 22)
LAST_WEEK = (date(2020, 9, 16), DATA_END)
MAX_ROWS_TO_MODEL = 30
CLAUDE_MODEL = "claude-opus-5-5"
GROUP_BY = ("none", "day", "week", "month", "channel", "product_group")
WINDOWS = {"F": "tuần 23–29/09/2020 (sau dữ liệu)", "T": "tuần test 16–22/09/2020", "V": "tuần validation 09–15/09/2020"}
METHODS = {"recent_repeat_als_popularity": "Lai phân tầng A5", "als": "ALS A5",
           "recent_repeat_popularity": "Mua lại + phổ biến", "popularity": "Phổ biến"}


def fmt_int(value) -> str:
    return f"{int(value):,}".replace(",", ".")


def fmt_num(value, digits: int = 4) -> str:
    return f"{value:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def codes(column) -> np.ndarray:
    """Integer codes for a string column. Distinct counts on codes are ~30x faster than on strings."""
    return pc.dictionary_encode(column).combine_chunks().indices.to_numpy()


@dataclass
class ToolResult:
    title: str
    text: str                                  # Vietnamese summary; also what the model reads
    frame: pd.DataFrame | None = None
    chart: dict | None = None                  # {"x": col, "y": col}
    action: dict | None = None                 # prediction proposal rendered as a button
    is_error: bool = False

    def for_model(self) -> str:
        parts = [self.text]
        if self.frame is not None and not self.frame.empty:
            parts.append(self.frame.head(MAX_ROWS_TO_MODEL).to_csv(index=False))
            if len(self.frame) > MAX_ROWS_TO_MODEL:
                parts.append(f"(còn {len(self.frame) - MAX_ROWS_TO_MODEL} dòng không gửi)")
        if self.action:
            parts.append("Đã tạo nút dự đoán trên giao diện; người dùng phải bấm thì mô hình mới chạy.")
        return "\n".join(parts)


@dataclass
class Answer:
    text: str
    results: list[ToolResult] = field(default_factory=list)
    engine: str = "offline"


# ---------------------------------------------------------------- data tools
class DataTools:
    def __init__(self, runs: ProjectRuns, lookup: pd.DataFrame):
        self.runs = runs
        self.lookup = lookup
        self.dataset = ds.dataset(runs.nb1_artifact("transactions"), format="parquet", partitioning="hive")
        self.groups = sorted(lookup["product_group_name"].dropna().unique().tolist())

    # -- helpers
    def _range(self, start: str | None, end: str | None, default=None) -> tuple[date, date]:
        if not start and not end and default:
            return default
        s = date.fromisoformat(start) if start else DATA_START
        e = date.fromisoformat(end) if end else DATA_END
        if s > e:
            s, e = e, s
        s, e = max(s, DATA_START), min(e, DATA_END)
        if s > e:
            raise ValueError(f"Dữ liệu chỉ có từ {fmt_date(DATA_START)} đến {fmt_date(DATA_END)}.")
        return s, e

    def _scan(self, start: date, end: date, columns: list[str], channel: int | None = None,
              extra: ds.Expression | None = None) -> pa.Table:
        if channel is not None and (isinstance(channel, bool) or not isinstance(channel, (int, np.integer))
                                    or int(channel) not in (1, 2)):
            raise ValueError("Kênh bán không hợp lệ. Dữ liệu chỉ hỗ trợ kênh 1 hoặc kênh 2.")
        expr = ((ds.field("t_dat") >= pa.scalar(start, pa.date32())) &
                (ds.field("t_dat") <= pa.scalar(end, pa.date32())))
        if channel in (1, 2):
            expr &= ds.field("sales_channel_id") == int(channel)
        if extra is not None:
            expr &= extra
        return self.dataset.to_table(filter=expr, columns=columns)

    def _group(self, name: str | None) -> str | None:
        if not name:
            return None
        key = strip_accents(name).lower().strip()
        for group in self.groups:
            if strip_accents(group).lower() == key:
                return group
        for group in self.groups:
            if key in strip_accents(group).lower():
                return group
        raise ValueError(f"Không có nhóm sản phẩm '{name}'. Các nhóm: " + ", ".join(self.groups))

    def _articles_in_group(self, group: str) -> pa.Array:
        return pa.array(self.lookup.loc[self.lookup.product_group_name == group, "article_id"].tolist())

    def resolve_customer(self, text: str) -> str | list[str]:
        key = text.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{6,64}", key):
            raise ValueError("Mã khách là chuỗi hex 64 ký tự (có thể nhập 6 ký tự đầu trở lên).")
        users = ds.dataset(self.runs.nb1_artifact("user_map"), format="parquet")
        if len(key) == 64:
            found = users.to_table(filter=ds.field("customer_id") == key, columns=["customer_id"])
        else:
            found = users.to_table(filter=pc.starts_with(ds.field("customer_id"), pattern=key),
                                   columns=["customer_id"])
        ids = found.column("customer_id").to_pylist()[:10]
        if not ids:
            raise ValueError(f"Không tìm thấy khách nào có mã bắt đầu bằng '{key}'.")
        return ids[0] if len(ids) == 1 else ids

    # -- tools
    def dataset_overview(self) -> ToolResult:
        o = read_json(self.runs.nb1_run / "overview_metrics.json")
        rows = [
            ("Dòng giao dịch được chấp nhận", fmt_int(o["accepted_rows"])),
            ("Khách có giao dịch", fmt_int(o["transaction_customers"])),
            ("Sản phẩm có giao dịch", fmt_int(o["transaction_articles"])),
            ("Dòng bị cách ly", fmt_int(o["quarantined_rows"])),
            ("Dòng trùng hoàn toàn (giữ lại)", fmt_int(o["duplicates"]["extra_identical_rows"])),
            ("Khoảng ngày", f"{o['min_date']} đến {o['max_date']}"),
        ]
        frame = pd.DataFrame(rows, columns=["Chỉ số", "Giá trị"])
        text = (f"Kho giao dịch H&M có {fmt_int(o['accepted_rows'])} lượt mua của {fmt_int(o['transaction_customers'])} khách "
                f"và {fmt_int(o['transaction_articles'])} sản phẩm, từ {o['min_date']} đến {o['max_date']}.")
        return ToolResult("Tổng quan dữ liệu", text, frame)

    def sales_summary(self, start_date: str | None = None, end_date: str | None = None,
                      group_by: str = "none", channel: int | None = None,
                      product_group: str | None = None) -> ToolResult:
        if group_by not in GROUP_BY:
            raise ValueError("group_by phải là một trong " + ", ".join(GROUP_BY))
        s, e = self._range(start_date, end_date)
        group = self._group(product_group)
        extra = ds.field("article_id").isin(self._articles_in_group(group)) if group else None
        cols = ["t_dat", "price", "customer_id", "article_id", "sales_channel_id", "partition_week_start"]
        tbl = self._scan(s, e, cols, channel, extra)
        scope = f"từ {fmt_date(s)} đến {fmt_date(e)}" + (f", kênh {channel}" if channel else "") + (f", nhóm {group}" if group else "")
        if tbl.num_rows == 0:
            return ToolResult("Thống kê giao dịch", f"Không có giao dịch nào {scope}.")
        total = tbl.num_rows
        cust = codes(tbl.column("customer_id"))
        customers = int(len(np.unique(cust)))
        value = pc.sum(tbl.column("price")).as_py()
        text = (f"{scope.capitalize()}: {fmt_int(total)} lượt mua, {fmt_int(customers)} khách, "
                f"tổng giá trị {fmt_num(value, 2)} (thang giá gốc của bộ dữ liệu, chưa rõ đơn vị tiền).")
        if group_by == "none":
            frame = pd.DataFrame([{"Lượt mua": total, "Khách": customers, "Tổng giá trị": round(value, 2),
                                   "Giá trung bình": round(value / total, 5)}])
            return ToolResult("Thống kê giao dịch", text, frame)
        if group_by == "product_group":
            per = tbl.group_by("article_id").aggregate([("price", "sum"), ("price", "count")]).to_pandas()
            per = per.merge(self.lookup[["article_id", "product_group_name"]], on="article_id", how="left")
            frame = (per.groupby("product_group_name", as_index=False)
                     .agg(**{"Lượt mua": ("price_count", "sum"), "Tổng giá trị": ("price_sum", "sum")})
                     .rename(columns={"product_group_name": "Nhóm sản phẩm"})
                     .sort_values("Lượt mua", ascending=False))
            frame["Tổng giá trị"] = frame["Tổng giá trị"].round(2)
            return ToolResult("Lượt mua theo nhóm sản phẩm", text, frame.reset_index(drop=True),
                              {"x": "Nhóm sản phẩm", "y": "Lượt mua"})
        # Integer keys: pyarrow strftime on millions of dates is very slow on Windows.
        t_dat = tbl.column("t_dat")
        if group_by == "month":
            key = pc.year(t_dat).to_numpy() * 100 + pc.month(t_dat).to_numpy()
            label, render = "Tháng", lambda k: f"{k // 100}-{k % 100:02d}"
        elif group_by in ("week", "day"):
            days = pc.cast(t_dat, pa.int32()).to_numpy()
            if group_by == "week":
                days = days - (days + 3) % 7      # 1970-01-01 was a Thursday; snap to Monday
            key = days
            label = "Tuần bắt đầu" if group_by == "week" else "Ngày"
            render = lambda k: (date(1970, 1, 1) + timedelta(days=int(k))).isoformat()
        else:
            key = tbl.column("sales_channel_id").to_numpy()
            label, render = "Kênh", lambda k: f"Kênh {k}"
        frame = (pd.DataFrame({"key": key, "cust": cust, "price": tbl.column("price").to_numpy()})
                 .groupby("key").agg(**{"Lượt mua": ("cust", "size"), "Khách": ("cust", "nunique"),
                                        "Tổng giá trị": ("price", "sum")})
                 .reset_index().sort_values("key"))
        frame.insert(0, label, frame.pop("key").map(render))
        frame["Tổng giá trị"] = frame["Tổng giá trị"].round(2)
        frame = frame.reset_index(drop=True)
        return ToolResult(f"Lượt mua theo {label.lower()}", text, frame, {"x": label, "y": "Lượt mua"})

    def top_articles(self, start_date: str | None = None, end_date: str | None = None, n: int = 10,
                     channel: int | None = None, product_group: str | None = None) -> ToolResult:
        if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or not 1 <= int(n) <= 50:
            raise ValueError("Số sản phẩm trong Top phải là số nguyên từ 1 đến 50.")
        n = int(n)
        s, e = self._range(start_date, end_date, default=LAST_WEEK)
        group = self._group(product_group)
        extra = ds.field("article_id").isin(self._articles_in_group(group)) if group else None
        tbl = self._scan(s, e, ["article_id", "customer_id"], channel, extra)
        scope = f"từ {fmt_date(s)} đến {fmt_date(e)}" + (f", kênh {channel}" if channel else "") + (f", nhóm {group}" if group else "")
        if tbl.num_rows == 0:
            return ToolResult("Sản phẩm bán chạy", f"Không có giao dịch nào {scope}.")
        articles = pc.dictionary_encode(tbl.column("article_id")).combine_chunks()
        agg = (pd.DataFrame({"a": articles.indices.to_numpy(), "c": codes(tbl.column("customer_id"))})
               .groupby("a").agg(customer_id_count=("c", "size"), customer_id_count_distinct=("c", "nunique"))
               .reset_index())
        agg["article_id"] = articles.dictionary.to_numpy(zero_copy_only=False)[agg.pop("a").to_numpy()]
        agg = agg.sort_values(["customer_id_count", "article_id"], ascending=[False, True]).head(n)
        frame = agg.merge(self.lookup, on="article_id", how="left")
        frame.insert(0, "Hạng", range(1, len(frame) + 1))
        frame = frame.rename(columns={"article_id": "Mã sản phẩm", "prod_name": "Tên", "product_group_name": "Nhóm",
                                      "colour_group_name": "Màu", "customer_id_count": "Lượt mua",
                                      "customer_id_count_distinct": "Khách mua"})
        frame = frame[["Hạng", "Mã sản phẩm", "Tên", "Nhóm", "Màu", "Lượt mua", "Khách mua"]]
        top = frame.iloc[0]
        text = (f"Top {len(frame)} sản phẩm bán chạy {scope}. Đứng đầu là {top['Tên']} ({top['Mã sản phẩm']}, "
                f"{top['Màu']}) với {fmt_int(top['Lượt mua'])} lượt mua.")
        return ToolResult("Sản phẩm bán chạy", text, frame)

    def customer_lookup(self, customer_id: str, start_date: str | None = None,
                        end_date: str | None = None, limit: int = 30) -> ToolResult:
        resolved = self.resolve_customer(customer_id)
        if isinstance(resolved, list):
            frame = pd.DataFrame({"Mã khách khớp": resolved})
            return ToolResult("Nhiều khách khớp", f"Có ít nhất {len(resolved)} khách bắt đầu bằng '{customer_id}'. "
                              "Hãy nhập thêm ký tự để chọn đúng một khách.", frame)
        s, e = self._range(start_date, end_date)
        tbl = self._scan(s, e, ["t_dat", "article_id", "price", "sales_channel_id"],
                         extra=ds.field("customer_id") == resolved)
        short = resolved[:12] + "…"
        if tbl.num_rows == 0:
            return ToolResult(f"Lịch sử khách {short}", f"Khách {short} không có giao dịch từ {fmt_date(s)} đến {fmt_date(e)}.")
        h = tbl.to_pandas().merge(self.lookup, on="article_id", how="left")
        h = h.sort_values(["t_dat", "article_id"], ascending=[False, True])
        groups = h["product_group_name"].value_counts().head(3)
        channels = h["sales_channel_id"].value_counts()
        text = (f"Khách {short} có {fmt_int(len(h))} lượt mua ({h.article_id.nunique()} sản phẩm khác nhau) "
                f"từ {fmt_date(h.t_dat.min())} đến {fmt_date(h.t_dat.max())}, tổng giá trị {fmt_num(h.price.sum(), 4)}. "
                "Nhóm mua nhiều nhất: " + ", ".join(f"{g} ({c})" for g, c in groups.items()) + ". "
                "Kênh: " + ", ".join(f"kênh {k}: {v}" for k, v in channels.items()) + ".")
        frame = h.head(max(1, min(int(limit or 30), 200)))[
            ["t_dat", "article_id", "prod_name", "product_group_name", "colour_group_name", "sales_channel_id", "price"]
        ].rename(columns={"t_dat": "Ngày", "article_id": "Mã sản phẩm", "prod_name": "Tên", "product_group_name": "Nhóm",
                          "colour_group_name": "Màu", "sales_channel_id": "Kênh", "price": "Giá"})
        return ToolResult(f"Lịch sử khách {short}", text, frame.reset_index(drop=True))

    def find_articles(self, keyword: str, n: int = 10, product_group: str | None = None) -> ToolResult:
        n = max(1, min(int(n or 10), 50))
        key = strip_accents(keyword or "").lower().strip()
        if not key:
            raise ValueError("Cần một từ khoá tên sản phẩm.")
        cat = self.lookup
        group = self._group(product_group)
        if group:
            cat = cat[cat.product_group_name == group]
        hits = cat[cat.prod_name.fillna("").map(lambda x: key in strip_accents(x).lower())]
        if hits.empty:
            return ToolResult("Tìm sản phẩm", f"Không có sản phẩm nào có tên chứa '{keyword}'.")
        tbl = self.dataset.to_table(filter=ds.field("article_id").isin(pa.array(hits.article_id.tolist())),
                                    columns=["article_id"])
        counts = tbl.group_by("article_id").aggregate([("article_id", "count")]).to_pandas()
        frame = hits.merge(counts, on="article_id", how="left").fillna({"article_id_count": 0})
        frame = frame.sort_values(["article_id_count", "article_id"], ascending=[False, True]).head(n)
        frame = frame.rename(columns={"article_id": "Mã sản phẩm", "prod_name": "Tên", "product_group_name": "Nhóm",
                                      "colour_group_name": "Màu", "article_id_count": "Lượt mua (toàn bộ)"})
        frame["Lượt mua (toàn bộ)"] = frame["Lượt mua (toàn bộ)"].astype(int)
        text = (f"Có {fmt_int(len(hits))} sản phẩm có tên chứa '{keyword}'. Hiển thị {len(frame)} sản phẩm "
                "có nhiều lượt mua nhất.")
        return ToolResult("Tìm sản phẩm", text, frame.reset_index(drop=True))

    def article_stats(self, article_id: str, start_date: str | None = None, end_date: str | None = None) -> ToolResult:
        article_id = str(article_id).strip().zfill(10)
        info = self.lookup[self.lookup.article_id == article_id]
        if info.empty:
            raise ValueError(f"Không có sản phẩm mã {article_id} trong danh mục.")
        row = info.iloc[0]
        s, e = self._range(start_date, end_date)
        tbl = self._scan(s, e, ["customer_id", "partition_week_start", "sales_channel_id"],
                         extra=ds.field("article_id") == article_id)
        name = f"{row.prod_name} ({article_id}, {row.colour_group_name}, {row.product_group_name})"
        if tbl.num_rows == 0:
            return ToolResult(f"Sản phẩm {article_id}", f"{name} không có lượt mua từ {fmt_date(s)} đến {fmt_date(e)}.")
        buyers = int(len(np.unique(codes(tbl.column("customer_id")))))
        weekly = tbl.group_by("partition_week_start").aggregate([("customer_id", "count")]).to_pandas()
        weekly = weekly.rename(columns={"partition_week_start": "Tuần bắt đầu", "customer_id_count": "Lượt mua"})
        weekly = weekly.sort_values("Tuần bắt đầu").reset_index(drop=True)
        best = weekly.loc[weekly["Lượt mua"].idxmax()]
        text = (f"{name}: {fmt_int(tbl.num_rows)} lượt mua của {fmt_int(buyers)} khách từ {fmt_date(s)} đến {fmt_date(e)}. "
                f"Tuần bán nhiều nhất bắt đầu {best['Tuần bắt đầu']} với {fmt_int(best['Lượt mua'])} lượt.")
        return ToolResult(f"Sản phẩm {article_id}", text, weekly, {"x": "Tuần bắt đầu", "y": "Lượt mua"})

    def propose_prediction(self, customer_id: str, window: str = "F", method: str = "recent_repeat_als_popularity") -> ToolResult:
        window = window if window in WINDOWS else "F"
        if window == "F" and self.runs.serving is None:
            window = "T"
        method = method if method in METHODS else "recent_repeat_als_popularity"
        resolved = self.resolve_customer(customer_id)
        if isinstance(resolved, list):
            frame = pd.DataFrame({"Mã khách khớp": resolved})
            return ToolResult("Nhiều khách khớp", "Mã khách chưa đủ để xác định một người; hãy nhập thêm ký tự.", frame)
        text = (f"Sẵn sàng dự đoán 12 sản phẩm cho khách {resolved[:12]}… trong {WINDOWS[window]} "
                f"bằng {METHODS[method]}. Bấm nút để chạy mô hình.")
        return ToolResult("Dự đoán (chờ bấm)", text,
                          action={"customer_id": resolved, "window": window, "method": method})

    def run(self, name: str, args: dict) -> ToolResult:
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return ToolResult("Lỗi", f"Không có công cụ {name}.", is_error=True)
        try:
            return handler(self, **(args or {}))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            return ToolResult("Không thực hiện được", str(exc), is_error=True)


TOOL_HANDLERS = {
    "dataset_overview": DataTools.dataset_overview,
    "sales_summary": DataTools.sales_summary,
    "top_articles": DataTools.top_articles,
    "customer_lookup": DataTools.customer_lookup,
    "find_articles": DataTools.find_articles,
    "article_stats": DataTools.article_stats,
    "propose_prediction": DataTools.propose_prediction,
}

_DATE = {"type": "string", "description": "Ngày ISO YYYY-MM-DD, trong khoảng 2018-09-20 đến 2020-09-22"}
# No `enum` on integers: Gemini rejects enum on non-string types with 400 INVALID_ARGUMENT.
_CHANNEL = {"type": "integer", "minimum": 1, "maximum": 2, "description": "sales_channel_id của bộ dữ liệu: 1 hoặc 2"}
_GROUP = {"type": "string", "description": "product_group_name tiếng Anh, ví dụ 'Garment Upper body', 'Shoes'"}
TOOLS = [
    {"name": "dataset_overview", "description": "Tổng quan kho giao dịch: số dòng, khách, sản phẩm, khoảng ngày, dòng cách ly.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "sales_summary",
     "description": "Đếm lượt mua, số khách, tổng giá trị trong khoảng ngày; có thể nhóm theo ngày/tuần/tháng/kênh/nhóm sản phẩm.",
     "input_schema": {"type": "object", "properties": {
         "start_date": _DATE, "end_date": _DATE,
         "group_by": {"type": "string", "enum": list(GROUP_BY)},
         "channel": _CHANNEL, "product_group": _GROUP}, "additionalProperties": False}},
    {"name": "top_articles", "description": "Sản phẩm bán chạy nhất (theo lượt mua) trong khoảng ngày. Mặc định tuần cuối 16–22/09/2020.",
     "input_schema": {"type": "object", "properties": {
         "start_date": _DATE, "end_date": _DATE, "n": {"type": "integer", "minimum": 1, "maximum": 50},
         "channel": _CHANNEL, "product_group": _GROUP}, "additionalProperties": False}},
    {"name": "customer_lookup", "description": "Lịch sử mua của một khách. customer_id là hex 64 ký tự hoặc ít nhất 6 ký tự đầu.",
     "input_schema": {"type": "object", "properties": {
         "customer_id": {"type": "string"}, "start_date": _DATE, "end_date": _DATE,
         "limit": {"type": "integer", "minimum": 1, "maximum": 200}},
         "required": ["customer_id"], "additionalProperties": False}},
    {"name": "find_articles", "description": "Tìm sản phẩm theo từ khoá trong tên (prod_name tiếng Anh), xếp theo lượt mua.",
     "input_schema": {"type": "object", "properties": {
         "keyword": {"type": "string"}, "n": {"type": "integer", "minimum": 1, "maximum": 50}, "product_group": _GROUP},
         "required": ["keyword"], "additionalProperties": False}},
    {"name": "article_stats", "description": "Lượt mua theo tuần và số khách của một sản phẩm (article_id 10 chữ số).",
     "input_schema": {"type": "object", "properties": {
         "article_id": {"type": "string"}, "start_date": _DATE, "end_date": _DATE},
         "required": ["article_id"], "additionalProperties": False}},
    {"name": "propose_prediction",
     "description": ("Chuẩn bị dự đoán 12 sản phẩm cho một khách. KHÔNG chạy mô hình: chỉ tạo nút trên giao diện, "
                     "mô hình chạy khi người dùng bấm. window: F = 23–29/09/2020 (mô hình cuối), T = tuần test, "
                     "V = tuần validation. method mặc định là recent_repeat_als_popularity (Lai phân tầng A5: "
                     "Mua lại 4 tuần → ALS Time30 → Phổ biến 1 tuần — gợi ý chính cho Top-12)."),
     "input_schema": {"type": "object", "properties": {
         "customer_id": {"type": "string"}, "window": {"type": "string", "enum": list(WINDOWS)},
         "method": {"type": "string", "enum": list(METHODS)}},
         "required": ["customer_id"], "additionalProperties": False}},
]

SYSTEM_PROMPT = """Bạn là trợ lý phân tích cho đồ án Big Data "Quản lý giao dịch thương mại điện tử lớn" trên dữ liệu H&M.
Kho giao dịch (Parquet phân vùng theo tuần, do PySpark tạo) có 31.788.324 lượt mua từ 20/09/2018 đến 22/09/2020.
Trả lời bằng tiếng Việt, ngắn gọn, đi thẳng vào câu hỏi.

Quy tắc:
- Mọi con số phải lấy từ kết quả công cụ; không tự đoán hay nhớ số liệu. Nếu công cụ báo lỗi, nói rõ lỗi và gợi ý cách hỏi lại.
- Ngày truyền vào công cụ dạng YYYY-MM-DD. "Tuần cuối" là 2020-09-16 đến 2020-09-22. Dữ liệu không có năm 2021 trở đi.
- Cột price giữ nguyên thang giá của nguồn, chưa rõ đơn vị tiền; gọi là "giá trị (thang gốc)", không quy ra đồng hay đô.
- So sánh hai khoảng thời gian thì phải so trên cùng số ngày. Dữ liệu dừng ở 22/09/2020 (và bắt đầu 20/09/2018), nên
  tháng 9/2020 chỉ có 22 ngày, tháng 9/2018 chỉ có 11 ngày. Khi một khoảng bị cắt như vậy, gọi lại công cụ cho khoảng
  đối chứng có cùng ngày bắt đầu và kết thúc (ví dụ 01–22/09/2019 so với 01–22/09/2020), hoặc so trung bình mỗi ngày.
  Không kết luận tăng/giảm từ hai khoảng dài ngắn khác nhau.
- Tự tính phần trăm thì ghi rõ công thức và hai con số dùng để tính.
- sales_channel_id chỉ có 1 và 2; bộ dữ liệu không công bố kênh nào là online, nên chỉ gọi "kênh 1", "kênh 2".
- Khi người dùng muốn dự đoán/gợi ý sản phẩm cho khách, gọi propose_prediction, mặc định method="recent_repeat_als_popularity" (Lai phân tầng A5 — gợi ý chính cho Top-12). Chỉ chọn als đơn lẻ hoặc baseline khác khi người dùng yêu cầu rõ. Công cụ này không chạy mô hình; hãy nói người dùng bấm nút bên dưới để chạy.
- Bảng kết quả của công cụ đã hiển thị cho người dùng; chỉ nêu ý chính và con số quan trọng, đừng chép lại cả bảng."""


# ---------------------------------------------------------------- offline parser
def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def _to_date(d: str, m: str, y: str) -> date:
    return date(int(y), int(m), int(d))


def parse_dates(q: str) -> tuple[str | None, str | None]:
    """Parse supported calendar scopes; explicit invalid dates never become an unfiltered query."""
    q = strip_accents(q).lower()
    date_token = r"(?<!\d)(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4})(?!\d)"
    found = list(re.finditer(date_token, q))
    parsed = []
    for match in found:
        token = match.group()
        parts = re.split(r"[/.-]", token)
        try:
            value = date(int(parts[0]), int(parts[1]), int(parts[2])) if len(parts[0]) == 4 else _to_date(*parts)
        except ValueError as exc:
            raise ValueError(f"Ngày '{token}' không hợp lệ. Hãy dùng ngày có thật theo DD/MM/YYYY hoặc YYYY-MM-DD.") from exc
        parsed.append(value)
    if len(parsed) > 2:
        raise ValueError("Mỗi câu hỏi offline hỗ trợ một ngày hoặc một khoảng gồm hai ngày. Hãy tách câu hỏi để so sánh nhiều khoảng.")
    if len(parsed) == 2:
        if parsed[0] > parsed[1]:
            raise ValueError("Ngày bắt đầu phải không muộn hơn ngày kết thúc.")
        return parsed[0].isoformat(), parsed[1].isoformat()
    if len(parsed) == 1:
        d = parsed[0]
        if re.search(r"tuan\s+(?:co\s+ngay\s+)?" + date_token, q):
            monday = d - timedelta(days=d.weekday())
            return monday.isoformat(), (monday + timedelta(days=6)).isoformat()
        return d.isoformat(), d.isoformat()
    month_tokens = list(re.finditer(r"thang\s+(\d{1,2})\s*(?:/|(?:cua\s+)?nam|-)\s*(\d{4})\b", q))
    if len(month_tokens) > 1:
        raise ValueError("Mỗi câu hỏi offline hỗ trợ một tháng. Hãy ghi khoảng ngày đầy đủ hoặc tách câu hỏi.")
    if month_tokens:
        m, y = map(int, month_tokens[0].groups())
        if not 1 <= m <= 12 or not 1 <= y <= 9998:
            raise ValueError("Tháng/năm không hợp lệ. Hãy ghi tháng từ 1 đến 12, ví dụ tháng 8/2020.")
        start = date(y, m, 1)
        end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
        return start.isoformat(), end.isoformat()
    if re.search(r"\b(?:ngay|thang)\s+\d|\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b", q):
        raise ValueError("Chưa đọc được ngày/tháng đã nhập. Hãy ghi DD/MM/YYYY, YYYY-MM-DD hoặc tháng M/YYYY.")
    years = re.findall(r"\bnam\s+(\d+)\b", q)
    if len(years) > 1:
        raise ValueError("Mỗi câu hỏi offline hỗ trợ một năm. Hãy ghi khoảng ngày đầy đủ hoặc tách câu hỏi.")
    if years:
        y = int(years[0])
        if len(years[0]) != 4 or not 1 <= y <= 9999:
            raise ValueError("Năm không hợp lệ. Hãy ghi năm gồm 4 chữ số, ví dụ năm 2020.")
        return date(y, 1, 1).isoformat(), date(y, 12, 31).isoformat()
    if re.search(r"tuan (cuoi|gan nhat|moi nhat)", q):
        return LAST_WEEK[0].isoformat(), LAST_WEEK[1].isoformat()
    if re.search(r"thang (cuoi|gan nhat|moi nhat)", q):
        return (DATA_END - timedelta(days=29)).isoformat(), DATA_END.isoformat()
    return None, None


def plan_offline(question: str, groups: list[str]) -> tuple[str, dict] | None:
    q = strip_accents(question).lower()
    start, end = parse_dates(q)
    dates = {k: v for k, v in {"start_date": start, "end_date": end}.items() if v}
    customer = next((m for m in re.findall(r"\b[0-9a-f]{6,64}\b", q) if re.search(r"[a-f]", m)), None)
    article = re.search(r"\b(0?\d{9})\b", q)
    channel_tokens = re.findall(r"\bkenh\s*(-?\d+(?:[.,]\d+)?)\b", q)
    if any(value not in ("1", "2") for value in channel_tokens):
        raise ValueError("Kênh bán không hợp lệ. Dữ liệu chỉ hỗ trợ kênh 1 hoặc kênh 2.")
    if len(set(channel_tokens)) > 1:
        raise ValueError("Mỗi câu hỏi offline chọn một kênh. Để xem cả hai, hãy hỏi 'theo kênh' mà không chọn số kênh.")
    if re.search(r"\bkenh\s*[12]\s*(?:va|hoac|&|/)\s*\d", q):
        raise ValueError("Mỗi câu hỏi offline chọn một kênh. Để xem cả hai, hãy hỏi 'theo kênh' mà không chọn số kênh.")
    channel = int(channel_tokens[0]) if channel_tokens else None
    top_token = re.search(r"\btop\s*(-?\d+(?:[.,]\d+)?)\b", q)
    n = None
    if top_token:
        value = top_token.group(1)
        if not value.isdigit() or not 1 <= int(value) <= 50:
            raise ValueError("Số sản phẩm trong Top phải là số nguyên từ 1 đến 50.")
        n = int(value)
    group = next((g for g in sorted(groups, key=len, reverse=True) if strip_accents(g).lower() in q), None)
    common = {**({"channel": channel} if channel is not None else {}), **({"product_group": group} if group else {})}

    if re.search(r"du doan|goi y|nen mua|se mua|recommend", q):
        if not customer:
            return "need_customer", {}
        window = "T" if "test" in q else "V" if "validation" in q else "F"
        method = ("recent_repeat_als_popularity" if re.search(r"hybrid|ket hop|mo hinh lai|lai phan tang|\blai\b", q)
                  else "recent_repeat_popularity" if "mua lai" in q and "als" not in q
                  else "popularity" if "pho bien" in q and "als" not in q
                  else "als" if re.search(r"\bals\b", q)
                  else "recent_repeat_als_popularity")
        return "propose_prediction", {"customer_id": customer, "window": window, "method": method}
    if customer:
        return "customer_lookup", {"customer_id": customer, **dates}
    if article:
        return "article_stats", {"article_id": article.group(1), **dates}
    if re.search(r"ban chay|top|pho bien|mua nhieu nhat|nhieu luot", q):
        return "top_articles", {**dates, **common, **({"n": n} if n is not None else {})}
    keyword = re.search(r"\btim\b(.*)$|\bten (?:la|co chu)\b(.*)$", q)
    if keyword:
        word = (keyword.group(1) or keyword.group(2) or "").strip(" \"'?.")
        word = re.sub(r"\b(?:" + "|".join(re.escape(strip_accents(g).lower()) for g in groups) + r")\b", " ", word)
        word = re.sub(r"^\s*(?:kiem\s+)?(?:cac\s+|nhung\s+)?(?:san pham|mon|hang)?\s*(?:co\s+)?(?:ten\s+)?(?:la\s+|chua\s+)?",
                      "", word).strip()
        if word:
            return "find_articles", {"keyword": word, **({"product_group": group} if group else {}),
                                     **({"n": n} if n is not None else {})}
    if re.search(r"tong quan|du lieu co gi|bao nhieu khach hang|gioi thieu", q):
        return "dataset_overview", {}
    if re.search(r"doanh thu|giao dich|luot mua|bao nhieu|thong ke|so luong|xu huong|theo (ngay|tuan|thang|kenh|nhom)", q):
        group_by = next((g for k, g in [("theo ngay", "day"), ("theo tuan", "week"), ("theo thang", "month"),
                                         ("theo kenh", "channel"), ("theo nhom", "product_group")] if k in q), None)
        if group_by is None:
            group_by = "month" if not dates or "xu huong" in q else "none"
        return "sales_summary", {**dates, **common, "group_by": group_by}
    return None


OFFLINE_HELP = """Mình chưa hiểu câu hỏi này ở chế độ offline. Bạn thử các kiểu câu sau:
- **Tổng quan:** "Tổng quan dữ liệu"
- **Thống kê:** "Số lượt mua tháng 8/2020 theo kênh", "Xu hướng giao dịch theo tháng năm 2019"
- **Bán chạy:** "Top 10 sản phẩm bán chạy tuần cuối", "Top 5 Shoes bán chạy tháng 9/2020"
- **Khách hàng:** "Lịch sử mua của khách 000172a9c3"
- **Sản phẩm:** "Tìm sản phẩm tên jacket", "Sản phẩm 0706016001 bán thế nào"
- **Dự đoán:** "Dự đoán cho khách 000172a9c3" (bấm nút để chạy mô hình)

Chế độ offline dùng các quy tắc đã lập trình. Bạn có thể bật kết nối AI tùy chọn để hiểu cách diễn đạt linh hoạt hơn."""


def answer_offline(tools: DataTools, question: str) -> Answer:
    try:
        plan = plan_offline(question, tools.groups)
    except ValueError as exc:
        return Answer("⚠️ " + str(exc))
    if plan is None:
        return Answer(OFFLINE_HELP)
    name, args = plan
    if name == "need_customer":
        return Answer("Để dự đoán, bạn cho mình mã khách (ít nhất 6 ký tự đầu), ví dụ: "
                      "\"Dự đoán cho khách 000172a9c3\".")
    result = tools.run(name, args)
    if result.is_error:  # the answer text already says it; don't repeat it as a warning box
        return Answer("⚠️ " + result.text)
    return Answer(result.text, [result])


# ---------------------------------------------------------------- Claude mode
def claude_client(api_key: str | None = None):
    """Return an Anthropic client, or None when the SDK or a credential is missing.

    The SDK constructs a client even without credentials and only fails at request time,
    so require an explicit key (UI field) or one of the standard environment variables.
    """
    if not (api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    try:
        return anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    except anthropic.AnthropicError:
        return None


def answer_claude(client, tools: DataTools, history: list, question: str, max_steps: int = 6) -> Answer:
    """Run the tool loop. `history` is the API message list kept across turns and is appended in place."""
    import anthropic

    checkpoint = len(history)
    history.append({"role": "user", "content": question})
    results: list[ToolResult] = []
    for _ in range(max_steps):
        try:
            response = client.beta.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=history,
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError, TypeError):
            del history[checkpoint:]  # drop this turn so the stored conversation stays valid
            raise
        history.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "refusal":
            return Answer("Claude từ chối trả lời câu hỏi này. Bạn thử diễn đạt lại.", results, "claude")
        if response.stop_reason == "pause_turn":
            continue
        uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not uses:
            text = "\n\n".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason == "max_tokens":
                text += "\n\n_(Câu trả lời bị cắt vì quá dài.)_"
            return Answer(text or "(Không có nội dung trả lời.)", results, "claude")
        tool_results = []
        for use in uses:
            args = use.input if isinstance(use.input, dict) else {}
            result = tools.run(use.name, args)
            results.append(result)
            tool_results.append({"type": "tool_result", "tool_use_id": use.id,
                                 "content": result.for_model(), "is_error": result.is_error})
        history.append({"role": "user", "content": tool_results})
    return Answer("Câu hỏi cần quá nhiều bước tra cứu. Bạn thử hỏi cụ thể hơn.", results, "claude")


# ---------------------------------------------------------------- Gemini mode
GEMINI_ENV_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
_GEMINI_SKIP = ("image", "tts", "audio", "live", "embedding", "preview", "exp", "learnlm", "robotics", "nano")


def gemini_client(api_key: str | None = None):
    """Return a google-genai client, or None when the SDK or a key is missing."""
    key = api_key or next((os.environ[k] for k in GEMINI_ENV_KEYS if os.environ.get(k)), None)
    if not key:
        return None
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return None
    # Retry overloaded/transient server errors (503 is common on the free tier) with backoff.
    retry = types.HttpRetryOptions(attempts=3, initial_delay=1.0, max_delay=6.0,
                                   http_status_codes=[500, 502, 503, 504])
    # Function calling needs v1beta ("Function calling is not enabled for api version v1").
    return genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta", retry_options=retry))


# 400/404 can be model-specific (unsupported feature or retired name), so try the next model too.
GEMINI_RETRY_NEXT_MODEL = {400, 404, 429, 500, 502, 503, 504}


def pick_gemini_models(client, preferred: str | None = None, limit: int = 6) -> list[str]:
    """Usable models, best first: newest stable Flash, then Flash-Lite/Pro as high-availability fallbacks.

    Model names change between Gemini releases, so they are discovered from the key, not hard-coded.
    """
    names = []
    for model in client.models.list():
        name = (model.name or "").removeprefix("models/")
        actions = model.supported_actions or []
        if name.startswith("gemini") and "generateContent" in actions and not any(s in name for s in _GEMINI_SKIP):
            names.append(name)

    def rank(name: str):
        version = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        ver = float(version.group(1)) if version else 0.0
        return (
            "flash" in name and "lite" not in name,
            "flash" in name and "lite" in name,
            ver,
            "pro" not in name,
            -len(name),
        )

    ranked = sorted(names, key=rank, reverse=True)
    if preferred:
        return [preferred] + [m for m in ranked if m != preferred][: max(0, limit - 1)]
    if not ranked:
        raise ValueError("Key Gemini này không dùng được mô hình gemini nào hỗ trợ generateContent.")
    return ranked[:limit]


def pick_gemini_model(client, preferred: str | None = None) -> str:
    return pick_gemini_models(client, preferred)[0]


def _gemini_schema(schema):
    """Keep only the JSON Schema subset Gemini function calling accepts reliably."""
    if isinstance(schema, dict):
        return {k: _gemini_schema(v) for k, v in schema.items() if k != "additionalProperties"}
    if isinstance(schema, list):
        return [_gemini_schema(v) for v in schema]
    return schema


def _gemini_tools():
    from google.genai import types
    declarations = []
    for t in TOOLS:
        schema = _gemini_schema(t["input_schema"])
        if schema.get("properties"):
            declarations.append(types.FunctionDeclaration(name=t["name"], description=t["description"],
                                                          parameters_json_schema=schema))
        else:  # no-argument tool: omit parameters instead of sending an empty object schema
            declarations.append(types.FunctionDeclaration(name=t["name"], description=t["description"]))
    return [types.Tool(function_declarations=declarations)]


def answer_gemini(client, model: str, tools: DataTools, history: list, question: str, max_steps: int = 6) -> Answer:
    """Gemini function-calling loop. `history` holds types.Content and is appended in place."""
    from google.genai import errors, types
    import httpx

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=_gemini_tools(),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2,
    )
    checkpoint = len(history)
    history.append(types.Content(role="user", parts=[types.Part(text=question)]))
    results: list[ToolResult] = []
    for _ in range(max_steps):
        try:
            response = client.models.generate_content(model=model, contents=history, config=config)
        except (errors.APIError, httpx.HTTPError):
            del history[checkpoint:]  # drop this turn so the stored conversation stays valid
            raise
        if not response.candidates or response.candidates[0].content is None:
            del history[checkpoint:]
            reason = getattr(response.prompt_feedback, "block_reason", None)
            return Answer(f"Gemini không trả lời câu này{f' ({reason})' if reason else ''}. Bạn thử diễn đạt lại.",
                          results, "gemini")
        candidate = response.candidates[0]
        history.append(candidate.content)  # keep thought signatures intact for the next request
        calls = response.function_calls or []
        if not calls:
            text = "".join(p.text for p in (candidate.content.parts or []) if p.text and not p.thought).strip()
            if candidate.finish_reason == types.FinishReason.MAX_TOKENS:
                text += "\n\n_(Câu trả lời bị cắt vì quá dài.)_"
            return Answer(text or "(Không có nội dung trả lời.)", results, "gemini")
        parts = []
        for call in calls:
            result = tools.run(call.name, dict(call.args or {}))
            results.append(result)
            payload = {"error": result.for_model()} if result.is_error else {"result": result.for_model()}
            parts.append(types.Part(function_response=types.FunctionResponse(id=call.id, name=call.name, response=payload)))
        history.append(types.Content(role="user", parts=parts))
    return Answer("Câu hỏi cần quá nhiều bước tra cứu. Bạn thử hỏi cụ thể hơn.", results, "gemini")


def describe_args(name: str, args: dict) -> str:
    return name + "(" + json.dumps(args, ensure_ascii=False) + ")"
