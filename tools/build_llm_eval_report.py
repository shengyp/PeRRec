"""Build formal Word (.docx) and PDF (.pdf) report from real RTX 5070 Ti local LLM evaluation results."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Cm, Pt, RGBColor

EVAL_DIR = Path(r"D:\第三个工作\营养大模型调用实测")
JSON_PATH = EVAL_DIR / "eval_results.json"
OUT_DOCX = EVAL_DIR / "营养领域与通用大语言模型本地调用实测报告.docx"
OUT_PDF = EVAL_DIR / "营养领域与通用大语言模型本地调用实测报告.pdf"

FONT_BODY = "宋体"
FONT_HEAD = "黑体"
FONT_LATIN = "Calibri"
FONT_CODE = "Consolas"

COLOR_INK = RGBColor(0x1B, 0x26, 0x31)
COLOR_BLUE = RGBColor(0x16, 0x6C, 0x99)
COLOR_MUTED = RGBColor(0x5A, 0x6B, 0x78)
HEX_HEADER = "166C99"
HEX_SUBBG = "EEF6FB"
HEX_CODEBG = "F5F8FA"
HEX_BORDER = "C7D9E5"

MODEL_ORDER = [
    "FoodyLLM-8B",
    "FoodSEM-LLM",
    "food-Qwen2-VL-2B",
    "Qwen2.5-7B-Instruct",
    "Llama-3-8B-Instruct",
]


def set_run_font(run, font_cn=FONT_BODY, size_pt=10.5, bold=False, color=COLOR_INK, font_latin=FONT_LATIN):
    run.font.name = font_latin
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), font_cn)
    rfonts.set(qn("w:ascii"), font_latin)
    rfonts.set(qn("w:hAnsi"), font_latin)


def set_cell_shading(cell, fill_hex: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(
        parse_xml(
            f'<w:tcMar {nsdecls("w")}>'
            f'<w:top w:w="{top}" w:type="dxa"/>'
            f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
            f'<w:left w:w="{left}" w:type="dxa"/>'
            f'<w:right w:w="{right}" w:type="dxa"/>'
            f"</w:tcMar>"
        )
    )


def set_table_borders(table, color=HEX_BORDER):
    tbl_pr = table._tbl.tblPr
    tbl_pr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:color="{color}"/>'
            f'<w:bottom w:val="single" w:sz="6" w:color="{color}"/>'
            f'<w:insideH w:val="single" w:sz="4" w:color="{color}"/>'
            f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="single" w:sz="4" w:color="{color}"/>'
            f"</w:tblBorders>"
        )
    )


def add_p(doc, text: str, bold_prefix: str = "", size_pt=10.5, indent=True, space_after=5.0):
    parts = [seg for seg in text.split("\n") if seg.strip()] or [text]
    last_p = None
    for idx, seg in enumerate(parts):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.line_spacing = 1.45
        pf.space_before = Pt(1.5 if idx == 0 else 0.5)
        pf.space_after = Pt(space_after if idx == len(parts) - 1 else 3.0)
        if indent:
            pf.first_line_indent = Pt(size_pt * 2)
        if idx == 0 and bold_prefix:
            r0 = p.add_run(bold_prefix)
            set_run_font(r0, FONT_HEAD, size_pt, True, COLOR_INK)
        tokens = seg.split("**")
        for t_idx, tok in enumerate(tokens):
            if not tok:
                continue
            r = p.add_run(tok)
            if t_idx % 2 == 1:
                set_run_font(r, FONT_HEAD, size_pt, True, COLOR_INK)
            else:
                set_run_font(r, FONT_BODY, size_pt, False, COLOR_INK)
        last_p = p
    return last_p


def add_h1(doc, text: str, page_break=False):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = page_break
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 14.0, True, COLOR_BLUE)
    ppr = p._p.get_or_add_pPr()
    ppr.append(parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="3" w:color="{HEX_HEADER}"/></w:pBdr>'))
    return p


def add_h2(doc, text: str):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 11.5, True, COLOR_INK)
    return p


def add_callout(doc, title: str, body: str, bg_hex=HEX_SUBBG):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, bg_hex)
    set_cell_margins(cell, 90, 90, 140, 140)
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_pr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="18" w:color="{HEX_HEADER}"/>'
            f'<w:top w:val="single" w:sz="4" w:color="{HEX_BORDER}"/>'
            f'<w:right w:val="single" w:sz="4" w:color="{HEX_BORDER}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:color="{HEX_BORDER}"/>'
            f"</w:tcBorders>"
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.38
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    r0 = p.add_run(title + "\n")
    set_run_font(r0, FONT_HEAD, 10.0, True, COLOR_BLUE)
    r1 = p.add_run(body)
    set_run_font(r1, FONT_BODY, 9.5, False, COLOR_INK)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(3)


def add_page_number_field(paragraph):
    run = paragraph.add_run()
    set_run_font(run, FONT_LATIN, 9.5, False, COLOR_MUTED)
    for xml in (
        f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>',
        f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>',
        f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>',
        f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>',
    ):
        run._r.append(parse_xml(xml))


def add_hyperlink(paragraph, url: str, text: str | None = None, size_pt: float = 8.5):
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:eastAsia"), FONT_BODY)
    rFonts.set(qn("w:ascii"), FONT_LATIN)
    rFonts.set(qn("w:hAnsi"), FONT_LATIN)
    rPr.append(rFonts)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), HEX_HEADER)
    rPr.append(color)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(size_pt * 2)))
    rPr.append(sz)
    szCs = OxmlElement("w:szCs")
    szCs.set(qn("w:val"), str(int(size_pt * 2)))
    rPr.append(szCs)
    new_run.append(rPr)

    t = OxmlElement("w:t")
    t.text = text or url
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_cell_content(p, val, size_pt: float = 9.0):
    """Render cell text; supports strings or lists of ('text', str) / ('link', label, url) tuples."""
    if isinstance(val, str):
        if val.startswith(("http://", "https://")):
            add_hyperlink(p, val, val, size_pt=min(size_pt, 8.2))
        else:
            r = p.add_run(val)
            set_run_font(r, FONT_BODY, size_pt, False, COLOR_INK)
        return
    for item in val:
        if item[0] == "link":
            add_hyperlink(p, item[2], item[1], size_pt=min(size_pt, 8.2))
        else:
            r = p.add_run(item[1])
            set_run_font(r, FONT_BODY, size_pt, False, COLOR_INK)


def add_styled_table(doc, headers: list[str], rows: list[list], col_widths_cm: list[float], cant_split: bool = False):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, h in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.width = Cm(col_widths_cm[j])
        set_cell_shading(cell, HEX_HEADER)
        set_cell_margins(cell, 80, 80, 90, 90)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        set_run_font(r, FONT_HEAD, 9.5, True, RGBColor(0xFF, 0xFF, 0xFF))
    for i, row in enumerate(rows):
        if cant_split:
            tr_pr = tbl.rows[i + 1]._tr.get_or_add_trPr()
            tr_pr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        bg = "FAFDFE" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row):
            cell = tbl.cell(i + 1, j)
            cell.width = Cm(col_widths_cm[j])
            set_cell_shading(cell, bg)
            set_cell_margins(cell, 70, 70, 90, 90)
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing = 1.32
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            add_cell_content(p, val, size_pt=9.0)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)
    return tbl


def truncate_clean(text: str, limit: int = 560) -> str:
    lines = text.strip().splitlines()
    collapsed: list[str] = []
    prev_norm = None
    repeat_count = 0
    for ln in lines:
        norm = ln.strip()
        if norm and norm == prev_norm:
            repeat_count += 1
            if repeat_count < 3:
                collapsed.append(ln)
        else:
            if repeat_count >= 3:
                collapsed.append(f"……（上述行连续重复输出共 {repeat_count + 1} 次，模型陷入重复循环）")
            collapsed.append(ln)
            prev_norm = norm
            repeat_count = 0
    if repeat_count >= 3:
        collapsed.append(f"……（上述行连续重复输出共 {repeat_count + 1} 次，模型陷入重复循环）")
    t = "\n".join(collapsed).strip()
    if len(t) <= limit:
        return t
    return t[:limit].rstrip() + " ……（输出较长，完整原文见 eval_results.json）"


def build_report():
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    hw = data["hardware"]
    models = data["models"]
    test_cases = data["test_cases"]

    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run("基于营养知识图谱与大语言模型的个性化食谱推荐系统 — 大模型本地调用实测报告")
    set_run_font(hr, FONT_BODY, 8.5, False, COLOR_MUTED)
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(fp)

    # 标题区
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(6)
    p_title.paragraph_format.space_after = Pt(4)
    rt = p_title.add_run("营养领域与通用大语言模型本地调用实测报告")
    set_run_font(rt, FONT_HEAD, 18.0, True, COLOR_INK)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(12)
    rs = p_sub.add_run("（面向“营养食谱问答”模块呈现方式与模型选型参考 · 本机 RTX 5070 Ti 实测）")
    set_run_font(rs, FONT_BODY, 10.5, False, COLOR_MUTED)

    add_callout(
        doc,
        "实测环境与说明",
        f"测试硬件：{hw['gpu']}（显存 {hw['vram_total_gb']} GB）+ 32 GB 内存；软件环境：PyTorch {hw['torch_version']} + Transformers 5.13 + PEFT + bitsandbytes（4-bit NF4 / BF16）。\n"
        "所有 5 个模型均直接从 Hugging Face 拉取开源权重并在本机 GPU 真实推理（共 25 组执行事例），未做任何结果改写或虚构。下文汇总了运行开销、各任务真实输出、问题定位以及问答界面的最终呈现建议。",
    )

    # ==================== 一、实测模型清单与运行开销 ====================
    add_h1(doc, "一、实测开源模型清单与运行开销")
    add_p(
        doc,
        "本次选取了 3 个有真实开源权重可下载的营养/食品领域专用模型（FoodyLLM-8B、FoodSEM-LLM、food-Qwen2-VL-2B），以及 2 个通用基座对照模型（Qwen2.5-7B-Instruct 中文基座、Llama-3-8B-Instruct 英文/多语基座）。除这 5 个本机实测模型外，文献调研中其余仅公开代码未放权重或仅发论文的项目（如 KERL、FoodLMM、NutriGen、FoodSky）在文末另作对比说明。",
    )

    model_links = {
        "FoodyLLM-8B": [
            ("link", "https://huggingface.co/Matej/FoodyLLM", "https://huggingface.co/Matej/FoodyLLM"),
            ("text", "\n代码："),
            ("link", "https://github.com/matejMartinc/FoodyLLM", "https://github.com/matejMartinc/FoodyLLM"),
        ],
        "FoodSEM-LLM": [
            ("link", "https://huggingface.co/Matej/FoodSEM-LLM", "https://huggingface.co/Matej/FoodSEM-LLM"),
            ("text", "\n论文："),
            ("link", "https://arxiv.org/abs/2509.22125", "https://arxiv.org/abs/2509.22125"),
        ],
        "food-Qwen2-VL-2B": [
            ("link", "https://huggingface.co/AdaptLLM/food-Qwen2-VL-2B-Instruct", "https://huggingface.co/AdaptLLM/food-Qwen2-VL-2B-Instruct"),
        ],
        "Qwen2.5-7B-Instruct": [
            ("link", "https://huggingface.co/unsloth/Qwen2.5-7B-Instruct-bnb-4bit", "https://huggingface.co/unsloth/Qwen2.5-7B-Instruct-bnb-4bit"),
            ("text", "\n原版："),
            ("link", "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct", "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct"),
        ],
        "Llama-3-8B-Instruct": [
            ("link", "https://huggingface.co/unsloth/llama-3-8b-Instruct-bnb-4bit", "https://huggingface.co/unsloth/llama-3-8b-Instruct-bnb-4bit"),
            ("text", "\n原版："),
            ("link", "https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct", "https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct"),
        ],
    }

    summary_rows = []
    for name in MODEL_ORDER:
        m = models[name]
        avg_lat = sum(c["latency_s"] for c in m["cases"]) / len(m["cases"])
        avg_tps = sum(c["tokens_per_sec"] for c in m["cases"]) / len(m["cases"])
        summary_rows.append([
            name,
            m["role"],
            model_links[name],
            m["quant"],
            f"{m['peak_vram_gb']:.2f} GB",
            f"{avg_lat:.2f} s",
            f"{avg_tps:.1f} tok/s",
        ])
    add_styled_table(
        doc,
        ["模型名称", "定位", "开源权重与论文/代码链接", "精度/加载", "峰值显存", "平均耗时", "生成速度"],
        summary_rows,
        [2.3, 2.5, 5.1, 2.1, 1.5, 1.4, 1.7],
    )
    add_p(
        doc,
        "从资源开销看，5 个模型在单张 RTX 5070 Ti 上均只需 4.8～5.7 GB 显存，单次推理耗时大多在 1～10 秒之间，生成速度达到 24～59 tokens/s；其中 FoodyLLM-8B 和 FoodSEM-LLM 共享同一个 Llama-3-8B 4-bit 基座，只需在推理时动态挂载约 160 MB 的 LoRA 权重即可切换，部署和切换开销很低。",
    )

    # ==================== 二、统一测试场景设计 ====================
    add_h1(doc, "二、统一测试场景设计（T1～T5）")
    add_p(
        doc,
        "为全面检验各模型在营养计算、健康评级、知识图谱实体对齐、中文自由问答和知识图谱 RAG 协同问答上的真实表现，设计了以下 5 个覆盖系统核心环节的测试题目，所有 5 个模型均使用完全相同的输入提示词、关闭随机采样（do_sample=False）执行推理：",
    )
    tc_rows = [[tc["id"].split("_")[0], tc["title"], tc["category"], tc["ground_truth"]] for tc in test_cases]
    add_styled_table(
        doc,
        ["编号", "测试任务", "考察方向", "对照基准 / 核查要点"],
        tc_rows,
        [1.2, 3.8, 2.6, 9.0],
    )

    # ==================== 三、五组任务的真实执行事例对比 ====================
    add_h1(doc, "三、各模型真实执行事例与效果对比", page_break=True)

    case_analysis = {
        "T1_nutrient_estimation": (
            "本例对应系统内置“豆腐西兰花藜麦”食谱，USDA 标准库精确核算结果为每 100 g 约 94.67 kcal、蛋白质 5.10 g、脂肪 4.10 g。\n"
            "实测结论：所有 5 个模型直接估算食谱营养值时都存在明显数值偏差——FoodyLLM-8B 格式最紧凑（仅 2.15 秒、52 token 直接给出 6 项数值），但能量偏高至 173 kcal；food-Qwen2-VL-2B 出现严重幻觉（把 160g 豆腐算成 1000 kcal）；FoodSEM-LLM 偏离至列举大量维生素；通用模型 Llama-3-8B 和 Qwen2.5-7B 试图分步算，但篇幅冗长且单食材数值仍靠记忆估算。这说明：精确营养计算必须由系统后端按 USDA/营养表确定性算出，不能交给纯 LLM 拍脑袋估算。"
        ),
        "T2_traffic_light": (
            "本例测试英国/国际通用的交通灯营养健康标签分类（脂肪、饱和脂肪、糖、盐四项分绿/黄/红三档）。\n"
            "实测结论：营养领域专用模型优势明显。FoodyLLM-8B（0.98 秒）和 FoodSEM-LLM（0.74 秒）都在 1 秒内直接输出干净、准确、可直接被前端解析渲染的 4 项 Green 标签；food-Qwen2-VL-2B 也给出了正确结论和简短解释（1.61 秒）。反观通用模型，Llama-3-8B 写了 340 token 却把 1 g 盐误判成 RED，Qwen2.5-7B 写了 380 token 还在列公式尚未得出最终标签。"
        ),
        "T3_food_entity_linking": (
            "本例测试食品命名实体识别与 Hansard 标准食品分类本体链接，直接关系到营养知识图谱里的食材实体标准化。\n"
            "实测结论：只有营养/食品领域微调模型具备这项专业能力。FoodSEM-LLM（4.08 秒）和 FoodyLLM-8B（5.20 秒）准确输出了真实的 Hansard 食品分类编码（如 AG.01.d.07 [Seafood]、AG.01.h.02.c [Leaf vegetables]、AG.01.h.02.g [Pulse]、AG.01.f [Fat/oil]），可直接写入知识图谱作为实体类型属性。通用模型 Qwen2.5-7B 直接拒答（误以为 Hansard 仅是英国议会语料），Llama-3-8B 则编造了非标准路径，food-Qwen2-VL-2B 只重复了原词。"
        ),
        "T4_zh_personalized_qa": (
            "本例直接按用户在本系统“营养食谱问答”里提出多约束中文需求（550 kcal、蛋白 ≥ 35 g、低钠 ≤ 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼），且不向模型提供系统检索上下文。\n"
            "实测结论：暴露出两个关键问题——① 语言退化：英文语料微调的 FoodyLLM-8B、FoodSEM-LLM 无法用中文作答（前者输出英文长调料单，后者陷入 0.5 g 死循环）；2B 的 food-Qwen2-VL-2B 也出现 `- 100 g` 重复退化；② 中文模型虽流利但存在“迎合式数值幻觉”：Qwen2.5-7B-Instruct（7.24 秒）中文表达很好、也正确排除了三文鱼并包含豆腐和羽衣甘蓝，但它给 150g 豆腐 + 200g 羽衣甘蓝标称了“蛋白质 38 g、热量 550 kcal”（实际 150g 豆腐仅约 15g 蛋白，热量不到 250 kcal），属于为凑齐用户条件而编造数字。"
        ),
        "T5_zh_kg_rag_qa": (
            "本例将咱们系统真实检索出的营养知识图谱四元组（羽衣甘蓝/菠菜/豆腐关联与置信度）以及后端精确算好的食谱六项营养值注入提示词，检验“营养知识图谱 + 精确验算 + LLM”协同问答效果。\n"
            "实测结论：接入系统检索与精确验算数据后，效果产生质的飞跃。全部 5 个模型都 100% 忠实保留了精确营养数值（551.72 kcal / 46.36 g 蛋白质 / 13.76 g 脂肪 / 59.56 g 碳水 / 4.32 g 膳食纤维 / 128.76 mg 钠），零数值篡改。其中 Qwen2.5-7B-Instruct（7.34 秒）中文组织最自然、结构清晰；food-Qwen2-VL-2B（2B 小模型）也能在中文 RAG 上下文约束下输出规范的推荐说明；FoodSEM-LLM 在中文指令下也直接复述了完整图谱三元组与精确营养值。"
        ),
    }

    for idx, tc in enumerate(test_cases, 1):
        cid = tc["id"]
        add_h2(doc, f"3.{idx}  用例 {idx}：{tc['title']}")
        add_callout(doc, f"输入提示词（{cid}）", tc["prompt"] + f"\n\n【核查基准】{tc['ground_truth']}", bg_hex=HEX_CODEBG)

        rows = []
        for mname in MODEL_ORDER:
            m = models[mname]
            c = next(x for x in m["cases"] if x["case_id"] == cid)
            rows.append([
                f"{mname}\n({c['latency_s']}s / {c['tokens_per_sec']} tok/s)",
                truncate_clean(c["response"], 520),
            ])
        add_styled_table(doc, ["模型与耗时", "本机真实执行输出（原文）"], rows, [3.6, 13.0])
        add_p(doc, case_analysis[cid], bold_prefix="本组实测分析：", indent=False, space_after=8.0)

    # ==================== 四、综合能力对比与适用定位 ====================
    add_h1(doc, "四、模型综合能力对比矩阵与选型结论", page_break=True)
    add_p(
        doc,
        "综合 25 组真实执行结果，没有任何一个单一模型能把“食品本体链接、健康标签分类、精确营养计算、中文自然语言多轮问答”全部做到最好，各模型呈现非常清晰的能力互补：",
    )
    matrix_rows = [
        ["FoodyLLM-8B", "营养领域 LoRA", "★★☆（格式好但数值偏）", "★★★（极快准确）", "★★★（标准编码）", "★☆☆（英文为主）", "★★☆（英文保真）", "适合做后端红绿灯评级与英文营养标签"],
        ["FoodSEM-LLM", "食品实体 LoRA", "★☆☆（易跑题）", "★★★（0.74s 极快）", "★★★（最精准）", "★☆☆（易循环）", "★★☆（保留三元组）", "适合做知识图谱导入前的食材实体标准化"],
        ["food-Qwen2-VL-2B", "食品多模态 2B", "★☆☆（数值幻觉大）", "★★★（准确带解释）", "★☆☆（仅提取词）", "★☆☆（易重复）", "★★☆（中文通顺）", "适合轻量图文识别/配图食谱辅助说明"],
        ["Qwen2.5-7B-Instruct", "中文通用 7B", "★★☆（分步但不准）", "★★☆（冗长易截断）", "★☆☆（不识分类法）", "★★☆（流利但编数）", "★★★（最佳中文呈现）", "最适合作为中文知识图谱 RAG 问答主模型"],
        ["Llama-3-8B-Instruct", "多语通用 8B", "★☆☆（算错公式）", "★☆☆（盐分误判红）", "★☆☆（编造路径）", "★☆☆（切回英文）", "★★★（中文保真好）", "仅作英文基座对照，不建议直连中文问答"],
    ]
    add_styled_table(
        doc,
        ["模型", "类型", "T1 数值估算", "T2 健康评级", "T3 实体链接", "T4 中文直答", "T5 KG+RAG", "系统内推荐分工"],
        matrix_rows,
        [2.3, 1.8, 2.0, 2.0, 2.0, 2.0, 2.0, 2.5],
    )
    add_p(
        doc,
        "补充说明：本次调研的另外几篇代表性营养论文中，KERL（ACL 2025，Phi-3-mini + FoodKG）、Food-R1（HUSTVL）、FoodLMM（IEEE TMM）和 NutriGen（USDA 膳食计划）虽公开了实验代码但未直接托管开箱即用的推理权重；中科院计算所 FoodSky（arXiv:2406.10261）原 GitHub 仓库目前不可访问。下表汇总了上述相关营养项目的核验链接，供老师后续查阅：",
    )
    ref_rows = [
        [
            "KERL（ACL 2025）",
            "知识图谱 + Phi-3-mini LoRA 个性化食谱推荐",
            [
                ("text", "论文："), ("link", "https://arxiv.org/abs/2505.14629", "https://arxiv.org/abs/2505.14629"),
                ("text", "\n代码："), ("link", "https://github.com/mohbattharani/KERL", "https://github.com/mohbattharani/KERL"),
            ],
            "公开代码，需自训权重",
        ],
        [
            "Food-R1（HUSTVL）",
            "强化学习多任务食品视觉语言模型",
            [
                ("text", "论文："), ("link", "https://arxiv.org/abs/2606.04986", "https://arxiv.org/abs/2606.04986"),
                ("text", "\n代码："), ("link", "https://github.com/hustvl/Food-R1", "https://github.com/hustvl/Food-R1"),
            ],
            "公开代码仓库",
        ],
        [
            "FoodLMM（IEEE TMM）",
            "复旦/SMU 通用食品多模态大模型",
            [
                ("text", "论文："), ("link", "https://arxiv.org/abs/2312.14991", "https://arxiv.org/abs/2312.14991"),
                ("text", "\n代码："), ("link", "https://github.com/YuehaoYin/FoodLMM", "https://github.com/YuehaoYin/FoodLMM"),
            ],
            "公开代码，需自行组装基座",
        ],
        [
            "NutriGen（USDA）",
            "结合 USDA 数据库的个性化膳食计划生成",
            [
                ("text", "论文："), ("link", "https://arxiv.org/abs/2502.20601", "https://arxiv.org/abs/2502.20601"),
                ("text", "\n代码："), ("link", "https://github.com/SamanKhamesian/NutriGen", "https://github.com/SamanKhamesian/NutriGen"),
            ],
            "公开代码，未托管微调权重",
        ],
        [
            "FoodSky（中科院计算所）",
            "中文食品与营养领域专用大模型",
            [
                ("text", "论文："), ("link", "https://arxiv.org/abs/2406.10261", "https://arxiv.org/abs/2406.10261"),
                ("text", "\n（原 GitHub 链接 LanceZPF/FoodSky 当前返回 404）"),
            ],
            "仅可查阅论文 PDF",
        ],
    ]
    add_styled_table(
        doc,
        ["模型 / 项目", "研究方向", "核验论文与开源链接", "当前获取状态"],
        ref_rows,
        [2.8, 3.6, 7.6, 2.6],
        cant_split=True,
    )

    # ==================== 五、对“营养食谱问答”模块最终呈现方式的建议 ====================
    add_h1(doc, "五、关于“营养食谱问答”最终呈现形式的建议（供老师斟酌）")
    add_p(
        doc,
        "结合上面 25 组真实调用结果，纯大模型直答存在“数值幻觉”和“英文领域模型中文退化”两个硬伤，而“营养知识图谱 + 后端精确验算 + 大语言模型”的协同模式（T5）表现最稳。为了在最终系统中把“营养食谱问答”的效果和创新点充分表现出来，提出以下 3 点具体界面与交互设计方案供老师定夺：",
    )
    add_p(
        doc,
        "不要只展示一大段纯文本聊天。每轮回答拆成两部分呈现：① 上半部分由系统后端渲染**结构化食谱营养卡片**（列出精确食材克重、六项营养值、红绿灯健康评级徽章，其中营养值由系统锁定、红绿灯标签可由 FoodyLLM-8B 生成），确保零数值幻觉；② 下半部分由所选中文大模型（如 DeepSeek-V3.2 或本地 Qwen2.5-7B-Instruct）基于检索到的知识图谱和精确数值生成自然语言推荐理由、烹饪思路与饮食微调建议。",
        bold_prefix="建议 1：采用“结构化营养卡片 + 大模型解释文本”的双层回答样式。",
    )
    add_p(
        doc,
        "目前问答页右侧只展示了“候选食谱列表”。建议升级为两个紧凑区块：① **命中的营养知识图谱证据**（列出本次问答引用了哪几条四元组、关系与置信度，例如“羽衣甘蓝 —[食材类别]→ 绿叶蔬菜 91%”）；② **候选食谱与精确营养对照**，让评审专家一眼看出回答不是大模型瞎编的，而是有知识图谱和数据验算托底的。",
        bold_prefix="建议 2：右侧“回答依据”栏同步显式展示“知识图谱依据 + 候选食谱”。",
    )
    add_p(
        doc,
        "在问答界面提供可选的“模式切换”（普通问答 / 效果对比模式），支持同一道营养问题并排展示：① 不同模型（如领域专用模型 FoodyLLM / 本地 Qwen2.5-7B / 云端 DeepSeek）的输出差异；或 ②“无知识图谱纯 LLM 直答”与“知识图谱 + 精确验算增强回答”的对比。这能非常直观地体现“营养知识图谱 + 大语言模型”协同架构的价值。",
        bold_prefix="建议 3：可选增加“多模型 / 增强前后对比视图”以突出系统特色。",
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved DOCX: {OUT_DOCX}", flush=True)


def export_pdf():
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        wdoc = word.Documents.Open(str(OUT_DOCX.resolve()))
        time.sleep(0.5)
        wdoc.Fields.Update()
        wdoc.Repaginate()
        pages = wdoc.ComputeStatistics(2)
        wdoc.Save()
        wdoc.ExportAsFixedFormat(
            OutputFileName=str(OUT_PDF.resolve()),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,
            CreateBookmarks=1,
        )
        print(f"[OK] Exported PDF: {OUT_PDF} ({pages} pages)", flush=True)
        wdoc.Close(SaveChanges=False)
    finally:
        word.Quit()


if __name__ == "__main__":
    build_report()
    export_pdf()
