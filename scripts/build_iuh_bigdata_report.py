"""Build the final Big Data course report DOCX matching MauBaocaoBigData.docx structure
and the IUH academic writing style from verified run outputs.

Reads live metrics from hm_nb1, hm_nb1b, hm_nb2, hm_lgbm_standalone, and hm_serving,
extracts OMML equations and the IUH logo from scripts/report_source.docx, builds a
native Word DrawingML system architecture diagram (Hình 1.1), strictly adheres to
black-only typography and ascending reference numbering [1]..[15], and writes
Bao_cao_Cuoi_ki_BigData_HM_2026.docx.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import re
import tempfile
from xml.sax.saxutils import escape as xml_escape
import zipfile

try:
    from paper_numbers import load_signal_ablation
except ImportError:
    from scripts.paper_numbers import load_signal_ablation

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token


ROOT = Path(__file__).resolve().parents[1]
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_figures as pf  # noqa: E402
SOURCE_DOCX = ROOT / "scripts" / "report_source.docx"
DEFAULT_OUTPUT = ROOT / "Bao_cao_Cuoi_ki_BigData_HM_2026.docx"

PAGE_W_CM = 21.0
PAGE_H_CM = 29.7
MARGIN_T_CM = 3.0
MARGIN_B_CM = 2.5
MARGIN_L_CM = 3.5
MARGIN_R_CM = 2.0
CONTENT_W_CM = PAGE_W_CM - MARGIN_L_CM - MARGIN_R_CM  # 15.5 cm
CONTENT_W_TWIPS = int(round(CONTENT_W_CM * 567))


BIBLIOGRAPHY = {
    "HM_DATASET": "H&M Group, Kaggle (2022), H&M Personalized Fashion Recommendations [Dataset], https://www.kaggle.com/competitions/h-and-m-personalized-fashion-recommendations.",
    "SPARK": "M. Zaharia, R. S. Xin, P. Wendell, T. Das, M. Armbrust, A. Dave, X. Meng, J. Rosen, S. Venkataraman, M. J. Franklin, A. Ghodsi, J. Gonzalez, S. Shenker, I. Stoica (2016), “Apache Spark: A Unified Engine for Big Data Processing”, Communications of the ACM, 59(11), pp. 56–65.",
    "SPARK_SQL": "M. Armbrust, R. S. Xin, C. Lian, Y. Huai, D. Liu, J. K. Bradley, X. Meng, T. Kaftan, M. J. Franklin, A. Ghodsi, M. Zaharia (2015), “Spark SQL: Relational Data Processing in Spark”, Proceedings of the 2015 ACM SIGMOD International Conference on Management of Data, pp. 1383–1394.",
    "DELTA_LAKE": "M. Armbrust, T. Das, L. Sun, B. Yavuz, S. Zhu, M. Murthy, J. Torres, H. van Hovell, A. Ionescu, M. Zaharia (2020), “Delta Lake: High-Performance ACID Table Storage over Cloud Object Stores”, Proceedings of the VLDB Endowment, 13(12), pp. 3411–3424.",
    "HU_2008": "Y. Hu, Y. Koren, C. Volinsky (2008), “Collaborative Filtering for Implicit Feedback Datasets”, Proceedings of the 8th IEEE International Conference on Data Mining (ICDM), pp. 263–272.",
    "ZHOU_2008": "Y. Zhou, D. Wilkinson, R. Schreiber, R. Pan (2008), “Large-Scale Parallel Collaborative Filtering for the Netflix Prize”, Algorithmic Aspects in Information and Management (AAIM 2008), LNCS 5034, pp. 337–348.",
    "LGBM": "G. Ke, Q. Meng, T. Finley, T. Wang, W. Chen, W. Ma, Q. Ye, T.-Y. Liu (2017), “LightGBM: A Highly Efficient Gradient Boosting Decision Tree”, Advances in Neural Information Processing Systems (NeurIPS), 30, pp. 3146–3154.",
    "MAPREDUCE": "J. Dean, S. Ghemawat (2008), “MapReduce: Simplified Data Processing on Large Clusters”, Communications of the ACM, 51(1), pp. 107–113.",
    "RDD": "M. Zaharia, M. Chowdhury, T. Das, A. Dave, J. Ma, M. McCauley, M. J. Franklin, S. Shenker, I. Stoica (2012), “Resilient Distributed Datasets: A Fault-Tolerant Abstraction for In-Memory Cluster Computing”, Proceedings of the 9th USENIX NSDI, pp. 15–28.",
    "ABADI_2008": "D. J. Abadi, S. R. Madden, N. Hachem (2008), “Column-Stores vs. Row-Stores: How Different Are They Really?”, Proceedings of the 2008 ACM SIGMOD International Conference on Management of Data, pp. 967–980.",
    "ZENG_2023": "X. Zeng, Y. Hui, J. Shen, A. Pavlo, W. McKinney, H. Zhang (2023), “An Empirical Evaluation of Columnar Storage Formats”, Proceedings of the VLDB Endowment (PVLDB), 17(2), pp. 148–161, DOI: 10.14778/3626292.3626298.",
    "DREMEL": "S. Melnik, A. Gubarev, J. J. Long, G. Romer, S. Shivakumar, M. Tolton, T. Vassilakis (2010), “Dremel: Interactive Analysis of Web-Scale Datasets”, Proceedings of the VLDB Endowment, 3(1), pp. 330–339.",
    "OCC": "H. T. Kung, J. T. Robinson (1981), “On Optimistic Methods for Concurrency Control”, ACM Transactions on Database Systems, 6(2), pp. 213–226.",
    "XIAN_2023": "D. Xian, S. Cui, B. Wang, L. Cui (2023), “H&M Personalized Fashion Product Recommendation Using LightgbmRanker”, Proceedings of the 2nd International Academic Conference on Blockchain, Information Technology and Smart Finance (ICBIS 2023), Atlantis Highlights in Computer Sciences, Vol. 33, Atlantis Press, DOI: 10.2991/978-94-6463-198-2_23.",
    "DACREMA_2019": "M. Ferrari Dacrema, P. Cremonesi, D. Jannach (2019), “Are We Really Making Much Progress? A Worrying Analysis of Recent Neural Recommendation Approaches”, Proceedings of the 13th ACM Conference on Recommender Systems (RecSys), pp. 101–109.",
    "MLLIB": "Apache Software Foundation (2025), Collaborative Filtering (ALS) – Spark MLlib 4.0 Documentation, https://spark.apache.org/docs/latest/ml-collaborative-filtering.html.",
    "BOOTSTRAP": "B. Efron, R. J. Tibshirani (1993), An Introduction to the Bootstrap, Chapman & Hall/CRC, New York.",
}


def load_ready(name: str) -> tuple[dict, Path, int]:
    root = ROOT / name
    latest = json.loads((root / "LATEST.json").read_text(encoding="utf-8"))
    assert latest["status"] == "ready", name
    manifest_path = root / latest["manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "ready", name
    if "all_checks_passed" in manifest:
        assert manifest["all_checks_passed"] is True, name
    run_dir = manifest_path.parent
    checks = json.loads((run_dir / "checks.json").read_text(encoding="utf-8"))
    assert checks and all(c["passed"] for c in checks), name
    return manifest, run_dir, len(checks)


def vi(val: float, digits: int = 5) -> str:
    return f"{float(val):.{digits}f}".replace(".", ",")


def vi_int(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


def signed_vi(val: float, digits: int = 5) -> str:
    return ("+" if val >= 0 else "−") + vi(abs(val), digits)


def extract_notebook_snippet(nb_rel: str, cell_idx: int, start_line: int, end_line: int) -> str:
    nb = json.loads((ROOT / nb_rel).read_text(encoding="utf-8"))
    lines = "".join(nb["cells"][cell_idx]["source"]).splitlines()
    return "\n".join(lines[start_line:end_line])


def extract_py_snippet(rel_path: str, start_line: int, end_line: int) -> str:
    lines = (ROOT / rel_path).read_text(encoding="utf-8").splitlines()
    return "\n".join(lines[start_line - 1 : end_line])


# ---------------------------------------------------------------------------
# Strict black-only typography, equations, captions, tables & Word DrawingML
# ---------------------------------------------------------------------------


def set_run_font(run, size: float = 13.0, bold: bool = False, italic: bool = False,
                 font_name: str = "Times New Roman") -> None:
    run.font.name = font_name
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), font_name)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor(0, 0, 0)


def set_para_spacing(p, before: float = 0, after: float = 6, line: float = 1.3,
                     align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_line_cm: float = 0.0,
                     keep_next: bool = False, page_break_before: bool = False) -> None:
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    pf.alignment = align
    if first_line_cm:
        pf.first_line_indent = Cm(first_line_cm)
    pf.keep_with_next = keep_next
    pf.page_break_before = page_break_before


def add_body_p(doc: Document, text: str = "", first_line: float = 0.75,
               after: float = 6.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY) -> object:
    p = doc.add_paragraph()
    set_para_spacing(p, before=0, after=after, line=1.3, align=align, first_line_cm=first_line)
    if text:
        r = p.add_run(text)
        set_run_font(r, size=13.0)
    return p


def add_mixed_p(doc: Document, segments: list[tuple[str, bool, bool]], first_line: float = 0.75,
                after: float = 6.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY, left_indent_cm: float = 0.0) -> object:
    p = doc.add_paragraph()
    set_para_spacing(p, before=0, after=after, line=1.3, align=align, first_line_cm=first_line)
    if left_indent_cm:
        p.paragraph_format.left_indent = Cm(left_indent_cm)
    for txt, is_bold, is_italic in segments:
        r = p.add_run(txt)
        set_run_font(r, size=13.0, bold=is_bold, italic=is_italic)
    return p


def add_bullet_p(doc: Document, marker: str, lead_bold: str, body: str,
                 left_cm: float = 0.85, hanging_cm: float = 0.45,
                 lead_italic: bool = False) -> object:
    p = doc.add_paragraph()
    set_para_spacing(p, before=0, after=4.5, line=1.3, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    pf = p.paragraph_format
    pf.left_indent = Cm(left_cm)
    pf.first_line_indent = Cm(-hanging_cm)
    set_run_font(p.add_run(marker + " "), size=13.0)
    if lead_bold:
        set_run_font(p.add_run(lead_bold), size=13.0, bold=True, italic=lead_italic)
    if body:
        set_run_font(p.add_run(body), size=13.0)
    return p


def add_chapter_heading(doc: Document, title: str, page_break: bool = True, in_toc: bool = True) -> object:
    p = doc.add_paragraph(style="Heading 1" if in_toc else "Normal")
    set_para_spacing(p, before=0, after=12, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER,
                     keep_next=True, page_break_before=page_break)
    set_run_font(p.add_run(title), size=16.0, bold=True)
    return p


def add_term_list(doc: Document, rows: list[list[str]], italic_term: bool = False) -> None:
    """Danh mục ký hiệu / chữ viết tắt dạng dòng văn bản như mẫu: thuật ngữ, tab, ý nghĩa (không dùng bảng)."""
    for term, meaning in rows:
        p = doc.add_paragraph()
        set_para_spacing(p, before=3, after=3, line=1.15, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        p.paragraph_format.left_indent = Cm(4.5)
        p.paragraph_format.first_line_indent = Cm(-3.23)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(4.5))
        set_run_font(p.add_run(term), size=13.0, italic=italic_term)
        set_run_font(p.add_run("	" + meaning), size=13.0)


def add_h2(doc: Document, title: str, before: float = 10.0, in_toc: bool = True) -> object:
    p = doc.add_paragraph(style="Heading 2" if in_toc else "Normal")
    set_para_spacing(p, before=before, after=6, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT, keep_next=True)
    set_run_font(p.add_run(title), size=14.0, bold=True)
    return p


def add_h3(doc: Document, title: str, before: float = 8.0, in_toc: bool = True) -> object:
    p = doc.add_paragraph(style="Heading 3" if in_toc else "Normal")
    set_para_spacing(p, before=before, after=4, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT, keep_next=True)
    set_run_font(p.add_run(title), size=13.0, bold=True, italic=True)
    return p


def add_h4(doc: Document, title: str, before: float = 6.0) -> object:
    p = doc.add_paragraph(style="Normal")
    set_para_spacing(p, before=before, after=3, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT, keep_next=True)
    set_run_font(p.add_run(title), size=13.0, bold=True)
    return p


def append_field(paragraph, instr: str, placeholder: str = "", font_size: float = 11.0, italic: bool = False) -> None:
    def _make_run(txt: str = ""):
        r = paragraph.add_run(txt)
        set_run_font(r, size=font_size, italic=italic)
        return r

    r_begin = _make_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    fld_begin.set(qn("w:dirty"), "true")
    r_begin._r.append(fld_begin)

    r_instr = _make_run()
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instr} "
    r_instr._r.append(instr_el)

    r_sep = _make_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fld_sep)

    if placeholder:
        _make_run(placeholder)

    r_end = _make_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_end._r.append(fld_end)


def add_seq_caption(doc: Document, kind: str, chapter_num: int, item_num: int, title: str,
                    above_table: bool = False) -> object:
    """Create a numbered Word caption (`Hình 1.1 ...` or `Bảng 1.1 ...`) tracked by SEQ fields."""
    p = doc.add_paragraph(style="Caption")
    set_para_spacing(
        p,
        before=6 if above_table else 3,
        after=4 if above_table else 8,
        line=1.15,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        keep_next=above_table,
    )
    set_run_font(p.add_run(f"{kind} {chapter_num}."), size=12.5, italic=True)
    append_field(p, f"SEQ {kind} \\* ARABIC \\r {item_num}", placeholder=str(item_num), font_size=12.5, italic=True)
    set_run_font(p.add_run(f" {title}"), size=12.5, italic=True)
    return p


def add_omml_equation(doc: Document, source_omath_xml: str, eq_label: str) -> None:
    """Insert a centered native Word OMML equation with right-aligned numbering `(1.1)`."""
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    pPr.append(OxmlElement("w:keepLines"))
    tabs = parse_xml(
        f'<w:tabs {nsdecls("w")}>'
        f'<w:tab w:val="center" w:pos="{CONTENT_W_TWIPS // 2}"/>'
        f'<w:tab w:val="right" w:pos="{CONTENT_W_TWIPS}"/>'
        f"</w:tabs>"
    )
    pPr.append(tabs)
    pPr.append(parse_xml(f'<w:spacing {nsdecls("w")} w:before="80" w:after="80"/>'))

    r_tab1 = p.add_run()
    r_tab1._r.append(OxmlElement("w:tab"))

    p._p.append(parse_xml(source_omath_xml))

    r_num = p.add_run()
    r_num._r.append(OxmlElement("w:tab"))
    set_run_font(r_num, size=13.0)
    r_lbl = p.add_run(f"({eq_label})")
    set_run_font(r_lbl, size=13.0)


def extract_source_omaths() -> dict[int, str]:
    src = Document(SOURCE_DOCX)
    out = {}
    for idx in (252, 266, 268, 270, 272, 309, 311, 313):
        xml = src.paragraphs[idx]._p.xml
        start = xml.find("<m:oMath>")
        end = xml.find("</m:oMath>") + len("</m:oMath>")
        assert start != -1 and end > start, f"Missing oMath at P{idx}"
        omath_body = xml[start + len("<m:oMath>") : end - len("</m:oMath>")]
        out[idx] = f'<m:oMath {nsdecls("m", "w")}>{omath_body}</m:oMath>'
    return out


def set_cell_borders(cell, color: str = "000000", sz: int = 4) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tcBorders>"
    )
    existing = tcPr.find(qn("w:tcBorders"))
    if existing is not None:
        tcPr.remove(existing)
    tcPr.append(borders)


def set_cell_margins(cell, top: int = 75, bottom: int = 75, left: int = 110, right: int = 110) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tcPr.append(mar)


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def prevent_row_split(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths_cm: list[float],
    col_aligns: list | None = None,
    bold_rows: set[int] | None = None,
    font_size: float = 11.5,
) -> object:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    hdr_row = tbl.rows[0]
    hdr_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    prevent_row_split(hdr_row)
    keep_all_rows_together = 1 <= len(rows) <= 10
    for cell, text, width_cm in zip(hdr_row.cells, headers, col_widths_cm):
        cell.width = Cm(width_cm)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_borders(cell, color="000000", sz=6)
        set_cell_margins(cell, top=85, bottom=85, left=100, right=100)
        set_cell_shading(cell, "F3F4F6")
        p = cell.paragraphs[0]
        set_para_spacing(p, before=0, after=0, line=1.15, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=bool(rows))
        set_run_font(p.add_run(text), size=font_size, bold=True)

    for i, row_vals in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        is_bold_row = bool(bold_rows and i in bold_rows)
        row_keep_next = (i < len(rows) - 1) if keep_all_rows_together else (i == len(rows) - 2)
        for j, (cell, text, width_cm) in enumerate(zip(row.cells, row_vals, col_widths_cm)):
            cell.width = Cm(width_cm)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_borders(cell, color="000000", sz=4)
            set_cell_margins(cell, top=65, bottom=65, left=100, right=100)
            align = col_aligns[j] if col_aligns else WD_ALIGN_PARAGRAPH.LEFT
            p = cell.paragraphs[0]
            set_para_spacing(p, before=0, after=0, line=1.15, align=align, keep_next=row_keep_next)
            set_run_font(p.add_run(text), size=font_size, bold=is_bold_row)
    return tbl


def add_code_box(doc: Document, title: str, code: str) -> None:
    """Monochrome black code box on light grey background obeying black-only text rule."""
    if title:
        p_t = doc.add_paragraph()
        set_para_spacing(p_t, before=6, after=3, line=1.2, align=WD_ALIGN_PARAGRAPH.LEFT, keep_next=True)
        set_run_font(p_t.add_run(title), size=12.0, bold=True)

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    cell = tbl.rows[0].cells[0]
    cell.width = Cm(CONTENT_W_CM)
    set_cell_borders(cell, color="000000", sz=4)
    set_cell_margins(cell, top=95, bottom=95, left=140, right=130)
    set_cell_shading(cell, "F5F7FA")

    p = cell.paragraphs[0]
    set_para_spacing(p, before=0, after=0, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT)
    first_para = True
    for line in code.splitlines():
        if not first_para:
            p = cell.add_paragraph()
            set_para_spacing(p, before=0, after=0, line=1.08, align=WD_ALIGN_PARAGRAPH.LEFT)
        first_para = False
        if not line:
            set_run_font(p.add_run(" "), size=8.2, font_name="Consolas")
            continue
        for tok, val in lex(line, PythonLexer()):
            if val == "\n":
                continue
            is_bold = tok in Token.Keyword or tok in Token.Keyword.Namespace
            is_italic = tok in Token.Comment or tok in Token.Literal.String.Doc
            set_run_font(p.add_run(val), size=8.2, bold=is_bold, italic=is_italic, font_name="Consolas")


def build_native_word_diagram(doc: Document) -> None:
    """Create Hình 1.1 as native editable Word DrawingML Canvas vector shapes (+ VML fallback)."""
    from docx.oxml import parse_xml

    CX = 5580000
    CY = 5320000
    W_PT = round(CX / 12700, 2)
    H_PT = round(CY / 12700, 2)
    COORD_W = CX // 1000
    COORD_H = CY // 1000

    ns = (
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:v="urn:schemas-microsoft-com:vml" '
        'xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:w10="urn:schemas-microsoft-com:office:word"'
    )
    sid = [100]

    def next_id() -> int:
        sid[0] += 1
        return sid[0]

    wpc_shapes: list[str] = []
    vml_shapes: list[str] = []

    def make_txbx_paras(lines: list[tuple[str, bool, int]], space_after: int = 20) -> str:
        paras = []
        for text, bld, sz_half_pt in lines:
            b_tag = "<w:b/>" if bld else ""
            rpr = (
                '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
                f'{b_tag}<w:color w:val="000000"/><w:sz w:val="{sz_half_pt}"/></w:rPr>'
            )
            paras.append(
                f'<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:before="0" w:after="{space_after}"/>'
                f'{rpr}</w:pPr><w:r>{rpr}<w:t>{xml_escape(text)}</w:t></w:r></w:p>'
            )
        return "".join(paras)

    def add_box(x: int, y: int, cx: int, cy: int, lines: list[tuple[str, bool, int]],
                prst: str = "rect", adj: str = "", dashed: bool = False,
                lw: int = 12700, border_hex: str = "000000", fill_hex: str = "FFFFFF") -> None:
        i = next_id()
        av = f'<a:avLst><a:gd name="adj" fmla="val {adj}"/></a:avLst>' if adj else "<a:avLst/>"
        dash_xml = '<a:prstDash val="dash"/>' if dashed else ""
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>' if fill_hex else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="{lw}"><a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill>{dash_xml}</a:ln>'
            if lw > 0 else "<a:ln><a:noFill/></a:ln>"
        )
        style_xml = (
            '<wps:style>'
            '<a:lnRef idx="2"><a:schemeClr val="tx1"/></a:lnRef>'
            '<a:fillRef idx="1"><a:schemeClr val="bg1"/></a:fillRef>'
            '<a:effectRef idx="0"><a:schemeClr val="tx1"/></a:effectRef>'
            '<a:fontRef idx="minor"><a:schemeClr val="tx1"/></a:fontRef>'
            '</wps:style>'
        )
        paras_xml = make_txbx_paras(lines) if lines else ""
        txbx_xml = f'<wps:txbx><w:txbxContent>{paras_xml}</w:txbxContent></wps:txbx>' if lines else ""
        body_pr = (
            '<wps:bodyPr rot="0" spcFirstLastPara="0" vertOverflow="overflow" horzOverflow="overflow" '
            'vert="horz" wrap="square" lIns="45720" tIns="25400" rIns="45720" bIns="25400" '
            'numCol="1" spcCol="0" rtlCol="0" fromWordArt="0" anchor="ctr" anchorCtr="0" forceAA="0" compatLnSpc="1">'
            '<a:prstTxWarp prst="textNoShape"><a:avLst/></a:prstTxWarp><a:noAutofit/></wps:bodyPr>'
        )
        wpc_shapes.append(
            f'<wps:wsp><wps:cNvPr id="{i}" name="Shape{i}"/><wps:cNvSpPr/>'
            f'<wps:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="{prst}">{av}</a:prstGeom>{fill_xml}{ln_xml}</wps:spPr>'
            f'{style_xml}{txbx_xml}{body_pr}</wps:wsp>'
        )

        # Matching VML fallback for compatibility mode / non-Word viewers
        vx, vy, vcx, vcy = x // 1000, y // 1000, cx // 1000, cy // 1000
        v_tag = "v:roundrect" if prst == "roundRect" else "v:rect"
        arc_attr = ' arcsize="7864f"' if prst == "roundRect" else ""
        filled_attr = f' filled="t" fillcolor="#{fill_hex}"' if fill_hex else ' filled="f"'
        if lw > 0:
            sw_pt = round(lw / 12700, 2)
            v_dash = ' dashstyle="dash"' if dashed else ""
            stroke_attr = f' stroked="t" strokecolor="#{border_hex}" strokeweight="{sw_pt}pt"'
            stroke_el = f'<v:stroke{v_dash}/>'
        else:
            stroke_attr = ' stroked="f"'
            stroke_el = ""
        v_txbx = (
            f'<v:textbox style="mso-fit-shape-to-text:f" inset="2.5pt,1.5pt,2.5pt,1.5pt">'
            f'<w:txbxContent>{paras_xml}</w:txbxContent></v:textbox>'
            if lines else ""
        )
        vml_shapes.append(
            f'<{v_tag} id="VmlShape{i}"{arc_attr} '
            f'style="position:absolute;left:{vx};top:{vy};width:{vcx};height:{vcy};v-text-anchor:middle"'
            f'{filled_attr}{stroke_attr}>{stroke_el}{v_txbx}</{v_tag}>'
        )

    def add_arrow(x1: int, y1: int, x2: int, y2: int, lw: int = 15875) -> None:
        i = next_id()
        off_x, off_y = min(x1, x2), min(y1, y2)
        ext_x, ext_y = abs(x2 - x1), abs(y2 - y1)
        flip_h = ' flipH="1"' if x2 < x1 else ""
        flip_v = ' flipV="1"' if y2 < y1 else ""
        style_xml = (
            '<wps:style>'
            '<a:lnRef idx="1"><a:schemeClr val="tx1"/></a:lnRef>'
            '<a:fillRef idx="0"><a:schemeClr val="tx1"/></a:fillRef>'
            '<a:effectRef idx="0"><a:schemeClr val="tx1"/></a:effectRef>'
            '<a:fontRef idx="minor"><a:schemeClr val="tx1"/></a:fontRef>'
            '</wps:style>'
        )
        wpc_shapes.append(
            f'<wps:wsp><wps:cNvPr id="{i}" name="Arrow{i}"/><wps:cNvCnPr/>'
            f'<wps:spPr><a:xfrm{flip_h}{flip_v}><a:off x="{off_x}" y="{off_y}"/><a:ext cx="{ext_x}" cy="{ext_y}"/></a:xfrm>'
            f'<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
            f'<a:ln w="{lw}"><a:solidFill><a:srgbClr val="000000"/></a:solidFill><a:tailEnd type="triangle"/></a:ln>'
            f'</wps:spPr>{style_xml}<wps:bodyPr/></wps:wsp>'
        )
        sw_pt = round(lw / 12700, 2)
        vml_shapes.append(
            f'<v:line id="VmlArrow{i}" from="{x1 // 1000},{y1 // 1000}" to="{x2 // 1000},{y2 // 1000}" '
            f'strokecolor="#000000" strokeweight="{sw_pt}pt"><v:stroke endarrow="block"/></v:line>'
        )

    # Giai đoạn 1 container & blocks (y: 60..2340)
    add_box(60000, 60000, 5460000, 2280000, [], prst="roundRect", adj="7000", lw=22225)
    add_box(120000, 110000, 1580000, 400000,
            [("1. Quản lý & Lưu trữ", True, 20), ("(quản lý dữ liệu và nạp tăng dần)", True, 18)], lw=0, fill_hex="")
    add_box(1820000, 140000, 2500000, 490000,
            [("NGUỒN DỮ LIỆU H&M (CSV)", True, 19), ("31.788.324 giao dịch · 1,37M khách · 105K SP", False, 17)],
            prst="rect", lw=15875)
    add_box(220000, 820000, 2360000, 540000,
            [("Kiểm định & Cách ly", True, 19), ("SHA-256 · Schema 10 số · Quarantine", False, 17)],
            prst="roundRect", adj="12000", dashed=True, lw=15875)
    add_box(3000000, 820000, 2360000, 540000,
            [("Nạp tăng dần & Nhật ký OCC", True, 19), ("7 lô hằng ngày · _txn_log (v0→v9)", False, 17)],
            prst="roundRect", adj="12000", dashed=True, lw=15875)
    add_box(220000, 1580000, 2360000, 620000,
            [("Kho Parquet đa bố cục", True, 19), ("CSV · Parquet · Phân vùng tuần (106)", False, 17)],
            prst="roundRect", adj="10000", dashed=False, lw=15875)
    add_box(3000000, 1580000, 2360000, 620000,
            [("Tối ưu tra cứu & Truy vấn Q1–Q7", True, 19), ("Sắp xếp theo khách (0,18s) · xxhash64", False, 17)],
            prst="roundRect", adj="10000", dashed=True, lw=15875)
    add_arrow(2520000, 630000, 1400000, 820000)
    add_arrow(3600000, 630000, 4180000, 820000)
    add_arrow(1400000, 1360000, 1400000, 1580000)
    add_arrow(4180000, 1360000, 4180000, 1580000)
    add_arrow(2580000, 1890000, 3000000, 1890000)
    add_arrow(2790000, 2340000, 2790000, 2540000, lw=22225)

    # Giai đoạn 2 container & blocks (y: 2540..5260)
    add_box(60000, 2540000, 5460000, 2720000, [], prst="roundRect", adj="6000", lw=22225)
    add_box(120000, 2600000, 1600000, 440000,
            [("2. Mô hình hóa,", True, 20), ("Đánh giá & Triển khai", True, 20)], lw=0, fill_hex="")
    add_box(1800000, 2630000, 2860000, 500000,
            [("Chia cửa sổ & Cohort (27.375 khách)", True, 19), ("CV_2 · CV_1 · V (chọn) → T (khóa) · F", False, 17)],
            prst="rect", lw=15875)
    add_box(180000, 3370000, 1660000, 740000,
            [("Nhánh chính: ALS-WR", True, 19), ("Tín hiệu Time30 (h=30)", False, 17), ("rank=64, λ=0,2, α=10", False, 17)],
            prst="roundRect", adj="10000", dashed=True, lw=15875)
    add_box(1960000, 3370000, 1660000, 740000,
            [("Chiến lược Lai phân tầng", True, 19), ("Mua lại (4 tuần) → ALS Time30", False, 17), ("→ Phổ biến (1 tuần)", False, 17)],
            prst="roundRect", adj="10000", dashed=True, lw=15875)
    add_box(3740000, 3370000, 1660000, 740000,
            [("LightGBM độc lập", True, 19), ("0% ALS · 13 & 37 đặc trưng", False, 17), ("Co-oc · Repeat · GroupPop", False, 17)],
            prst="roundRect", adj="10000", dashed=True, lw=15875)
    add_box(180000, 4380000, 1660000, 760000,
            [("Kiểm định V/T & Lock", True, 19), ("MAP@12 · Recall@12", False, 17), ("Bootstrap 95% (300 lần)", False, 17)],
            prst="roundRect", adj="10000", dashed=False, lw=15875)
    add_box(1960000, 4380000, 1660000, 760000,
            [("Huấn luyện lại mô hình cuối", True, 19), ("Học 31,78M dòng đến 22/09", False, 17), ("Xuất vector tuần F", False, 17)],
            prst="roundRect", adj="10000", dashed=True, lw=15875)
    add_box(3740000, 4380000, 1660000, 760000,
            [("Ứng dụng Demo Streamlit", True, 19), ("Top-12 thẻ sản phẩm · Tra cứu", False, 17), ("Báo cáo & Trợ lý hỏi đáp", False, 17)],
            prst="roundRect", adj="10000", dashed=False, lw=15875)
    add_arrow(2400000, 3130000, 1010000, 3370000)
    add_arrow(2790000, 3130000, 2790000, 3370000)
    add_arrow(3800000, 3130000, 4570000, 3370000)
    add_arrow(1010000, 4110000, 1010000, 4380000)
    add_arrow(2790000, 4110000, 1450000, 4380000)
    add_arrow(4570000, 4110000, 1700000, 4380000)
    add_arrow(1840000, 4760000, 1960000, 4760000)
    add_arrow(3620000, 4760000, 3740000, 4760000)

    run_xml = (
        f'<w:r {ns}><mc:AlternateContent>'
        f'<mc:Choice Requires="wpc"><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{CX}" cy="{CY}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="9001" name="So_do_mo_hinh_tong_quat"/>'
        f'<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        f'<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas">'
        f'<wpc:wpc><wpc:bg><a:solidFill><a:prstClr val="white"/></a:solidFill></wpc:bg><wpc:whole/>'
        f'{"".join(wpc_shapes)}'
        f'</wpc:wpc></a:graphicData></a:graphic></wp:inline></w:drawing></mc:Choice>'
        f'<mc:Fallback><w:pict>'
        f'<v:group id="SoDoMoHinhTongQuat" style="width:{W_PT}pt;height:{H_PT}pt" '
        f'coordorigin="0,0" coordsize="{COORD_W},{COORD_H}">'
        f'{"".join(vml_shapes)}'
        f'</v:group></w:pict></mc:Fallback>'
        f'</mc:AlternateContent></w:r>'
    )
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_with_next = True
    p._p.append(parse_xml(run_xml))


def assign_sequential_citations(doc: Document) -> list[tuple[int, str]]:
    """Replace [[KEY]] tokens strictly in order of first appearance [1], [2], ..."""
    order: list[str] = []
    token_re = re.compile(r"\[\[([A-Z0-9_]+)\]\]")

    def replace_in_para(p) -> None:
        for r in p.runs:
            if "[[" not in (r.text or ""):
                continue

            def _sub(match):
                key = match.group(1)
                assert key in BIBLIOGRAPHY, f"Unknown reference key: {key}"
                if key not in order:
                    order.append(key)
                return f"[{order.index(key) + 1}]"

            r.text = token_re.sub(_sub, r.text)

    for p in doc.paragraphs:
        replace_in_para(p)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    replace_in_para(p)
    return [(i + 1, BIBLIOGRAPHY[k]) for i, k in enumerate(order)]


# ---------------------------------------------------------------------------
# Data-driven matplotlib figures (numbered 1.2 .. 1.9)
# ---------------------------------------------------------------------------


DEMO_DIR = ROOT / "anh_bao_cao_demo"


def add_figure(doc: Document, path: Path, num: int, title: str, width: float = 15.2) -> None:
    p = doc.add_paragraph()
    set_para_spacing(p, before=2, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    p.add_run().add_picture(str(path), width=Cm(width))
    add_seq_caption(doc, "Hình", 1, num, title)


def generate_extra_figures(fig_dir: Path, nb1_dir: Path, nb1b_dir: Path) -> dict[str, Path]:
    """Sơ đồ cơ chế/chu trình tự vẽ và biểu đồ quy mô từ số liệu đã lưu."""
    import matplotlib.dates as mdates
    from matplotlib.patches import FancyBboxPatch
    import datetime as dt
    fig_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}

    def box(ax, x, y, w, h, text, fc="#EFF6FF", ec="#1D4ED8", fs=9.0, bold=False):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=fc, ec=ec, lw=1.3))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", linespacing=1.35)

    def arrow(ax, x1, y1, x2, y2, label=None, lx=0.0, ly=0.0):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#334155", lw=1.4))
        if label:
            ax.text((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontsize=8.5, color="#334155", ha="center", va="center", fontweight="bold")

    # ---- cơ chế _txn_log ----
    fig, ax = plt.subplots(figsize=(11.2, 4.9))
    ax.set_xlim(0, 13.4); ax.set_ylim(0, 5.4); ax.axis("off")
    box(ax, 0.1, 3.9, 2.6, 1.0, "Lô CSV hằng ngày\n(transactions_YYYY-MM-DD)")
    box(ax, 3.2, 3.9, 2.4, 1.0, "Băm nội dung\n→ batch_id (SHA-256)")
    box(ax, 6.1, 3.9, 2.6, 1.0, "batch_id đã có\ntrong _txn_log?", fc="#FEF3C7", ec="#B45309", bold=True)
    box(ax, 9.3, 3.9, 3.9, 1.0, "Ghi tệp Parquet mới\n(crash ở bước này: bảng nguyên vẹn)")
    arrow(ax, 2.7, 4.4, 3.2, 4.4); arrow(ax, 5.6, 4.4, 6.1, 4.4); arrow(ax, 8.7, 4.4, 9.3, 4.4, "chưa", 0, 0.28)
    box(ax, 6.1, 2.2, 2.6, 1.0, "Bỏ qua lô trùng\n(skipped_duplicate, 0,02 s)", fc="#F1F5F9", ec="#64748B")
    arrow(ax, 7.4, 3.9, 7.4, 3.2, "đã có", 0.45, 0)
    box(ax, 9.3, 2.2, 3.9, 1.0, "Tạo 00000{v+1}.json bằng\nhard link nguyên tử (os.link)", fc="#DBEAFE")
    arrow(ax, 11.25, 3.9, 11.25, 3.2)
    box(ax, 8.2, 0.2, 2.5, 1.2, "Thành công:\ncommit phiên bản v + 1\n(thêm/gỡ tệp trong log)", fc="#DCFCE7", ec="#15803D")
    box(ax, 10.95, 0.2, 2.4, 1.2, "Tệp đã tồn tại → CommitConflict:\nđọc lại ảnh chụp mới\nvà thử lại", fc="#FEE2E2", ec="#B91C1C", fs=8.3)
    arrow(ax, 10.3, 2.2, 9.5, 1.4, "tạo được", -0.2, 0.0); arrow(ax, 12.2, 2.2, 12.2, 1.4, "tranh chấp v + 1", 0.0, 0.0)
    ax.text(0.1, 1.15, "Chế độ append: từ chối nếu ngày đã tồn tại.", fontsize=8.3, color="#475569", va="center")
    ax.text(0.1, 0.75, "Chế độ replace: gỡ tệp cũ, thêm tệp mới trong cùng một phiên bản.", fontsize=8.3, color="#475569", va="center")
    ax.text(0.1, 0.35, "Đọc bảng ở phiên bản v: phát lại các mục log 0…v.", fontsize=8.3, color="#475569", va="center")
    fig.tight_layout(pad=0.6)
    out["txn"] = fig_dir / "fig_txn.png"; fig.savefig(out["txn"], dpi=200, facecolor="white"); plt.close(fig)

    # ---- chiến lược Lai phân tầng ----
    fig, ax = plt.subplots(figsize=(11.2, 3.5))
    ax.set_xlim(0, 13.4); ax.set_ylim(0, 3.7); ax.axis("off")
    box(ax, 0.1, 1.2, 2.3, 1.5, "Khách u và\nlịch sử trước\nđầu tuần mục tiêu", fc="#F1F5F9", ec="#64748B", bold=True)
    box(ax, 3.0, 1.2, 2.5, 1.5, "Tầng 1: Mua lại\ngần đây (4 tuần)\nxếp theo ngày gần nhất\nvà tần suất", fc="#DBEAFE")
    box(ax, 6.1, 1.2, 2.5, 1.5, "Tầng 2: ALS Time30\ntích vô hướng vector ẩn\n(rank 64), bỏ món trùng", fc="#E0E7FF", ec="#4338CA")
    box(ax, 9.2, 1.2, 2.2, 1.5, "Tầng 3: Phổ biến\ntuần liền trước\n(dự phòng cold-start)", fc="#FEF3C7", ec="#B45309")
    box(ax, 11.9, 1.2, 1.4, 1.5, "Top-12\nkhông\ntrùng lặp", fc="#DCFCE7", ec="#15803D", bold=True)
    for x1, x2 in [(2.4, 3.0), (5.5, 6.1), (8.6, 9.2), (11.4, 11.9)]:
        arrow(ax, x1, 1.95, x2, 1.95)
    ax.text(5.8, 0.65, "Mỗi tầng chỉ bổ sung cho đến khi đủ K = 12 sản phẩm; khách chưa có nhân tố ALS chuyển thẳng xuống tầng 3.", fontsize=8.8, ha="center", color="#334155")
    ax.text(6.7, 3.3, "Chiến lược Lai phân tầng (Cascade Hybrid): MAP@12 = 0,02644 trên tuần T", fontsize=10, ha="center", fontweight="bold")
    fig.tight_layout(pad=0.6)
    out["cascade"] = fig_dir / "fig_cascade.png"; fig.savefig(out["cascade"], dpi=200, facecolor="white"); plt.close(fig)

    # ---- trục thời gian các cửa sổ ----
    D = dt.date
    wins = [("CV_2", D(2020, 8, 26), D(2020, 9, 1), "#64748B", False), ("CV_1", D(2020, 9, 2), D(2020, 9, 8), "#64748B", False),
            ("V = CV_0", D(2020, 9, 9), D(2020, 9, 15), "#2563EB", False), ("T (kiểm tra)", D(2020, 9, 16), D(2020, 9, 22), "#15803D", False),
            ("F (phục vụ)", D(2020, 9, 23), D(2020, 9, 29), "#B45309", True)]
    fig, ax = plt.subplots(figsize=(10.5, 3.7))
    left_edge = D(2020, 7, 20)
    for i, (name, a, b, col, hatch) in enumerate(wins):
        y = len(wins) - 1 - i
        hist_end = a - dt.timedelta(days=1)
        ax.barh(y, (hist_end - left_edge).days, left=mdates.date2num(left_edge), height=0.5, color="#E2E8F0", edgecolor="#CBD5E1")
        ax.barh(y, (b - a).days + 1, left=mdates.date2num(a), height=0.5, color=col, hatch="//" if hatch else None, edgecolor="white" if not hatch else "#78350F")
        ax.text(mdates.date2num(left_edge) + 1, y, "◄ lịch sử từ 20/09/2018 (cắt trước đầu tuần)", va="center", fontsize=8, color="#475569")
        ax.text(mdates.date2num(b) + 1.2, y, name + (" – chưa có nhãn" if hatch else ""), va="center", fontsize=8.8, fontweight="bold")
    ax.set_yticks([]); ax.set_ylim(-0.6, len(wins) - 0.3)
    ax.set_xlim(mdates.date2num(left_edge), mdates.date2num(D(2020, 10, 22)))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.set_xlabel("Ngày (2020); thanh màu = tuần được chấm hoặc dự đoán, thanh xám = dữ liệu được phép dùng để huấn luyện")
    ax.set_title("Các cửa sổ thời gian cuốn chiếu và quy tắc chống rò rỉ dữ liệu", fontsize=10.5, fontweight="bold")
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.tight_layout(pad=1.2)
    out["timeline"] = fig_dir / "fig_timeline.png"; fig.savefig(out["timeline"], dpi=200, facecolor="white"); plt.close(fig)

    # ---- quy mô truy vấn B ----
    sc = pd.read_csv(nb1_dir / "scale_benchmarks.csv")
    g = sc.groupby("customer_bucket_limit").agg(rows=("actual_rows", "first"), med=("seconds", "median")).reset_index().sort_values("rows")
    xs = (g["rows"] / 1e6).tolist(); ys = g["med"].tolist()
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    ax.plot(xs, ys, marker="o", color="#2563EB", lw=2)
    for k, (x, y) in enumerate(zip(xs, ys)):
        ax.annotate(f"{vi(y, 2)} s\n({vi(y / x, 2)} s/triệu dòng)", (x, y), textcoords="offset points", xytext=(50 if k == 0 else 0, -30 if k == 0 else 10), ha="center", fontsize=8.5)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xticks(xs); ax.set_xticklabels([vi(v, 2) for v in xs])
    ax.set_yticks(ys); ax.set_yticklabels([vi(v, 2) for v in ys])
    ax.set_xlabel("Số dòng giao dịch đọc (triệu, thang log)"); ax.set_ylabel("Thời gian trung vị (giây, thang log)")
    ax.set_title("Thời gian truy vấn B trên Parquet theo quy mô dữ liệu", fontsize=10.5, fontweight="bold")
    ax.grid(color="#E2E8F0", linewidth=0.7, which="both"); ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(min(ys) * 0.6, max(ys) * 2.2)
    fig.tight_layout(pad=1.2)
    out["scale"] = fig_dir / "fig_scale.png"; fig.savefig(out["scale"], dpi=200, facecolor="white"); plt.close(fig)

    import shutil
    out["incr"] = fig_dir / "fig_incr.png"
    shutil.copyfile(nb1b_dir / "incremental_vs_full.png", out["incr"])
    return out


def generate_figures(fig_dir: Path, nb1_dir: Path, nb1b_dir: Path, a5_dir: Path, lgbm_dir: Path) -> dict[str, Path]:
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
    })
    out: dict[str, Path] = {}

    # 1.2 Dataset statistics
    q7 = {r["activity_group"]: r["customers"] for r in json.loads((nb1_dir / "queries/Q7_customer_activity.json").read_text(encoding="utf-8"))}
    order_q7 = ["1", "2-5", "6-20", "21-100", "101+"]
    q7_vals = [q7[k] for k in order_q7]
    scopes_a5 = pd.read_csv(a5_dir / "data_scopes.csv").set_index("window")
    win_labels = ["CV_2\n(26/08–01/09)", "CV_1\n(02/09–08/09)", "V = CV_0\n(09/09–15/09)", "T (Test)\n(16/09–22/09)"]
    _ts = pd.read_csv(a5_dir / "training_scopes.csv").set_index("window")
    win_users = [int(_ts.loc[w, "evaluation_users"]) for w in ("CV_2", "CV_1", "V", "T")]
    win_pairs_m = [int(_ts.loc[w, "training_pairs"]) / 1e6 for w in ("CV_2", "CV_1", "V", "T")]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    bars1 = ax1.bar(order_q7, q7_vals, color=["#64748B", "#3B82F6", "#1D4ED8", "#2563EB", "#0F172A"], width=0.58)
    ax1.set_title("Phân bố 1.362.281 khách theo số lượt mua (Q7)", fontsize=10.5, fontweight="bold", pad=10)
    ax1.set_xlabel("Nhóm số lượt mua trên toàn kho dữ liệu")
    ax1.set_ylabel("Số lượng khách hàng")
    ax1.set_ylim(0, max(q7_vals) * 1.18)
    ax1.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax1.set_axisbelow(True)
    ax1.spines[["top", "right"]].set_visible(False)
    for b, v in zip(bars1, q7_vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + max(q7_vals) * 0.02, vi_int(v), ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    bars2 = ax2.bar(win_labels, win_users, color=["#64748B", "#64748B", "#2563EB", "#15803D"], width=0.52)
    ax2.set_title("Số khách cohort được chấm theo cửa sổ thời gian", fontsize=10.5, fontweight="bold", pad=10)
    ax2.set_ylabel("Số khách được chấm")
    ax2.set_ylim(0, max(win_users) * 1.24)
    ax2.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax2.set_axisbelow(True)
    ax2.spines[["top", "right"]].set_visible(False)
    for b, v, pm in zip(bars2, win_users, win_pairs_m):
        ax2.text(b.get_x() + b.get_width() / 2, v + 30, f"{vi_int(v)} khách\n({vi(pm, 2)}M cặp)", ha="center", va="bottom", fontsize=8)
    fig.tight_layout(pad=1.6)
    p = fig_dir / "fig_1_2.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.2"] = p

    # 1.3 Storage & lookup performance
    nb1_bench = pd.read_csv(nb1_dir / "query_benchmark_medians.csv")
    nb1b_bench = pd.read_csv(nb1b_dir / "layout_benchmark_medians.csv")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    queries = ["A", "B", "C"]
    q_names = ["A · Một tuần", "B · Toàn bảng", "C · Có join"]
    x = np.arange(len(queries))
    w = 0.27
    for idx, (fmt, label, col) in enumerate([
        ("csv", "CSV (3.837,7 MB)", "#94A3B8"),
        ("parquet", "Parquet (762,3 MB)", "#2563EB"),
        ("parquet_week", "Parquet tuần (730,3 MB)", "#0F766E"),
    ]):
        vals = [float(nb1_bench[(nb1_bench.query_id == q) & (nb1_bench.format == fmt)].iloc[0]["median_seconds"]) for q in queries]
        bars = ax1.bar(x + (idx - 1) * w, vals, width=w * 0.92, label=label, color=col)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.65, vi(v, 2) + "s", ha="center", va="bottom", fontsize=7.0)
    ax1.set_xticks(x)
    ax1.set_xticklabels(q_names)
    ax1.set_ylabel("Thời gian trung vị (giây)")
    ax1.set_ylim(0, 47)
    ax1.set_title("Hiệu năng truy vấn A/B/C theo bố cục lưu trữ", fontsize=10.5, fontweight="bold", pad=10)
    ax1.legend(frameon=True, facecolor="white", edgecolor="#E2E8F0", fontsize=7.6, loc="upper left", ncol=2)
    ax1.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax1.set_axisbelow(True)
    ax1.spines[["top", "right"]].set_visible(False)

    lk = nb1b_bench[nb1b_bench.workload == "lookup"].set_index("layout")
    lk_keys = ["parquet_week", "parquet", "customer_sorted"]
    lk_labels = ["Parquet phân vùng\ntuần (31,6M dòng)", "Parquet không\nphân vùng (31,8M dòng)", "Sắp xếp theo\nkhách hàng (14.456 dòng)"]
    lk_vals = [float(lk.loc[k, "median_seconds"]) for k in lk_keys]
    bars2 = ax2.barh(lk_labels, lk_vals, color=["#64748B", "#94A3B8", "#15803D"], height=0.52)
    ax2.invert_yaxis()
    ax2.set_title("Tra cứu lịch sử 1 khách trên 60 lượt đo", fontsize=10.5, fontweight="bold", pad=10)
    ax2.set_xlabel("Thời gian trung vị (giây)")
    ax2.set_xlim(0, max(lk_vals) * 1.28)
    ax2.grid(axis="x", color="#E2E8F0", linewidth=0.7)
    ax2.set_axisbelow(True)
    ax2.spines[["top", "right"]].set_visible(False)
    for b, v in zip(bars2, lk_vals):
        ax2.text(v + 0.05, b.get_y() + b.get_height() / 2, vi(v, 2) + " s", va="center", fontsize=8.5, fontweight="bold")
    fig.tight_layout(pad=1.6)
    p = fig_dir / "fig_1_3.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.3"] = p

    # 1.4 Signal screening + A5 tuning
    val_trials = pd.read_csv(a5_dir / "validation_summary.csv")
    sig_rows = load_signal_ablation()["ordered"]
    sig_names = [r["label"] for r in sig_rows]
    sig_cv2 = [r["cv2"] for r in sig_rows]
    sig_cv1 = [r["cv1"] for r in sig_rows]
    sig_cv0 = [r["cv0"] for r in sig_rows]
    sig_mean = [r["mean_map"] for r in sig_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    xs = np.arange(len(sig_names))
    ws = 0.24
    ax1.bar(xs - ws, sig_cv2, width=ws, label="CV_2", color="#94A3B8")
    ax1.bar(xs, sig_cv1, width=ws, label="CV_1", color="#3B82F6")
    ax1.bar(xs + ws, sig_cv0, width=ws, label="CV_0 (V)", color="#1D4ED8")
    ax1.plot(xs, sig_mean, color="#DC2626", marker="o", linewidth=1.8, label="Trung bình 3 tuần", zorder=5)
    for xi, mv in zip(xs, sig_mean):
        ax1.text(xi, mv + 0.00065, vi(mv, 5), ha="center", va="bottom", fontsize=7.4, color="#991B1B",
                 fontweight="bold", bbox=dict(facecolor="white", alpha=0.88, edgecolor="none", pad=0.8), zorder=6)
    ax1.set_xticks(xs)
    ax1.set_xticklabels(sig_names)
    ax1.set_ylabel("MAP@12")
    ax1.set_ylim(0, 0.0195)
    ax1.set_title("Khảo sát 5 tín hiệu tương tác (CV_2, CV_1, V)", fontsize=10, fontweight="bold", pad=10)
    ax1.legend(frameon=False, fontsize=7.8, loc="upper left")
    ax1.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax1.set_axisbelow(True)
    ax1.spines[["top", "right"]].set_visible(False)

    xt = np.arange(len(val_trials))
    wt = 0.34
    _vlab = {"B0": "Ban đầu\n(rank 32)", "A4_CTRL": "Được chọn\n(rank 64)", "T3_a40_reg0p4": "α = 40\nλ = 0,4", "T1_iter12": "12 vòng\nlặp"}
    t_labels = [_vlab.get(r.variant, r.variant) for r in val_trials.itertuples()]
    als_m = val_trials.als_mean_map_at_12.tolist()
    hyb_m = val_trials.hybrid_mean_map_at_12.tolist()
    b_a = ax2.bar(xt - wt / 2, als_m, width=wt, label="ALS đơn lẻ (TB CV)", color="#2563EB")
    b_h = ax2.bar(xt + wt / 2, hyb_m, width=wt, label="Lai Cascade (TB CV)", color="#0F766E")
    for b, v in zip(b_a, als_m):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.0005, vi(v, 5), ha="center", va="bottom", fontsize=7.2)
    for b, v in zip(b_h, hyb_m):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.0005, vi(v, 5), ha="center", va="bottom", fontsize=7.2)
    ax2.set_xticks(xt)
    ax2.set_xticklabels(t_labels, fontsize=9)
    ax2.set_ylabel("MAP@12 trung bình (CV_2, CV_1, V)")
    ax2.set_ylim(0, 0.0305)
    ax2.set_title("Sàng lọc cấu hình ALS trên ba tuần CV", fontsize=10, fontweight="bold", pad=10)
    ax2.legend(frameon=False, fontsize=8, loc="upper right")
    ax2.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax2.set_axisbelow(True)
    ax2.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(pad=1.6)
    p = fig_dir / "fig_1_4.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.4"] = p

    # 1.5 Final 6-method T comparison
    comp = pd.read_csv(lgbm_dir / "final_method_comparison.csv")
    comp_t = comp[comp.window == "T"].set_index("method")
    order_m = [
        ("popularity", "Phổ biến", "#94A3B8"),
        ("recent_repeat_popularity", "Mua lại + phổ biến", "#64748B"),
        ("nb2_als_time30", "ALS Time30", "#3B82F6"),
        ("nb2_cascade_hybrid", "Lai phân tầng (Cascade Hybrid)", "#1D4ED8"),
        ("lgbm_standalone_sources", "LightGBM 13 đặc trưng", "#F59E0B"),
        ("lgbm_standalone_full", "LightGBM 37 đặc trưng", "#D97706"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0), sharey=True)
    lbls = [l for _, l, _ in order_m]
    cols = [c for _, _, c in order_m]
    for ax, met, ttl in zip(axes, ["map_at_12", "recall_at_12"], ["MAP@12 (Tuần kiểm tra T)", "Recall@12 (Tuần kiểm tra T)"]):
        vals = [float(comp_t.loc[m, met]) for m, _, _ in order_m]
        bars = ax.barh(lbls, vals, color=cols, height=0.6)
        ax.invert_yaxis()
        ax.set_title(ttl, fontsize=10.5, fontweight="bold", pad=10)
        ax.set_xlim(0, max(vals) * 1.24)
        ax.grid(axis="x", color="#E2E8F0", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
        for b, v in zip(bars, vals):
            ax.text(v + max(vals) * 0.02, b.get_y() + b.get_height() / 2, vi(v, 5), va="center", fontsize=8.2, fontweight="bold")
    axes[1].tick_params(labelleft=False)
    fig.tight_layout(pad=1.6)
    p = fig_dir / "fig_1_5.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.5"] = p

    # 1.6 Warm vs Cold breakdown on T
    a5_res = pd.read_csv(a5_dir / "results_summary.csv")
    lg_res = pd.read_csv(lgbm_dir / "results_summary.csv")
    warm_vals = [
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "popularity") & (a5_res.cohort == "warm_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "recent_repeat_popularity") & (a5_res.cohort == "warm_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "als_a4_ctrl_r64_i5_reg0p2_a10") & (a5_res.cohort == "warm_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "hybrid_a4_ctrl_r64_i5_reg0p2_a10") & (a5_res.cohort == "warm_history")].iloc[0]["map_at_12"]),
        float(lg_res[(lg_res.window == "T") & (lg_res.method == "lgbm_standalone_sources") & (lg_res.cohort == "has_history")].iloc[0]["map_at_12"]),
        float(lg_res[(lg_res.window == "T") & (lg_res.method == "lgbm_standalone_full") & (lg_res.cohort == "has_history")].iloc[0]["map_at_12"]),
    ]
    cold_vals = [
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "popularity") & (a5_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "recent_repeat_popularity") & (a5_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "als_a4_ctrl_r64_i5_reg0p2_a10") & (a5_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
        float(a5_res[(a5_res.window == "T") & (a5_res.method == "hybrid_a4_ctrl_r64_i5_reg0p2_a10") & (a5_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
        float(lg_res[(lg_res.window == "T") & (lg_res.method == "lgbm_standalone_sources") & (lg_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
        float(lg_res[(lg_res.window == "T") & (lg_res.method == "lgbm_standalone_full") & (lg_res.cohort == "cold_history")].iloc[0]["map_at_12"]),
    ]
    short_lbls = ["Phổ biến", "Mua lại+PB", "ALS Time30", "Lai phân tầng", "LGBM 13", "LGBM 37"]
    xc = np.arange(len(short_lbls))
    wc = 0.36
    fig, ax = plt.subplots(figsize=(9.5, 3.8))
    bw = ax.bar(xc - wc / 2, warm_vals, width=wc, label="Có lịch sử trước mốc (1.301 khách · 92,8%)", color="#1D4ED8")
    bc = ax.bar(xc + wc / 2, cold_vals, width=wc, label="Chưa có lịch sử / Cold-start (101 khách · 7,2%)", color="#DC2626")
    for b, v in zip(bw, warm_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0005, vi(v, 5), ha="center", va="bottom", fontsize=7.6, fontweight="bold")
    for b, v in zip(bc, cold_vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0005, vi(v, 5), ha="center", va="bottom", fontsize=7.6)
    ax.set_xticks(xc)
    ax.set_xticklabels(short_lbls)
    ax.set_ylabel("MAP@12 trên tuần T")
    ax.set_ylim(0, 0.034)
    ax.set_title("Chênh lệch MAP@12 giữa nhóm có lịch sử và nhóm Cold-start trên tuần T", fontsize=10.5, fontweight="bold", pad=10)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(pad=1.4)
    p = fig_dir / "fig_1_6.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.6"] = p

    # 1.7 Hit rate & Feature importance
    a5_pum = pd.read_csv(a5_dir / "per_user_metrics.csv")
    lg_pum = pd.read_csv(lgbm_dir / "per_user_metrics.csv")
    hit_rates = [
        ("Phổ biến", float((a5_pum[(a5_pum.window == "T") & (a5_pum.method == "popularity")].ap_at_12 > 0).mean() * 100), "#94A3B8"),
        ("ALS Time30", float((a5_pum[(a5_pum.window == "T") & (a5_pum.method == "als_a4_ctrl_r64_i5_reg0p2_a10")].ap_at_12 > 0).mean() * 100), "#3B82F6"),
        ("Mua lại + PB", float((a5_pum[(a5_pum.window == "T") & (a5_pum.method == "recent_repeat_popularity")].ap_at_12 > 0).mean() * 100), "#64748B"),
        ("LightGBM 13", float((lg_pum[(lg_pum.window == "T") & (lg_pum.method == "lgbm_standalone_sources")].ap_at_12 > 0).mean() * 100), "#F59E0B"),
        ("Lai phân tầng", float((a5_pum[(a5_pum.window == "T") & (a5_pum.method == "hybrid_a4_ctrl_r64_i5_reg0p2_a10")].ap_at_12 > 0).mean() * 100), "#1D4ED8"),
        ("LightGBM 37", float((lg_pum[(lg_pum.window == "T") & (lg_pum.method == "lgbm_standalone_full")].ap_at_12 > 0).mean() * 100), "#D97706"),
    ]
    fi = pd.read_csv(lgbm_dir / "feature_importance.csv")
    fi_top = fi[(fi.phase == "test_refit") & (fi.trial_id == "LGBM_FULL")].sort_values("gain", ascending=False).head(12)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.3))
    bh = ax1.bar([h[0] for h in hit_rates], [h[1] for h in hit_rates], color=[h[2] for h in hit_rates], width=0.55)
    ax1.set_title("Tỷ lệ khách có ≥1 gợi ý đúng trong Top-12 (tuần T)", fontsize=10, fontweight="bold", pad=10)
    ax1.set_ylabel("Tỷ lệ khách trúng (% trong 1.402 khách)")
    ax1.set_ylim(0, 14.5)
    ax1.tick_params(axis="x", rotation=18)
    ax1.grid(axis="y", color="#E2E8F0", linewidth=0.7)
    ax1.set_axisbelow(True)
    ax1.spines[["top", "right"]].set_visible(False)
    for b, h in zip(bh, hit_rates):
        ax1.text(b.get_x() + b.get_width() / 2, h[1] + 0.25, vi(h[1], 2) + "%", ha="center", va="bottom", fontsize=8, fontweight="bold")

    bf = ax2.barh(fi_top.feature.tolist(), fi_top.gain.tolist(), color="#0F766E", height=0.62)
    ax2.invert_yaxis()
    ax2.set_title("Top 12 đặc trưng Gain cao nhất của LightGBM 37", fontsize=10, fontweight="bold", pad=10)
    ax2.set_xlabel("Tổng Gain (giai đoạn test_refit)")
    ax2.set_xlim(0, fi_top.gain.max() * 1.22)
    ax2.grid(axis="x", color="#E2E8F0", linewidth=0.7)
    ax2.set_axisbelow(True)
    ax2.spines[["top", "right", "left"]].set_visible(False)
    ax2.tick_params(axis="y", length=0, labelsize=8.2)
    for b, v in zip(bf, fi_top.gain.tolist()):
        ax2.text(v + 35, b.get_y() + b.get_height() / 2, vi_int(v), va="center", fontsize=7.8)
    fig.tight_layout(pad=1.6)
    p = fig_dir / "fig_1_7.png"
    fig.savefig(p, dpi=220, facecolor="white")
    plt.close(fig)
    out["1.7"] = p

    # 1.8 & 1.9 Case cards
    def render_case_pair(cases, out_path, is_hit: bool) -> None:
        fig, axes = plt.subplots(1, 2, figsize=(11.4, 3.6), gridspec_kw={"wspace": 0.08})
        border_c = "#16A34A" if is_hit else "#DC2626"
        bg_c = "#F0FDF4" if is_hit else "#FEF2F2"
        title_c = "#15803D" if is_hit else "#B91C1C"
        badge = "✓ ĐÚNG - Kết quả đối soát tuần T" if is_hit else "✕ CHƯA TRÚNG - Kết quả đối soát tuần T"
        for ax, c in zip(axes, cases):
            ax.set_xlim(-0.3, 10.3)
            ax.set_ylim(0.0, 10.2)
            ax.axis("off")
            rect = patches.FancyBboxPatch((0.05, 0.35), 9.9, 9.4, boxstyle="round,pad=0.22",
                                          linewidth=1.5, edgecolor=border_c, facecolor=bg_c)
            ax.add_patch(rect)
            ax.text(0.32, 9.25, badge, fontsize=9.4, fontweight="bold", color=title_c, va="top")
            ax.text(0.32, 8.32, f"Khách hàng: {c['cid']}   |   {c['hist_summary']}", fontsize=7.4, color="#1E293B", va="top")
            ax.plot([0.32, 9.68], [7.72, 7.72], color="#CBD5E1", linewidth=0.8)
            ax.text(0.32, 7.35, "Top gợi ý mô hình (Lai phân tầng / ALS Time30):", fontsize=7.8, fontweight="bold", color="#0F172A", va="top")
            y = 6.55
            for line in c["preds"]:
                ax.text(0.42, y, line, fontsize=6.95, color="#334155", va="top")
                y -= 0.78
            ax.plot([0.32, 9.68], [3.38, 3.38], color="#CBD5E1", linewidth=0.8)
            ax.text(0.32, 3.00, f"Thực tế mua tuần T:\n{c['actual']}", fontsize=7.3, fontweight="bold", color="#0F172A", va="top")
            ax.text(0.32, 1.32, c["metric_note"], fontsize=7.35, fontweight="bold", color=title_c, va="top")
        fig.subplots_adjust(left=0.01, right=0.99, top=0.97, bottom=0.03)
        fig.savefig(out_path, dpi=220, facecolor="white")
        plt.close(fig)

    hit_cases = [
        {
            "cid": "07a12cdfa7e6…",
            "hist_summary": "89 lượt mua · gần nhất 15/09/2020",
            "preds": [
                "#1  0894956001 · Paros Cropped Bra Tank [recent_repeat]  ✓ TRÚNG",
                "#2  0924243001 · Ohlsson (Garment Upper body) [recent_repeat]  ✓ TRÚNG",
                "#3  0923758001 · Vanessa [als]",
                "#4  0894956006 · Paros Cropped Bra Tank (biến thể màu) [als]",
            ],
            "actual": "0894956001 và 0924243001 (trúng đủ 2/2)",
            "metric_note": "Kết quả: Lai phân tầng AP@12 = 1,0000 | ALS Time30 AP@12 = 1,0000",
        },
        {
            "cid": "e1cb9ae08a5b…",
            "hist_summary": "2 lượt mua · gần nhất 13/01/2019",
            "preds": [
                "#1  0898596007 · Skinny Ankle RW Brooklyn [als]  ✓ TRÚNG (MỚI)",
                "#2  0399256001 · Skinny Ankle R.W Brooklyn [als]",
                "#3  0610776068 · Tilly (1) [als]",
                "#4  0636323001 · Skinny H.W Ankle Queens [als]",
            ],
            "actual": "0898596007 Skinny Ankle RW Brooklyn (chưa từng mua)",
            "metric_note": "Mua lại+PB AP@12 = 0,0000 | ALS Time30 & Lai phân tầng AP@12 = 1,0000",
        },
    ]
    miss_cases = [
        {
            "cid": "0196eed0284a…",
            "hist_summary": "0 lượt mua trước 16/09 (Cold-start)",
            "preds": [
                "#1  0909370001 · FF PI Haley dress [popularity_fill]",
                "#2  0865799006 · Pink HW barrel [popularity_fill]",
                "#3  0918522001 · Jackie cable vest [popularity_fill]",
                "#4  0924243001 · Ohlsson [popularity_fill]",
            ],
            "actual": "0572998001 (Mom Fit Dnm) & 0926500001 (Midwash Denim)",
            "metric_note": "AP@12 = 0,0000 — Chưa có lịch sử nên chỉ dùng Phổ biến chung",
        },
        {
            "cid": "0050daf92485…",
            "hist_summary": "19 lượt mua · gần nhất 09/08/2020 (>5 tuần)",
            "preds": [
                "#1  0559616013 · Timeless Push Triangle (Swimwear) [als]",
                "#2  0879944002 · Timeless MR Tie Tanga (Swimwear) [als]",
                "#3  0806225002 · All That Jazz Push Up Bra [als]",
                "#4  0730683050 · HAVANA HW tights [als]",
            ],
            "actual": "0762846026 · Lucy blouse (Garment Upper body)",
            "metric_note": "AP@12 = 0,0000 — Lệch nhu cầu chuyển mùa & quá 4 tuần repeat",
        },
    ]
    p8 = fig_dir / "fig_1_8.png"
    p9 = fig_dir / "fig_1_9.png"
    render_case_pair(hit_cases, p8, is_hit=True)
    render_case_pair(miss_cases, p9, is_hit=False)
    out["1.8"] = p8
    out["1.9"] = p9
    return out


# ---------------------------------------------------------------------------
# Report builder following MauBaocaoBigData.docx skeleton + PDF writing style
# ---------------------------------------------------------------------------


def build_report(output_path: Path, demo_fig_path: Path | None = None) -> None:
    nb1, nb1_dir, c_nb1 = load_ready("hm_nb1")
    nb1b, nb1b_dir, c_nb1b = load_ready("hm_nb1b")
    a5, a5_dir, c_a5 = load_ready("hm_nb2")
    lgbm, lgbm_dir, c_lgbm = load_ready("hm_lgbm_standalone")
    final, _, c_final = load_ready("hm_serving")

    overview = json.loads((nb1_dir / "overview_metrics.json").read_text(encoding="utf-8"))
    nb1b_sum = json.loads((nb1b_dir / "summary.json").read_text(encoding="utf-8"))
    comp = pd.read_csv(lgbm_dir / "final_method_comparison.csv").set_index(["window", "method"])
    a5_boot = pd.read_csv(a5_dir / "paired_bootstrap.csv").set_index(["window", "left", "right", "metric"])
    lg_boot = pd.read_csv(lgbm_dir / "paired_bootstrap.csv").set_index(["window", "contrast", "metric"])

    omaths = extract_source_omaths()
    with zipfile.ZipFile(SOURCE_DOCX) as z:
        logo_bytes = z.read("word/media/image1.png")

    total_checks = c_nb1 + c_nb1b + c_a5 + c_lgbm + c_final
    map_als_t = float(comp.loc[("T", "nb2_als_time30"), "map_at_12"])
    rec_als_t = float(comp.loc[("T", "nb2_als_time30"), "recall_at_12"])
    map_hyb_t = float(comp.loc[("T", "nb2_cascade_hybrid"), "map_at_12"])
    rec_hyb_t = float(comp.loc[("T", "nb2_cascade_hybrid"), "recall_at_12"])
    map_rep_t = float(comp.loc[("T", "recent_repeat_popularity"), "map_at_12"])
    map_pop_t = float(comp.loc[("T", "popularity"), "map_at_12"])
    map_lgbm_t = float(comp.loc[("T", "lgbm_standalone_full"), "map_at_12"])
    rec_lgbm_t = float(comp.loc[("T", "lgbm_standalone_full"), "recall_at_12"])
    map_lgbm13_t = float(comp.loc[("T", "lgbm_standalone_sources"), "map_at_12"])

    with tempfile.TemporaryDirectory() as tmp:
        figs = generate_figures(Path(tmp) / "figs", nb1_dir, nb1b_dir, a5_dir, lgbm_dir)
        figs.update({"x_" + k: v for k, v in generate_extra_figures(Path(tmp) / "figs_x", nb1_dir, nb1b_dir).items()})
        _il = pd.read_csv(nb1b_dir / "ingest_log.csv")
        figs["x_txn"] = pf.txn_diagram(Path(tmp) / "pf_txn.png", float(_il[_il.action == "skipped_duplicate"].seconds.iloc[0]))
        figs["x_timeline"] = pf.timeline_figure(Path(tmp) / "pf_time.png")
        figs["x_cascade"] = pf.cascade_figure(Path(tmp) / "pf_casc.png")
        figs["1.4"] = pf.tuning_figure(Path(tmp) / "pf_tune.png")
        _cases = pf.case_data(["07a12cdfa7e6", "e1cb9ae08a5b", "0196eed0284a", "0050daf92485"])
        figs["1.8"] = pf.case_figure(Path(tmp) / "pf_hit.png", _cases[:2], True)
        figs["1.9"] = pf.case_figure(Path(tmp) / "pf_miss.png", _cases[2:], False)
        _vs = pd.read_csv(a5_dir / "validation_summary.csv").set_index("variant")
        _sel = _vs[_vs.selected_primary].index[0]
        assert _vs.loc[_sel, "als_mean_map_at_12"] == _vs.als_mean_map_at_12.max() and _vs.loc[_sel, "hybrid_mean_map_at_12"] == _vs.hybrid_mean_map_at_12.max()

        doc = Document()
        settings_el = doc.settings.element
        if settings_el.find(qn("w:updateFields")) is None:
            settings_el.append(parse_xml(f'<w:updateFields {nsdecls("w")} w:val="true"/>'))

        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(13)
        normal.font.color.rgb = RGBColor(0, 0, 0)
        for style_id, size_pt, bld, itl in [
            ("Heading 1", 16, True, False),
            ("Heading 2", 14, True, False),
            ("Heading 3", 13, True, True),
            ("Caption", 12.5, False, True),
        ]:
            st_obj = doc.styles[style_id]
            st_obj.font.name = "Times New Roman"
            st_obj.font.size = Pt(size_pt)
            st_obj.font.bold = bld
            st_obj.font.italic = itl
            st_obj.font.color.rgb = RGBColor(0, 0, 0)
            rpr = st_obj._element.get_or_add_rPr()
            rpr.insert(0, parse_xml(f'<w:rFonts {nsdecls("w")} w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>'))

        def configure_sec(sec, pg_fmt: str | None = None, start_num: int | None = None) -> None:
            sec.page_width = Cm(PAGE_W_CM)
            sec.page_height = Cm(PAGE_H_CM)
            sec.top_margin = Cm(MARGIN_T_CM)
            sec.bottom_margin = Cm(MARGIN_B_CM)
            sec.left_margin = Cm(MARGIN_L_CM)
            sec.right_margin = Cm(MARGIN_R_CM)
            sec.header_distance = Cm(1.3)
            sec.footer_distance = Cm(1.2)
            sec.header.is_linked_to_previous = False
            sec.footer.is_linked_to_previous = False
            if pg_fmt is not None:
                sectPr = sec._sectPr
                pg = sectPr.find(qn("w:pgNumType"))
                if pg is not None:
                    sectPr.remove(pg)
                start_attr = f' w:start="{start_num}"' if start_num is not None else ""
                sectPr.append(parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="{pg_fmt}"{start_attr}/>'))
                hp = sec.header.paragraphs[0]
                set_para_spacing(hp, before=0, after=0, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
                append_field(hp, "PAGE", placeholder="i" if pg_fmt == "lowerRoman" else "1", font_size=11.0)

        # ==================== SECTION 0: COVER PAGES ====================
        configure_sec(doc.sections[0])

        def render_cover(is_second: bool = False) -> None:
            if is_second:
                doc.add_page_break()
            for txt, sz, bld, sp_after in [
                ("TRƯỜNG ĐẠI HỌC CÔNG NGHIỆP TP HỒ CHÍ MINH", 15, True, 3),
                ("KHOA CÔNG NGHỆ THÔNG TIN", 15, True, 18),
            ]:
                p = doc.add_paragraph()
                set_para_spacing(p, before=0, after=sp_after, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
                set_run_font(p.add_run(txt), size=sz, bold=bld)

            p_logo = doc.add_paragraph()
            set_para_spacing(p_logo, before=6, after=22, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER)
            p_logo.add_run().add_picture(io.BytesIO(logo_bytes), width=Cm(6.6))

            for txt, sz, bld, itl, sp_before, sp_after in [
                ("ĐỒ ÁN CUỐI KÌ", 18, True, False, 10, 4),
                ("GIỚI THIỆU VỀ DỮ LIỆU LỚN", 16, True, False, 0, 14),
                ("ĐỀ TÀI 16: QUẢN LÝ GIAO DỊCH THƯƠNG MẠI ĐIỆN TỬ LỚN", 14.5, True, False, 0, 4),
                ("(Dữ liệu H&M Personalized Fashion Recommendations – Apache Spark / PySpark)", 13, False, True, 0, 34),
            ]:
                p = doc.add_paragraph()
                set_para_spacing(p, before=sp_before, after=sp_after, line=1.25, align=WD_ALIGN_PARAGRAPH.CENTER)
                set_run_font(p.add_run(txt), size=sz, bold=bld, italic=itl)

            info_tbl = doc.add_table(rows=5, cols=2)
            info_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            info_tbl.autofit = False
            info_rows = [
                ("Người thực hiện:", "...................................... – ................"),
                ("", "...................................... – ................"),
                ("Lớp :", "......................................"),
                ("Khoá :", "......................................"),
                ("Người hướng dẫn:", "TS. BÙI THANH HÙNG"),
            ]
            for row, (left_lbl, right_val) in zip(info_tbl.rows, info_rows):
                prevent_row_split(row)
                c0, c1 = row.cells
                c0.width, c1.width = Cm(6.5), Cm(8.5)
                for cell in (c0, c1):
                    tcPr = cell._tc.get_or_add_tcPr()
                    tcPr.append(parse_xml(
                        f'<w:tcBorders {nsdecls("w")}>'
                        f'<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/>'
                        f'</w:tcBorders>'
                    ))
                    set_cell_margins(cell, top=35, bottom=35, left=40, right=40)
                p0 = c0.paragraphs[0]
                set_para_spacing(p0, before=0, after=0, line=1.2, align=WD_ALIGN_PARAGRAPH.RIGHT)
                set_run_font(p0.add_run(left_lbl), size=13.5, italic=bool(left_lbl))
                p1 = c1.paragraphs[0]
                set_para_spacing(p1, before=0, after=0, line=1.2, align=WD_ALIGN_PARAGRAPH.LEFT)
                set_run_font(p1.add_run(right_val), size=13.5, bold=True)

            p_bot = doc.add_paragraph()
            set_para_spacing(p_bot, before=42, after=0, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
            set_run_font(p_bot.add_run("THÀNH PHỐ HỒ CHÍ MINH, NĂM 2026"), size=13.5, bold=True)

        render_cover(is_second=False)
        render_cover(is_second=True)

        # ==================== SECTION 1: FRONT MATTER (ROMAN i, ii, iii, iv) ====================
        sec_roman = doc.add_section(WD_SECTION.NEW_PAGE)
        configure_sec(sec_roman, pg_fmt="lowerRoman", start_num=1)

        add_chapter_heading(doc, "LỜI CẢM ƠN", page_break=False, in_toc=True)
        add_body_p(
            doc,
            "Nhóm chúng tôi xin gửi lời cảm ơn chân thành đến TS. Bùi Thanh Hùng và Khoa Công nghệ Thông tin, "
            "Trường Đại học Công nghiệp TP. Hồ Chí Minh vì sự giảng dạy tận tâm và những định hướng chuyên môn quý báu trong suốt học phần Giới thiệu về Dữ liệu lớn. "
            "Các kiến thức về tính toán phân tán, tổ chức lưu trữ dữ liệu lớn, quản trị giao dịch và hệ gợi ý trong học phần là cơ sở để nhóm thực hiện đồ án này.",
        )
        add_body_p(
            doc,
            "Nhóm cũng xin trân trọng cảm ơn H&M Group và cộng đồng Kaggle đã cung cấp bộ dữ liệu giao dịch thương mại điện tử quy mô lớn phục vụ nghiên cứu, thử nghiệm và kiểm chứng.",
        )

        # Lời cam đoan
        p_cd1 = doc.add_paragraph()
        set_para_spacing(p_cd1, before=0, after=4, line=1.25, align=WD_ALIGN_PARAGRAPH.CENTER, page_break_before=True, keep_next=True)
        set_run_font(p_cd1.add_run("ĐỒ ÁN ĐƯỢC HOÀN THÀNH"), size=15.0, bold=True)
        p_cd2 = doc.add_paragraph()
        set_para_spacing(p_cd2, before=0, after=14, line=1.25, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        set_run_font(p_cd2.add_run("TẠI TRƯỜNG ĐẠI HỌC CÔNG NGHIỆP TP HỒ CHÍ MINH"), size=15.0, bold=True)

        add_body_p(
            doc,
            "Chúng tôi xin cam đoan đây là sản phẩm đồ án của riêng chúng tôi và được sự hướng dẫn của TS. Bùi Thanh Hùng. "
            "Các nội dung nghiên cứu, kết quả trong đề tài này do nhóm thực hiện và chưa được công bố dưới bất kỳ hình thức nào trước đây. "
            "Những số liệu trong các bảng biểu phục vụ cho việc phân tích, nhận xét, đánh giá do nhóm thực nghiệm và trích xuất từ dữ liệu nguồn, có ghi rõ trong phần tài liệu tham khảo.",
        )
        add_body_p(
            doc,
            "Ngoài ra, trong đồ án còn sử dụng một số nhận xét, đánh giá cũng như cơ sở phương pháp của các tác giả khác đều có trích dẫn và chú thích nguồn gốc đầy đủ.",
        )
        add_mixed_p(doc, [
            ("Nếu phát hiện có bất kỳ sự gian lận nào tôi xin hoàn toàn chịu trách nhiệm về nội dung đồ án của mình. ", True, False),
            ("Trường Đại học Công nghiệp TP Hồ Chí Minh không liên quan đến những vi phạm tác quyền, bản quyền do tôi gây ra trong quá trình thực hiện (nếu có).", False, False),
        ])
        for txt, itl, sp_b, sp_a in [
            ("TP. Hồ Chí Minh, ngày ..... tháng ..... năm 2026", True, 16, 4),
            ("Tác giả", True, 0, 2),
            ("(ký tên và ghi rõ họ tên)", True, 0, 28),
            ("................................................", False, 0, 14),
            ("................................................", False, 0, 0),
        ]:
            p = doc.add_paragraph()
            set_para_spacing(p, before=sp_b, after=sp_a, line=1.2, align=WD_ALIGN_PARAGRAPH.RIGHT)
            p.paragraph_format.right_indent = Cm(0.8)
            set_run_font(p.add_run(txt), size=13.0, italic=itl)

        # Phần đánh giá của giảng viên
        add_chapter_heading(doc, "PHẦN XÁC NHẬN VÀ ĐÁNH GIÁ CỦA GIẢNG VIÊN", page_break=True, in_toc=True)
        for _ in range(8):
            p_line = doc.add_paragraph()
            set_para_spacing(p_line, before=4, after=10, line=1.35, align=WD_ALIGN_PARAGRAPH.CENTER)
            set_run_font(p_line.add_run("_" * 64), size=13.0)
        for txt, sp_b in [
            ("Tp. Hồ Chí Minh, ngày ..... tháng ..... năm 2026", 14),
            ("(kí và ghi họ tên)", 2),
        ]:
            p = doc.add_paragraph()
            set_para_spacing(p, before=sp_b, after=4, line=1.2, align=WD_ALIGN_PARAGRAPH.CENTER)
            set_run_font(p.add_run(txt), size=13.0)

        # TÓM TẮT (<= 1 trang: giới thiệu, phương pháp làm, kết quả, nhận xét; không hình/bảng)
        add_chapter_heading(doc, "TÓM TẮT", page_break=True, in_toc=True)
        add_body_p(
            doc,
            f"Quản lý và khai thác dữ liệu giao dịch thương mại điện tử quy mô hàng chục triệu bản ghi là một bài toán điển hình của Dữ liệu lớn, "
            f"đòi hỏi hệ thống vừa bảo toàn tính toàn vẹn dữ liệu và truy vấn phân tích nhanh, vừa khai thác được lịch sử mua sắm để gợi ý sản phẩm cho từng khách hàng. "
            f"Nghiên cứu tập trung vào bộ dữ liệu H&M Personalized Fashion Recommendations [[HM_DATASET]] gồm {vi_int(overview['accepted_rows'])} lượt mua hợp lệ của {vi_int(overview['catalogs']['customers']['rows'])} khách hàng và {vi_int(overview['catalogs']['articles']['rows'])} sản phẩm (20/09/2018 – 22/09/2020), "
            f"đề cập các vấn đề: dung lượng và tốc độ đọc của tệp văn bản, lỗi định dạng mã sản phẩm, xung đột khi cập nhật lô hằng ngày, thay đổi sở thích theo mùa và nguy cơ rò rỉ dữ liệu theo thời gian.",
        )
        add_body_p(
            doc,
            "Đồ án xây dựng hệ thống gồm năm quy trình thực nghiệm nối tiếp trên nền Apache Spark [[SPARK]], [[SPARK_SQL]] và LightGBM [[LGBM]] cùng ứng dụng minh họa Streamlit. "
            "Ở tầng quản trị dữ liệu, hệ thống kết hợp kiểm định lược đồ cách ly lỗi (quarantine), lưu trữ hướng cột Parquet nén Snappy phân vùng theo tuần, nhật ký giao dịch phiên bản hóa (_txn_log) theo mô hình điều khiển đồng thời lạc quan [[DELTA_LAKE]], [[OCC]] và bố cục sắp xếp theo khách hàng. "
            "Ở tầng gợi ý, mô hình lọc cộng tác phản hồi ngầm ALS-WR [[HU_2008]], [[ZHOU_2008]] với tín hiệu suy giảm bán rã 30 ngày (Time30) được sàng lọc trên ba tuần kiểm định cuốn chiếu CV_2, CV_1 và V trước khi khóa tham số, ghép tầng cùng chiến lược Lai phân tầng (Mua lại gần đây → ALS Time30 → Phổ biến) và đối chiếu độc lập với LightGBM 37 đặc trưng phi ALS trước khi huấn luyện lại mô hình cuối.",
        )
        add_body_p(
            doc,
            f"Cả {total_checks} kiểm tra tự động của năm lần chạy đều đạt. "
            f"Parquet phân vùng tuần thu gọn dung lượng từ 3.837,7 MB xuống 730,3 MB (tiết kiệm 5,26 lần) và giảm độ trễ truy vấn một tuần từ 17,77 giây xuống 0,46–0,84 giây, còn bố cục sắp xếp theo khách hàng rút ngắn tra cứu một khách xuống 0,18 giây. "
            f"Trên tuần kiểm tra T (1.402 khách), ALS Time30 đạt MAP@12 = {vi(map_als_t)} (tăng 19,0% so với cấu hình ban đầu), Lai phân tầng đạt MAP@12 = {vi(map_hyb_t)} và Recall@12 = {vi(rec_hyb_t)} (vượt nền Mua lại + Phổ biến có ý nghĩa thống kê với khoảng bootstrap 95% [+0,00145; +0,00795]), trong khi LightGBM 37 đặc trưng đạt MAP@12 = {vi(map_lgbm_t)} và Recall@12 = {vi(rec_lgbm_t)}. "
            f"Hệ thống đáp ứng các yêu cầu quản trị dữ liệu; về gợi ý, chiến lược Lai phân tầng cho MAP@12 cao hơn mốc Mua lại + Phổ biến và ngang LightGBM 37 đặc trưng. Hạn chế còn lại gồm nhóm 101 khách cold-start (MAP@12 = 0,00404), sự thay đổi nhu cầu theo mùa và phạm vi đánh giá chỉ một tuần.",
        )

        # ==================== SECTION 2: MAIN REPORT (ARABIC 1, 2, 3...) ====================
        sec_main = doc.add_section(WD_SECTION.NEW_PAGE)
        configure_sec(sec_main, pg_fmt="decimal", start_num=1)

        add_chapter_heading(doc, "MỤC LỤC", page_break=False, in_toc=True)
        p_toc = doc.add_paragraph()
        set_para_spacing(p_toc, before=0, after=6, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT)
        append_field(p_toc, 'TOC \\o "1-3" \\h \\z \\u',
                     placeholder=" ",
                     font_size=12.0, italic=True)

        add_chapter_heading(doc, "DANH MỤC KÍ HIỆU VÀ CHỮ VIẾT TẮT", page_break=True, in_toc=True)
        add_h2(doc, "CÁC KÝ HIỆU", before=4, in_toc=False)
        add_term_list(
            doc,
            [
                ["u, i", "Chỉ số khách hàng (user) và mã sản phẩm (article/item)"],
                ["r_ui", "Cường độ tương tác tích lũy theo thời gian của khách u với sản phẩm i"],
                ["p_ui", "Biến ưa thích nhị phân: bằng 1 nếu r_ui > 0, bằng 0 nếu ngược lại"],
                ["c_ui", "Trọng số độ tin cậy quan sát trong phản hồi ngầm: c_ui = 1 + α·r_ui"],
                ["x_u, y_i", "Vector đặc trưng ẩn k chiều của khách hàng u và sản phẩm i"],
                ["k, λ, α", "Số chiều vector ẩn (rank), hệ số chính quy hóa (regParam) và hệ số tin cậy (alpha)"],
                ["h", "Chu kỳ bán rã của hàm trọng số suy giảm theo thời gian (đơn vị: ngày)"],
                ["K", "Số lượng sản phẩm gợi ý cho mỗi khách (K = 12)"],
                ["R_u, T_u", "Tập sản phẩm khách u thực mua và danh sách top-K gợi ý của mô hình"],
            ],
            italic_term=True,
        )
        add_h2(doc, "CÁC CHỮ VIẾT TẮT", before=10, in_toc=False)
        add_term_list(
            doc,
            [
                ["ACID", "Atomicity, Consistency, Isolation, Durability – Bốn thuộc tính đảm bảo giao dịch tin cậy"],
                ["ALS-WR", "Alternating Least Squares with Weighted-λ-Regularization – Bình phương tối thiểu luân phiên"],
                ["AP / MAP", "Average Precision / Mean Average Precision – Độ chính xác trung bình xếp hạng"],
                ["CI", "Confidence Interval – Khoảng tin cậy (trong đồ án dùng Bootstrap 95%)"],
                ["CSV", "Comma-Separated Values – Tệp văn bản phân tách bởi dấu phẩy"],
                ["CV", "Cross Validation – Kiểm định cuốn chiếu theo các cửa sổ thời gian"],
                ["GBDT", "Gradient Boosted Decision Trees – Cây quyết định tăng cường độ dốc"],
                ["OCC", "Optimistic Concurrency Control – Điều khiển đồng thời lạc quan"],
                ["RDD", "Resilient Distributed Dataset – Tập dữ liệu phân tán bất biến của Spark"],
                ["SHA-256", "Secure Hash Algorithm 256-bit – Hàm băm kiểm chứng toàn vẹn tệp nguồn"],
                ["SQL", "Structured Query Language – Ngôn ngữ truy vấn dữ liệu có cấu trúc"],
            ],
        )

        add_chapter_heading(doc, "DANH MỤC CÁC HÌNH VẼ", page_break=True, in_toc=True)
        p_tof = doc.add_paragraph()
        set_para_spacing(p_tof, before=4, after=6, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT)
        append_field(p_tof, 'TOC \\h \\z \\c "Hình"',
                     placeholder=" ",
                     font_size=12.0, italic=True)

        add_chapter_heading(doc, "DANH MỤC CÁC BẢNG", page_break=True, in_toc=True)
        p_tot = doc.add_paragraph()
        set_para_spacing(p_tot, before=4, after=6, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT)
        append_field(p_tot, 'TOC \\h \\z \\c "Bảng"',
                     placeholder=" ",
                     font_size=12.0, italic=True)

        # ==================== CHƯƠNG 1 (DUY NHẤT - BÁM SÁT CẤU TRÚC MẪU BIG DATA) ====================
        add_chapter_heading(
            doc,
            "CHƯƠNG 1: QUẢN LÝ GIAO DỊCH THƯƠNG MẠI ĐIỆN TỬ LỚN VỚI APACHE SPARK TRÊN DỮ LIỆU H&M",
            page_break=True,
            in_toc=True,
        )

        # 1.1 Giới thiệu về bài toán (Bài toán là gì? Có ý nghĩa gì?)
        add_h2(doc, "1.1 Giới thiệu về bài toán")
        add_h4(doc, "Bài toán này là bài toán gì?")
        add_body_p(
            doc,
            f"Các hệ thống thương mại điện tử ghi nhận mỗi lượt mua của khách hàng thành một bản ghi giao dịch, và quy mô dữ liệu có thể đạt hàng chục triệu bản ghi. "
            f"Bài toán “Quản lý giao dịch thương mại điện tử lớn” (Đề tài 16) tập trung vào vòng đời của dữ liệu giao dịch trên bộ dữ liệu H&M Personalized Fashion Recommendations [[HM_DATASET]] — "
            f"bao gồm {vi_int(overview['accepted_rows'])} giao dịch, {vi_int(overview['catalogs']['customers']['rows'])} khách hàng và {vi_int(overview['catalogs']['articles']['rows'])} mã sản phẩm trải dài trong 106 tuần (20/09/2018 – 22/09/2020) — "
            f"từ khâu nạp kiểm định toàn vẹn, tổ chức lưu trữ hướng cột có phân vùng, cập nhật lô hằng ngày có kiểm soát đồng thời, cho đến khai phá lịch sử mua để tạo danh sách gợi ý 12 sản phẩm cá nhân hóa.",
        )
        add_body_p(
            doc,
            "Việc xử lý dữ liệu ở quy mô này gặp ba nhóm vấn đề kỹ thuật. "
            "Thứ nhất, định dạng văn bản thuần (CSV) có dung lượng lớn, tốc độ đọc chậm và dễ phát sinh mất chữ số 0 đứng đầu ở mã sản phẩm 10 ký tự (article_id) hoặc vi phạm toàn vẹn khóa ngoại. "
            "Thứ hai, việc nạp bổ sung dữ liệu hằng ngày trực tiếp vào kho tệp có thể gây trùng lặp bản ghi, để lộ dữ liệu ghi dở khi gặp sự cố hoặc ghi đè lẫn nhau giữa các tiến trình song song. "
            "Thứ ba, trong tầng khai phá dữ liệu gợi ý, ma trận khách hàng–sản phẩm rất thưa, hành vi mua sắm phụ thuộc mạnh vào thời gian gần (recency) và xu hướng mùa vụ; nếu không cắt mốc thời gian đúng, mô hình có thể dùng thông tin của tương lai (rò rỉ dữ liệu). "
            "Để giải quyết các vấn đề này, đồ án thực hiện năm quy trình thực nghiệm nối tiếp trên Apache Spark [[SPARK]], [[SPARK_SQL]] và LightGBM [[LGBM]], và minh họa kết quả bằng ứng dụng Streamlit.",
        )

        add_h4(doc, "Bài toán này có ý nghĩa gì?")
        add_body_p(
            doc,
            "Bài toán gắn kỹ thuật dữ liệu lớn (Data Engineering) với mô hình hóa học máy (Machine Learning) trong cùng một quy trình. "
            "Về phương diện quản trị dữ liệu, hệ thống kiểm soát chất lượng dữ liệu nguồn, không bỏ qua dòng lỗi mà không ghi nhận, truy vết nguồn qua mã băm SHA-256 và rút ngắn thời gian truy vấn theo tuần cũng như tra cứu lịch sử từng khách hàng (kết quả ở mục 1.5). "
            "Về phương diện kinh doanh và học máy, khả năng kết hợp tín hiệu suy giảm theo thời gian với lọc cộng tác và xếp hạng cây quyết định được kỳ vọng cải thiện độ chính xác của gợi ý cá nhân hóa; giao diện Streamlit và trợ lý hỏi đáp cho phép khai thác kho dữ liệu đã xử lý mà không cần khởi chạy lại Spark.",
        )

        # 1.2 Phân tích yêu cầu của bài toán
        add_h2(doc, "1.2 Phân tích yêu cầu của bài toán")

        add_h3(doc, "1.2.1 Yêu cầu của bài toán")
        add_body_p(
            doc,
            "Từ đặc thù của bài toán quản lý giao dịch quy mô lớn và gợi ý trên bộ dữ liệu H&M, hệ thống phải đáp ứng sáu yêu cầu kỹ thuật sau:",
            first_line=0.0,
        )
        add_bullet_p(
            doc, "+",
            "Toàn vẹn và Kiểm định dữ liệu đa tầng (Data Integrity & Quarantine): ",
            "Đọc đủ 100% tệp CSV bằng lược đồ khai báo tường minh, bảo toàn mã sản phẩm 10 chữ số dạng chuỗi, "
            "không được bỏ qua lỗi định dạng mà không ghi nhận và phải tách riêng các bản ghi vi phạm giá trị (ngày, kênh bán {1, 2}, giá không âm, khóa ngoại danh mục) ra vùng cách ly kèm lý do, đồng thời giữ nguyên 2.974.905 dòng trùng hoàn toàn do phản ánh số lượng mua thực tế.",
        )
        add_bullet_p(
            doc, "+",
            "Lưu trữ hướng cột và Cắt tỉa phân vùng (Columnar Storage & Pruning): ",
            "Chuyển đổi kho giao dịch sang định dạng nén cột Parquet phân vùng theo tuần để giảm dung lượng lưu trữ để truy vấn theo khoảng ngày chỉ đọc các phân vùng liên quan thay vì quét toàn bảng.",
        )
        add_bullet_p(
            doc, "+",
            "Cập nhật tăng dần và Kiểm soát đồng thời (Incremental ACID / OCC): ",
            "Hệ thống cập nhật lô hằng ngày trên hệ tệp cục bộ phải chặn nạp trùng dựa trên mã băm nội dung, cô lập dữ liệu khi tiến trình gặp sự cố giữa chừng, phát hiện xung đột ghi đồng thời, hỗ trợ sửa lô sai (replace) và khôi phục phiên bản quá khứ.",
        )
        add_bullet_p(
            doc, "+",
            "Mô hình hóa sở thích suy giảm theo thời gian (Time-Aware Filtering): ",
            "Lượt mua càng gần ngày dự đoán phải mang trọng số càng lớn để nắm bắt chuyển dịch xu hướng thời trang, kết hợp được tín hiệu mua lặp ngắn hạn với khả năng gợi ý sản phẩm mới phù hợp.",
        )
        add_bullet_p(
            doc, "+",
            "Xử lý nhóm khách hàng mới và tính mất cân bằng (Cold-Start Handling): ",
            "Hỗ trợ dự đoán đồng thời cho cả nhóm khách có lịch sử dài hạn lẫn nhóm khách chưa từng mua trước mốc đánh giá thông qua cơ chế dự phòng, nhằm bao phủ toàn bộ tập khách.",
        )
        add_bullet_p(
            doc, "+",
            "Chống rò rỉ dữ liệu và Khả năng tái lập (Leakage-Free & Reproducibility): ",
            "Mọi đặc trưng và mô hình ở tuần mục tiêu chỉ được tiếp cận dữ liệu trước ngày đầu tuần; cấu hình tối ưu phải được khóa bằng SHA-256 trên tập kiểm định V trước khi chấm một lần duy nhất trên tuần kiểm tra T.",
        )

        add_h3(doc, "1.2.2 Các phương pháp giải quyết bài toán")
        add_body_p(
            doc,
            "Nhóm đã nghiên cứu các công trình khoa học tiêu biểu tương ứng với bốn cấu phần chính của bài toán gồm xử lý phân tán, lưu trữ hướng cột, quản lý giao dịch trên kho tệp và mô hình gợi ý/xếp hạng:",
            first_line=0.0,
        )
        literature = [
            (
                "a) Mô hình xử lý phân tán theo lô – MapReduce",
                "“MapReduce: Simplified Data Processing on Large Clusters” – Jeffrey Dean và Sanjay Ghemawat (2008) [[MAPREDUCE]].",
                "Áp dụng mô hình tính toán phân tán gồm hai pha map và reduce trên cụm máy phổ thông; nền tảng tự động chia nhỏ dữ liệu, điều phối tác vụ và chạy lại khi nút gặp lỗi.",
                "Các bài toán xử lý nhật ký web, chỉ mục tìm kiếm và tổng hợp dữ liệu quy mô terabyte đến petabyte.",
                "Cho phép xử lý ổn định khối lượng dữ liệu vượt xa bộ nhớ của một máy đơn và mở rộng tuyến tính theo số máy.",
                "Mỗi bước phải tuần tự hóa và ghi kết quả trung gian ra đĩa phân tán, gây độ trễ I/O lớn đối với truy vấn SQL nối tiếp và các thuật toán học máy lặp nhiều vòng như phân rã ma trận.",
            ),
            (
                "b) Xử lý trong bộ nhớ với Apache Spark và Spark SQL",
                "“Apache Spark: A Unified Engine for Big Data Processing” – Zaharia và cộng sự (2016) [[SPARK]]; cùng “Spark SQL: Relational Data Processing in Spark” – Armbrust và cộng sự (2015) [[SPARK_SQL]].",
                "Biểu diễn tập dữ liệu phân tán bất biến trong RAM (RDD) và cung cấp giao diện DataFrame cùng bộ tối ưu Catalyst biến đổi kế hoạch truy vấn logic sang kế hoạch vật lý (đẩy bộ lọc, cắt cột thừa).",
                "Hệ sinh thái phân tích dữ liệu lớn, truy vấn SQL phân tán và học máy lặp nhiều vòng trên cụm máy.",
                "Xử lý trong bộ nhớ giúp các tác vụ lặp nhiều lần nhanh hơn đáng kể so với MapReduce ghi dữ liệu trung gian ra đĩa và cho phép tối ưu hóa thống nhất nhiều nguồn dữ liệu khác nhau.",
                "Cần cấu hình bộ nhớ driver/executor phù hợp, và hiệu năng vẫn phụ thuộc nhiều vào cách tổ chức bố cục tệp vật lý khi lọc điểm (point lookup).",
            ),
            (
                "c) Lưu trữ hướng cột và định dạng Parquet / Dremel",
                "“An Empirical Evaluation of Columnar Storage Formats” – Zeng và cộng sự (2023) [[ZENG_2023]]; cùng công trình nền tảng “Dremel: Interactive Analysis of Web-Scale Datasets” – Melnik và cộng sự (2010) [[DREMEL]].",
                "Lưu giữ các giá trị cùng một cột liên tiếp trên đĩa kết hợp mã hóa từ điển, nén (Snappy/Zstd) và siêu dữ liệu thống kê ở từng nhóm hàng (row group) dựa trên mô hình biểu diễn cột Dremel.",
                "Đánh giá thực nghiệm Apache Parquet/ORC trên dữ liệu phân tích quy mô lớn và kho dữ liệu tại Google.",
                "Chứng minh định dạng hướng cột hiện đại như Parquet giảm mạnh dung lượng lưu trữ và chi phí đọc I/O khi truy vấn chỉ lấy một phần cột; đồng thời chỉ rõ ảnh hưởng của giải mã và kích thước row group tới hiệu năng lọc chọn.",
                "Lưu trữ cột tối ưu cho quét phân tích hơn là tra cứu điểm; trong thực nghiệm của nhóm, khi tìm kiếm một khóa đơn lẻ (ví dụ một customer_id) trong bảng phân vùng theo thời gian, truy vấn vẫn phải duyệt qua hầu hết các tệp nếu không sắp xếp lại bố cục.",
            ),
            (
                "d) Giao dịch tin cậy trên kho tệp với OCC và Delta Log",
                "“On Optimistic Methods for Concurrency Control” – Kung và Robinson (1981) [[OCC]]; cùng “Delta Lake: High-Performance ACID Table Storage over Cloud Object Stores” – Armbrust và cộng sự (2020) [[DELTA_LAKE]].",
                "Duy trì nhật ký giao dịch JSON đánh số tuần tự làm nguồn chân lý cho trạng thái bảng; mỗi giao dịch ghi tệp mới trước rồi xác nhận phiên bản bằng thao tác nguyên tử theo cơ chế điều khiển đồng thời lạc quan (OCC).",
                "Các hồ dữ liệu lớn (Data Lakehouse) xử lý đồng thời nhiều luồng đọc và ghi trên Apache Spark.",
                "Cho phép giao dịch có tính nguyên tử khi xảy ra sự cố, cô lập ảnh chụp đọc–ghi, chặn nạp trùng và đọc lại bảng ở các phiên bản trước.",
                "Phát sinh thêm chi phí quản lý danh sách tệp trong nhật ký JSON và đòi hỏi thao tác commit nguyên tử ở tầng hệ thống tệp.",
            ),
            (
                "e) Lọc cộng tác phản hồi ngầm ALS-WR",
                "“Collaborative Filtering for Implicit Feedback Datasets” – Hu, Koren và Volinsky (2008) [[HU_2008]]; cùng “Large-Scale Parallel Collaborative Filtering for the Netflix Prize” – Zhou và cộng sự (2008) [[ZHOU_2008]].",
                "Biến đổi cường độ tương tác ngầm thành biến sở thích nhị phân p_ui đi kèm độ tin cậy c_ui = 1 + α·r_ui, sau đó tối ưu hai ma trận nhân tố ẩn X, Y luân phiên với chính quy hóa có trọng số (ALS-WR).",
                "Hệ thống gợi ý truyền hình quy mô lớn (>300.000 người dùng) và tập dữ liệu Netflix Prize (100 triệu lượt đánh giá).",
                "Mỗi vòng cập nhật quy về nghiệm bình phương tối thiểu lồi đóng, dễ song song hóa trên Spark MLlib [[MLLIB]] và suy luận nhanh cho từng khách hàng.",
                "Không giải quyết trực tiếp nhóm khách hàng cold-start và dễ bị chi phối bởi giao dịch quá cũ nếu dùng đếm thô không suy giảm theo thời gian.",
            ),
            (
                "f) Vai trò của Baseline, LightGBM Ranker và nghiên cứu trên bộ H&M",
                "“H&M Personalized Fashion Product Recommendation Using LightgbmRanker” – Xian và cộng sự (2023) [[XIAN_2023]]; cùng “LightGBM: A Highly Efficient Gradient Boosting Decision Tree” – Ke và cộng sự (2017) [[LGBM]] và nghiên cứu đối chứng baseline của Ferrari Dacrema và cộng sự (2019) [[DACREMA_2019]].",
                "Thiết lập các mốc đối chứng đơn giản theo đặc thù miền (Phổ biến, Mua lại gần đây) và xây dựng bộ xếp hạng LightgbmRanker khai thác đặc trưng sản phẩm, khách hàng và lịch sử giao dịch trực tiếp trên bộ dữ liệu H&M.",
                "Bộ dữ liệu H&M Personalized Fashion Recommendations (31,78 triệu giao dịch) trong nghiên cứu của Xian và cộng sự (2023) và 18 công trình gợi ý trong tổng quan của Ferrari Dacrema và cộng sự (2019).",
                "Xian và cộng sự (2023) đạt MAP = 0,0282 với LightgbmRanker (vượt các mô hình nền như SVD), khẳng định sức mạnh của kỹ thuật tạo đặc trưng giao dịch kết hợp đối chứng chuẩn mực để tránh ảo tưởng cải tiến mô hình.",
                "Mô hình xếp hạng dạng cây phụ thuộc nhiều vào chất lượng bước tạo tập ứng viên (candidate generation) và đòi hỏi quy trình trích xuất đặc trưng phải tách mốc thời gian nghiêm ngặt để tránh rò rỉ dữ liệu.",
            ),
        ]
        for sub_t, paper, method, data, res, lim in literature:
            add_h4(doc, sub_t)
            for lbl, val in [
                ("Bài báo: ", paper),
                ("Phương pháp: ", method),
                ("Dữ liệu thực nghiệm: ", data),
                ("Kết quả: ", res),
                ("Hạn chế: ", lim),
            ]:
                p = doc.add_paragraph()
                set_para_spacing(p, before=0, after=3.2, line=1.28, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
                set_run_font(p.add_run(lbl), size=13.0, bold=True)
                set_run_font(p.add_run(val), size=13.0)

        add_h3(doc, "1.2.3 Phương pháp đề xuất giải quyết bài toán")
        add_body_p(
            doc,
            "Dựa trên tổng hợp các công trình nghiên cứu và yêu cầu đặc thù của giao dịch thương mại điện tử H&M, hướng giải quyết nhóm lựa chọn là kiến trúc xử lý và gợi ý tích hợp toàn trình: xây dựng nền móng kho giao dịch Parquet phân vùng tuần kết hợp nhật ký phiên bản OCC (_txn_log) và bảng sắp xếp theo khách hàng bằng Apache Spark, đồng bộ với mô hình lọc cộng tác ALS-WR trọng số suy giảm bán rã 30 ngày (Time30) và chiến lược Lai phân tầng (Cascade Hybrid), đồng thời đối chiếu chéo với nhánh LightGBM 37 đặc trưng phi ALS trước khi huấn luyện mô hình phục vụ cuối.",
        )
        add_body_p(
            doc,
            "Lý do lựa chọn: tầng kỹ thuật dữ liệu và tầng học máy bổ trợ cho nhau. Nén cột Parquet phân vùng tuần và nhật ký _txn_log giúp lưu trữ toàn vẹn 31,78 triệu bản ghi và nạp lô hằng ngày an toàn ngay trên cấu hình local[4]; trọng số bán rã 30 ngày kết hợp cơ chế xếp tầng Mua lại → ALS Time30 → Phổ biến nhằm bù cho việc ALS tĩnh phản ứng chậm với hành vi gần đây, đồng thời vẫn đề xuất được sản phẩm mới. Ngoài ra, giao thức khóa lựa chọn bằng SHA-256 trên V cùng phép lấy mẫu Bootstrap ghép cặp 300 lần [[BOOTSTRAP]] nhằm hạn chế sai lệch khi kết luận về hiệu năng.",
        )
        add_body_p(
            doc,
            "Các phương pháp đơn lẻ như chỉ gợi ý theo Phổ biến toàn cục hoặc chỉ dùng Mua lại gần đây + Phổ biến vẫn được giữ lại và đánh giá song song trong cùng tập khách kiểm tra đóng vai trò làm chuẩn đối chiếu bắt buộc (baseline) nhằm đo lường chính xác phần giá trị gia tăng của mô hình học máy, song không được chọn làm giải pháp trung tâm. Nhánh LightGBM 37 đặc trưng được dùng làm đối chứng độc lập; do kết quả của nó ngang Lai phân tầng về mặt thống kê (khoảng tin cậy chứa 0) nhưng chi phí tạo đặc trưng và ứng viên cao hơn, nhóm giữ ALS Time30 làm mô hình phục vụ cuối vì suy luận chỉ cần phép nhân ma trận.",
        )

        # 1.3 Phương pháp giải quyết bài toán
        add_h2(doc, "1.3 Phương pháp giải quyết bài toán")

        add_h3(doc, "1.3.1 Mô hình tổng quát")
        add_body_p(
            doc,
            "Kiến trúc tổng quát của hệ thống quản lý và khai thác giao dịch H&M được tự thiết kế bằng công cụ vẽ vector của Word trong Hình 1.1, chia thành hai giai đoạn chính nối tiếp nhau (tên notebook tương ứng của từng quy trình được đối chiếu ở Phụ lục B):",
            first_line=0.0,
        )
        add_bullet_p(doc, "-", "Giai đoạn 1 – Quản lý, kiểm định, lưu trữ đa bố cục và nhật ký giao dịch: ",
                     "Đọc ba tệp CSV nguồn theo lược đồ chuẩn, kiểm chứng mã băm SHA-256, tách dòng lỗi sang vùng quarantine, lưu kho Parquet phân vùng theo tuần, thực thi 7 truy vấn nghiệp vụ (Q1–Q7), thử nghiệm nhật ký OCC _txn_log qua 10 phiên bản và tối ưu tra cứu theo bố cục sắp xếp khách hàng.")
        add_bullet_p(doc, "-", "Giai đoạn 2 – Mô hình hóa gợi ý, Đối chiếu LightGBM & Triển khai (mô hình ALS, đối chứng LightGBM, huấn luyện lại mô hình cuối, Streamlit): ",
                     "Chia cửa sổ thời gian cuốn chiếu CV_2, CV_1, V, T trên cohort 27.375 khách hàng; sàng lọc tín hiệu Time30 và tham số ALS; đánh giá song song Chiến lược Lai phân tầng và LightGBM 13/37 đặc trưng phi ALS; kiểm định Bootstrap 95%; huấn luyện lại toàn phần mô hình cuối đến hết 22/09/2020 và phục vụ trên ứng dụng Streamlit 5 phân hệ.")

        build_native_word_diagram(doc)
        add_seq_caption(doc, "Hình", 1, 1, "Sơ đồ mô hình tổng quát hệ thống quản lý và gợi ý giao dịch H&M")

        add_h3(doc, "1.3.2 Đặc trưng của mô hình đề xuất")

        add_h4(doc, "a) Khối nạp, kiểm định chất lượng và tổ chức lưu trữ đa bố cục")
        add_body_p(
            doc,
            "Khối nạp tính toán mã băm SHA-256 trên ba tệp nguồn để hình thành data_version duy nhất và ánh xạ tới job_id, để việc chạy lại trên cùng dữ liệu không tạo bản sao dư thừa. "
            "Cơ chế kiểm định hai bước kiểm tra số cột hợp lệ (dừng ngay nếu gặp lỗi dấu ngoặc kép hoặc bản ghi đa dòng, để không mất dòng mà không được ghi nhận), chuẩn hóa định dạng ngày t_dat, kênh bán sales_channel_id ∈ {1, 2}, giá không âm hữu hạn và ràng buộc khóa ngoại với danh mục khách hàng/sản phẩm; mọi dòng sai được định tuyến ra vùng quarantine kèm nguyên nhân. "
            "Dữ liệu sạch được lưu ở ba bố cục đối chứng (CSV, Parquet không phân vùng và Parquet phân vùng theo ngày thứ Hai đầu tuần theo công thức 1.1) nhằm cho phép bộ tối ưu Catalyst cắt tỉa trực tiếp các thư mục nằm ngoài khoảng thời gian lọc:",
        )
        add_omml_equation(doc, omaths[252], "1.1")

        add_h4(doc, "b) Khối nạp tăng dần OCC (_txn_log) và tối ưu tra cứu theo khách hàng")
        add_body_p(
            doc,
            "Nhằm giải quyết bài toán cập nhật giao dịch hằng ngày trên kho tệp cục bộ, quy trình nạp tăng dần tổ chức bảng dữ liệu bất biến kèm thư mục nhật ký _txn_log chứa các tệp 000000.json, 000001.json, ... ghi nhận danh sách tệp thêm (add) và tệp loại bỏ (remove) tại từng phiên bản. "
            "Mỗi lô dữ liệu được băm nội dung thành batch_id độc lập tên tệp để tự động bỏ qua nếu nạp trùng; kiểm tra trùng ngày ở chế độ append hoặc đánh dấu thay thế tệp cũ ở chế độ replace; và xác nhận commit ở phiên bản v + 1 thông qua thao tác tạo liên kết cứng (hard link) nguyên tử. "
            "Nếu hai tiến trình đồng thời cùng tranh chấp phiên bản v + 1, tiến trình đến sau sẽ nhận ngoại lệ CommitConflict, đọc lại ảnh chụp mới rồi thử lại. Toàn vẹn dữ liệu sau mọi thao tác được xác nhận bằng số dòng và dấu vân tay đa tập xxhash64 trùng khớp 100% với kho dữ liệu đã kiểm định. Song song đó, bố cục thứ tư sắp xếp và gom nhóm theo customer_id (16 buckets) giúp Spark chỉ cần đọc một phần rất nhỏ tệp khi tra cứu lịch sử khách hàng.",
        )

        add_body_p(doc, "Hình 1.2 mô tả chu trình một lần nạp lô: băm nội dung để chặn lô trùng, ghi tệp mới rồi mới xác nhận phiên bản bằng thao tác nguyên tử; nếu tranh chấp, tiến trình đến sau đọc lại ảnh chụp và thử lại.")
        add_figure(doc, figs["x_txn"], 2, "Chu trình nạp lô tăng dần và xác nhận phiên bản nguyên tử của nhật ký _txn_log")

        add_h4(doc, "c) Khối mô hình hóa tín hiệu Time30, ALS-WR, Chiến lược Lai và LightGBM đối chiếu")
        add_body_p(
            doc,
            "Tại tầng gợi ý, mỗi lượt mua e của khách u đối với sản phẩm i trước ngày đầu tuần mục tiêu được gán trọng số suy giảm mũ theo tuổi giao dịch a_e (đo bằng số ngày đến ngày tham chiếu) với chu kỳ bán rã h ngày (mặc định Time30 với h = 30 ngày) như công thức (1.2):",
        )
        add_omml_equation(doc, omaths[266], "1.2")
        add_body_p(
            doc,
            "Theo khuôn khổ phản hồi ngầm [[HU_2008]], biến sở thích nhị phân p_ui được gán độ tin cậy tuyến tính theo cường độ r_ui và hệ số tin cậy α ở công thức (1.3). Thuật toán ALS-WR [[ZHOU_2008]], [[MLLIB]] tìm hai ma trận nhân tố ẩn X (khách hàng) và Y (sản phẩm) k chiều bằng cách cực tiểu hóa hàm mục tiêu chính quy hóa có trọng số (1.4) và luân phiên giải nghiệm đóng song song (1.5):",
        )
        add_omml_equation(doc, omaths[268], "1.3")
        add_omml_equation(doc, omaths[270], "1.4")
        add_omml_equation(doc, omaths[272], "1.5")
        add_body_p(
            doc,
            "Chiến lược Lai phân tầng (Cascade Hybrid) kết hợp ba tầng nguồn theo thứ tự ưu tiên cố định để tạo đủ K = 12 gợi ý không trùng lặp: (1) sản phẩm mua lại trong 4 tuần gần nhất xếp theo ngày gần nhất và tần suất; (2) ứng viên từ tích vô hướng vector ẩn ALS Time30; và (3) danh sách Phổ biến tuần liền trước làm dự phòng cho khách cold-start chưa có nhân tố ALS. "
            "Để kiểm chứng độc lập, mô hình LightGBM Ranker (0% ALS) xếp hạng tập ứng viên tổng hợp từ Mua lại, Co-occurrence, Phổ biến nhóm hàng và Phổ biến toàn cục bằng 13 đặc trưng nguồn và 37 đặc trưng đầy đủ về tần suất, xu hướng 7 ngày, độ tương đồng màu/nhóm và chênh lệch giá.",
        )

        add_body_p(doc, "Hình 1.3 minh họa thứ tự xếp tầng của chiến lược Lai phân tầng dùng để lấp đủ 12 gợi ý.")
        add_figure(doc, figs["x_cascade"], 3, "Chiến lược Lai phân tầng (Cascade Hybrid) và tỷ trọng nguồn của từng vị trí gợi ý trên tuần T")

        add_h4(doc, "d) Khối huấn luyện lại mô hình cuối và triển khai ứng dụng Streamlit")
        add_body_p(
            doc,
            "Sau khi hoàn tất đối chiếu trên tập T, bước huấn luyện cuối kiểm tra mã băm SHA-256 của cấu hình đã khóa ở giai đoạn tinh chỉnh ALS, rồi huấn luyện lại mô hình ALS Time30 (rank 64, λ = 0,2, α = 10, maxIter 5) một lần trên toàn bộ 31.788.324 giao dịch đến hết ngày 22/09/2020 để phục vụ tuần F (23–29/09/2020). "
            "Ứng dụng web Streamlit đọc trực tiếp bảng factor qua PyArrow và tính điểm bằng phép nhân ma trận NumPy trong thời gian dưới giây, đồng thời tích hợp 5 phân hệ gồm: Phân tích giao dịch toàn kho, Gợi ý sản phẩm kèm ảnh thật H&M, Tra cứu khách hàng, Báo cáo & kiểm chứng số liệu của từng lần chạy và Trợ lý hỏi đáp tiếng Việt sử dụng 7 công cụ truy vấn cố định an toàn.",
        )

        # 1.4 Thực nghiệm
        add_h2(doc, "1.4 Thực nghiệm")

        add_h3(doc, "1.4.1 Dữ liệu")
        add_body_p(
            doc,
            f"Nguồn dữ liệu thực nghiệm là bộ dữ liệu thương mại điện tử “H&M Personalized Fashion Recommendations” được H&M Group công bố trên Kaggle năm 2022 [[HM_DATASET]]. "
            f"Kho dữ liệu gồm ba tệp CSV với tổng dung lượng trên 3,7 GB như mô tả chi tiết ở Bảng 1.1: transactions_train.csv chứa {vi_int(overview['accepted_rows'])} dòng giao dịch trong 106 tuần (20/09/2018 – 22/09/2020), "
            f"customers.csv chứa thông tin nhân khẩu học và trạng thái của {vi_int(overview['catalogs']['customers']['rows'])} khách hàng, và articles.csv mô tả thuộc tính của {vi_int(overview['catalogs']['articles']['rows'])} sản phẩm (tên, nhóm hàng, màu sắc). "
            f"Tổng số giao dịch hợp lệ thuộc {vi_int(overview['transaction_customers'])} khách hàng (trong đó kênh cửa hàng chiếm 29,6%, kênh trực tuyến chiếm 70,4%) và {vi_int(overview['transaction_articles'])} mã sản phẩm từng phát sinh mua.",
        )
        add_seq_caption(doc, "Bảng", 1, 1, "Mô tả chi tiết nguồn dữ liệu H&M và quy mô sau kiểm định", above_table=True)
        add_styled_table(
            doc,
            ["Tệp / Chỉ tiêu dữ liệu", "Dung lượng / Phạm vi", "Số lượng / Thuộc tính chính"],
            [
                ["transactions_train.csv", "3.488,0 MB (20/09/2018 – 22/09/2020)", "31.788.324 dòng (t_dat, customer_id, article_id, price, sales_channel_id)"],
                ["customers.csv", "207,1 MB", "1.371.980 khách (tuổi, trạng thái FN/Active, mã bưu chính)"],
                ["articles.csv", "36,1 MB", "105.542 sản phẩm (mã 10 chữ số, prod_name, product_group_name, colour)"],
                ["Bản ghi trùng hoàn toàn giữ lại", "106 tuần (0 dòng bị cách ly)", "2.974.905 dòng (phản ánh đúng số sản phẩm khách đã mua)"],
                ["Phân bố theo kênh bán (Q6)", "Kênh 1 / Kênh 2", "9.408.462 (29,6%) / 22.379.862 (70,4%)"],
                ["Tập đánh giá Cohort (20/1000 bucket)", "Băm SHA-256 + seed 2026", "27.375 khách (CV_2: 1.546; CV_1: 1.544; V: 1.441; T: 1.402 khách)"],
            ],
            [5.0, 4.4, 6.1],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
            font_size=11.0,
        )

        add_body_p(
            doc,
            "Hình 1.4 thống kê phân tầng mức độ mua sắm của 1.362.281 khách hàng trong kho dữ liệu đã kiểm định theo kết quả truy vấn Q7 (nhóm 6–20 lượt mua chiếm đa số với 437.746 khách, tiếp đến là 2–5 lượt với 369.844 khách, 21–100 lượt với 367.061 khách, 1 lượt với 131.514 khách và nhóm 101+ lượt với 56.116 khách) cùng số lượng khách được chấm và số cặp tương tác huấn luyện tăng dần qua các cửa sổ thời gian thực nghiệm.",
        )
        p_f12 = doc.add_paragraph()
        set_para_spacing(p_f12, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f12.add_run().add_picture(str(figs["1.2"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 4, "Thống kê phân bố khách hàng (Q7) và số mẫu qua các cửa sổ thực nghiệm")

        add_h3(doc, "1.4.2 Xử lý dữ liệu")
        add_body_p(
            doc,
            "Đối với bài toán này, nhóm không thực hiện bước loại bỏ các dòng giao dịch trùng hoàn toàn (2.974.905 dòng) hoặc cắt bớt chuỗi lịch sử mua hàng thô vì hai lý do: thứ nhất, dữ liệu H&M không có mã hóa đơn riêng cho từng món trong một giỏ hàng nên mỗi dòng trùng lặp phản ánh đúng số đơn vị sản phẩm khách thực mua (tín hiệu tần suất quan trọng cho cả trọng số Time30 lẫn mua lại); thứ hai, giữ nguyên toàn bộ tập giao dịch hợp lệ để các phép đo lưu trữ, truy vấn và gợi ý được thực hiện trên dữ liệu gốc.",
        )
        add_body_p(
            doc,
            "Quy trình xử lý chuẩn hóa gồm năm thao tác kỹ thuật: (1) Đọc CSV theo lược đồ định sẵn, giữ nguyên kiểu chuỗi 10 chữ số cho article_id và chuyển price, t_dat sang kiểu chuẩn; (2) Kiểm định ràng buộc toàn vẹn và định tuyến dòng sai sang quarantine; (3) Tạo cột phân vùng partition_week_start và ánh xạ mã định danh sang số nguyên liên tục user_map, item_map; (4) Phân tách thời gian thành các cửa sổ cuốn chiếu CV_2 (26/08–01/09/2020), CV_1 (02/09–08/09/2020), V = CV_0 (09/09–15/09/2020), T (16/09–22/09/2020) và F (23/09–29/09/2020); và (5) Ở từng tuần mục tiêu, chỉ dùng lịch sử trước ngày đầu tuần để tính cường độ r_ui theo công thức (1.2), nhằm tránh rò rỉ dữ liệu từ tương lai.",
        )

        add_body_p(doc, "Hình 1.5 thể hiện các cửa sổ thời gian cuốn chiếu: ở mỗi tuần mục tiêu, chỉ lịch sử trước ngày đầu tuần được dùng để huấn luyện.")
        add_figure(doc, figs["x_timeline"], 5, "Các cửa sổ thời gian cuốn chiếu CV_2, CV_1, V, T và F")

        add_h3(doc, "1.4.3 Công nghệ sử dụng")
        # Strictly <= 6 concise lines per MauBaocaoBigData.docx specification
        for lbl, val in [
            ("Ngôn ngữ lập trình: ", "Python 3.12 / 3.13."),
            ("Xử lý dữ liệu phân tán: ", "Apache Spark 4.0.4 (Kaggle: quản lý dữ liệu, mô hình ALS, đối chứng LightGBM, huấn luyện lại mô hình cuối) và Spark 4.2.0 (Windows: nạp tăng dần), Spark SQL, PySpark MLlib."),
            ("Lưu trữ & định dạng cột: ", "Apache Parquet nén Snappy, phân vùng tuần, PyArrow Dataset."),
            ("Học máy & kiểm định: ", "PySpark ALS-WR (Time30), LightGBM 4.6.0 (LGBMRanker), NumPy, Pandas, Scikit-learn, Paired Bootstrap."),
            ("Triển khai & trực quan hóa: ", "Streamlit (ứng dụng web 5 phân hệ), Matplotlib, Altair, Gemini/Claude API (tùy chọn hỏi đáp)."),
        ]:
            p = doc.add_paragraph()
            set_para_spacing(p, before=0, after=3.0, line=1.22, align=WD_ALIGN_PARAGRAPH.LEFT, first_line_cm=0.0)
            set_run_font(p.add_run(lbl), size=13.0, bold=True)
            set_run_font(p.add_run(val), size=13.0)

        add_h3(doc, "1.4.4 Cách đánh giá")
        add_body_p(
            doc,
            "Hiệu năng hạ tầng dữ liệu lớn (quản lý dữ liệu và nạp tăng dần) được đánh giá bằng tỷ lệ nén dung lượng so với CSV, thời gian thực thi trung vị của ba truy vấn chuẩn A/B/C qua ba lượt đo xoay vòng thứ tự có xóa bộ nhớ đệm Spark, thời gian tra cứu lịch sử 1 khách hàng trên 60 lượt đo và số lượng bản ghi thực đọc ở tầng quét Parquet.",
        )
        add_body_p(
            doc,
            "Hiệu năng của mô hình gợi ý sản phẩm được đo trên tập khách U thuộc cohort có ít nhất một lượt mua thực tế trong tuần đánh giá thông qua hai độ đo xếp hạng chuẩn của bài toán H&M [[HM_DATASET]] tại ngưỡng K = 12 là Độ chính xác trung bình (AP@12, MAP@12) và Độ bao phủ (Recall@12), đồng thời kiểm định sự khác biệt có ý nghĩa thống kê bằng Paired User Bootstrap 300 lần lấy mẫu lại (khoảng tin cậy 95%) [[BOOTSTRAP]]:",
        )
        add_omml_equation(doc, omaths[309], "1.6")
        add_omml_equation(doc, omaths[311], "1.7")
        add_omml_equation(doc, omaths[313], "1.8")
        add_body_p(doc, "Trong đó:", first_line=0.0, after=3)
        add_bullet_p(doc, "•", "", "K = 12: Số lượng sản phẩm được gợi ý tối đa cho mỗi khách hàng.", left_cm=1.0, hanging_cm=0.35)
        add_bullet_p(doc, "•", "", "U: Tập hợp các khách hàng hợp lệ được chấm điểm trong tuần mục tiêu (1.441 khách ở tuần V và 1.402 khách ở tuần T).", left_cm=1.0, hanging_cm=0.35)
        add_bullet_p(doc, "•", "", "R_u: Tập mã sản phẩm duy nhất khách u thực mua trong tuần đánh giá; rel_u(k) ∈ {0, 1} bằng 1 nếu sản phẩm hạng k thuộc R_u và P_u(k) là tỷ lệ trúng trong k vị trí đầu.", left_cm=1.0, hanging_cm=0.35)

        # 1.5 Kết quả đạt được
        add_h2(doc, "1.5 Kết quả đạt được")

        add_h4(doc, "Tham số thực nghiệm và thiết lập cấu hình")
        add_body_p(
            doc,
            "Các cấu phần lưu trữ, mô hình ALS Time30 (cấu hình được chọn và khóa trước khi chạm tập T) cùng mô hình đối chiếu LightGBM được cấu hình nhất quán qua Bảng 1.2 và Bảng 1.3.",
        )
        add_seq_caption(doc, "Bảng", 1, 2, "Thông số cấu trúc kho dữ liệu và mô hình gợi ý", above_table=True)
        add_styled_table(
            doc,
            ["Thành phần", "Tham số", "Giá trị thiết lập"],
            [
                ["Kho lưu trữ giao dịch", "Định dạng / Nén / Phân vùng", "Parquet / Snappy / partition_week_start (106 tuần)"],
                ["Nhật ký nạp tăng dần", "Cơ chế commit / Bố cục khách", "OCC JSON _txn_log (v0→v9) / 16 buckets sorted, row-group 16 MB"],
                ["Tín hiệu tương tác", "Chế độ / Bán rã / Tham chiếu", "time_decay / half-life = 30 ngày / trước đầu tuần mục tiêu"],
                ["ALS Time30 (cấu hình được chọn)", "rank / maxIter / regParam / alpha", "64 chiều / 5 vòng lặp / 0,2 / 10,0 (implicitPrefs=True)"],
                ["Chiến lược Lai phân tầng", "Thứ tự xếp tầng (K = 12)", "Mua lại (4 tuần) → ALS Time30 → Phổ biến (1 tuần)"],
                ["LightGBM Độc lập", "Số đặc trưng / Lượng ứng viên", "13 đặc trưng nguồn & 37 đặc trưng đầy đủ · 133.712 cặp trên T"],
            ],
            [4.2, 5.2, 6.1],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
            font_size=11.0,
        )
        add_seq_caption(doc, "Bảng", 1, 3, "Tham số huấn luyện, phần cứng thực thi và giao thức kiểm định", above_table=True)
        add_styled_table(
            doc,
            ["Tham số", "Giá trị", "Chi tiết thực thi"],
            [
                ["Chiến lược chọn cấu hình", "CV_2, CV_1, V cuốn chiếu", "Khóa cấu hình thắng trước khi chạy tập T một lần duy nhất"],
                ["Môi trường Spark (Kaggle)", "local[4] · Driver 8–12 GB", "shuffle.partitions = 32 (quản lý dữ liệu, huấn luyện lại mô hình cuối) / 64 (mô hình ALS) · Python 3.13 · Java 21 · Spark 4.0.4"],
                ["Môi trường nạp tăng dần (Windows)", "local[4] · Driver 8 GB", "Python 3.12.10 · Spark 4.2.0 · Java 17"],
                ["Đo hiệu năng hệ thống", "3 lượt / 60 lượt (tra cứu)", "Xoay vòng thứ tự, xóa cache Spark, báo cáo trung vị"],
                ["Huấn luyện LightGBM", "LGBMRanker (LambdaRank)", "early_stopping trên V; bản 37 đặc trưng dừng ở 40 cây (best_iteration)"],
                ["Kiểm định tin cậy", "Paired User Bootstrap", "300 lần lấy mẫu lại có hoàn lại trên 1.402 khách T, mức 95%"],
                ["Random Seed", "2026", "Cố định cho chia cohort (20/1000), huấn luyện ALS và LightGBM"],
            ],
            [4.5, 4.5, 6.5],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
            font_size=11.0,
        )

        add_h4(doc, "Kết quả lưu trữ, truy vấn và cập nhật tăng dần")
        add_body_p(
            doc,
            f"Ở quy trình quản lý dữ liệu (85/85 phép kiểm tra đạt), Bảng 1.4 và Hình 1.6 cho thấy định dạng Parquet nén Snappy giảm dung lượng từ 3.837,7 MB (CSV) xuống còn 730,3 MB ở bản phân vùng tuần (tiết kiệm 5,26 lần) và giảm độ trễ truy vấn một tuần (A) từ 17,77 giây xuống 0,46–0,84 giây (nhanh hơn khoảng 21–39 lần). Ở truy vấn A, bản phân vùng tuần (0,84 s) chậm hơn bản Parquet không phân vùng (0,46 s); nguyên nhân có thể là chi phí liệt kê 106 thư mục phân vùng trên hệ tệp cục bộ local[4] lớn hơn lợi ích cắt tỉa, trong khi bản không phân vùng chỉ gồm 9 tệp (chưa được kiểm chứng riêng). "
            f"Ở chiều tra cứu lịch sử chi tiết của một khách hàng cụ thể qua 60 lượt đo, bố cục sắp xếp theo customer_id giảm lượng dữ liệu phải đọc từ 31,6 triệu dòng (2,33 giây) xuống chỉ còn 14.456 dòng (0,18 giây), nhanh gấp gần 13 lần.",
        )
        add_seq_caption(doc, "Bảng", 1, 4, "So sánh dung lượng lưu trữ và thời gian truy vấn trung vị", above_table=True)
        add_styled_table(
            doc,
            ["Bố cục lưu trữ", "Dung lượng", "Số tệp", "Truy vấn A (1 tuần)", "Truy vấn B (toàn bảng)", "Truy vấn C / Tra cứu 1 khách"],
            [
                ["CSV (đối chứng, Kaggle)", "3.837,7 MB", "9", "17,77 s", "34,81 s", "34,11 s (join) / –"],
                ["Parquet không phân vùng", "762,3 MB", "9", "0,46 s", "10,94 s", "15,97 s (join) / 2,39 s (tra cứu)"],
                ["Parquet phân vùng tuần", "730,3 MB", "106", "0,84 s", "11,01 s", "16,58 s (join) / 2,33 s (tra cứu)"],
                ["Parquet sorted theo khách (Windows)**", "347,6 MB*", "16", "0,89 s (31,8M dòng)", "10,50 s", "– / 0,18 s (14.456 dòng)"],
            ],
            [3.8, 2.1, 1.3, 2.5, 2.5, 3.3],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER],
            bold_rows={2, 3},
            font_size=10.5,
        )
        p_n1 = doc.add_paragraph()
        set_para_spacing(p_n1, before=2, after=6, line=1.2, align=WD_ALIGN_PARAGRAPH.LEFT, first_line_cm=0.0)
        set_run_font(p_n1.add_run("*Ghi chú: Bố cục sắp xếp theo khách hàng đạt mức nén 347,6 MB nhờ gom nhóm giá trị mã khách hàng trùng lặp liền kề. **Ba hàng đầu đo trên Kaggle, hàng sorted đo trên Windows nên không so sánh trực tiếp thời gian tuyệt đối giữa hai nhóm. Trên cùng máy Windows, truy vấn A lần lượt là 0,67 s (Parquet), 1,08 s (phân vùng tuần), 0,89 s (sorted) và truy vấn B là 12,57 s, 9,58 s, 10,50 s; tức bố cục sorted không nhanh hơn ở truy vấn quét theo thời gian/toàn bảng mà chỉ cải thiện rõ ở tra cứu một khách (2,33 s xuống 0,18 s)."), size=11.0, bold=True, italic=True)

        p_f13 = doc.add_paragraph()
        set_para_spacing(p_f13, before=2, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f13.add_run().add_picture(str(figs["1.3"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 6, "Hiệu năng truy vấn theo bố cục lưu trữ và độ trễ tra cứu một khách hàng")

        add_body_p(doc, "Để kiểm tra khả năng mở rộng, truy vấn B được chạy lại trên 1%, 10% và 100% số nhóm khách (Hình 1.7): khi số dòng tăng 10 lần (từ 3,18 lên 31,79 triệu) thời gian chỉ tăng khoảng 9,2 lần (1,15 s lên 10,65 s), tức xấp xỉ tuyến tính với khoảng 0,34 s cho mỗi triệu dòng; ở quy mô nhỏ nhất (0,32 triệu dòng) chi phí khởi tạo cố định chiếm tỷ trọng lớn nên đơn giá cao hơn (0,78 s/triệu dòng).")
        add_figure(doc, figs["x_scale"], 7, "Thời gian truy vấn B trên Parquet theo quy mô dữ liệu", width=13.0)

        add_body_p(
            doc,
            f"Ở quy trình nạp tăng dần (29/29 kiểm tra đạt qua 10 phiên bản v0 → v9), việc nạp một lô hằng ngày (~32.866 dòng) mất trung vị {vi(nb1b_sum['incremental']['median_batch_seconds'], 2)} giây, thay vì phải ghi lại toàn bộ bảng mất {vi(nb1b_sum['incremental']['full_rewrite_seconds'], 2)} giây. Bảng 1.5 cho thấy _txn_log phát hiện ngay lô trùng nội dung sau 0,02 giây, giữ nguyên ảnh chụp đọc ổn định khi tiến trình gặp sự cố trước commit, chặn thành công xung đột giữa hai writer đồng thời, cách ly đúng 4 dòng sai trong lô sửa ngày 22/09 và khôi phục bản gốc khớp dấu vân tay xxhash64 của kho dữ liệu đã kiểm định.",
        )
        add_seq_caption(doc, "Bảng", 1, 5, "Kết quả 9 kịch bản kiểm thử nạp tăng dần với _txn_log", above_table=True)
        add_styled_table(
            doc,
            ["Kịch bản thực nghiệm", "Hành động xử lý", "Phiên bản", "Dòng ghi", "Thời gian"],
            [
                ["Lô ngày 16/09 (lô khởi đầu)", "commit (append)", "0 → 1", "27.028", "7,75 s"],
                ["Nạp lại / đổi tên tệp ngày 16/09", "bỏ qua do trùng batch_id", "1 → 1", "0", "0,02 s"],
                ["Lô ngày 18/09, giả lập crash trước commit", "thất bại, dữ liệu bảng bảo toàn", "2 → 2", "0", "2,33 s"],
                ["Chạy lại lô ngày 18/09", "commit (append)", "2 → 3", "39.284", "1,98 s"],
                ["Writer B ghi đè phiên bản cũ (tranh chấp v4)", "phát hiện xung đột OCC", "4 → 4", "0", "1,96 s"],
                ["Writer B đọc lại v5 và thử lại", "commit (append)", "5 → 6", "32.130", "1,99 s"],
                ["Lô sửa ngày 22/09 dùng append", "từ chối vì ngày đã tồn tại", "7 → 7", "0", "2,20 s"],
                ["Lô sửa ngày 22/09 dùng replace (4 dòng lỗi)", "commit replace; cách ly 4 dòng", "7 → 8", "32.861", "2,66 s"],
                ["Khôi phục bản gốc ngày 22/09", "commit (replace), khớp kho dữ liệu gốc", "8 → 9", "32.866", "1,49 s"],
            ],
            [5.2, 4.6, 1.9, 2.0, 1.8],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.RIGHT],
            font_size=10.5,
        )

        add_body_p(doc, "Hình 1.8 so sánh thời gian nạp mỗi lô hằng ngày (khoảng 2 giây) với việc ghi lại toàn bộ bảng (58,1 giây).")
        add_figure(doc, figs["x_incr"], 8, "Thời gian nạp lô tăng dần so với ghi lại toàn bộ bảng", width=14.0)

        add_h4(doc, "Kết quả tinh chỉnh tham số ALS và đối chiếu LightGBM")
        sig = load_signal_ablation()
        sg = sig["by_signal"]
        add_body_p(
            doc,
            f"Ở bước khảo sát năm tín hiệu tương tác trên cấu hình nền (rank {int(_vs.loc['B0', 'rank'])}, λ = {vi(_vs.loc['B0', 'regParam'], 1)}, α = {vi(_vs.loc['B0', 'alpha'], 0)}, {int(_vs.loc['B0', 'maxIter'])} vòng lặp; lần chạy {sig['run_id']}, {sig['checks_passed']}/{sig['checks_total']} kiểm tra đạt), "
            f"Hình 1.9 (trái) cho thấy trọng số suy giảm mũ bán rã 30 ngày (Time30) đạt MAP@12 trung bình ba tuần CV_2, CV_1 và V là {vi(sg['time30']['mean_map'], 5)} (Recall@12 {vi(sg['time30']['mean_recall'], 5)}), "
            f"tăng {vi(sig['time30_gain_pct'], 1)}% so với đếm thô ({vi(sg['raw']['mean_map'], 5)}) và cao hơn log(1 + n) ({vi(sg['log']['mean_map'], 5)}), Time90 ({vi(sg['time90']['mean_map'], 5)}) lẫn Time180 ({vi(sg['time180']['mean_map'], 5)}), qua đó xác thực việc giữ Time30 cho bước tinh chỉnh tiếp theo. "
            f"Trên cùng ba tuần CV_2, CV_1 và V (Hình 1.9, phải), cấu hình ban đầu (rank {int(_vs.loc['B0', 'rank'])}, λ = {vi(_vs.loc['B0', 'regParam'], 1)}) đạt MAP@12 trung bình {vi(_vs.loc['B0', 'als_mean_map_at_12'], 5)} ở nhánh ALS đơn lẻ và {vi(_vs.loc['B0', 'hybrid_mean_map_at_12'], 5)} ở nhánh Lai phân tầng; "
            f"cấu hình được chọn (rank {int(_vs.loc[_sel, 'rank'])}, λ = {vi(_vs.loc[_sel, 'regParam'], 1)}, α = {vi(_vs.loc[_sel, 'alpha'], 0)}, {int(_vs.loc[_sel, 'maxIter'])} vòng lặp) đạt {vi(_vs.loc[_sel, 'als_mean_map_at_12'], 5)} và {vi(_vs.loc[_sel, 'hybrid_mean_map_at_12'], 5)}, cao nhất ở cả hai nhánh nên được khóa lựa chọn trước khi đánh giá trên T.",
        )
        p_f14 = doc.add_paragraph()
        set_para_spacing(p_f14, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f14.add_run().add_picture(str(figs["1.4"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 9, "Khảo sát năm tín hiệu tương tác trên cấu hình nền (trái) và sàng lọc cấu hình ALS trên ba tuần kiểm định CV_2, CV_1, V (phải)")

        add_body_p(
            doc,
            "Bảng 1.6 và Hình 1.10 tổng hợp kết quả đánh giá của sáu phương pháp trên cùng tập khách kiểm định V (1.441 khách) và tập kiểm tra độc lập T (1.402 khách), đi kèm kiểm định Bootstrap 95% ở Bảng 1.7.",
        )
        add_seq_caption(doc, "Bảng", 1, 6, "So sánh MAP@12 và Recall@12 giữa các phương pháp trên tuần V và T", above_table=True)
        method_order = [
            ("Phổ biến (Popularity)", "popularity"),
            ("Mua lại gần đây + Phổ biến", "recent_repeat_popularity"),
            ("ALS Time30", "nb2_als_time30"),
            ("Lai phân tầng (Cascade Hybrid)", "nb2_cascade_hybrid"),
            ("LightGBM độc lập (13 đặc trưng)", "lgbm_standalone_sources"),
            ("LightGBM độc lập (37 đặc trưng)", "lgbm_standalone_full"),
        ]
        comp_rows = [
            [
                lbl,
                vi(comp.loc[("V", mkey), "map_at_12"]),
                vi(comp.loc[("V", mkey), "recall_at_12"]),
                vi(comp.loc[("T", mkey), "map_at_12"]),
                vi(comp.loc[("T", mkey), "recall_at_12"]),
            ]
            for lbl, mkey in method_order
        ]
        add_styled_table(
            doc,
            ["Phương pháp", "MAP@12 (V)", "Recall@12 (V)", "MAP@12 (T)", "Recall@12 (T)"],
            comp_rows,
            [5.3, 2.55, 2.55, 2.55, 2.55],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.RIGHT],
            bold_rows={3, 5},
            font_size=11.0,
        )

        p_f15 = doc.add_paragraph()
        set_para_spacing(p_f15, before=6, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f15.add_run().add_picture(str(figs["1.5"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 10, "Biểu đồ so sánh MAP@12 và Recall@12 giữa sáu phương pháp trên tuần kiểm tra T")

        add_seq_caption(doc, "Bảng", 1, 7, "Kiểm định chênh lệch MAP@12 trên tuần T bằng Paired User Bootstrap 95% (300 mẫu)", above_table=True)
        inv = a5_boot.loc[("T", "als", "recent_repeat_als_popularity", "map_at_12")]
        boot_tbl_rows = []
        for label, row_obj, note in [
            ("ALS Time30 − Phổ biến", a5_boot.loc[("T", "als", "popularity", "map_at_12")], "ALS Time30 cao hơn có ý nghĩa"),
            ("ALS Time30 − Mua lại + Phổ biến", a5_boot.loc[("T", "als", "recent_repeat_popularity", "map_at_12")], "Khoảng chứa 0"),
            ("Lai phân tầng − ALS Time30", None, "Lai phân tầng cao hơn có ý nghĩa"),
            ("Lai phân tầng − Mua lại + Phổ biến", a5_boot.loc[("T", "recent_repeat_als_popularity", "recent_repeat_popularity", "map_at_12")], "Lai phân tầng cao hơn có ý nghĩa"),
            ("LightGBM 37 − Lai phân tầng", lg_boot.loc[("T", "lgbm_full_vs_cascade_hybrid", "map_at_12")], "Khoảng chứa 0"),
            ("LightGBM 37 − Mua lại + Phổ biến", lg_boot.loc[("T", "lgbm_full_vs_recent_repeat", "map_at_12")], "LightGBM 37 cao hơn có ý nghĩa"),
        ]:
            if row_obj is None:
                diff_v = -float(inv["observed_difference"])
                lo_v, hi_v = -float(inv["ci_high"]), -float(inv["ci_low"])
            else:
                diff_v = float(row_obj["observed_difference"])
                lo_v, hi_v = float(row_obj["ci_low"]), float(row_obj["ci_high"])
            boot_tbl_rows.append([label, signed_vi(diff_v), f"[{signed_vi(lo_v)}; {signed_vi(hi_v)}]", note])
        add_styled_table(
            doc,
            ["Cặp đối chiếu (Tuần T)", "Chênh lệch MAP@12", "Khoảng tin cậy 95%", "Diễn giải thống kê"],
            boot_tbl_rows,
            [4.8, 2.9, 4.1, 3.7],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
            font_size=10.8,
        )

        add_h4(doc, "Giải thích nguyên nhân kết quả và phân tích chuyên sâu")
        add_body_p(
            doc,
            f"Sự chênh lệch giữa các phương pháp có thể được giải thích theo ba hướng sau; đây là suy luận từ kết quả, chưa được kiểm chứng bằng thí nghiệm loại trừ riêng. "
            f"Thứ nhất, ALS Time30 sau tinh chỉnh tăng 19,0% MAP@12 so với ALS ở cấu hình ban đầu (từ 0,01616 lên {vi(map_als_t)}) và vượt Phổ biến ({vi(map_pop_t)}) với khoảng tin cậy [+0,00491; +0,01682] hoàn toàn dương, với cấu hình rank 64 và λ = 0,2 được chọn trên các tuần kiểm định. Tuy vậy, ALS đơn lẻ không vượt mốc Mua lại gần đây + Phổ biến ({vi(map_rep_t)}), khoảng tin cậy của chênh lệch chứa 0; một giải thích khả dĩ là ALS dùng toàn bộ lịch sử trước T và không ưu tiên các giao dịch của vài tuần gần nhất. "
            f"Thứ hai, phương pháp Lai phân tầng ưu tiên mặt hàng khách vừa tương tác trong 4 tuần gần nhất trước khi bổ sung gợi ý từ ALS, và đạt MAP@12 = {vi(map_hyb_t)}, Recall@12 = {vi(rec_hyb_t)}, cao hơn cả ALS đơn lẻ (+0,00721) lẫn Mua lại + Phổ biến (+0,00417; khoảng 95% [+0,00145; +0,00795]). "
            f"Thứ ba, mô hình đối chiếu LightGBM từ 13 đặc trưng ({vi(map_lgbm13_t)}) lên 37 đặc trưng ({vi(map_lgbm_t)}, Recall@12 = {vi(rec_lgbm_t)}) tăng khi bổ sung các đặc trưng về xu hướng ngắn hạn, độ tương thích màu/nhóm hàng và chênh lệch giá (chưa tách riêng đóng góp của từng nhóm đặc trưng); khoảng bootstrap 95% của chênh lệch LightGBM 37 − Lai phân tầng là [−0,00376; +0,00364] chứa 0 nên chưa đủ bằng chứng để kết luận hai phương pháp khác nhau trên T.",
        )

        add_body_p(
            doc,
            "Hình 1.11 và Hình 1.12 phân tích thêm theo nhóm khách hàng và theo đặc trưng của mô hình. Trên 1.301 khách có lịch sử (92,8%), Lai phân tầng (0,02818) và LightGBM 37 (0,02857) đạt MAP@12 cao gấp hơn 3 lần Phổ biến (0,00921); trái lại trên 101 khách chưa từng có lịch sử (cold-start, 7,2%), mọi phương pháp đều sụt về mức nền Phổ biến (0,00404) do không có dữ liệu tương tác cá nhân. Tương ứng, tỷ lệ khách hàng trúng ít nhất một gợi ý trong top-12 tăng liên tục từ 6,70% (94 khách ở Phổ biến) lên 8,27% (ALS Time30), 10,49% (Lai phân tầng) và 11,77% (165 khách ở LightGBM 37), trong đó các đặc trưng có độ quan trọng (Gain) cao nhất là rrf_standalone_score, item_count7, days_since_pair và days_since_user.",
        )
        p_f16 = doc.add_paragraph()
        set_para_spacing(p_f16, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f16.add_run().add_picture(str(figs["1.6"]), width=Cm(14.8))
        add_seq_caption(doc, "Hình", 1, 11, "So sánh MAP@12 giữa nhóm có lịch sử (1.301 khách) và Cold-start (101 khách) trên tuần T")

        p_f17 = doc.add_paragraph()
        set_para_spacing(p_f17, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f17.add_run().add_picture(str(figs["1.7"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 12, "Tỷ lệ khách trúng gợi ý (trái) và Top 12 đặc trưng Gain cao nhất của LightGBM 37 (phải)")

        add_body_p(
            doc,
            "Hình 1.13 và Hình 1.14 đối soát các ca dự đoán thực tế tiêu biểu trên tuần T để minh họa rõ ràng những hạn chế còn lại:",
        )
        p_f18 = doc.add_paragraph()
        set_para_spacing(p_f18, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f18.add_run().add_picture(str(figs["1.8"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 13, "Một số mẫu dự đoán đúng tiêu biểu trên tập kiểm tra T (Nguồn ảnh sản phẩm: bộ dữ liệu H&M trên Kaggle)")

        p_f19 = doc.add_paragraph()
        set_para_spacing(p_f19, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p_f19.add_run().add_picture(str(figs["1.9"]), width=Cm(15.2))
        add_seq_caption(doc, "Hình", 1, 14, "Một số mẫu dự đoán chưa trúng trên tập kiểm tra T (Nguồn ảnh sản phẩm: bộ dữ liệu H&M trên Kaggle)")

        add_bullet_p(
            doc, "•", "",
            "Thứ nhất, ở nhóm dự đoán trúng (Hình 1.13), khách hàng 07a12cdfa7e6… có 89 lượt mua khớp đủ 2/2 sản phẩm ngay vị trí #1 và #2 qua nhánh mua lại, trong khi khách e1cb9ae08a5b… vốn chỉ có 2 giao dịch cũ từ năm 2019 (nhánh Mua lại không gợi ý được, AP@12 = 0) vẫn được ALS Time30 gợi ý đúng sản phẩm mới 0898596007 ở ngay hạng #1.",
        )
        add_bullet_p(
            doc, "•", "",
            "Thứ hai, với 101 khách hàng cold-start (Hình 1.14 trái: khách 0196eed0284a… có 0 lịch sử trước 16/09), việc thiếu nhân tố ALS khiến hệ thống chỉ dựa vào Phổ biến chung và không đoán đúng nhu cầu quần denim của khách.",
        )
        add_bullet_p(
            doc, "•", "",
            "Thứ ba, ở ca chuyển mùa (Hình 1.14 phải: khách 0050daf92485… lần mua cuối ngày 09/08/2020 là đồ bơi), hai gợi ý đầu của ALS đều thuộc nhóm đồ bơi trong khi sản phẩm mua ở tuần T là áo sơ mi Lucy blouse; đây là một ca đơn lẻ, chưa đủ để kết luận về ảnh hưởng của trọng số bán rã.",
        )
        add_bullet_p(
            doc, "•", "",
            "Cuối cùng, do chưa tích hợp đặc trưng hình ảnh/nội dung sản phẩm mới vào tầng ứng viên ALS/Lai, hệ thống không thể gợi ý trước cho 3,75% (158/4.213) cặp nhãn thuộc các mã hàng mới xuất hiện lần đầu trong tuần T.",
        )

        add_body_p(
            doc,
            f"Ở bước hoàn thiện triển khai, bước huấn luyện lại mô hình cuối sử dụng đúng cấu hình đã khóa để học lại trên toàn bộ {vi_int(final['training_rows'])} giao dịch đến 22/09/2020 (tạo {vi_int(final['training_pairs'])} cặp tương tác cho {vi_int(final['training_users'])} khách và {vi_int(final['training_items'])} sản phẩm trong {vi(final['fit_seconds'], 2)} giây, đạt {c_final}/{c_final} kiểm tra), xuất gói mô hình phục vụ cho tuần F (23–29/09/2020). Ứng dụng demo Streamlit (Hình 1.15) đọc dữ liệu kho giao dịch, bộ factor V/T/F và trợ lý hỏi đáp 7 công cụ dữ liệu an toàn để minh họa kết quả thực nghiệm.",
        )
        if demo_fig_path is not None and demo_fig_path.exists():
            p_f110 = doc.add_paragraph()
            set_para_spacing(p_f110, before=4, after=2, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
            p_f110.add_run().add_picture(str(demo_fig_path), width=Cm(15.2))
            add_seq_caption(doc, "Hình", 1, 15, "Giao diện ứng dụng Demo Streamlit: Gợi ý 12 sản phẩm kèm ảnh H&M (trên), Phân tích giao dịch và Trợ lý hỏi đáp (dưới) (Nguồn ảnh sản phẩm: bộ dữ liệu H&M trên Kaggle)")

        add_body_p(
            doc,
            "Bảng 1.8 tổng hợp bảy truy vấn nghiệp vụ Q1–Q7 chạy trên toàn bộ 31.788.324 giao dịch của kho dữ liệu đã kiểm định (số liệu lấy từ nhật ký thời gian chạy của quy trình quản lý dữ liệu). Khác với truy vấn A/B/C ở Bảng 1.4, đây là thời gian của một lần chạy, không phải trung vị nhiều lượt đo, nên chỉ mang tính tham khảo về chi phí tương đối của từng loại truy vấn.",
        )
        add_seq_caption(doc, "Bảng", 1, 8, "Bảy truy vấn nghiệp vụ Q1–Q7 trên kho giao dịch (một lần chạy)", above_table=True)
        add_styled_table(
            doc,
            ["Truy vấn", "Nội dung", "Số dòng kết quả", "Thời gian"],
            [
                ["Q1", "Lịch sử mua của một khách hàng mẫu", "25", "0,65 s"],
                ["Q2", "Số dòng mua theo ngày của một sản phẩm bán chạy", "666", "1,52 s"],
                ["Q3", "Tổng hợp theo tuần: dòng mua, khách duy nhất, tổng giá", "106", "20,23 s (tính và ghi Parquet); 0,10 s (đọc lại)"],
                ["Q4", "Top 10 sản phẩm bán chạy của mỗi tuần", "1.060", "6,02 s"],
                ["Q5", "Số dòng mua và tổng giá theo nhóm hàng (có nối bảng sản phẩm)", "19", "17,73 s"],
                ["Q6", "Số dòng mua và tổng giá theo kênh bán", "2", "10,90 s"],
                ["Q7", "Phân tầng khách theo số lượt mua (1, 2–5, 6–20, 21–100, 101+)", "5", "7,43 s"],
            ],
            [1.8, 7.6, 2.6, 3.5],
            [WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER],
            font_size=10.8,
        )
        p_q = doc.add_paragraph()
        set_para_spacing(p_q, before=2, after=6, line=1.2, align=WD_ALIGN_PARAGRAPH.LEFT, first_line_cm=0.0)
        set_run_font(p_q.add_run("Ghi chú: Q3 có hai số đo vì notebook ghi thời gian hai bước cùng nhãn: lần đầu tính tổng hợp theo tuần trên toàn bộ dữ liệu và ghi ra bảng tổng hợp theo tuần (định dạng Parquet) (20,23 s), lần sau đọc lại tệp này để trả lời truy vấn (0,10 s). Q5 chậm hơn các truy vấn còn lại do phải nối với bảng sản phẩm."), size=11.0, italic=True)

        _demo_pages = [
            ("tra_cuu.png", 16, "Trang Tra cứu khách hàng: hồ sơ và tổng quan mua sắm đọc từ kho giao dịch"),
            ("tro_ly.png", 17, "Trang Trợ lý hỏi đáp (chế độ offline): câu hỏi top 10 sản phẩm bán chạy tuần cuối"),
            ("bao_cao.png", 18, "Trang Báo cáo & kiểm chứng: chỉ số chất lượng dữ liệu của lần chạy quản lý dữ liệu"),
        ]
        if all((DEMO_DIR / n).exists() for n, _, _ in _demo_pages):
            add_body_p(doc, "Hình 1.16–1.18 minh họa thêm ba phân hệ còn lại của ứng dụng (ảnh sản phẩm lấy từ bộ dữ liệu H&M trên Kaggle).")
            for _n, _num, _t in _demo_pages:
                add_figure(doc, DEMO_DIR / _n, _num, _t, width=15.0)

        # 1.6 Kết luận
        add_h2(doc, "1.6 Kết luận")
        add_body_p(
            doc,
            f"Tóm tắt kết quả đạt được: Đồ án đã xây dựng và đánh giá quy trình quản lý, cập nhật và khai thác dữ liệu giao dịch thương mại điện tử quy mô lớn trên {vi_int(overview['accepted_rows'])} giao dịch H&M với tổng cộng {total_checks}/{total_checks} kiểm tra tự động đạt chuẩn qua năm lần chạy: quản lý dữ liệu (85), nạp tăng dần (29), mô hình ALS (188), đối chứng LightGBM (119) và huấn luyện lại mô hình cuối (43). "
            f"Kho lưu trữ Parquet phân vùng tuần nén Snappy thu gọn dung lượng hơn 5 lần (730,3 MB so với 3.837,7 MB), tăng tốc truy vấn một tuần từ 17,77 giây xuống 0,46–0,84 giây, trong khi bảng phiên bản hóa _txn_log hoạt động đúng qua 10 phiên bản và bố cục sắp xếp theo khách hàng giảm tra cứu một khách xuống 0,18 giây. "
            f"Trên tầng gợi ý, cấu hình tinh chỉnh ALS Time30 đạt MAP@12 = {vi(map_als_t)} (+19,0% so với cấu hình ban đầu); chiến lược Lai phân tầng đạt MAP@12 = {vi(map_hyb_t)} và Recall@12 = {vi(rec_hyb_t)} cao hơn có ý nghĩa thống kê so với nền Mua lại + Phổ biến; và nhánh đối chiếu LightGBM 37 đặc trưng đạt MAP@12 = {vi(map_lgbm_t)} trên cùng cohort.",
        )
        add_body_p(
            doc,
            "Hạn chế của giải pháp: Một là các phép đo thời gian thực hiện trên chế độ Spark đơn máy local[4] ở hai môi trường khác nhau (Kaggle cho các quy trình quản lý dữ liệu, mô hình ALS, LightGBM và huấn luyện lại mô hình cuối; Windows cho quy trình nạp tăng dần) nên không đại diện cho khả năng mở rộng cụm nhiều nút; hai là cơ chế nhật ký _txn_log dùng hard-link cục bộ, phụ thuộc khả năng lưu tệp trên một máy chủ; ba là mô hình gợi ý còn hạn chế trước nhóm khách hàng cold-start (MAP@12 = 0,00404), chuyển dịch sở thích theo mùa và 3,75% sản phẩm mới chưa có trong lịch sử; bốn là tuần F nằm sau ngày cuối dữ liệu nguồn nên chưa có nhãn để chấm MAP@12/Recall@12; năm là đánh giá chỉ thực hiện trên một tuần kiểm tra T với cohort nhỏ (1.402 khách, khoảng 2% tập khách), bootstrap 300 lần và một hạt giống ngẫu nhiên duy nhất nên kết luận về ý nghĩa thống kê cần được kiểm chứng thêm trên nhiều tuần và nhiều seed.",
        )
        add_body_p(
            doc,
            "Hướng phát triển trong tương lai: Mở rộng triển khai trên cụm Spark đa nút kết hợp Delta Lake phân tán; đánh giá cuốn chiếu đa tuần xuyên qua nhiều mùa và nhiều hạt giống huấn luyện; bổ sung tầng xếp hạng lai hai giai đoạn kết hợp điểm nhân tố ẩn ALS cùng 37 đặc trưng LightGBM; tích hợp đặc trưng ảnh và mô tả văn bản sản phẩm để giải quyết bài toán cold-start và sản phẩm mới; đồng thời ứng dụng chỉ mục vector láng giềng gần đúng (FAISS) phục vụ gợi ý thời gian thực ở quy mô hàng triệu người dùng.",
        )

        # ==================== LÀM VIỆC NHÓM (TRƯỚC TÀI LIỆU THAM KHẢO THEO ĐÚNG MẪU) ====================
        add_chapter_heading(doc, "LÀM VIỆC NHÓM", page_break=True, in_toc=True)
        add_body_p(
            doc,
            "Cách thức làm việc nhóm: Nhóm phân công theo hai mảng kỹ thuật dữ liệu lớn (quản lý dữ liệu và nạp tăng dần) và khai phá gợi ý/ứng dụng (mô hình ALS, đối chứng LightGBM, huấn luyện lại mô hình cuối, Streamlit), quản lý mã nguồn và nhật ký thực nghiệm thống nhất theo mã định danh từng lần chạy, tệp mô tả lần chạy và các ca kiểm tra tự động để các thành viên đối chiếu chéo kết quả trước khi tổng hợp báo cáo.",
            first_line=0.0,
        )
        add_h2(doc, "Phân chia công việc của các thành viên trong nhóm", before=6, in_toc=False)
        add_seq_caption(doc, "Bảng", 1, 9, "Phân chia công việc và tiến độ thực hiện giữa các thành viên", above_table=True)
        add_styled_table(
            doc,
            ["MSSV", "Thành viên", "Nhiệm vụ phụ trách", "Tiến độ"],
            [
                ["................", "........................................", "Khảo sát dữ liệu H&M, xây dựng quy trình quản lý dữ liệu, quy trình nạp tăng dần (nhật ký giao dịch, bố cục lưu trữ) và đo hiệu năng truy vấn.", "Hoàn thành"],
                ["................", "........................................", "Tinh chỉnh mô hình ALS Time30, đối chiếu LightGBM 37 đặc trưng, huấn luyện lại mô hình cuối và xây dựng ứng dụng Streamlit.", "Hoàn thành"],
            ],
            [2.6, 4.1, 6.6, 2.2],
            [WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER],
            font_size=11.0,
        )
        for line in [
            "- Tổng số lần gặp nhau (tính theo buổi): ........ buổi (kết hợp họp trực tuyến và trao đổi trực tiếp).",
            "- Tổng thời gian gặp nhau (tính theo giờ): ........ giờ.",
        ]:
            p = doc.add_paragraph()
            set_para_spacing(p, before=4, after=4, line=1.25, align=WD_ALIGN_PARAGRAPH.LEFT, first_line_cm=0.35)
            set_run_font(p.add_run(line), size=13.0)

        # ==================== TÀI LIỆU THAM KHẢO (ĐÁNH CHỈ MỤC TỪ NHỎ TỚI LỚN THEO THỨ TỰ XUẤT HIỆN) ====================
        ordered_refs = assign_sequential_citations(doc)
        add_chapter_heading(doc, "TÀI LIỆU THAM KHẢO", page_break=True, in_toc=True)
        for num, citation in ordered_refs:
            p = doc.add_paragraph()
            set_para_spacing(p, before=0, after=4.5, line=1.25, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
            p.paragraph_format.left_indent = Cm(0.8)
            p.paragraph_format.first_line_indent = Cm(-0.8)
            set_run_font(p.add_run(f"[{num}] {citation}"), size=12.5)

        # ==================== PHỤ LỤC (NGẮN GỌN HƠN PHẦN CHÍNH, MÃ NGUỒN ĐEN/XÁM THUẦN) ====================
        add_chapter_heading(doc, "PHỤ LỤC", page_break=True, in_toc=True)
        add_h2(doc, "Phụ lục A. Mã nguồn tiêu biểu thực hiện hệ thống", before=4, in_toc=False)
        snip_nb1 = extract_notebook_snippet("NB1_HM_PySpark_Quan_ly_Du_lieu1.ipynb", 9, 0, 26)
        snip_nb1b = extract_notebook_snippet("NB1B_HM_Quan_ly_Giao_dich_Bo_sung.ipynb", 8, 12, 37)
        snip_a5 = extract_notebook_snippet("caitien/a5-als-time30-deep-tuning-vs-repeat.ipynb", 10, 68, 86)
        snip_lgbm = extract_notebook_snippet("caitien/lgbm-standalone-no-als.ipynb", 12, 16, 38)
        snip_demo = extract_py_snippet("hm_demo_data.py", 373, 397)

        add_code_box(doc, "1. Kiểm định cấu trúc CSV và cách ly dòng lỗi (quy trình quản lý dữ liệu)", snip_nb1 + "\n    # ... (rút gọn)")
        add_code_box(doc, "2. Quản lý ảnh chụp phiên bản và commit OCC nguyên tử _txn_log (quy trình nạp tăng dần)", snip_nb1b + "\n    # ... (rút gọn)")
        add_code_box(doc, "3. Huấn luyện ALS-WR trên tín hiệu suy giảm thời gian Time30 (quy trình mô hình ALS)", snip_a5 + "\n    # ... (rút gọn)")
        add_code_box(doc, "4. Huấn luyện đối chứng độc lập LightGBM Ranker", snip_lgbm + "\n    # ... (rút gọn)")
        add_code_box(doc, "5. Suy luận trực tiếp Top-12 từ factor Parquet bằng NumPy trên Streamlit", snip_demo + "\n    # ... (rút gọn)")

        add_h2(doc, "Phụ lục B. Tổng hợp năm lần chạy kiểm chứng và kế hoạch thực thi", before=10, in_toc=False)
        add_body_p(doc, "Bảng 1.10 đối chiếu tên gọi các quy trình dùng trong báo cáo với tên notebook, thư mục kết quả và mã lần chạy tương ứng trong mã nguồn của đồ án.")
        add_seq_caption(doc, "Bảng", 1, 10, "Danh sách năm quy trình thực nghiệm, mã lần chạy và kết quả kiểm tra tự động", above_table=True)
        add_styled_table(
            doc,
            ["Quy trình / Notebook", "Thư mục kết quả", "Mã lần chạy", "Kiểm tra đạt"],
            [
                ["Quản lý và lưu trữ dữ liệu (NB1)", "hm_nb1/", nb1["run_id"], f"{c_nb1}/{c_nb1}"],
                ["Nạp tăng dần và nhật ký OCC (NB1B)", "hm_nb1b/", nb1b["run_id"], f"{c_nb1b}/{c_nb1b}"],
                ["Mô hình ALS Time30 và Lai (A5)", "hm_nb2/", a5["run_id"], f"{c_a5}/{c_a5}"],
                ["Đối chứng LightGBM độc lập (không dùng ALS)", "hm_lgbm_standalone/", lgbm["run_id"], f"{c_lgbm}/{c_lgbm}"],
                ["Huấn luyện lại mô hình cuối, phục vụ tuần F (Train_Final)", "hm_serving/", final["run_id"], f"{c_final}/{c_final}"],
            ],
            [4.5, 3.6, 5.2, 2.2],
            [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER],
            font_size=10.8,
        )
        add_body_p(
            doc,
            f"Ghi chú đối soát tín hiệu: Ngoài 5 lần chạy chính thức nêu trên ({total_checks}/{total_checks} kiểm tra đạt), dữ liệu thực nghiệm của lần chạy khảo sát 5 tín hiệu tương tác gốc "
            f"(mã lần chạy {sig['run_id']}, {sig['checks_passed']}/{sig['checks_total']} kiểm tra đạt, lưu riêng ngoài LATEST.json tại thư mục lưu trữ hm_nb2-20261125T072523Z-1-001) được đọc trực tiếp để kiểm chứng phần khảo sát Time30 trong Hình 1.9 (trái).",
        )

        # ==================== TỰ ĐÁNH GIÁ (CHÍNH XÁC BẢNG Ô GỘP THEO MAUBAOCAOBIGDATA.DOCX) ====================
        add_chapter_heading(doc, "TỰ ĐÁNH GIÁ", page_break=True, in_toc=True)
        rubric_tbl = doc.add_table(rows=10, cols=5)
        rubric_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        rubric_tbl.autofit = False
        r_widths = [1.8, 5.2, 1.9, 1.8, 4.8]
        rubric_data = [
            ["STT", "Nội dung", "Điểm chuẩn", "Tự chấm", "Ghi chú"],
            ["1\n(8.5)", "1.1 Giới thiệu về bài toán", "0.5", "", "Mục 1.1: nêu rõ bài toán, 3 nhóm thách thức 31,78M dòng H&M và ý nghĩa thực tiễn."],
            ["", "1.2 Phân tích yêu cầu của bài toán", "1", "", "Mục 1.2: 6 yêu cầu kỹ thuật, 6 nhóm phương pháp với 15 tài liệu trích dẫn và lý do đề xuất."],
            ["", "1.3 Phương pháp giải quyết bài toán", "1.5", "", "Mục 1.3: Hình 1.1 tự vẽ bằng Word; đầy đủ cơ chế quản lý dữ liệu, nạp tăng dần, ALS, Lai phân tầng và LightGBM và công thức (1.1)–(1.5)."],
            ["", "1.4 Thực nghiệm", "4", "", "Mục 1.4: dữ liệu Kaggle H&M, lý do xử lý, 5 dòng công nghệ, công thức (1.6)–(1.8) & Bootstrap 95%."],
            ["", "1.5 Kết quả đạt được", "1", "", f"Mục 1.5: Bảng 1.2–1.8, Hình 1.2–1.18 (quản lý dữ liệu, nạp tăng dần, mô hình ALS, LightGBM 37 đặc trưng, huấn luyện lại mô hình cuối {total_checks}/{total_checks} kiểm tra, mẫu đúng/sai, demo Streamlit)."],
            ["", "1.6 Kết luận", "0.5", "", "Mục 1.6: tóm tắt kết quả định lượng, nêu 5 hạn chế và 5 hướng phát triển."],
            ["2 (1)", "Báo cáo (chú ý các chú ý 1,2,3,4,5,6,7 ở mẫu báo cáo)", "1đ", "", "Thống nhất chữ đen Times New Roman; công thức/hình/bảng đánh số theo Chương 1; trích dẫn tăng dần [1]–[15]."],
            ["3 (0.5)", "Điểm nhóm (trả lời đầy đủ các câu hỏi trong mục Làm việc nhóm)", "0.5đ", "", "Trình bày đầy đủ tại mục Làm việc nhóm và Bảng 1.9."],
            ["Tổng điểm", "", "", "", ""],
        ]
        for ri, row in enumerate(rubric_tbl.rows):
            prevent_row_split(row)
            if ri == 0:
                row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
            for ci, cell in enumerate(row.cells):
                cell.width = Cm(r_widths[ci])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_borders(cell, color="000000", sz=6 if ri in (0, 9) else 4)
                set_cell_margins(cell, top=75, bottom=75, left=85, right=85)
                if ri == 0:
                    set_cell_shading(cell, "F3F4F6")

        # Exact vertical & horizontal merges matching MauBaocaoBigData.docx
        rubric_tbl.cell(1, 0).merge(rubric_tbl.cell(6, 0))
        rubric_tbl.cell(9, 0).merge(rubric_tbl.cell(9, 2))

        for ri, row_vals in enumerate(rubric_data):
            for ci, text in enumerate(row_vals):
                if (2 <= ri <= 6 and ci == 0) or (ri == 9 and ci in (1, 2)):
                    continue
                cell = rubric_tbl.cell(ri, ci)
                p = cell.paragraphs[0]
                align = (
                    WD_ALIGN_PARAGRAPH.CENTER
                    if (ri == 0 or ci in (0, 2, 3))
                    else WD_ALIGN_PARAGRAPH.LEFT
                )
                set_para_spacing(p, before=0, after=0, line=1.15, align=align, keep_next=(ri < len(rubric_data) - 1))
                set_run_font(p.add_run(text), size=11.0, bold=(ri in (0, 9) or ci == 0))

        p_warn = doc.add_paragraph()
        set_para_spacing(p_warn, before=10, after=4, line=1.2, align=WD_ALIGN_PARAGRAPH.LEFT, first_line_cm=0.0)
        set_run_font(
            p_warn.add_run("Chú ý: Nếu bài không hiện thực được (code không chạy, không có 1.4 + 1.5 + 1.6), chấm tối đa không quá 5 điểm cả Project = 1 + 2 + 3."),
            size=12.0, bold=True, italic=True,
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(output_path)
        print(f"REPORT_SAVED: {output_path} ({output_path.stat().st_size:,} bytes, refs={len(ordered_refs)})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--demo-image", type=Path, default=None)
    args = parser.parse_args()
    demo = args.demo_image
    if demo is None and (DEMO_DIR / "tong_quan.png").exists():
        demo = DEMO_DIR / "tong_quan.png"
    build_report(args.output.resolve(), demo.resolve() if demo else None)


if __name__ == "__main__":
    main()
