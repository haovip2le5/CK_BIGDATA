"""Shared look for every page: CSS, hero, KPI tiles, section headers, product cards."""

from __future__ import annotations

import base64
from functools import lru_cache
from html import escape
import io
from pathlib import Path
import zipfile
import zlib

import streamlit as st

INK = "#1B1714"
ACCENT = "#A3192F"
# Soft tints for product placeholders, keyed by product group (stable per group).
TINTS = [("#F6E3E5", "#A3192F"), ("#E3EDF7", "#1467B3"), ("#F5ECDA", "#8A5600"),
         ("#ECE6F4", "#7046A6"), ("#DFF0E8", "#0B7149"), ("#EFECE6", "#5B534A")]

CSS = """
<style>
.block-container {max-width: 1380px; padding-top: 1.6rem; padding-bottom: 3rem; padding-left:2rem; padding-right:2rem;}
[data-testid="stHeader"] {background: transparent;}
h1, h2, h3 {letter-spacing: -0.025em;}
[data-testid="stCaptionContainer"] {color: #6F665C;}

/* ---------- sidebar */
[data-testid="stSidebar"] {border-right: none;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color: #A79D90;}
.hm-brand {display:flex; gap:12px; align-items:center; margin: 4px 0 22px;}
.hm-brand .mark {width:42px; height:42px; border-radius:12px; display:grid; place-items:center;
  background: linear-gradient(135deg, #C8283F, #7A0F22); color:#fff; font-weight:800; font-size:15px;
  letter-spacing:.02em; box-shadow: 0 6px 18px rgba(163,25,47,.35);}
.hm-brand .name {font-weight:700; font-size:16px; color:#F5F0E8; line-height:1.15;}
.hm-brand .sub {font-size:12px; color:#A79D90; margin-top:2px;}
.hm-side-label {font-size:11px; font-weight:700; letter-spacing:.14em; color:#8C8276; text-transform:uppercase;
  margin: 18px 0 6px;}
.hm-ready {display:flex; gap:8px; align-items:center; color:#BDE6CD; font-size:13px; margin:6px 0 10px;}
.hm-ready span {width:8px; height:8px; background:#49BB7B; border-radius:50%; flex-shrink:0;}

/* navigation radio -> menu (Streamlit 1.66 DOM: radiogroup > div > label[data-testid=stRadioOption]) */
.st-key-nav [data-testid="stWidgetLabel"] {display:none;}
.st-key-nav [data-testid="stElementContainer"], .st-key-nav .stRadio {width:100%;}
.st-key-nav [role="radiogroup"] {gap:4px; width:100%;}
.st-key-nav [role="radiogroup"] > div {width:100%;}
.st-key-nav [data-testid="stRadioOption"] {width:100%; margin:0; padding:10px 14px; border-radius:10px;
  transition: background .15s ease; cursor:pointer;}
.st-key-nav [data-testid="stRadioOption"]:hover {background: rgba(255,255,255,.06);}
.st-key-nav [data-testid="stRadioOption"] > div > div:first-child {display:none;}
.st-key-nav [data-testid="stRadioOption"] p {font-size:14.5px; font-weight:500; color:#CFC7BB;}
.st-key-nav [data-testid="stRadioOption"][data-selected="true"] {background: rgba(224,90,106,.16);
  box-shadow: inset 3px 0 0 #E05A6A;}
.st-key-nav [data-testid="stRadioOption"][data-selected="true"] p {color:#fff; font-weight:650;}
[data-testid="stSidebar"] [data-testid="stExpander"] details {background:#26201A; border-color:#3A322A;}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p,
[data-testid="stSidebar"] [data-testid="stExpander"] summary span {color:#EDE8DF;}

/* ---------- hero */
.hm-hero {position:relative; overflow:hidden; border-radius:20px; padding:25px 28px 23px; margin-bottom:22px;
  background: radial-gradient(1200px 380px at 100% 0%, rgba(200,40,63,.55), transparent 60%),
              linear-gradient(135deg, #1B1714 0%, #2A211B 100%);
  color:#F5F0E8; box-shadow: 0 18px 40px rgba(27,23,20,.18);}
.hm-hero .eyebrow {font-size:12px; font-weight:700; letter-spacing:.18em; color:#F0A3AE; text-transform:uppercase;}
.hm-hero h1 {color:#fff; font-size:32px; line-height:1.15; margin:9px 0; padding:0; font-weight:800;}
.hm-hero p {color:#D6CEC3; font-size:15px; line-height:1.55; max-width:900px; margin:0;}
.hm-hero .chips {display:flex; flex-wrap:wrap; gap:8px; margin-top:20px;}
.hm-hero .chip {font-size:12.5px; padding:6px 12px; border-radius:999px; background: rgba(255,255,255,.08);
  border:1px solid rgba(255,255,255,.14); color:#EDE6DB;}
.hm-hero .chip b {color:#fff; font-weight:700;}

/* ---------- KPI tiles */
.hm-kpis {display:grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap:14px; margin: 4px 0 22px;}
.hm-kpi {background:#fff; border:1px solid #E9E4DB; border-radius:16px; padding:16px 18px;
  box-shadow: 0 1px 2px rgba(27,23,20,.04);}
.hm-kpi .label {font-size:12.5px; color:#7A7166; font-weight:500;}
.hm-kpi .value {font-size:26px; font-weight:750; color:#1B1714; letter-spacing:-.02em; margin-top:4px; line-height:1.15;}
.hm-kpi .value.text {font-size:18px; line-height:1.3; padding-top:4px;}
.hm-kpi .sub {font-size:12px; color:#8C8276; margin-top:4px;}
.hm-kpi.accent {background: linear-gradient(180deg, #fff 0%, #FBF1F2 100%); border-color:#F0D3D7;}
.hm-kpi.accent .value {color:#A3192F;}

/* ---------- section header */
.hm-section {display:flex; align-items:center; gap:12px; margin: 30px 0 12px;}
.hm-section .num {width:30px; height:30px; border-radius:9px; background:#1B1714; color:#fff; font-weight:700;
  font-size:13px; display:grid; place-items:center;}
.hm-section .title {font-size:21px; font-weight:750; letter-spacing:-.02em; color:#1B1714;}
.hm-section .hint {font-size:13.5px; color:#7A7166; margin-left:auto;}

/* ---------- metrics, containers, tabs, buttons */
[data-testid="stMetric"] {background:#fff; border:1px solid #E9E4DB; border-radius:16px; padding:14px 18px;
  box-shadow: 0 1px 2px rgba(27,23,20,.04);}
[data-testid="stMetricLabel"] p {color:#7A7166; font-size:13px;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff;}
.stTabs [data-baseweb="tab-list"] {gap: 6px; border-bottom: 1px solid #E4DFD6;}
.stTabs [data-baseweb="tab"] {padding: 10px 16px; border-radius: 10px 10px 0 0; font-weight:600;}
.stTabs [aria-selected="true"] {background: #fff;}
.stButton > button[kind="primary"] {box-shadow: 0 6px 16px rgba(163,25,47,.25); font-weight:650;}
[data-testid="stMain"] [data-testid="stExpander"] details {background:#fff; border-radius:12px;}
[data-testid="stAlert"] {border-radius:14px;}

/* ---------- product cards */
.hm-grid {display:grid; grid-template-columns: repeat(auto-fill, minmax(185px, 1fr)); gap:14px; margin:6px 0 12px;}
.hm-card {background:#fff; border:1px solid #E9E4DB; border-radius:18px; overflow:hidden;
  transition: transform .18s ease, box-shadow .18s ease;}
.hm-card:hover {transform: translateY(-3px); box-shadow: 0 14px 30px rgba(27,23,20,.10);}
.hm-card .media {position:relative; height:205px; display:grid; place-items:center; overflow:hidden;}
.hm-card .media img {width:100%; height:100% !important; max-height:100%; object-fit:contain; background:#fff;}
.hm-card .media.photo {height:205px; background:#fff !important;}
.hm-card .mono {font-size:44px; font-weight:800; letter-spacing:-.04em; opacity:.85;}
.hm-card .group {position:absolute; bottom:10px; left:12px; font-size:11px; font-weight:600; letter-spacing:.06em;
  text-transform:uppercase; opacity:.75;}
.hm-card .rank {position:absolute; top:10px; left:10px; background:#1B1714; color:#fff; font-size:12px; font-weight:700;
  padding:4px 9px; border-radius:999px;}
.hm-card .seen {position:absolute; top:10px; right:10px; background:rgba(255,255,255,.9); color:#1B1714;
  font-size:11px; font-weight:600; padding:4px 8px; border-radius:999px;}
.hm-card .body {padding:14px 16px 16px;}
.hm-card .name {font-size:15.5px; font-weight:700; color:#1B1714; line-height:1.3; min-height:40px;}
.hm-card .meta {font-size:12.5px; color:#7A7166; margin-top:4px;}
.hm-card .src {display:inline-block; margin-top:10px; font-size:11.5px; font-weight:600; padding:4px 9px;
  border-radius:999px; background:#F2EFE9; color:#4A4038;}
.hm-card .src.als {background:#FBEDEF; color:#A3192F;}
.hm-card .src.repeat {background:#E6F2EC; color:#0B7149;}
.hm-card .bar {height:5px; border-radius:99px; background:#F2EFE9; margin-top:12px; overflow:hidden;}
.hm-card .bar span {display:block; height:100%; border-radius:99px; background: linear-gradient(90deg, #C8283F, #7A0F22);}
.hm-card .score {font-size:11.5px; color:#8C8276; margin-top:5px;}

/* ---------- compact product strip */
.hm-strip {display:grid; grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap:10px; margin:6px 0 14px;}
.hm-mini {background:#fff; border:1px solid #E9E4DB; border-radius:14px; overflow:hidden;}
.hm-mini .ph {position:relative; height:135px; background:#fff; display:grid; place-items:center; overflow:hidden;}
.hm-mini .ph img {width:100%; height:135px !important; max-height:135px; object-fit:contain;}
.hm-mini .ph .mono {font-size:28px; font-weight:800; opacity:.8;}
.hm-mini .noimg, .hm-card .noimg {position:absolute; left:0; right:0; bottom:8px; text-align:center; font-size:10.5px;
  font-weight:500; color:#7A7166; padding:0 8px;}
.hm-card .noimg {bottom:34px; font-size:11.5px;}
.hm-mini .tag {position:absolute; top:7px; left:7px; background:rgba(27,23,20,.86); color:#fff; font-size:10.5px;
  font-weight:700; padding:3px 7px; border-radius:999px;}
.hm-mini .txt {padding:8px 10px 10px;}
.hm-mini .n {font-size:12.5px; font-weight:650; color:#1B1714; line-height:1.25; height:31px; overflow:hidden;}
.hm-mini .m {font-size:11px; color:#8C8276; margin-top:3px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.hm-compare {display:flex; align-items:center; gap:10px; margin: 2px 0 6px; font-size:13.5px; color:#6F665C;}
.hm-compare b {color:#1B1714;}

/* ---------- chat */
[data-testid="stChatMessage"] {background:#fff; border:1px solid #ECE7DF; border-radius:16px; padding:14px 16px;}
.st-key-suggestions button {background:#fff; border:1px solid #E4DFD6; border-radius:999px; font-size:14px;
  justify-content:flex-start; padding: 8px 16px;}
.st-key-suggestions button:hover {border-color:#A3192F; color:#A3192F;}
[data-testid="stChatInput"] {border-radius:16px;}
@media (max-width:1100px) {
  .block-container {padding-left:1.35rem; padding-right:1.35rem;}
  .hm-hero {padding:22px;}
  .hm-hero h1 {font-size:28px;}
}
@media (max-width:640px) {
  .block-container {padding:1rem .8rem 2.5rem;}
  .hm-hero h1 {font-size:25px;}
  .hm-hero .chips {gap:6px; margin-top:14px;}
  .hm-kpis {grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px;}
  .hm-grid {grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px;}
  .hm-card .media, .hm-card .media.photo {height:165px;}
  .hm-card .body {padding:10px;}
  .hm-card .name {font-size:14px;}
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def sidebar_brand() -> None:
    st.markdown(
        '<div class="hm-brand"><div class="mark">TX</div><div><div class="name">Retail Transaction Lab</div>'
        '<div class="sub">Dữ liệu H&amp;M · Đề tài 16</div></div></div>', unsafe_allow_html=True)


def side_label(text: str) -> None:
    st.markdown(f'<div class="hm-side-label">{escape(text)}</div>', unsafe_allow_html=True)


def hero(eyebrow: str, title: str, subtitle: str, chips: list[tuple[str, str]] | None = None) -> None:
    chip_html = ""
    if chips:
        chip_html = '<div class="chips">' + "".join(
            f'<span class="chip">{escape(k)} <b>{escape(v)}</b></span>' for k, v in chips) + "</div>"
    st.markdown(f'<div class="hm-hero"><div class="eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
                f'<p>{escape(subtitle)}</p>{chip_html}</div>', unsafe_allow_html=True)


def kpis(items: list[tuple[str, str, str | None]], accent_first: bool = False) -> None:
    cards = []
    for i, (label, value, sub) in enumerate(items):
        cls = "hm-kpi accent" if accent_first and i == 0 else "hm-kpi"
        sub_html = f'<div class="sub">{escape(sub)}</div>' if sub else ""
        value_cls = "value" if value[:1].isdigit() else "value text"  # words get a smaller size than numbers
        cards.append(f'<div class="{cls}"><div class="label">{escape(label)}</div>'
                     f'<div class="{value_cls}">{escape(value)}</div>{sub_html}</div>')
    st.markdown('<div class="hm-kpis">' + "".join(cards) + "</div>", unsafe_allow_html=True)


def section(num: str, title: str, hint: str = "") -> None:
    hint_html = f'<div class="hint">{escape(hint)}</div>' if hint else ""
    st.markdown(f'<div class="hm-section"><div class="num">{escape(num)}</div>'
                f'<div class="title">{escape(title)}</div>{hint_html}</div>', unsafe_allow_html=True)


def _tint(group: str) -> tuple[str, str]:
    return TINTS[zlib.crc32(group.encode("utf-8")) % len(TINTS)]


def _monogram(name: str) -> str:
    words = [w for w in name.replace("-", " ").split() if w[:1].isalnum()]
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper() if words else "•"


# ---------------------------------------------------------------- product images
def default_image_source(project_root: str | Path) -> str:
    """Prefer an extracted `images/` folder; otherwise read straight from the Kaggle `images.zip`."""
    root = Path(project_root)
    folder, archive = root / "images", root / "images.zip"
    if folder.is_dir() and any(folder.iterdir()):  # an empty or half-made folder is skipped
        return str(folder)
    if archive.is_file():
        return str(archive)
    return str(folder)


@st.cache_resource(show_spinner=False)
def _zip_index(path: str, mtime: float):
    """Open the archive once; map 'XXX/article.jpg' (with or without a leading 'images/') to its entry name."""
    archive = zipfile.ZipFile(path)
    index = {}
    for name in archive.namelist():
        if name.endswith(".jpg"):
            index[name.removeprefix("images/")] = name
    return archive, index


@lru_cache(maxsize=4096)
def _thumbnail(source: str, mtime: float, article: str, width: int) -> str | None:
    rel = f"{article[:3]}/{article}.jpg"
    try:
        if source.lower().endswith(".zip"):
            archive, index = _zip_index(source, mtime)
            if rel not in index:
                return None
            data = archive.read(index[rel])
        else:
            path = next((p for p in (Path(source) / rel, Path(source) / f"{article}.jpg") if p.is_file()), None)
            if path is None:
                return None
            data = path.read_bytes()
        from PIL import Image  # bundled with Streamlit
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((width, int(width * 1.5)))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=82, optimize=True)
    except (OSError, ValueError, zipfile.BadZipFile):
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def product_thumbnail(source: str | None, article: str, width: int = 360) -> str | None:
    """Small JPEG data URI for an article from the H&M image folder or zip; None when unavailable."""
    if not source:
        return None
    path = Path(source).expanduser()
    candidates = [path]
    if path.is_dir():  # partially extracted folder: fall back to the zip next to it
        candidates.append(path.with_name(path.name + ".zip"))
    for candidate in candidates:
        if candidate.exists():
            image = _thumbnail(str(candidate), candidate.stat().st_mtime, str(article), width)
            if image:
                return image
    return None


def _image_data(image: str | None) -> str | None:
    return image if image and image.startswith("data:image/") else None


def product_strip(items: list[dict], source: str | None) -> None:
    """Small image tiles. items: article_id, name, meta, tag (optional short label like '#1' or a date)."""
    tiles = []
    for it in items:
        article = str(it["article_id"])
        img = product_thumbnail(source, article, 240)
        if img:
            ph = f'<img src="{img}" alt="{escape(it["name"])}">'
            bg = "#fff"
        else:
            bg, fg = _tint(it.get("group") or "")
            note = "Không có ảnh trong bộ dữ liệu" if source else "Chưa gắn thư mục ảnh"
            ph = (f'<div class="mono" style="color:{fg}">{escape(_monogram(it["name"]))}</div>'
                  f'<div class="noimg">{note}</div>')
        tag = f'<span class="tag">{escape(str(it["tag"]))}</span>' if it.get("tag") else ""
        tiles.append(f'<div class="hm-mini"><div class="ph" style="background:{bg}">{ph}{tag}</div>'
                     f'<div class="txt"><div class="n">{escape(it["name"])}</div>'
                     f'<div class="m">{escape(it.get("meta") or article)}</div></div></div>')
    if tiles:
        st.markdown('<div class="hm-strip">' + "".join(tiles) + "</div>", unsafe_allow_html=True)


def product_cards(rows: list[dict]) -> None:
    """rows: rank, article_id, name, colour, group, source_label, source_kind, seen, score, score_ratio,
    image (a data URI from product_thumbnail, or None for the monogram placeholder)."""
    cards = []
    for r in rows:
        bg, fg = _tint(r["group"])
        img = _image_data(r.get("image"))
        media = (f'<img src="{img}" alt="{escape(r["name"])}">' if img else
                 f'<div class="mono" style="color:{fg}">{escape(_monogram(r["name"]))}</div>'
                 f'<div class="noimg">Không có ảnh sản phẩm</div>'
                 f'<div class="group" style="color:{fg}">{escape(r["group"])}</div>')
        seen = '<span class="seen">Đã từng mua</span>' if r.get("seen") else ""
        score = ""
        if r.get("score") is not None:
            width = max(4, min(100, int(round(100 * r.get("score_ratio", 0)))))
            score = (f'<div class="bar"><span style="width:{width}%"></span></div>'
                     f'<div class="score">Điểm ALS {r["score"]:.4f}</div>')
        cards.append(
            f'<div class="hm-card"><div class="media{" photo" if img else ""}" style="background:{bg}">{media}'
            f'<span class="rank">#{r["rank"]:02d}</span>{seen}</div>'
            f'<div class="body"><div class="name">{escape(r["name"])}</div>'
            f'<div class="meta">{escape(r["colour"])} · {escape(r["article_id"])}</div>'
            f'<span class="src {escape(r["source_kind"])}">{escape(r["source_label"])}</span>{score}</div></div>')
    st.markdown('<div class="hm-grid">' + "".join(cards) + "</div>", unsafe_allow_html=True)
