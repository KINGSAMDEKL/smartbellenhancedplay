#!/usr/bin/env python3
"""Build a professional .docx of the SmartBell FYP report.

Pipeline:
  1. pandoc converts the markdown to a raw .docx (real Word tables + inline images).
  2. python-docx post-processes it:
       - Times New Roman 12pt, 1.5 line spacing everywhere
       - heading styles (TNR, sized, coloured)
       - professional coloured/styled tables (header shading, banded rows, borders)
       - centred, page-fitted images
       - Figure / Table captions styled (Caption / TableCaption) so Word can build LOF/LOT
       - automatic TOC / List of Figures / List of Tables Word fields
       - page breaks before every major section, A4 page, 1-inch margins
       - fields set to refresh on open
"""
import os
import re
import subprocess
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
MD = os.path.join(HERE, "GROUP_13_FINAL_YEAR_REPORT_v5.md")
RAW = os.path.join(HERE, "report_raw.docx")
OUT = os.path.join(HERE, "GROUP_13_FINAL_YEAR_REPORT_v5.docx")

FONT = "Times New Roman"
BODY_PT = 12.0
TABLE_PT = 10.5
CAPTION_PT = 11.0

# Palette (professional blues/greys)
HEADER_FILL = "1F4E79"      # dark blue header row
HEADER_TEXT = RGBColor(0xFF, 0xFF, 0xFF)
BAND_FILL = "DCE6F1"        # light blue banding
H1_COLOR = RGBColor(0x1F, 0x30, 0x64)
H2_COLOR = RGBColor(0x1F, 0x4E, 0x79)
H3_COLOR = RGBColor(0x2E, 0x54, 0x96)
BORDER_COLOR = "8EAADB"

MAX_IMG_WIDTH = Inches(6.2)

# Front-matter H2 headings that should NOT start a new page (part of title page)
TITLE_PAGE_H2 = {"THE COLLEGE OF INFORMATICS AND VIRTUAL EDUCATION"}


# --------------------------------------------------------------------------- #
# Step 1: pandoc
# --------------------------------------------------------------------------- #
def run_pandoc():
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.local/bin") + os.pathsep + env.get("PATH", "")
    cmd = [
        "pandoc", MD,
        "-f", "markdown-implicit_figures",
        "-t", "docx",
        "-o", RAW,
        "--resource-path", HERE,
    ]
    print("Running pandoc ...")
    subprocess.run(cmd, check=True, env=env, cwd=HERE)
    print("  wrote", RAW)


# --------------------------------------------------------------------------- #
# XML helpers
# --------------------------------------------------------------------------- #
def set_run_font(run, name=FONT, size=None, bold=None, color=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def shade_cell(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = tcpr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcpr.append(shd)
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=40, bottom=40, left=80, right=80):
    tcpr = cell._tc.get_or_add_tcPr()
    m = OxmlElement("w:tcMar")
    for tag, val in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        e = OxmlElement(f"w:{tag}")
        e.set(qn("w:w"), str(val))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tcpr.append(m)


def set_table_borders(table, color=BORDER_COLOR, sz=6):
    tblpr = table._element.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        borders.append(e)
    tblpr.append(borders)


def repeat_header_row(row):
    trpr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader")
    h.set(qn("w:val"), "true")
    trpr.append(h)


# --------------------------------------------------------------------------- #
# Step 2a: base styles
# --------------------------------------------------------------------------- #
def style_base(doc):
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(BODY_PT)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)
    pf = normal.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = 1.5
    pf.space_after = Pt(6)

    heads = {
        "Heading 1": (16, True, H1_COLOR),
        "Heading 2": (15, True, H2_COLOR),
        "Heading 3": (13, True, H3_COLOR),
        "Heading 4": (12, True, H3_COLOR),
    }
    for name, (sz, bold, col) in heads.items():
        try:
            st = doc.styles[name]
        except KeyError:
            continue
        st.font.name = FONT
        st.font.size = Pt(sz)
        st.font.bold = bold
        st.font.color.rgb = col
        rpr = st.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), FONT)
        st.paragraph_format.space_before = Pt(12)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.keep_with_next = True


def ensure_caption_styles(doc):
    """Ensure 'Caption' (figures) and 'TableCaption' (tables) paragraph styles exist."""
    from docx.enum.style import WD_STYLE_TYPE

    styles = doc.styles
    for name in ("Caption", "TableCaption"):
        try:
            st = styles[name]
        except KeyError:
            st = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        st.font.name = FONT
        st.font.size = Pt(CAPTION_PT)
        st.font.italic = True
        st.font.bold = False
        st.font.color.rgb = RGBColor(0x40, 0x40, 0x40)
        rpr = st.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), FONT)
        st.paragraph_format.line_spacing = 1.0
        st.paragraph_format.space_before = Pt(4)
        st.paragraph_format.space_after = Pt(10)
        st.paragraph_format.keep_with_next = False


# --------------------------------------------------------------------------- #
# Step 2b: tables
# --------------------------------------------------------------------------- #
def style_tables(doc):
    n = 0
    for table in doc.tables:
        n += 1
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = True
        try:
            table.style = "Table Grid"
        except Exception:
            pass
        set_table_borders(table)

        rows = table.rows
        for r_idx, row in enumerate(rows):
            is_header = r_idx == 0
            for cell in row.cells:
                set_cell_margins(cell)
                if is_header:
                    shade_cell(cell, HEADER_FILL)
                elif r_idx % 2 == 0:
                    shade_cell(cell, BAND_FILL)
                # vertical centring
                tcpr = cell._tc.get_or_add_tcPr()
                va = OxmlElement("w:vAlign")
                va.set(qn("w:val"), "center")
                tcpr.append(va)
                for para in cell.paragraphs:
                    para.paragraph_format.line_spacing = 1.0
                    para.paragraph_format.space_after = Pt(2)
                    para.paragraph_format.space_before = Pt(2)
                    if not para.runs and para.text:
                        para.add_run(para.text)
                    for run in para.runs:
                        if is_header:
                            set_run_font(run, size=TABLE_PT, bold=True, color=HEADER_TEXT)
                        else:
                            set_run_font(run, size=TABLE_PT)
        if rows:
            repeat_header_row(rows[0])
    print(f"  styled {n} tables")
    return n


# --------------------------------------------------------------------------- #
# Step 2c: images
# --------------------------------------------------------------------------- #
def resize_images(doc):
    count = 0
    for shape in doc.inline_shapes:
        try:
            w = shape.width
            h = shape.height
            if w and w > MAX_IMG_WIDTH:
                ratio = MAX_IMG_WIDTH / w
                shape.width = int(MAX_IMG_WIDTH)
                shape.height = int(h * ratio)
            count += 1
        except Exception:
            pass
    # centre any paragraph that contains a drawing
    for para in doc.paragraphs:
        if para._p.findall(".//" + qn("w:drawing")):
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.paragraph_format.space_before = Pt(6)
            para.paragraph_format.space_after = Pt(2)
    print(f"  sized {count} images")
    return count


# --------------------------------------------------------------------------- #
# Step 2d: captions
# --------------------------------------------------------------------------- #
FIG_RE = re.compile(r"^Figure\s+\d+[:.]", re.IGNORECASE)
TAB_RE = re.compile(r"^Table\s+\d+[:.]", re.IGNORECASE)


def style_captions(doc):
    figs = tabs = 0
    for para in doc.paragraphs:
        txt = para.text.strip()
        if FIG_RE.match(txt):
            para.style = doc.styles["Caption"]
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in para.runs:
                set_run_font(run, size=CAPTION_PT)
                run.font.italic = True
            figs += 1
        elif TAB_RE.match(txt):
            para.style = doc.styles["TableCaption"]
            para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for run in para.runs:
                set_run_font(run, size=CAPTION_PT, bold=False)
                run.font.italic = True
            tabs += 1
    print(f"  styled {figs} figure captions, {tabs} table captions")
    return figs, tabs


# --------------------------------------------------------------------------- #
# Step 2e: TOC / LOF / LOT fields
# --------------------------------------------------------------------------- #
def make_field(paragraph, instr, placeholder):
    for r in list(paragraph.runs):
        r._element.getparent().remove(r._element)
    p = paragraph._p

    def _run():
        r = OxmlElement("w:r")
        p.append(r)
        return r

    r1 = _run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "begin")
    r1.append(fc)

    r2 = _run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r2.append(it)

    r3 = _run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "separate")
    r3.append(fc)

    r4 = _run()
    t = OxmlElement("w:t")
    t.text = placeholder
    r4.append(t)

    r5 = _run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "end")
    r5.append(fc)


def insert_fields(doc):
    paras = doc.paragraphs
    targets = {
        "TABLE OF CONTENTS": ('TOC \\o "1-3" \\h \\z \\u',
                              "Right-click and choose 'Update Field' to build the table of contents."),
        "LIST OF FIGURES": ('TOC \\h \\z \\t "Caption,1"',
                            "Right-click and choose 'Update Field' to build the list of figures."),
        "LIST OF TABLES": ('TOC \\h \\z \\t "Table Caption,1"',
                           "Right-click and choose 'Update Field' to build the list of tables."),
    }
    done = set()
    for i, para in enumerate(paras):
        heading = para.text.strip().upper()
        if heading in targets and heading not in done:
            # the following non-empty paragraph is the placeholder
            for j in range(i + 1, min(i + 4, len(paras))):
                nxt = paras[j]
                if nxt.text.strip():
                    instr, placeholder = targets[heading]
                    make_field(nxt, instr, placeholder)
                    done.add(heading)
                    break
    print(f"  inserted fields: {sorted(done)}")
    return done


def set_update_fields_on_open(doc):
    settings = doc.settings.element
    existing = settings.find(qn("w:updateFields"))
    if existing is None:
        uf = OxmlElement("w:updateFields")
        uf.set(qn("w:val"), "true")
        settings.insert(0, uf)


# --------------------------------------------------------------------------- #
# Step 2f: page setup & breaks
# --------------------------------------------------------------------------- #
def setup_pages(doc):
    for section in doc.sections:
        section.page_height = Inches(11.69)  # A4
        section.page_width = Inches(8.27)
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)


def add_page_breaks(doc):
    breaks = 0
    first_h2_seen = False
    for para in doc.paragraphs:
        style = (para.style.name or "")
        txt = para.text.strip()
        if style == "Heading 2":
            if txt.upper() in {s.upper() for s in TITLE_PAGE_H2}:
                continue
            para.paragraph_format.page_break_before = True
            breaks += 1
    print(f"  set page-break-before on {breaks} section headings")


def _set_outline_level(para, level):
    """Override a paragraph's outline level (9 = body text, excluded from TOC)."""
    ppr = para._p.get_or_add_pPr()
    ol = ppr.find(qn("w:outlineLvl"))
    if ol is None:
        ol = OxmlElement("w:outlineLvl")
        ppr.append(ol)
    ol.set(qn("w:val"), str(level))


def centre_title_page(doc):
    """Centre the title-page paragraphs and drop them from the TOC outline."""
    for para in doc.paragraphs:
        style = para.style.name or ""
        if style == "Heading 2" and para.paragraph_format.page_break_before:
            break
        if para._p.findall(".//" + qn("w:tbl")):
            continue
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if style.startswith("Heading"):
            _set_outline_level(para, 9)  # keep visual style, exclude from TOC


def exclude_front_matter_from_toc(doc):
    """Keep the TOC/LOF/LOT/abbreviation headings out of the generated TOC."""
    exclude = {
        "TABLE OF CONTENTS",
        "LIST OF FIGURES",
        "LIST OF TABLES",
        "LIST OF ABBREVIATIONS",
    }
    for para in doc.paragraphs:
        if para.text.strip().upper() in exclude and (para.style.name or "").startswith("Heading"):
            _set_outline_level(para, 9)


# --------------------------------------------------------------------------- #
def main():
    run_pandoc()
    doc = Document(RAW)
    print("Post-processing ...")
    setup_pages(doc)
    style_base(doc)
    ensure_caption_styles(doc)
    style_captions(doc)
    style_tables(doc)
    resize_images(doc)
    insert_fields(doc)
    add_page_breaks(doc)
    centre_title_page(doc)
    exclude_front_matter_from_toc(doc)
    set_update_fields_on_open(doc)
    doc.save(OUT)
    print("Saved", OUT)


if __name__ == "__main__":
    main()
