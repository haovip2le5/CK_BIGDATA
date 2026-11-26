"""Hình cho bài báo: sơ đồ vẽ theo đúng luồng mã nguồn, biểu đồ và thẻ minh họa lấy từ dữ liệu thực nghiệm."""

from __future__ import annotations

import datetime as dt
import glob
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from matplotlib.patches import Circle, FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
try:
    from paper_numbers import load_signal_ablation
except ImportError:
    from scripts.paper_numbers import load_signal_ablation
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.unicode_minus": False})

INK, MUTE, LINE = "#1F2937", "#6B7280", "#CBD5E1"
BLUE, BLUE_L = "#1D4ED8", "#DBEAFE"
AMBER, AMBER_L = "#B45309", "#FEF3C7"
GREEN, GREEN_L = "#15803D", "#DCFCE7"
RED, RED_L = "#B91C1C", "#FEE2E2"
GREY_L = "#F3F4F6"
TEAL, TEAL_L = "#0F766E", "#CCFBF1"


def vi(x: float, d: int = 2) -> str:
    return f"{float(x):.{d}f}".replace(".", ",")


def vi_int(x: float) -> str:
    return f"{int(round(x)):,}".replace(",", ".")


def _run(name: str) -> Path:
    latest = json.loads((ROOT / name / "LATEST.json").read_text(encoding="utf-8"))
    return (ROOT / name / latest["manifest"]).parent


# ---------------------------------------------------------------------------
# Thành phần vẽ chung
# ---------------------------------------------------------------------------
def rbox(ax, x, y, w, h, fc, ec, lw=1.3, r=0.1, z=2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw, zorder=z))


def badge(ax, x, y, n, color, r=0.21):
    ax.add_patch(Circle((x, y), r, fc=color, ec="white", lw=1.2, zorder=6))
    ax.text(x, y, str(n), ha="center", va="center", color="white", fontsize=8.6, fontweight="bold", zorder=7)


def arrow(ax, pts, color=INK, lw=1.5, z=4, head=True):
    xs, ys = zip(*pts)
    if len(pts) > 2:
        ax.plot(xs[:-1], ys[:-1], color=color, lw=lw, zorder=z, solid_capstyle="round")
    ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle="-|>" if head else "-", color=color, lw=lw, shrinkA=0, shrinkB=0, mutation_scale=13), zorder=z)


def card(ax, x, y, w, h, n, title, lines, fc, ec, tfs=10.0, sfs=8.6, wrap=26, ndigit_color=None):
    rbox(ax, x, y, w, h, fc, ec)
    badge(ax, x + 0.28, y + h - 0.28, n, ndigit_color or ec)
    ax.text(x + 0.58, y + h - 0.28, title, ha="left", va="center", fontsize=tfs, fontweight="bold", color=INK, zorder=5)
    body = "\n".join(textwrap.fill(s, wrap) for s in lines)
    ax.text(x + w / 2, y + (h - 0.62) / 2, body, ha="center", va="center", fontsize=sfs, color=INK, linespacing=1.4, zorder=5)


# ---------------------------------------------------------------------------
# Hình 1: sơ đồ hệ thống
# ---------------------------------------------------------------------------
def overview_diagram(path: Path, rows: int) -> Path:
    fig, ax = plt.subplots(figsize=(11.6, 6.0))
    ax.set_xlim(0, 16); ax.set_ylim(0, 8.7); ax.axis("off")
    xs = [1.15 + i * 2.97 for i in range(5)]
    w = 2.55

    # dải giai đoạn
    rbox(ax, 0.1, 4.75, 15.8, 3.85, "#F8FAFF", "#BFDBFE", lw=1.0, r=0.15, z=0)
    rbox(ax, 0.1, 4.75, 0.55, 3.85, BLUE, BLUE, lw=0, r=0.15, z=1)
    ax.text(0.375, 6.67, "GIAI ĐOẠN I", rotation=90, ha="center", va="center", color="white", fontsize=10, fontweight="bold", zorder=3)
    rbox(ax, 0.1, 0.1, 15.8, 3.85, "#FFFBF0", "#FDE68A", lw=1.0, r=0.15, z=0)
    rbox(ax, 0.1, 0.1, 0.55, 3.85, AMBER, AMBER, lw=0, r=0.15, z=1)
    ax.text(0.375, 2.025, "GIAI ĐOẠN II", rotation=90, ha="center", va="center", color="white", fontsize=10, fontweight="bold", zorder=3)

    ax.text(1.15, 8.42, "Quản lý dữ liệu giao dịch", fontsize=10.5, fontweight="bold", color=BLUE, va="center")
    ax.text(1.15, 3.77, "Mô hình hóa gợi ý và triển khai", fontsize=10.5, fontweight="bold", color=AMBER, va="center")
    top = [
        (1, "Nguồn dữ liệu", ["3 tệp CSV: giao dịch,", "khách hàng, sản phẩm", f"{vi_int(rows)} giao dịch", "mã băm SHA-256"], GREY_L, MUTE),
        (2, "Nạp và kiểm định", ["lược đồ tường minh,", "ràng buộc, khóa ngoại", "dòng vi phạm chuyển", "sang vùng cách ly"], BLUE_L, BLUE),
        (3, "Lưu trữ đa bố cục", ["CSV · Parquet", "Parquet phân vùng tuần", "Parquet sắp xếp", "theo khách hàng"], BLUE_L, BLUE),
        (4, "Nạp tăng dần", ["nhật ký giao dịch", "phiên bản hóa theo", "điều khiển đồng thời", "lạc quan"], BLUE_L, BLUE),
        (5, "Truy vấn", ["Q1–Q7 nghiệp vụ", "A/B/C đo hiệu năng", "tra cứu một khách"], GREEN_L, GREEN),
    ]
    for i, (n, t, ls, fc, ec) in enumerate(top):
        card(ax, xs[i], 5.0, w, 2.95, n, t, ls, fc, ec, wrap=40)
    for i in range(4):
        arrow(ax, [(xs[i] + w, 6.4), (xs[i + 1], 6.4)])

    bot_y = 0.4
    card(ax, xs[0], bot_y, w, 2.95, 6, "Cohort và cửa sổ", ["CV_2, CV_1, V, T, F", "chỉ dùng lịch sử trước", "ngày đầu tuần mục tiêu"], GREY_L, MUTE, wrap=40)
    card(ax, xs[1], bot_y, w, 2.95, 7, "ALS-WR", ["trọng số suy giảm", "bán rã 30 ngày", "rank 64, λ = 0,2, α = 10"], AMBER_L, AMBER, wrap=40)
    # hai nhánh xếp chồng
    rbox(ax, xs[2], 1.9, w, 1.45, "#EEF2FF", "#4338CA"); badge(ax, xs[2] + 0.28, 3.07, "8", "#4338CA")
    ax.text(xs[2] + 0.58, 3.07, "Lai phân tầng", fontsize=10, fontweight="bold", va="center", zorder=5)
    ax.text(xs[2] + w / 2, 2.38, "mua lại → ALS → phổ biến", fontsize=8.6, ha="center", va="center", zorder=5)
    rbox(ax, xs[2], bot_y, w, 1.45, AMBER_L, AMBER)
    ax.text(xs[2] + w / 2, 1.28, "LightGBM đối chứng", ha="center", fontsize=10, fontweight="bold", va="center", zorder=5)
    ax.text(xs[2] + w / 2, 0.78, "13/37 đặc trưng, không ALS", fontsize=8.6, ha="center", va="center", zorder=5)
    card(ax, xs[3], bot_y, w, 2.95, 9, "Đánh giá", ["MAP@12, Recall@12", "tuần V và tuần T", "bootstrap ghép cặp 95%"], GREY_L, MUTE, wrap=40)
    card(ax, xs[4], bot_y, w, 2.95, 10, "Mô hình cuối", ["học lại trên toàn bộ", "dữ liệu đến 22/09/2020", "ứng dụng Streamlit"], GREEN_L, GREEN, wrap=40)
    mid = 1.88
    arrow(ax, [(xs[0] + w, mid), (xs[1], mid)])
    arrow(ax, [(xs[1] + w, mid), (xs[1] + w + 0.15, mid), (xs[1] + w + 0.15, 2.62), (xs[2], 2.62)])
    arrow(ax, [(xs[1] + w + 0.15, mid), (xs[1] + w + 0.15, 1.12), (xs[2], 1.12)])
    arrow(ax, [(xs[2] + w, 2.62), (xs[2] + w + 0.15, 2.62), (xs[2] + w + 0.15, mid), (xs[3], mid)])
    arrow(ax, [(xs[2] + w, 1.12), (xs[2] + w + 0.15, 1.12), (xs[2] + w + 0.15, mid)], head=False)
    arrow(ax, [(xs[3] + w, mid), (xs[4], mid)])
    # từ lưu trữ xuống cohort
    arrow(ax, [(xs[2] + w / 2, 5.0), (xs[2] + w / 2, 4.35), (xs[0] + w / 2, 4.35), (xs[0] + w / 2, bot_y + 2.95)])
    ax.text((xs[0] + xs[2] + w) / 2 + 0.2, 4.55, "bảng giao dịch đã kiểm định", ha="center", va="bottom", fontsize=8.6, color=MUTE, style="italic", zorder=6,
            bbox=dict(fc="white", ec="none", pad=1.5))
    fig.tight_layout(pad=0.3)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Hình 2: chu trình nạp lô theo mã nguồn NB1B (ingest_batch)
# ---------------------------------------------------------------------------
def txn_diagram(path: Path, dup_seconds: float) -> Path:
    fig, ax = plt.subplots(figsize=(11.6, 5.9))
    ax.set_xlim(0, 16); ax.set_ylim(-0.7, 8.0); ax.axis("off")
    w = 3.55
    cols = [0.15, 4.15, 8.15, 12.15]
    heads = ["1. Nhận dạng lô", "2. Kiểm định", "3. Kiểm tra theo chế độ nạp", "4. Ghi và xác nhận phiên bản"]
    edges = [BLUE, BLUE, AMBER, GREEN]
    fills = [BLUE_L, BLUE_L, AMBER_L, GREEN_L]
    for i, (x, h) in enumerate(zip(cols, heads)):
        rbox(ax, x, 0.0, w, 7.85, "#FAFAFA", LINE, lw=1.0, r=0.14, z=0)
        rbox(ax, x, 7.15, w, 0.7, edges[i], edges[i], lw=0, r=0.14, z=1)
        ax.text(x + w / 2, 7.5, h, ha="center", va="center", color="white", fontsize=9.4, fontweight="bold", zorder=3)
    cx = [c + w / 2 for c in cols]

    def box(i, y, h, text, fc=None, ec=None, fs=8.7, x=None, bw=None):
        x0 = cols[i] + 0.25 if x is None else x
        ww = (w - 0.5) if bw is None else bw
        rbox(ax, x0, y, ww, h, fc or fills[i], ec or edges[i], lw=1.2)
        ax.text(x0 + ww / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=1.35, zorder=5)
        return x0 + ww / 2

    # ---- cột 1
    box(0, 5.7, 1.0, "Tệp CSV của một ngày;\nkiểm tra tiêu đề cột")
    box(0, 4.1, 1.05, "Băm SHA-256 nội dung\nbatch_id = \"b_\" + 24 ký tự đầu")
    box(0, 2.45, 1.05, "batch_id đã có trong\nnhật ký giao dịch?", AMBER_L, AMBER)
    box(0, 0.4, 1.3, f"Bỏ qua lô\n(skipped_duplicate,\n{vi(dup_seconds, 2)} giây)", GREY_L, MUTE, 8.5)
    arrow(ax, [(cx[0], 5.7), (cx[0], 5.15)]); arrow(ax, [(cx[0], 4.1), (cx[0], 3.5)])
    arrow(ax, [(cx[0], 2.45), (cx[0], 1.7)]); ax.text(cx[0] + 0.15, 2.07, "có", fontsize=8.8, fontweight="bold", va="center")
    # ---- cột 2
    box(1, 5.7, 1.0, "Đọc theo lược đồ tường minh;\nép kiểu ngày, giá, kênh bán")
    box(1, 4.1, 1.05, "Nối với danh mục khách hàng\nvà sản phẩm; kiểm tra điều kiện")
    box(1, 2.45, 1.05, "Tách dòng hợp lệ\nvà dòng vi phạm")
    box(1, 0.4, 1.3, "Dòng vi phạm ghi vào\nvùng cách ly kèm lý do", RED_L, RED, 8.5)
    arrow(ax, [(cx[1], 5.7), (cx[1], 5.15)]); arrow(ax, [(cx[1], 4.1), (cx[1], 3.5)])
    arrow(ax, [(cx[1], 2.45), (cx[1], 1.7)]); ax.text(cx[1] + 0.15, 2.07, "vi phạm", fontsize=8.2, color=RED, fontweight="bold", va="center")
    # nối cột 1 -> 2 (batch mới)
    g = cols[0] + w + 0.2
    arrow(ax, [(cols[0] + w - 0.25, 2.97), (g, 2.97), (g, 6.2), (cols[1] + 0.25, 6.2)])
    ax.text(g - 0.07, 4.6, "chưa có", fontsize=8.4, fontweight="bold", rotation=90, ha="right", va="center")
    # ---- cột 3
    box(2, 4.85, 1.85, "Với mode = append:\ntừ chối nếu ngày của lô\nđã có trong bảng\n\nVới mode = replace:\nphải trùng và bao trọn\ncác ngày của lô bị thay", fs=8.3)
    bx = cols[2] + 0.25
    box(2, 2.55, 1.2, "Vi phạm:\nBatchRejected,\nbảng không đổi", RED_L, RED, 8.2, x=bx, bw=1.5)
    box(2, 2.55, 1.2, "Hợp lệ:\nchuyển sang\nbước ghi", GREEN_L, GREEN, 8.2, x=bx + 1.75, bw=1.25)
    arrow(ax, [(bx + 0.75, 4.85), (bx + 0.75, 3.75)]); arrow(ax, [(bx + 2.38, 4.85), (bx + 2.38, 3.75)])
    g2 = cols[1] + w + 0.2
    arrow(ax, [(cols[1] + w - 0.25, 2.97), (g2, 2.97), (g2, 5.77), (cols[2] + 0.25, 5.77)])
    ax.text(g2 - 0.07, 4.3, "hợp lệ", fontsize=8.4, fontweight="bold", rotation=90, ha="right", va="center", color=GREEN)
    # ---- cột 4
    box(3, 5.7, 1.0, "Ghi tệp Parquet mới,\nphân vùng theo tuần")
    box(3, 3.9, 1.3, "Tạo {v+1}.json bằng liên kết\ncứng nguyên tử (os.link),\nghi danh sách tệp thêm/gỡ", fs=8.4)
    bx4 = cols[3] + 0.25
    box(3, 0.95, 1.5, "Thành công:\ncommit\nphiên bản v + 1", GREEN_L, GREEN, 8.2, x=bx4, bw=1.5)
    box(3, 0.95, 1.5, "Tệp đã tồn tại:\nCommitConflict;\nđọc lại, thử lại", RED_L, RED, 7.9, x=bx4 + 1.75, bw=1.25)
    arrow(ax, [(cx[3], 5.7), (cx[3], 5.2)])
    arrow(ax, [(bx4 + 0.75, 3.9), (bx4 + 0.75, 2.45)]); arrow(ax, [(bx4 + 2.38, 3.9), (bx4 + 2.38, 2.45)])
    ax.text(bx4 + 0.67, 3.17, "tạo được", fontsize=8.2, color=GREEN, fontweight="bold", ha="right", va="center")
    ax.text(bx4 + 2.45, 3.17, "tranh chấp", fontsize=8.2, color=RED, fontweight="bold", ha="left", va="center")
    g3 = cols[2] + w + 0.2
    arrow(ax, [(bx + 3.0 - 0.0, 3.15), (g3, 3.15), (g3, 6.2), (cols[3] + 0.25, 6.2)])
    ax.text(cx[3] - 0.0, 0.45, "Nếu tiến trình gặp sự cố trước bước xác nhận, tệp mới chưa nằm trong nhật ký\nnên bảng vẫn nguyên vẹn.", ha="center", va="center", fontsize=8.2, color=MUTE, style="italic")
    fig.tight_layout(pad=0.3)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Hình 3: cửa sổ thời gian (dữ liệu từ data_scopes / training_scopes)
# ---------------------------------------------------------------------------
def timeline_figure(path: Path) -> Path:
    nb2 = _run("hm_nb2"); sv = _run("hm_serving")
    sc = pd.read_csv(nb2 / "training_scopes.csv").set_index("window")
    ts = json.loads((sv / "training_scope.json").read_text(encoding="utf-8"))
    order = ["CV_2", "CV_1", "V", "T"]
    names = {"CV_2": "CV_2 · sàng lọc", "CV_1": "CV_1 · sàng lọc", "V": "V · sàng lọc và dừng sớm", "T": "T · chấm một lần"}
    cols = {"CV_2": "#64748B", "CV_1": "#64748B", "V": BLUE, "T": GREEN}
    D = lambda s: dt.date.fromisoformat(str(s)[:10])
    left = dt.date(2020, 7, 27)
    fig, ax = plt.subplots(figsize=(11.2, 4.6))
    rows = order + ["F"]
    for i, w in enumerate(rows):
        y = len(rows) - 1 - i
        if w == "F":
            a, b = D(ts["prediction_start"]), D(ts["prediction_end"])
            cutoff = a - dt.timedelta(days=1)
            col, lab = AMBER, f"F · phục vụ, chưa có nhãn"
            n_txt = ""
        else:
            a, b = D(sc.loc[w, "target_window_start"]), D(sc.loc[w, "target_window_end"])
            cutoff = a - dt.timedelta(days=1)
            col, lab = cols[w], names[w]
            n_txt = f"{vi_int(sc.loc[w, 'evaluation_users'])} khách được chấm"
        ax.barh(y, (cutoff - left).days + 1, left=mdates.date2num(left), height=0.52, color="#E5E7EB", edgecolor="#D1D5DB", zorder=2)
        ax.barh(y, (b - a).days + 1, left=mdates.date2num(a), height=0.52, color=col, hatch="///" if w == "F" else None, edgecolor="white" if w != "F" else "#78350F", zorder=3)
        ax.plot([mdates.date2num(cutoff) + 1] * 2, [y - 0.36, y + 0.36], color=INK, lw=1.2, zorder=4)
        ax.text(mdates.date2num(b) + 1.6, y + 0.1, lab, va="center", fontsize=9.6, fontweight="bold", color=INK)
        if n_txt:
            ax.text(mdates.date2num(b) + 1.6, y - 0.22, n_txt, va="center", fontsize=8.6, color=MUTE)
    ax.text(mdates.date2num(left) + 0.8, len(rows) - 1 + 0.55, "◄ lịch sử giao dịch từ 20/09/2018 (chỉ dùng phần trước vạch đen)", fontsize=8.8, color=MUTE, va="center")
    ax.set_yticks([]); ax.set_ylim(-0.6, len(rows) - 0.1)
    ax.set_xlim(mdates.date2num(left), mdates.date2num(dt.date(2020, 10, 28)))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.set_xlabel("Ngày (năm 2020). Vạch đen: ngày tham chiếu = một ngày trước tuần mục tiêu; thanh màu: tuần được chấm hoặc dự đoán", fontsize=8.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x", color="#EEF2F7", lw=0.8, zorder=0); ax.set_axisbelow(True)
    fig.tight_layout(pad=0.8)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Hình 4: chiến lược Lai phân tầng + tỷ trọng nguồn theo hạng (dữ liệu thật)
# ---------------------------------------------------------------------------
def cascade_shares() -> tuple[pd.DataFrame, int]:
    rec = pd.read_parquet(_run("hm_nb2") / "recommendations.parquet")
    h = rec[(rec.window == "T") & (rec.model == "recent_repeat_als_popularity")].copy()
    h["src"] = h.source.replace({"popularity_fill": "popularity"})
    share = h.groupby(["rank", "src"]).size().unstack(fill_value=0)
    return share.div(share.sum(axis=1), axis=0) * 100, h.customer_id.nunique()


def cascade_figure(path: Path) -> Path:
    share, n_users = cascade_shares()

    fig = plt.figure(figsize=(11.2, 6.2))
    ax = fig.add_axes([0.02, 0.50, 0.96, 0.48]); ax.set_xlim(0, 16); ax.set_ylim(0, 4.6); ax.axis("off")
    boxes = [
        (0.1, 2.7, GREY_L, MUTE, "Khách u", ["lịch sử trước", "ngày đầu tuần"]),
        (3.55, 3.2, BLUE_L, BLUE, "Tầng 1 · Mua lại", ["sản phẩm đã mua trong", "4 tuần gần nhất, xếp theo", "ngày gần nhất và tần suất"]),
        (7.4, 3.2, "#EEF2FF", "#4338CA", "Tầng 2 · ALS Time30", ["tích vô hướng vector ẩn", "khách–sản phẩm, loại", "món đã có ở tầng 1"]),
        (11.25, 2.95, AMBER_L, AMBER, "Tầng 3 · Phổ biến", ["Phổ biến tuần liền trước,", "dự phòng khi chưa đủ 12", "hoặc chưa có nhân tố ALS"]),
    ]
    for k, (x, w, fc, ec, t, ls) in enumerate(boxes):
        rbox(ax, x, 0.9, w, 2.9, fc, ec)
        if k:
            badge(ax, x + 0.3, 3.5, k, ec)
        ax.text(x + (0.62 if k else 0.2), 3.5, t, fontsize=10.2, fontweight="bold", va="center", color=INK, zorder=5)
        ax.text(x + w / 2, 2.0, "\n".join(ls), fontsize=9, ha="center", va="center", color=INK, linespacing=1.45, zorder=5)
    for a, b in [(2.8, 3.55), (6.75, 7.4), (10.6, 11.25)]:
        arrow(ax, [(a, 2.35), (b, 2.35)])
    rbox(ax, 14.45, 1.3, 1.5, 2.1, GREEN_L, GREEN)
    ax.text(15.2, 2.35, "Top-12\nkhông\ntrùng lặp", fontsize=9.4, fontweight="bold", ha="center", va="center", zorder=5)
    arrow(ax, [(14.2, 2.35), (14.45, 2.35)])
    ax.text(8.0, 0.35, "Mỗi tầng chỉ bổ sung cho đến khi đủ K = 12 sản phẩm", fontsize=9.2, ha="center", color=MUTE, style="italic")

    ax2 = fig.add_axes([0.075, 0.1, 0.9, 0.32])
    ranks = list(range(1, 13))
    bottom = np.zeros(12)
    for key, lab, col in [("recent_repeat", "Mua lại", BLUE), ("als", "ALS Time30", "#6366F1"), ("popularity", "Phổ biến", "#F59E0B")]:
        vals = np.array([share.loc[r, key] if key in share.columns else 0 for r in ranks])
        ax2.bar(ranks, vals, bottom=bottom, color=col, label=lab, width=0.72)
        bottom += vals
    ax2.set_xticks(ranks); ax2.set_ylim(0, 100); ax2.set_xlim(0.4, 12.6)
    ax2.set_xlabel("Vị trí trong danh sách 12 gợi ý"); ax2.set_ylabel("Tỷ trọng nguồn (%)")
    ax2.set_title(f"Nguồn của từng vị trí gợi ý trên tuần T ({vi_int(n_users)} khách có gợi ý)", fontsize=9.8, fontweight="bold", loc="left")
    ax2.legend(ncol=3, frameon=False, fontsize=8.8, loc="lower right", bbox_to_anchor=(1.0, 1.0))
    ax2.spines[["top", "right"]].set_visible(False); ax2.grid(axis="y", color="#EEF2F7"); ax2.set_axisbelow(True)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Hình 8: khảo sát 5 tín hiệu tương tác (trái) và sàng lọc cấu hình ALS (phải)
# ---------------------------------------------------------------------------
def tuning_figure(path: Path) -> Path:
    sig = load_signal_ablation()["ordered"]
    vs = pd.read_csv(_run("hm_nb2") / "validation_summary.csv")
    lab = {"B0": "Ban đầu", "A4_CTRL": "Được chọn", "T3_a40_reg0p4": "Thử 3", "T1_iter12": "Thử 1"}
    sub = {r.variant: f"rank {int(r.rank)} · λ = {vi(r.regParam, 1)}\nα = {vi(r.alpha, 0)} · {int(r.maxIter)} vòng" for r in vs.itertuples()}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.45), gridspec_kw={"width_ratios": [1.05, 1.0]})

    # Trái: khảo sát 5 tín hiệu tương tác ở cấu hình nền B0
    xs = np.arange(len(sig))
    ws = 0.24
    s_labels = [r["label"] for r in sig]
    cv2 = [r["cv2"] for r in sig]
    cv1 = [r["cv1"] for r in sig]
    cv0 = [r["cv0"] for r in sig]
    mean_v = [r["mean_map"] for r in sig]
    best_sig = int(np.argmax(mean_v))
    ax1.axvspan(best_sig - 0.48, best_sig + 0.48, color=BLUE_L, alpha=0.55, zorder=0)
    ax1.bar(xs - ws, cv2, width=ws, label="CV_2", color="#94A3B8")
    ax1.bar(xs, cv1, width=ws, label="CV_1", color="#3B82F6")
    ax1.bar(xs + ws, cv0, width=ws, label="CV_0 (V)", color="#1D4ED8")
    ax1.plot(xs, mean_v, color=RED, marker="o", linewidth=1.8, label="TB 3 tuần", zorder=5)
    for xi, mv in zip(xs, mean_v):
        ax1.text(
            xi,
            mv + 0.0007,
            vi(mv, 5),
            ha="center",
            va="bottom",
            fontsize=7.3,
            color="#991B1B",
            fontweight="bold",
            bbox=dict(facecolor="white", alpha=0.88, edgecolor="none", pad=0.7),
            zorder=6,
        )
    ax1.set_xticks(xs)
    ax1.set_xticklabels(s_labels, fontsize=8.8)
    ax1.set_ylabel("MAP@12")
    ax1.set_ylim(0, 0.0205)
    ax1.set_title("Khảo sát năm tín hiệu tương tác (cấu hình nền)", fontsize=10.2, fontweight="bold", pad=14)
    ax1.legend(frameon=False, loc="upper left", fontsize=8.0, ncol=2)
    ax1.spines[["top", "right"]].set_visible(False)
    ax1.grid(axis="y", color="#EEF2F7")
    ax1.set_axisbelow(True)

    # Phải: sàng lọc siêu tham số ALS trên ba tuần kiểm định
    x = np.arange(len(vs))
    w = 0.36
    b1 = ax2.bar(x - w / 2, vs.als_mean_map_at_12, w, color="#3B82F6", label="ALS đơn lẻ")
    b2 = ax2.bar(x + w / 2, vs.hybrid_mean_map_at_12, w, color="#0F766E", label="Lai phân tầng")
    for b in list(b1) + list(b2):
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.0005, vi(b.get_height(), 5), ha="center", va="bottom", fontsize=7.5)
    sel = list(vs.variant).index(vs[vs.selected_primary].variant.iloc[0])
    ax2.axvspan(sel - 0.5, sel + 0.5, color=GREEN_L, alpha=0.7, zorder=0)
    ax2.text(sel, 0.0297, "được chọn", ha="center", va="bottom", fontsize=8.6, fontweight="bold", color=GREEN)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{lab[v]}\n{sub[v]}" for v in vs.variant], fontsize=8.1)
    ax2.set_ylabel("MAP@12 trung bình (CV_2, CV_1, V)")
    ax2.set_ylim(0, 0.0325)
    ax2.set_title("Sàng lọc cấu hình ALS trên ba tuần kiểm định", fontsize=10.2, fontweight="bold", pad=14)
    ax2.legend(frameon=False, loc="upper right", fontsize=8.3, ncol=2, bbox_to_anchor=(1.0, 1.0))
    ax2.spines[["top", "right"]].set_visible(False)
    ax2.grid(axis="y", color="#EEF2F7")
    ax2.set_axisbelow(True)

    fig.tight_layout(pad=1.2)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Hình 12–13: thẻ minh họa có ảnh sản phẩm, toàn bộ nội dung tính từ dữ liệu
# ---------------------------------------------------------------------------
MODEL_LABEL = {"recent_repeat_als_popularity": "Lai phân tầng", "als": "ALS Time30", "recent_repeat_popularity": "Mua lại + Phổ biến", "popularity": "Phổ biến"}
SRC_LABEL = {"recent_repeat": "mua lại", "als": "ALS", "popularity": "phổ biến", "popularity_fill": "phổ biến"}


def _ap(recs: list[str], actual: set[str]) -> float:
    hits = s = 0
    for k, a in enumerate(recs[:12], 1):
        if a in actual:
            hits += 1
            s += hits / k
    return s / min(len(actual), 12) if actual else 0.0


def case_data(prefixes: list[str]) -> list[dict]:
    nb1, nb2 = _run("hm_nb1"), _run("hm_nb2")
    rec = pd.read_parquet(nb2 / "recommendations.parquet")
    rt = rec[rec.window == "T"]
    ids = [next(c for c in rt.customer_id.unique() if c.startswith(p)) for p in prefixes]
    lookup = pd.read_parquet(nb1 / "article_lookup.parquet")
    lookup["article_id"] = lookup.article_id.astype(str)
    lk = lookup.set_index("article_id")
    acc = glob.glob(str(ROOT / "hm_nb1/ingestion/versions/*/accepted"))[0]
    tx = ds.dataset(acc, format="parquet", partitioning="hive").to_table(filter=ds.field("customer_id").isin(ids)).to_pandas()
    tx["t_dat"] = pd.to_datetime(tx.t_dat); tx["article_id"] = tx.article_id.astype(str)
    out = []
    for cid in ids:
        t = tx[tx.customer_id == cid]
        prior = t[t.t_dat < "2020-09-16"]
        actual = list(dict.fromkeys(t[(t.t_dat >= "2020-09-16") & (t.t_dat <= "2020-09-22")].article_id))
        recs = {}
        for m in MODEL_LABEL:
            x = rt[(rt.customer_id == cid) & (rt.model == m)].sort_values("rank")
            recs[m] = (x.article_id.astype(str).tolist(), x.source.tolist())
        out.append(dict(cid=cid, prior_n=len(prior), last=prior.t_dat.max(), first=prior.t_dat.min(), actual=actual, recs=recs,
                        ap={m: _ap(recs[m][0], set(actual)) for m in MODEL_LABEL}, lookup=lk))
    return out


def _img(article: str) -> Image.Image | None:
    p = ROOT / "images" / article[:3] / f"{article}.jpg"
    if p.exists():
        im = Image.open(p).convert("RGB"); im.thumbnail((260, 340)); return im
    return None


def _thumb(ax, x, y, w, h, article, border, lw=2.0):
    im = _img(article)
    if im is not None:
        r = im.width / im.height
        ww, hh = (h * r, h) if h * r <= w else (w, w / r)
        ax.imshow(np.asarray(im), extent=(x + (w - ww) / 2, x + (w + ww) / 2, y + (h - hh) / 2, y + (h + hh) / 2), zorder=3)
    else:
        rbox(ax, x, y, w, h, GREY_L, LINE, r=0.02); ax.text(x + w / 2, y + h / 2, article, ha="center", va="center", fontsize=6.5, zorder=4)
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.03", fc="none", ec=border, lw=lw, zorder=5))


def case_figure(path: Path, cases: list[dict], hit: bool) -> Path:
    CW, CH, GAP = 8.2, 8.0, 0.35
    fig, ax = plt.subplots(figsize=(11.2, 5.55 * (CH / 8.0) * 1.0))
    ax.set_xlim(0, 2 * CW + GAP); ax.set_ylim(0, CH); ax.axis("off"); ax.set_aspect("equal")
    col = GREEN if hit else RED
    for k, c in enumerate(cases):
        x0 = k * (CW + GAP)
        rbox(ax, x0, 0.05, CW, CH - 0.1, "white", col, lw=1.8, r=0.2, z=0)
        rbox(ax, x0, CH - 1.05, CW, 1.0, col, col, lw=0, r=0.2, z=1)
        ax.text(x0 + 0.3, CH - 0.55, ("ĐÚNG · gợi ý trúng sản phẩm thực mua" if hit else "CHƯA TRÚNG · không có gợi ý nào khớp"), color="white", fontsize=9.6, fontweight="bold", va="center", zorder=3)
        hist = ("chưa có giao dịch trước 16/09/2020" if c["prior_n"] == 0 else f"{c['prior_n']} lượt mua trước tuần T · gần nhất {c['last']:%d/%m/%Y}")
        ax.text(x0 + 0.3, CH - 1.45, f"Khách {c['cid'][:12]}… · {hist}", fontsize=8.2, color=INK, va="center")
        # gợi ý (Lai phân tầng)
        recs, srcs = c["recs"]["recent_repeat_als_popularity"]
        actual = set(c["actual"])
        ax.text(x0 + 0.3, CH - 2.05, "Sáu gợi ý đầu của chiến lược Lai phân tầng", fontsize=8.6, fontweight="bold", color=INK, va="center")
        tw, th = 1.1, 1.55
        sp = (CW - 0.6 - 6 * tw) / 5
        for j in range(6):
            tx_ = x0 + 0.3 + j * (tw + sp)
            ty_ = CH - 2.2 - th - 0.05
            hitj = recs[j] in actual
            _thumb(ax, tx_, ty_, tw, th, recs[j], GREEN if hitj else LINE, 2.6 if hitj else 1.0)
            ax.text(tx_ + tw / 2, ty_ - 0.2, f"#{j + 1} {SRC_LABEL.get(srcs[j], srcs[j])}", fontsize=6.9, ha="center", va="center", color=GREEN if hitj else MUTE, fontweight="bold" if hitj else "normal")
            nm = textwrap.shorten(str(c["lookup"].loc[recs[j], "prod_name"]) if recs[j] in c["lookup"].index else recs[j], 15, placeholder="…")
            ax.text(tx_ + tw / 2, ty_ - 0.5, nm, fontsize=6.3, ha="center", va="center", color=INK)
        # thực tế
        y2 = 0.35 + 1.55 + 0.9
        ax.plot([x0 + 0.3, x0 + CW - 0.3], [3.05, 3.05], color=LINE, lw=0.9)
        ax.text(x0 + 0.3, 2.78, f"Thực tế mua trong tuần T ({len(actual)} sản phẩm khác nhau)", fontsize=8.6, fontweight="bold", color=INK, va="center")
        shown = c["actual"][:4]
        for j, a in enumerate(shown):
            tx_ = x0 + 0.3 + j * (tw + sp)
            _thumb(ax, tx_, 0.95, tw, th * 0.82, a, GREEN if a in set(recs[:12]) else LINE, 2.6 if a in set(recs[:12]) else 1.0)
            nm = textwrap.shorten(str(c["lookup"].loc[a, "prod_name"]) if a in c["lookup"].index else a, 15, placeholder="…")
            ax.text(tx_ + tw / 2, 0.68, nm, fontsize=6.3, ha="center", va="center", color=INK)
        ap = c["ap"]
        txt = "AP@12:  " + "  ·  ".join(f"{MODEL_LABEL[m]} {vi(ap[m], 3)}" for m in ("recent_repeat_als_popularity", "als", "recent_repeat_popularity", "popularity"))
        ax.text(x0 + 0.3, 0.3, txt, fontsize=6.3, color=col, fontweight="bold", va="center")
    fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path
