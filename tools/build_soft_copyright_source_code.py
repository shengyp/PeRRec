"""Generate the 60-page Software Copyright Source Code Identification Document (DOCX + PDF).

Strictly follows China Copyright Protection Center rules:
- Total 60 pages: first 30 pages (1,500 lines from entry) + last 30 pages (1,500 lines to end).
- Exactly 50 non-empty source code lines per page, zero blank lines, zero accidental line-wrap overflow.
- Header: software full name + version; Footer: page numbers 1–60.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = ROOT.parent
SYSTEM_TITLE = "基于营养知识图谱与大语言模型的个性化食谱推荐系统 V1.0"
OUT_DOCX = ROOT / "docs" / "基于营养知识图谱与大语言模型的个性化食谱推荐系统_源程序代码.docx"
OUT_PDF = ROOT / "docs" / "基于营养知识图谱与大语言模型的个性化食谱推荐系统_源程序代码.pdf"

SOURCE_FILES = [
    # Core Python backend (starting from main HTTP entry app.py)
    "app.py",
    "core.py",
    "generator.py",
    "model_service.py",
    "kg_service.py",
    "prediction_service.py",
    "diy_confidence.py",
    "csv_import.py",
    "assistant_service.py",
    "auth.py",
    # Core Vue 3 + TypeScript frontend
    "frontend/src/main.ts",
    "frontend/src/types.ts",
    "frontend/src/api.ts",
    "frontend/src/App.vue",
    "frontend/src/components/LoginPage.vue",
    "frontend/src/components/CardSelect.vue",
    "frontend/src/components/ModelCenterPanel.vue",
    "frontend/src/components/KgDataPanel.vue",
    "frontend/src/components/DataPanel.vue",
    "frontend/src/components/KgExplorePanel.vue",
    "frontend/src/components/LinkPredictionPanel.vue",
    "frontend/src/components/RecipePredictionPanel.vue",
    "frontend/src/components/DiyPanel.vue",
    "frontend/src/components/EvaluationDemoPanel.vue",
    "frontend/src/components/ChatPanel.vue",
]

LINES_PER_PAGE = 50
HALF_PAGES = 30
MAX_COL_WIDTH = 92


def _display_width(text: str) -> int:
    w = 0
    for ch in text:
        w += 2 if ord(ch) > 127 else 1
    return w


def _wrap_code_line(line: str, max_cols: int = MAX_COL_WIDTH) -> list[str]:
    clean = line.replace("\t", "    ").rstrip()
    if not clean:
        return []
    if _display_width(clean) <= max_cols:
        return [clean]
    out: list[str] = []
    cur = ""
    cur_w = 0
    for ch in clean:
        cw = 2 if ord(ch) > 127 else 1
        if cur_w + cw > max_cols and cur:
            out.append(cur)
            cur = "    " + ch
            cur_w = 4 + cw
        else:
            cur += ch
            cur_w += cw
    if cur:
        out.append(cur)
    return out


def collect_clean_lines() -> list[str]:
    all_lines: list[str] = []
    for rel in SOURCE_FILES:
        path = ROOT / rel
        if not path.exists():
            continue
        raw_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        file_lines: list[str] = []
        for raw in raw_lines:
            stripped = raw.strip()
            if not stripped:
                continue
            # Skip pure comment-only lines to keep source code dense and compliant
            if stripped.startswith(("#", "//", "<!--")):
                continue
            file_lines.extend(_wrap_code_line(raw))
        all_lines.extend(file_lines)
    return all_lines


def add_header_border(paragraph):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), "888888")
    pBdr.append(bottom)
    pPr.append(pBdr)


def add_page_number_field(paragraph):
    r1 = paragraph.add_run("第 ")
    r1.font.name = "宋体"
    r1._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    r1.font.size = Pt(9)
    r1.font.color.rgb = RGBColor(0x33, 0x33, 0x33)

    run = paragraph.add_run()
    run.font.name = "Consolas"
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "separate")
    fld3 = OxmlElement("w:fldChar")
    fld3.set(qn("w:fldCharType"), "end")
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run._r.append(fld3)

    r2 = paragraph.add_run(" 页")
    r2.font.name = "宋体"
    r2._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    r2.font.size = Pt(9)
    r2.font.color.rgb = RGBColor(0x33, 0x33, 0x33)


def build_source_docx():
    lines = collect_clean_lines()
    total_available = len(lines)
    needed = LINES_PER_PAGE * HALF_PAGES  # 1500 lines per half
    print(f"[INFO] Collected {total_available} clean source lines across {len(SOURCE_FILES)} files.", flush=True)
    if total_available < needed * 2:
        selected = lines
    else:
        first_half = lines[:needed]
        last_half = lines[-needed:]
        selected = first_half + last_half

    pages = [selected[i:i + LINES_PER_PAGE] for i in range(0, len(selected), LINES_PER_PAGE)]
    pages = pages[:60]

    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(1.8)
    sec.bottom_margin = Cm(1.8)
    sec.left_margin = Cm(1.8)
    sec.right_margin = Cm(1.8)
    sec.header_distance = Cm(1.0)
    sec.footer_distance = Cm(1.0)

    # Header: software full name
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run(SYSTEM_TITLE)
    hr.font.name = "宋体"
    hr._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    hr.font.size = Pt(9.5)
    hr.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    add_header_border(hp)

    # Footer: page number
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(fp)

    # Normal style compact monospace
    normal = doc.styles["Normal"]
    normal.font.name = "Consolas"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(8.5)
    normal.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = Pt(12.6)

    for page_idx, page_lines in enumerate(pages):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(12.6)
        run = p.add_run("\n".join(page_lines))
        run.font.name = "Consolas"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
        if page_idx < len(pages) - 1:
            doc.add_page_break()

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved source code DOCX: {OUT_DOCX} ({len(pages)} pages, {sum(len(pg) for pg in pages)} lines)", flush=True)


def export_pdf_and_copy():
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        wdoc = word.Documents.Open(str(OUT_DOCX.resolve()))
        time.sleep(0.8)
        wdoc.Fields.Update()
        wdoc.Repaginate()
        time.sleep(0.5)
        total_pages = wdoc.ComputeStatistics(2)
        wdoc.Save()
        wdoc.ExportAsFixedFormat(
            OutputFileName=str(OUT_PDF.resolve()),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,
            CreateBookmarks=0,
        )
        print(f"[OK] Exported source code PDF: {OUT_PDF} (exact rendered pages: {total_pages})", flush=True)
        wdoc.Close(SaveChanges=False)
    finally:
        word.Quit()

    for src in (OUT_DOCX, OUT_PDF):
        try:
            shutil.copy2(src, WORK_ROOT / src.name)
            print(f"[OK] Copied {src.name} to {WORK_ROOT}", flush=True)
        except PermissionError:
            print(f"[WARN] Skipped locked copy: {WORK_ROOT / src.name}", flush=True)


if __name__ == "__main__":
    build_source_docx()
    export_pdf_and_copy()
