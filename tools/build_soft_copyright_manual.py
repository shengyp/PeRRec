"""Generate the Software Copyright Operation Manual (DOCX + PDF) in plain, non-template engineering prose."""
from __future__ import annotations

from pathlib import Path
import shutil
import struct
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "docs" / "功能模块截图_2026-12-20"
SYSTEM_NAME = "基于营养知识图谱与大语言模型的个性化食谱推荐系统"
OUT_DOCX = ROOT / "docs" / f"{SYSTEM_NAME}_使用说明书.docx"
OUT_PDF = ROOT / "docs" / f"{SYSTEM_NAME}_使用说明书.pdf"
WORK_ROOT = Path(r"D:\第三个工作")

FONT_BODY = "宋体"
FONT_HEAD = "黑体"
FONT_LATIN = "Calibri"
COLOR_INK = RGBColor(0x1A, 0x1A, 0x1A)
COLOR_MUTED = RGBColor(0x55, 0x55, 0x55)


def set_run_font(run, font_cn: str = FONT_BODY, size_pt: float = 12.0, bold: bool = False, color=COLOR_INK):
    run.font.name = FONT_LATIN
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
    rfonts.set(qn("w:ascii"), FONT_LATIN)
    rfonts.set(qn("w:hAnsi"), FONT_LATIN)


def set_paragraph_style(p, size_pt=12.0, line_spacing=1.6, space_before=3, space_after=6, first_line_chars=0.0):
    pf = p.paragraph_format
    pf.line_spacing = line_spacing
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    if first_line_chars > 0:
        pf.first_line_indent = Pt(size_pt * first_line_chars)


def add_body_p(doc, text: str, bold_prefix: str | None = None, indent: bool = True, space_after: float = 5.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_paragraph_style(
        p,
        size_pt=12.0,
        line_spacing=1.42,
        space_before=1.5,
        space_after=space_after,
        first_line_chars=2.0 if indent else 0.0,
    )
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        set_run_font(r0, FONT_HEAD, 12.0, bold=True, color=COLOR_INK)
    r1 = p.add_run(text)
    set_run_font(r1, FONT_BODY, 12.0, bold=False, color=COLOR_INK)
    return p


def add_h1(doc, text: str, page_break_before: bool = False):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 15.0, bold=True, color=COLOR_INK)
    return p


def add_h2(doc, text: str, page_break_before: bool = False):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, FONT_HEAD, 13.0, bold=True, color=COLOR_INK)
    return p


def add_page_number_field(paragraph):
    run = paragraph.add_run()
    set_run_font(run, FONT_LATIN, 10.5, False, COLOR_MUTED)
    for xml in (
        r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"),
        r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"),
        r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"),
        r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"),
    ):
        run._r.append(parse_xml(xml))


def add_toc_field(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run()
    set_run_font(run, FONT_BODY, 11.5, False, COLOR_INK)
    for xml in (
        r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"),
        r'<w:instrText %s xml:space="preserve"> TOC \o "1-2" \h \z \u </w:instrText>' % nsdecls("w"),
        r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"),
        r'<w:t %s>目录将在 Word 更新域后自动填充页码</w:t>' % nsdecls("w"),
        r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"),
    ):
        run._r.append(parse_xml(xml))


def set_section_page_start(section, start_num: int = 1):
    sect_pr = section._sectPr
    pg_num = sect_pr.find(qn("w:pgNumType"))
    if pg_num is None:
        pg_num = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num)
    pg_num.set(qn("w:start"), str(start_num))


def configure_margins(section):
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)


def add_header_border(paragraph):
    ppr = paragraph._p.get_or_add_pPr()
    ppr.append(
        parse_xml(
            r'<w:pBdr %s><w:bottom w:val="single" w:sz="4" w:space="4" w:color="BFBFBF"/></w:pBdr>' % nsdecls("w")
        )
    )


class FigureCounter:
    def __init__(self):
        self.n = 0

    def next(self) -> int:
        self.n += 1
        return self.n


def _png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    if header[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", header[16:24])
    return (1440, 900)


def add_figure(doc, counter: FigureCounter, img_name: str, caption: str, width_cm: float = 15.0, max_height_cm: float = 8.15):
    fig_num = counter.next()
    img_path = IMG_DIR / img_name
    if not img_path.exists():
        raise FileNotFoundError(f"Missing image: {img_path}")

    pw, ph = _png_size(img_path)
    aspect = pw / max(1, ph)
    fit_width = min(width_cm, max_height_cm * aspect)

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(2)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Cm(fit_width))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(1)
    p_cap.paragraph_format.space_after = Pt(5)
    p_cap.paragraph_format.line_spacing = 1.15
    r_cap = p_cap.add_run(f"图 {fig_num}  {caption}")
    set_run_font(r_cap, FONT_BODY, 10.5, bold=False, color=COLOR_INK)
    return fig_num


def add_step(doc, counter: FigureCounter, text_template: str, img_name: str, caption: str, width_cm: float = 15.0, max_height_cm: float = 8.15):
    next_num = counter.n + 1
    body_text = text_template.format(fig=next_num)
    p = add_body_p(doc, body_text, indent=True, space_after=2.5)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.keep_with_next = False
    add_figure(doc, counter, img_name, caption, width_cm=width_cm, max_height_cm=max_height_cm)


def build_manual():
    doc = docx.Document()
    counter = FigureCounter()

    normal = doc.styles["Normal"]
    normal.font.name = FONT_LATIN
    normal.font.size = Pt(12)
    normal._element.get_or_add_rPr().append(
        parse_xml(r'<w:rFonts %s w:eastAsia="%s" w:ascii="%s" w:hAnsi="%s"/>' % (nsdecls("w"), FONT_BODY, FONT_LATIN, FONT_LATIN))
    )

    # ==================== 第 1 节：封面与目录 ====================
    sec_front = doc.sections[0]
    configure_margins(sec_front)
    sec_front.different_first_page_header_footer = True

    for _ in range(8):
        doc.add_paragraph()

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(28)
    r_title = p_title.add_run(SYSTEM_NAME)
    set_run_font(r_title, FONT_HEAD, 22.0, bold=True, color=COLOR_INK)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_sub.paragraph_format.right_indent = Cm(1.2)
    p_sub.paragraph_format.space_before = Pt(10)
    r_sub = p_sub.add_run("使用说明书")
    set_run_font(r_sub, FONT_HEAD, 20.0, bold=True, color=COLOR_INK)

    doc.add_page_break()
    p_toc_title = doc.add_paragraph()
    p_toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_toc_title.paragraph_format.space_before = Pt(4)
    p_toc_title.paragraph_format.space_after = Pt(14)
    r_toc = p_toc_title.add_run("目  录")
    set_run_font(r_toc, FONT_HEAD, 16.0, bold=True, color=COLOR_INK)
    add_toc_field(doc)

    # ==================== 第 2 节：正文 ====================
    sec_body = doc.add_section(docx.enum.section.WD_SECTION.NEW_PAGE)
    configure_margins(sec_body)
    sec_body.different_first_page_header_footer = False
    sec_body.header.is_linked_to_previous = False
    sec_body.footer.is_linked_to_previous = False
    set_section_page_start(sec_body, 1)

    hp = sec_body.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run(SYSTEM_NAME)
    set_run_font(hr, FONT_BODY, 9.5, False, COLOR_MUTED)
    add_header_border(hp)

    fp = sec_body.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(fp)

    # ==================== 一、系统概述 ====================
    add_h1(doc, "一、系统概述", page_break_before=False)
    add_body_p(
        doc,
        "个性化饮食配餐需要同时核算能量、蛋白质、脂肪、碳水化合物、膳食纤维和钠六项营养指标，并严格排除用户的忌口或过敏食材。实际使用中，单一依靠食谱库检索较难覆盖羽衣甘蓝、藜麦、鹰嘴豆等小众（低频稀有）食材以及多区间营养限制；而直接向通用大语言模型提问时，文本生成过程不带定量核算环节，容易出现克重与六项营养值不对应的问题。",
    )
    add_body_p(
        doc,
        "本软件《基于营养知识图谱与大语言模型的个性化食谱推荐系统》将营养知识图谱（NCKG）、定量克重计算与多模型调度集成于同一 Web 平台。系统支持云端 API 模型、营养领域专用模型及本地开源模型的统一维护；支持四元组知识文件校验入库、营养成分表管理与图谱可视化；在食谱预测中按“自然语言解析→SPARQL 图谱查询→食谱子图检索排序（Task A）/ 食材子图与两阶段贪心克重优化（Task B）”的双路径执行，并衔接克重定制、自拟配方评分和多轮营养问答。",
    )

    # ==================== 二、系统主要功能 ====================
    add_h1(doc, "二、系统主要功能", page_break_before=False)
    add_h2(doc, "2.1 系统功能模块结构")
    add_body_p(
        doc,
        "登录进入主界面后，顶部导航栏依次排布五个一级功能模块：营养大模型中心、营养食谱知识管理、个性化营养食谱推荐、个性化营养食谱定制和个性化营养食谱问答。各模块包含的子功能见图 1。",
    )
    add_figure(doc, counter, "fig0_module_tree.png", "系统功能模块划分", width_cm=16.8)

    add_h2(doc, "2.2 系统主要功能")
    add_body_p(doc, "系统支持的主要任务及对应入口位置如下：", indent=True, space_after=5.0)
    add_body_p(
        doc,
        "位于顶部导航栏第 1 项。负责维护云端 API 模型、营养领域专用模型和本地部署开源模型列表，提供总数与分类统计、按名称或服务商检索、新增接入、配置修改和删除确认。状态设为“可用”的模型会自动出现在食谱定制和问答页面的模型下拉框中。",
        bold_prefix="（1）营养大模型中心：",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 2 项，下分“用户营养知识管理”“营养数据管理”和“知识图谱可视化”三个子页。用户营养知识管理页负责食谱三元组上传与 LLM 置信度评估、多套营养食谱数据集切换改名删除、单条与复选框批量增删改以及模糊查询与统计分析；营养数据管理页负责营养食谱多列表 CSV 的字段解析与导入，并在导入后以列表展示食谱六维营养明细与食材每 100 g 营养成分表；知识图谱可视化页支持力导向与环形两种布局，可展开 1～2 跳关联并查看原文依据。",
        bold_prefix="（2）营养食谱知识管理：",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 3 项，包含“食材搭配预测”和“个性化食谱推荐”两个子页。食材搭配预测页默认加载营养食谱搭配数据集与 UKG 图谱深度学习模型（如 UKGE、PassLeaf），展示测试集查询样本，支持以任务列表形式执行食材搭配补全并查看结构化预测结果；个性化食谱推荐页在四步统一流程内完成区间化营养需求解析、营养知识图谱检索匹配（输出 Top-3 推荐食谱及右侧匹配依据子图）、未命中差距分析以及纯算法两阶段贪心克重优化（TGO-IQD，确定各食材克重并核验六维营养区间），每轮推荐自动沉淀为可展开核查、支持勾选批量导出的任务列表。",
        bold_prefix="（3）个性化营养食谱推荐：",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 4 项，下设“定制食谱营养计算”和“相似食谱对比分析”两个子页。定制食谱营养计算页默认加载包含可计算食材及每 100 g 基准计算量的食材-营养映射表，并支持 CSV 自定义导入；用户录入自定义食材克重、勾选必选食材并设定六维营养目标后，系统核算【支持分】（必选食材是否齐全及食材间相容/相克核验）与【营养目标达成度分数】，同时通过营养知识图谱匹配相似标准食谱。相似食谱对比分析页支持从图谱匹配结果中选定规范标准食谱，呈现其规范食材搭配与营养元素克重配比，并输出定制食谱与标准食谱的完整定量对比分析报告。",
        bold_prefix="（4）个性化营养食谱定制：",
    )
    add_body_p(
        doc,
        "位于顶部导航栏第 5 项，界面按左栏历史会话、中间对话区、右栏回答依据（相关食谱）三栏排布，默认选用 DeepSeek 模型（deepseek-v3.2），也支持在提问前实时切换营养大模型中心内其他云端 API 模型、营养领域专用模型及本地开源模型（如 Qwen2.5-7B-Instruct、FoodyLLM-8B 等），开展多约束配餐、营养目标主食对比、小众（稀有）食材搭配及控钠高纤调整等多轮咨询，右侧实时列出本轮检索到的相关食谱与匹配分数。",
        bold_prefix="（5）个性化营养食谱问答：",
    )

    # ==================== 三、系统功能界面与操作 ====================
    add_h1(doc, "三、系统功能界面与操作", page_break_before=False)

    # ---------- 3.1 系统登录 ----------
    add_h2(doc, "3.1 系统登录", page_break_before=False)
    add_step(
        doc,
        counter,
        "访问系统首页后显示登录与注册界面（见图 {fig}）。首次使用可在右侧切换到“注册”标签，录入账号和密码提交注册并直接进入系统；已有账号在“登录”标签输入凭据后点击提交按钮即可进入主工作区。",
        "m1_01_login.png",
        "系统登录与注册页面",
    )

    # ---------- 3.2 营养大模型中心 (6 张图) ----------
    add_h2(doc, "3.2 营养大模型中心", page_break_before=False)
    add_step(
        doc,
        counter,
        "点击顶部第 1 项“营养大模型中心”进入模型管理主页（图 {fig}）。页面顶部四张统计卡列出当前模型分布：共 25 个模型，其中营养领域 LLM 8 个、云端 API 模型 7 个、通用本地模型 10 个，当前可用数 25 个。页面首屏的“营养领域 LLM”专区集中展示 FoodyLLM-8B、FoodSEM-LLM、KERL-Nutri、Food-R1、food-Qwen2-VL-2B、FoodLMM、NutriGen-Llama3-8B 和 FoodSky 等营养与食品领域模型，每张卡片标注擅长营养任务、基座模型和来源链接。",
        "m1_02_model_center_home.png",
        "营养大模型中心主页与营养领域 LLM 分组列表",
    )
    add_step(
        doc,
        counter,
        "新增营养领域大模型的操作顺序为：1）点击页面右上角或专区标题栏的“＋ 添加营养 LLM”按钮打开专用接入界面；2）填写模型名称（例如 NutriChat-8B）、选择本地部署或云端 API 接入方式，并填入基座模型与来源机构；3）点选擅长营养任务标签（如营养估算、健康评级、食谱生成、膳食推荐），补充服务地址、模型仓库或论文链接与功能说明后点击“确认添加营养 LLM”写入专区（图 {fig}）。",
        "m1_03_add_model_type.png",
        "添加营养领域 LLM 界面",
    )
    add_step(
        doc,
        counter,
        "图 {fig} 为修改云端 API 模型的界面。在 API 模型分组点击 deepseek-v3.2 卡片右上角的编辑图标后，可在弹窗内更新模型说明、API Key、Base URL、API 提供商以及启用状态，保存后问答和定制页面立即读取最新配置。",
        "m1_04_edit_api_model.png",
        "编辑云端 API 模型配置",
    )
    add_step(
        doc,
        counter,
        "针对已接入的营养领域 LLM，点击任意卡片（例如 FoodyLLM-8B）右上角的编辑图标即可进入“编辑营养领域 LLM 配置”界面（图 {fig}）。界面顶部汇总当前接入方式、更新时间、运行状态和原始模型主页入口，下方可在线修改基座模型、擅长营养任务标签、本地推理服务地址（默认 http://127.0.0.1:11434）、来源链接、功能描述与启停状态，点击“保存营养 LLM 配置”即时生效。",
        "m1_05_edit_local_model.png",
        "编辑营养领域 LLM 配置界面",
    )
    add_step(
        doc,
        counter,
        "需要快速定位特定模型时，在页面右上方搜索栏键入名称、任务或来源关键字（例如输入 Food、Nutrition 等关键词）。如图 {fig} 所示，输入“Food”后列表过滤出名称与营养领域相关的模型卡片，分组标题上的数量徽章随之变化。",
        "m1_06_model_search.png",
        "按关键词筛选营养领域 LLM",
    )
    add_step(
        doc,
        counter,
        "图 {fig} 是删除模型前的二次确认弹窗。点击卡片右上角删除图标后弹出提示，确认无误点击“确认删除”即可移除该条目，点击“取消”则保留原有配置。",
        "m1_07_model_delete_confirm.png",
        "删除模型前的确认对话框",
    )

    # ---------- 3.3 营养食谱知识管理 (8 张图) ----------
    add_h2(doc, "3.3 营养食谱知识管理", page_break_before=False)
    add_step(
        doc,
        counter,
        "进入顶部“营养食谱知识管理”后，默认打开“用户营养知识管理”子页（图 {fig}）。页面内设“功能模块主页”“数据管理”“查询与统计分析”三个切换页签，下方集中列出多套不同营养食谱数据集（例如控钠高纤膳食图谱、减脂高蛋白食谱三元组、基础营养食材食谱图谱），用户可按需点击卡片切换活动数据集，并执行重命名或删除操作。",
        "m2_01_kg_home.png",
        "用户营养知识管理主页与多套营养食谱数据集列表",
    )
    add_step(
        doc,
        counter,
        "导入食谱三元组的操作步骤如下：1）切换至“02 数据管理”；2）选择本地 CSV 或 JSON 食谱三元组文件，填写数据集名称与食材类别，勾选“由 LLM 自动给出三元组置信度信息”并在下拉框选定评估大模型；3）系统自动执行文件类型、体积及 head/relation/tail 必填字段检查，调用选定大模型为每条食谱三元组生成 [0, 1] 置信度并在下方列出合法三元组预览（见图 {fig}）。",
        "m2_02_kg_upload_check.png",
        "导入食谱三元组与 LLM 置信度评估核验",
    )
    add_step(
        doc,
        counter,
        "在校验预览区域下方，系统同步绘制本次导入数据的食谱三元组子图（图 {fig}），以食谱节点为中心展开所含食材、食材类别、营养标签、烹饪方式及食材间推荐搭配关系，并在每条连线上标注由大模型给出的置信度百分比。点击任意节点可高亮其关联边并核查对应的三元组明细，确认无误后点击“通过检查并构建图谱”完成入库。",
        "m2_02b_kg_upload_subgraph.png",
        "导入食谱三元组的大型子图预览",
    )
    add_step(
        doc,
        counter,
        "对于已入库的营养食谱数据集，可在下方“营养食谱三元组管理列表”中手动增加营养食谱知识。点击右上角“＋ 新增四元组”打开录入弹窗，例如手动新增一条小众高纤维搭配知识：起始实体填写“羽衣甘蓝”（类型“绿叶蔬菜”）、关系填写“推荐搭配”、置信度填写“0.91”、目标实体填写“藜麦”（类型“全谷物”）、来源填写“用户营养知识整理”、原文证据填写“高纤维低钠轻食组合，适合小众食材营养补全推荐”，点击“保存四元组”写入当前数据集（图 {fig}）。",
        "m2_03_kg_quadruple_crud.png",
        "手动新增营养食谱三元组窗口（含具体录入案例）",
    )
    add_step(
        doc,
        counter,
        "营养食谱三元组管理列表完整覆盖四项数据管理操作：1）增加（通过“＋ 新增四元组”弹窗录入）；2）修改（点击每行末尾“修改”按钮在线编辑实体、关系、置信度与证据）；3）删除与批量操作（每行左侧提供复选框并支持表头全选，点击单行“删除”或工具栏“批量删除”均会弹出删除确认对话框，核对将删三元组明细后再确认移除）；4）模糊查询（在工具栏检索框输入“羽衣甘蓝”“豆腐”等局部关键词并点击“模糊查询”，即时筛选匹配的食谱三元组），见图 {fig}。",
        "m2_03b_kg_manage_delete.png",
        "营养食谱三元组模糊查询、复选框批量选择与删除确认对话框",
    )
    add_step(
        doc,
        counter,
        "点击“03 查询与统计分析”切换至统计与检索页（图 {fig}）。顶部四张指标卡以黑色字体呈现当前营养食谱数据集的实体节点数、四元组总数、平均置信度与类别数，中间以黑色标签与刻度绘制置信度区间柱状图及高频核心实体排行，下方列出实体类型和关系类型统计，并支持按关键词、关系类型和最低置信度组合过滤。",
        "m2_04_kg_query_stats.png",
        "四元组条件查询与统计分布（黑色数值标签）",
    )
    add_step(
        doc,
        counter,
        "切换到二级导航“营养数据管理”后，顶部汇总当前食谱总数、标准食材总数、小众食材数与 13 列多列解析维度（图 {fig}）。在“01 营养食谱表多列解析与导入”区域上传多列营养食谱 CSV 文件（例如“营养食谱多列表.csv”）后，系统自动识别中/英文表头并拆解出食谱编号、食谱名称、份数、食材名称、食材类别、克重及能量、蛋白质、脂肪、碳水、膳食纤维、钠等 13 个字段，即时展示表头标签与明细行预览，核对无误后点击“解析多列数据并导入列表”写入营养计算库。",
        "m2_05_nutrition_overview.png",
        "营养数据管理与营养食谱表多列数据解析预览",
    )
    add_step(
        doc,
        counter,
        "多列数据导入完成后，页面下方“02 已导入营养食谱与食材成分列表”立即刷新展示结构化结果（图 {fig}）。用户可在“营养食谱列表”中逐道查看每道食谱的份数、解析出的食材克重组成以及能量、蛋白质、脂肪、碳水、膳食纤维、钠六项单份营养核算值，也可切换至“食材营养成分表”核对每种食材的类别、出现频次与每 100 g 营养密度，并支持通过顶部搜索框按食谱名、食材名或类别即时检索。",
        "m2_06_nutrition_list.png",
        "导入后的营养食谱明细与食材营养成分列表展示",
    )
    add_step(
        doc,
        counter,
        "切换到二级导航“知识图谱可视化”，画布默认采用力导向布局呈现当前营养食谱数据集的局部关联网络（图 {fig}）。例如在“基础营养食材食谱图谱”中以中心实体“午餐”（度数 8）展开 1 跳子图，共呈现 9 个节点与 8 条适用场景关系；点击画布中“糙米 —适用场景→ 午餐”连线后，右侧详情卡片列出起始实体类型（食材）、目标实体类型（场景）、置信度 88%、数据来源（营养知识图谱整理）及原文依据“糙米适用于稳糖午餐主食”。",
        "m2_07_kg_viz_graph.png",
        "知识图谱力导向浏览与连线依据核查示例",
    )
    add_step(
        doc,
        counter,
        "如需查看间接关系，在图谱工具栏点击“环形”切换布局，将“关联跳数”选为“2 跳间接关联”后点击“关联分析”，画布随即按环形排布展开一跳与二跳关联网络，右侧面板列出对应的关系详情与节点统计（见图 {fig}）。",
        "m2_08_kg_viz_ring_depth2.png",
        "环形布局与二跳关系展开",
    )

    # ---------- 3.4 个性化营养食谱推荐 (7 张图：食材搭配预测任务表 + 个性化食谱推荐 4 步流程与批量导出) ----------
    add_h2(doc, "3.4 个性化营养食谱推荐", page_break_before=False)
    add_step(
        doc,
        counter,
        "点击顶部导航“个性化营养食谱推荐”默认进入“食材搭配预测”子页（图 {fig}）。区域 01 为输入条件配置：系统默认加载营养食谱搭配预测数据集（如“基础营养食材食谱图谱”），并支持加载 UKG 图谱推理深度学习模型（支持 UKGE、PassLeaf、BEUrRE、GTransE 等）；下方卡片直接列出当前测试集的典型查询样本（格式如 <羽衣甘蓝, 推荐搭配, ?, 0.86>、<糙米, 推荐搭配, ?, 0.87>）。区域 02 为食材搭配预测任务列表，清晰展示各任务的名称、测试数据集、待补全查询、预测模型、状态（待执行 / 已执行）、进度条及补全食材数，操作列提供【开始】执行任务、【查看】预测结果与【删除】按钮。",
        "m3_05_pair_pred_home.png",
        "食材搭配预测输入条件、测试集样本与任务管理列表",
    )
    add_step(
        doc,
        counter,
        "针对处于“待执行（0%）”状态的任务点击【开始】即可调用已加载的 UKG 模型运行预测；任务执行至 100% 后点击【查看】打开结构化预测结果弹窗（图 {fig}）。例如查看“羽衣甘蓝搭配关系补全”任务（模型 UKGE、测试查询 <羽衣甘蓝, 推荐搭配, ?>），弹窗直接以表格列出排名靠前的补全四元组、预测搭配食材、实体类型与模型预测置信度分数，不做大模型文本改写，保持客观的图谱预测输出。",
        "m3_06_pair_pred_create.png",
        "查看食材搭配预测任务的补全结果明细",
    )
    add_step(
        doc,
        counter,
        "切换到本模块第二个子页“个性化食谱推荐”，页面顶部常驻自然语言问题输入栏与四步执行步骤条（01 输入饮食需求 → 02 食谱检索匹配 → 03 未找到现成食谱 → 04 调整克重并生成），整个四步流程中用户问题始终置顶保留不消失，且六项营养目标统一采用区间表示。图 {fig} 对应检索命中（Task A）案例：输入“能量 450–560 kcal、蛋白质 22–48 g、脂肪 10–22 g、碳水 42–65 g、膳食纤维 4–10 g、钠 ≤ 500 mg，喜欢豆腐和羽衣甘蓝，不吃三文鱼”并点击“推荐食谱”后，步骤 01 执行完毕自动变为灰色，步骤 02“食谱检索匹配”高亮激活；左侧列出推荐的 Top-3 食谱及单份六维营养核验表，右侧绘制当前选中食谱对应的营养知识图谱匹配依据子图。",
        "m3_01_rec_profile_and_hit.png",
        "步骤 02 食谱检索匹配：Top-3 推荐食谱与右侧匹配依据子图",
    )
    add_step(
        doc,
        counter,
        "在步骤 02 左侧 Top-3 候选列表中点击第二道候选食谱（如“豆腐西兰花藜麦”），右侧匹配依据子图随即切换为该食谱的食材与营养关联网络；点击子图中的任意节点（如“西兰花”），画布下方同步显示该节点的用量、类别与偏好属性详情，便于逐项核对匹配依据（见图 {fig}）。",
        "m3_02_rec_graph_and_table.png",
        "切换 Top-3 候选食谱并点击子图节点核查匹配依据",
    )
    add_step(
        doc,
        counter,
        "当用户提出更严格的区间营养目标、现有食谱库中无完全满足全部条件的现成食谱时，系统自动推进至步骤 03（图 {fig}）。例如输入高血压严格定制需求“能量 500–550 kcal、蛋白质 22–26 g、脂肪 18–22 g、碳水 55–65 g、膳食纤维 8–12 g、钠 ≤ 400 mg，喜欢三文鱼，绝对不吃豆腐和菠菜”并点击“推荐食谱”：顶部问题栏保持可见，已执行完成的步骤 01 与步骤 02 选项卡均变为灰色，步骤 03“未找到现成食谱”高亮，页面列出未命中差距原因、已从 2 跳营养图谱筛出的协同食材及最接近参考食谱，并提供“进入 04 两阶段贪心算法调整克重并生成新食谱”按钮。",
        "m3_03_rec_switch_candidate.png",
        "步骤 03 未找到现成食谱：已完成步骤置灰与差距分析引导",
    )
    add_step(
        doc,
        counter,
        "点击引导按钮进入步骤 04“调整克重并生成”（图 {fig}），此时步骤 01、02、03 均已变为灰色，顶部区间问题栏继续保留。本步骤采用纯算法两阶段贪心优化（TGO-IQD），不调用大语言模型：左侧展示协同食材清单、可实时微调的克重滑块以及阶段一能量等比缩放至阶段二逐轮偏差收敛曲线；右侧结构化输出生成的定制食谱名称、各食材的初始克重/阶段一缩放克重/最终锁定克重（g）、六维营养目标区间与实际核算值对照表，以及标准 JSON 格式的结构化食谱答案。",
        "m3_04_rec_strict_miss.png",
        "步骤 04 调整克重并生成：纯算法两阶段贪心优化与六维营养对照",
    )
    add_step(
        doc,
        counter,
        "每次点击“推荐食谱”并完成流程后，系统自动将对应问题与结果持久化保存至页面下方的“食谱推荐任务列表”（图 {fig}）。用户可点击任意任务行右侧的“展开结果”按钮回看该问题的 Top-3 推荐或两阶段贪心克重结果，也可通过左侧复选框勾选多条不同问题的任务记录，点击右上角“导出选中答案（JSON）”或“导出选中答案（CSV）”一次性批量导出多个问题的结构化答案。",
        "m3_04b_tasks_export.png",
        "食谱推荐任务列表展开核查与多问题答案批量导出",
    )

    # ---------- 3.5 个性化营养食谱定制 (6 张图：子功能 1 定制食谱营养计算 + 子功能 2 相似食谱对比分析) ----------
    add_h2(doc, "3.5 个性化营养食谱定制", page_break_before=False)
    add_step(
        doc,
        counter,
        "点击顶部导航栏“个性化营养食谱定制”，模块参照“个性化营养食谱推荐”的二级子功能结构，划分为“定制食谱营养计算”和“相似食谱对比分析”两个子页面，默认进入子功能（1）“定制食谱营养计算”（图 {fig}）。区域 01 为“食材-营养映射表”管理区，默认已加载包含可计算营养克重的食材及每 100 g 可食部计算基准量（含能量、蛋白质、脂肪、碳水、膳食纤维、钠六维数值），并支持下载模板 CSV 与一键导入自定义食材-营养映射表；区域 02 与区域 03 用于录入定制食谱名称、食材克重、勾选“必选”主料并设定每份六维营养目标。",
        "m4_01_mapping_and_input.png",
        "子功能（1）定制食谱营养计算：食材-营养映射表与定制配方录入",
    )
    add_step(
        doc,
        counter,
        "以个性化定制食谱“个性化定制三文鱼羽衣甘蓝藜麦碗”（三文鱼 125 g、羽衣甘蓝 95 g、藜麦 165 g、橄榄油 6 g，勾选三文鱼与羽衣甘蓝为必选食材）为例，点击“计算营养含量与搭配评分”后，页面输出两张核心评分卡与六维营养逐项核算卡（图 {fig}）。左侧【支持分】衡量食材组合搭配是否合理，综合核验必选食材是否全部齐全及食材两两之间的相容/相克关系；右侧【营养目标达成度分数】衡量当前食材组合与克重能否满足设定的六项营养目标，下方同步列出能量、蛋白质、脂肪、碳水、膳食纤维与钠的实际值、目标值及偏差比例。",
        "m4_02_score_and_compat.png",
        "定制食谱双维评分（支持分与营养目标达成度分数）及六维营养核算",
    )
    add_step(
        doc,
        counter,
        "继续向下查看核验明细（图 {fig}）。左栏逐对列出定制食谱中所有食材组合的相容/相克核验结论、知识图谱依据与烹饪建议（例如切换到“菠菜豆腐控脂均衡碗”时，系统自动检出“菠菜＋豆腐”存在草酸钙相克提示，相应扣减支持分并给出先沸水焯烫去草酸的化解建议）；右栏面向个性化定制食谱在标准库中无现成记录的场景，通过营养知识图谱关联与六维营养向量相似度匹配出 Top-5 相似/相关标准食谱，列出各食谱的综合相似度、规范食材预览及图谱匹配路径，点击“选中对比”可直接进入子功能（2）。",
        "m4_03_compat_and_similar_kg.png",
        "食材相容/相克核验明细与营养知识图谱匹配的相似标准食谱",
    )
    add_step(
        doc,
        counter,
        "点击“选中对比”或切换至二级导航子功能（2）“相似食谱对比分析”（图 {fig}）。区域 01 以平铺卡片列出营养知识图谱为当前定制食谱匹配到的全部相似标准食谱（如“三文鱼西兰花藜麦”“鸡肉羽衣甘蓝米饭”“豆腐西兰花藜麦”等），点击任意卡片即可切换对比对象；区域 02 完整展示已选相似标准食谱的“规范食材搭配与克重配比”表（含食材类别、规范克重 g、重量占比及与定制食谱的共享关系）以及“规范营养元素克重配比”卡片和蛋白/脂肪/碳水供能比例条。",
        "m4_04_compare_select_standard.png",
        "子功能（2）相似食谱对比分析：选中相似标准食谱与规范食材/营养配比",
    )
    add_step(
        doc,
        counter,
        "区域 03 完整呈现“个性化定制三文鱼羽衣甘蓝藜麦碗”与选中标准食谱“三文鱼西兰花藜麦”的定量对比分析结果（图 {fig}）。页面上方以四张汇总卡并列对比双方的【支持分】、【营养目标达成度分数】、六项达标项数与图谱综合相似度；中间以完整六维营养对照表及双色进度条逐项展示能量、蛋白质、脂肪、碳水、膳食纤维与钠的目标值、定制值、标准值、差值 Δ、相对变化率及双方达标状态；下方列出共同核心食材、定制独有食材、标准规范补充食材以及可执行的克重优化建议。",
        "m4_05_compare_complete_result.png",
        "定制食谱与相似标准食谱的完整对比分析结果",
    )
    add_step(
        doc,
        counter,
        "当切换为含相克提示的定制配方“菠菜豆腐控脂均衡碗”并在子功能（2）中选中知识图谱匹配的标准食谱“豆腐菠菜米饭”开展对比时（图 {fig}），对比报告完整反映双方在搭配支持分、营养目标达成度与六项营养克重上的具体差异，并在底部优化建议栏给出草酸焯水化解、能量与纤维微调的具体操作提示，形成从营养计算到相似食谱对照优化的完整工作流。",
        "m4_06_compare_switch_conflict.png",
        "含相克核验定制食谱与相似标准食谱的完整对比分析",
    )

    # ---------- 3.6 个性化营养食谱问答 (6 张图，默认 DeepSeek + 4 张真机模型多维度实测图) ----------
    add_h2(doc, "3.6 个性化营养食谱问答", page_break_before=False)
    add_step(
        doc,
        counter,
        "点击顶部第 5 项“个性化营养食谱问答”进入三栏式对话工作台（图 {fig}）。左栏用于新建、搜索和切换历史对话，中栏为提问与回答展示区并提供四条常用营养提问入口，右上角模型选择框默认选中 DeepSeek 模型（deepseek-v3.2），右栏为“回答依据”面板，用于在每轮问答后实时展示检索到的相关食谱。",
        "m5_01_qa_welcome.png",
        "个性化营养食谱问答工作台主页（默认选中 DeepSeek 模型）",
    )
    add_step(
        doc,
        counter,
        "展开右上角模型选择下拉框，系统实时加载营养大模型中心内全部处于可用状态的云端 API 模型（默认 DeepSeek）、营养领域专用模型及本地开源模型（图 {fig}）。选中本地已启动的 Qwen2.5-7B-Instruct 或 FoodyLLM-8B 时，下拉框下方显示“本地 GPU 服务已就绪，可直接实时推理”。",
        "m5_02_qa_model_dropdown.png",
        "展开并切换同步自营养大模型中心的问答模型",
    )
    add_step(
        doc,
        counter,
        "下面先依次展示三组面向不同营养目标的真实模型问答案例。图 {fig} 为选用本地 Qwen2.5-7B-Instruct 执行多约束晚餐食谱推荐的结果：用户输入问题“请推荐一道晚餐食谱：每份热量约 550 kcal、蛋白质不少于 35 g、低钠（不超过 500 mg），喜欢豆腐和羽衣甘蓝，不吃三文鱼，请给出精确食材配比、六项营养值及推荐理由”。右侧“回答依据”面板随即列出本轮检索到的 3 道相关食谱：01 鸡肉羽衣甘蓝米饭（约 552 kcal／份 · 蛋白质 46.4 g，匹配分数 0.77）、02 豆腐西兰花藜麦（约 453 kcal／份 · 蛋白质 24.4 g，匹配分数 0.77）、03 豆腐蘑菇米饭（约 444 kcal／份 · 蛋白质 21.7 g，匹配分数 0.76）；中间对话区模型参考右侧相关食谱，输出“鸡肉羽衣甘蓝米饭”的食材配比（鸡胸肉 120 g、羽衣甘蓝 100 g、米饭 180 g、橄榄油 8 g）及六项营养值（能量 551.72 千卡、蛋白质 46.36 g、脂肪 13.76 g、碳水 59.56 g、膳食纤维 4.32 g、钠 128.76 mg）。",
        "m5_03_qa_dim1_multi_constraint.png",
        "本地模型问答示例一：多约束晚餐食谱推荐（营养目标）",
    )
    add_step(
        doc,
        counter,
        "点击左侧“+ 新建对话”开启第二组营养目标会话，针对减脂营养目标提问：“减脂期主食选藜麦还是白米饭更合适？请结合系统食谱数据对比能量、蛋白质和膳食纤维，并给出搭配鸡胸肉与绿叶蔬菜的建议”（图 {fig}）。右侧“回答依据”面板检索并列出 3 道相关食谱：01 鸡肉番茄藜麦碗（约 473 kcal／份 · 蛋白质 40.0 g，匹配分数 0.84）、02 豆腐西兰花藜麦（约 453 kcal／份 · 蛋白质 24.4 g，匹配分数 0.73）、03 鸡胸肉西兰花米饭（约 554 kcal／份 · 蛋白质 46.3 g，匹配分数 0.72）；中间模型结合右侧相关食谱数据逐项对比藜麦与白米饭的能量、蛋白质与膳食纤维数值差异，并给出推荐搭配方案。",
        "m5_04_qa_dim2_staple_compare.png",
        "本地模型问答示例二：减脂期主食营养对比（营养目标）",
    )
    add_step(
        doc,
        counter,
        "继续开展第三组营养目标咨询——控钠高纤维膳食调整：用户提问“平时需要严格控钠（每餐低于 300 mg）同时提高膳食纤维摄入，现有的豆腐和菠菜类食谱应该如何调整食材和烹饪方式？”（图 {fig}）。右侧“回答依据”面板检索出 3 道相关食谱：01 豆腐西兰花藜麦（约 453 kcal／份 · 蛋白质 24.4 g，匹配分数 0.90）、02 豆腐菠菜米饭（约 471 kcal／份 · 蛋白质 23.0 g，匹配分数 0.83）、03 三文鱼西兰花藜麦（约 531 kcal／份 · 蛋白质 34.0 g，匹配分数 0.73）；中间模型以右侧排名第一、钠含量仅 66.86 mg 且膳食纤维达 8.9 g 的“豆腐西兰花藜麦”为基础，给出减少橄榄油至 5–6 g、增加菠菜至 150–180 g 及低钠豆腐水煮等具体克重修改方案；左侧会话栏完整保存了全部多轮历史对话，支持关键词检索与单条删除。",
        "m5_06_qa_dim4_low_sodium_fiber.png",
        "本地模型问答示例三：控钠高纤维食谱调整（营养目标）与会话管理",
    )
    add_step(
        doc,
        counter,
        "除定量营养目标问答外，图 {fig} 展示了面向小众（稀有）食材的搭配咨询案例。新建会话后用户提问羽衣甘蓝和鹰嘴豆两类出现频次较低的小众食材如何搭配实现高蛋白、低钠。右侧“回答依据”面板自动检索出含羽衣甘蓝与鹰嘴豆的 3 道相关食谱：01 鸡肉羽衣甘蓝米饭（约 552 kcal／份 · 蛋白质 46.4 g，匹配分数 0.74）、02 三文鱼西兰花藜麦（约 531 kcal／份 · 蛋白质 34.0 g，匹配分数 0.73）、03 鹰嘴豆番茄米饭（约 524 kcal／份 · 蛋白质 18.5 g，匹配分数 0.70）；中间模型据此给出“鸡肉羽衣甘蓝米饭”的克重做法与高蛋白低钠营养说明。",
        "m5_05_qa_dim3_longtail_pairing.png",
        "本地模型问答示例四：小众（稀有）食材搭配咨询",
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved DOCX: {OUT_DOCX} (total figures: {counter.n})", flush=True)

    all_text = "\n".join(p.text for p in doc.paragraphs)
    for bad in (
        "模拟", "演示", "CRUD", "环境配置", "系统内置", "#", "Food.com",
        "赋能", "闭环", "纳管", "直观呈现", "直观展示", "围绕", "一目了然",
        "同步更新", "显著", "突破", "降级", "兜底", "暂不支持", "局限", "凑不出来",
    ):
        cnt = all_text.count(bad)
        print(f"  [CHECK] '{bad}': {cnt} occurrences", flush=True)


def export_pdf_and_update_toc():
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        wdoc = word.Documents.Open(str(OUT_DOCX.resolve()))
        time.sleep(0.8)
        for toc in wdoc.TablesOfContents:
            toc.Update()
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
            CreateBookmarks=1,
        )
        print(f"[OK] Exported PDF: {OUT_PDF}", flush=True)
        print(f"[STATS] Total pages (with cover + TOC): {total_pages}", flush=True)
        for p in wdoc.Paragraphs:
            style_name = str(p.Style.NameLocal)
            if "Heading 1" in style_name or "标题 1" in style_name or "Heading 2" in style_name or "标题 2" in style_name:
                adj = p.Range.Information(1)
                print(f"  [{style_name}] {p.Range.Text.strip()} -> body_page={adj}", flush=True)
        wdoc.Close(SaveChanges=False)
    finally:
        word.Quit()

    for src_file in (OUT_DOCX, OUT_PDF):
        try:
            shutil.copy2(src_file, WORK_ROOT / src_file.name)
            print(f"[OK] Copied {src_file.name} to {WORK_ROOT}", flush=True)
        except PermissionError:
            print(f"[WARN] Skipped locked copy: {WORK_ROOT / src_file.name}", flush=True)


if __name__ == "__main__":
    build_manual()
    export_pdf_and_update_toc()
