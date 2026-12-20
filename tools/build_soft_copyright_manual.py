"""Generate the final Software Copyright Operation Manual (DOCX + PDF) aligned with the refactored system."""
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


def add_body_p(doc, text: str, bold_prefix: str | None = None, indent: bool = True, space_after: float = 7.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_paragraph_style(
        p,
        size_pt=12.0,
        line_spacing=1.65,
        space_before=2,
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
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.4)
    section.left_margin = Cm(2.6)
    section.right_margin = Cm(2.6)
    section.header_distance = Cm(1.4)
    section.footer_distance = Cm(1.4)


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


def add_figure(doc, counter: FigureCounter, img_name: str, caption: str, width_cm: float = 13.4):
    fig_num = counter.next()
    img_path = IMG_DIR / img_name
    if not img_path.exists():
        raise FileNotFoundError(f"Missing image: {img_path}")

    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(3)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    run_img = p_img.add_run()
    run_img.add_picture(str(img_path), width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(2)
    p_cap.paragraph_format.space_after = Pt(9)
    p_cap.paragraph_format.line_spacing = 1.2
    r_cap = p_cap.add_run(f"图 {fig_num}  {caption}")
    set_run_font(r_cap, FONT_BODY, 10.5, bold=False, color=COLOR_INK)
    return fig_num


def add_step(doc, counter: FigureCounter, text_template: str, img_name: str, caption: str, width_cm: float = 13.4):
    next_num = counter.n + 1
    body_text = text_template.format(fig=next_num)
    p = add_body_p(doc, body_text, indent=True, space_after=4.0)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.keep_with_next = True
    add_figure(doc, counter, img_name, caption, width_cm=width_cm)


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
        "日常配餐常常要同时顾及热量、蛋白质、脂肪、碳水化合物、膳食纤维和钠含量这六项指标，还要避开不能吃或不爱吃的食材。对于羽衣甘蓝、藜麦、鹰嘴豆这类平时出现较少的食材，普通食谱库里的搭配记录本来就不多；如果直接让大语言模型凭记忆推荐，又很容易把热量和营养数值算错。针对这些问题，我们开发了基于营养知识图谱与大语言模型的个性化食谱推荐系统，把知识图谱管理、长尾搭配补全、按克重精确核算和大语言模型生成结合起来，让推荐结果有据可查。",
    )
    add_body_p(
        doc,
        "系统分为大模型中心、营养食谱知识管理、个性化营养食谱推荐、个性化营养食谱定制和个性化营养食谱问答五个模块。用户可以在系统中管理云端 API 模型、营养领域专用模型和本地部署的开源模型，上传并核对营养知识四元组和食材营养表，按个人营养目标与口味获取带图谱依据的推荐食谱；条件较严时可继续调整食材克重或自拟配方评分，也可以直接选用真实部署的大模型进行多轮营养问答。",
    )

    # ==================== 二、系统主要功能 ====================
    add_h1(doc, "二、系统主要功能", page_break_before=True)
    add_h2(doc, "2.1 系统功能模块结构")
    add_body_p(
        doc,
        "系统包含大模型中心、营养食谱知识管理、个性化营养食谱推荐、个性化营养食谱定制和个性化营养食谱问答五个主要功能模块，各模块下包含若干具体操作功能，整体结构如图 1 所示。",
    )
    add_figure(doc, counter, "fig0_module_tree.png", "系统功能模块划分", width_cm=15.6)

    add_h2(doc, "2.2 系统主要功能")
    add_body_p(doc, "本系统支持的主要任务及功能入口位置如下：", indent=True, space_after=5.0)
    add_body_p(
        doc,
        "入口位于顶部导航栏第 1 项。统一管理云端 API 模型、营养领域专用模型和本地部署开源模型，展示模型总数及分组统计，支持按名称或提供商筛选，以及添加、编辑和删除模型配置；所有处于可用状态的模型会实时同步至食谱定制与问答页面。",
        bold_prefix="（1）大模型中心。",
    )
    add_body_p(
        doc,
        "入口位于顶部导航栏第 2 项，包括“用户营养知识管理”“营养数据管理”和“知识图谱可视化”三个子页。支持上传 CSV、JSON 格式的营养知识四元组文件并自动校验字段和置信度范围，提供数据集切换、重命名、删除，以及四元组记录的新增、修改、删除、条件检索与统计图表展示；支持导入食材营养表与食谱组成表，并检索标准食材营养目录；支持力导向与环形两种布局查看知识图谱，展开 1～2 跳关联并核对原文依据。",
        bold_prefix="（2）营养食谱知识管理。",
    )
    add_body_p(
        doc,
        "入口位于顶部导航栏第 3 项，包含“个性化食谱推荐”和“食材搭配预测”两个子页。推荐页支持套用常见人群模板或直接填写六项营养目标、偏好食材（标出长尾食材）和忌口食材，也可以用一句话自动解析填入；系统结合营养知识图谱里的长尾搭配线索列出 Top-5 推荐结果、六项营养对照表和食谱—食材—营养关系图。如果条件太严、现成食谱库里没有完全匹配的菜品，页面会说明差在哪些指标上，并给出跳转到食谱定制页继续调量的按钮。食材搭配预测页支持针对单个食材查潜在新搭配，选好后可直接带回推荐页使用。",
        bold_prefix="（3）个性化营养食谱推荐。",
    )
    add_body_p(
        doc,
        "入口位于顶部导航栏第 4 项，包含“智能克重与AI定制”“自拟配方评分评估”和“食谱效果对比”三个子页。克重定制页支持选定基础食谱和大模型，按目标自动调克重或拖滑块手动微调，核对六项营养后再由所选模型生成具体做法和方案；自拟配方页支持自己搭食材和克重，结合系统食谱库与知识图谱算出搭配支持分和营养达标分；食谱效果对比页用于对照不同方案的综合指标变化。",
        bold_prefix="（4）个性化营养食谱定制。",
    )
    add_body_p(
        doc,
        "入口位于顶部导航栏第 5 项。页面分为左栏历史对话、中间聊天区和右栏回答依据三部分，提问前可切换大模型中心里的云端模型或本机已启动的开源模型（如 Qwen2.5-7B-Instruct、FoodyLLM-8B 等）。支持按营养目标配餐、比较食材营养、咨询长尾食材搭配和调整控钠高纤食谱等日常问题，右侧会列出本轮检索到的候选食谱和匹配分数。",
        bold_prefix="（5）个性化营养食谱问答。",
    )

    # ==================== 三、系统功能界面与操作 ====================
    add_h1(doc, "三、系统功能界面与操作", page_break_before=True)

    # ---------- 3.1 系统登录 ----------
    add_h2(doc, "3.1 系统登录", page_break_before=False)
    add_step(
        doc,
        counter,
        "打开系统后进入登录与注册页面。用户在右侧表单可切换“登录”或“注册”标签，输入账号（或邮箱）及密码后点击底部提交按钮即可进入主界面，并通过顶部导航栏切换五大核心功能模块，如图 {fig} 所示。",
        "m1_01_login.png",
        "系统登录与注册页面",
    )

    # ---------- 3.2 大模型中心 (6 张图) ----------
    add_h2(doc, "3.2 大模型中心", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏中的“大模型中心”进入模型管理主页。页面上方统计了模型总数（25 个）、API 模型数（7 个）、本地部署模型数（18 个，置顶展示 FoodyLLM-8B、FoodSEM-LLM、KERL-Nutri、Food-R1、food-Qwen2-VL-2B、FoodLMM、NutriGen-Llama3-8B 和 FoodSky 等 8 个营养领域专用模型）以及当前可用数，如图 {fig} 所示。",
        "m1_02_model_center_home.png",
        "大模型中心主页与营养领域模型分组",
    )
    add_step(
        doc,
        counter,
        "点击页面右上角的“+ 添加模型”按钮，弹出“添加模型”窗口。输入模型名称，在“模型类型”下拉框中选择“API 模型”或“本地部署模型”，补充描述和接口地址后点击“保存模型”即可入库，如图 {fig} 所示。",
        "m1_03_add_model_type.png",
        "添加大模型配置",
    )
    add_step(
        doc,
        counter,
        "在 API 模型分组中点击任意卡片（如 deepseek-v3.2）右上角的编辑图标，可打开“编辑模型”窗口，配置模型描述、API Key、Base URL、API 提供商和启用状态，保存后立即同步到问答与定制模块，如图 {fig} 所示。",
        "m1_04_edit_api_model.png",
        "编辑云端 API 模型配置",
    )
    add_step(
        doc,
        counter,
        "在本地部署模型分组中点击营养领域模型卡片（如 FoodyLLM-8B）右上角的编辑图标，可查看或修改本地推理服务地址、模型说明与启用状态，便于将本地部署的开源营养模型接入系统调度，如图 {fig} 所示。",
        "m1_05_edit_local_model.png",
        "编辑本地营养领域模型配置",
    )
    add_step(
        doc,
        counter,
        "在顶部搜索框中输入名称或来源关键词（例如“Food”），下方分组会实时过滤出匹配的营养领域模型与对应数量徽章，方便快速定位目标模型，如图 {fig} 所示。",
        "m1_06_model_search.png",
        "按关键词筛选营养领域大模型",
    )
    add_step(
        doc,
        counter,
        "点击模型卡片右上角的删除图标，系统弹出“删除模型配置？”确认窗口。点击“确认删除”可将所选模型从模型中心移除，点击“取消”则保留原配置，如图 {fig} 所示。",
        "m1_07_model_delete_confirm.png",
        "删除大模型配置确认",
    )

    # ---------- 3.3 营养食谱知识管理 (8 张图) ----------
    add_h2(doc, "3.3 营养食谱知识管理", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏的“营养食谱知识管理”，默认进入“用户营养知识管理”子页。页面上方提供“功能模块主页”“数据管理”“查询与统计分析”三个切换入口，下方列出已接入的营养知识图谱数据集，支持切换当前数据集、在线重命名和删除，如图 {fig} 所示。",
        "m2_01_kg_home.png",
        "用户营养知识管理主页",
    )
    add_step(
        doc,
        counter,
        "点击“02 数据管理”切换到上传与四元组维护页面。选择本地 CSV 或 JSON 文件后，系统自动检查文件格式、编码大小、必需四元组字段和逐行置信度范围，并预览前 8 条合法数据，确认后点击“通过检查并构建图谱”入库，如图 {fig} 所示。",
        "m2_02_kg_upload_check.png",
        "上传四元组数据并执行格式校验",
    )
    add_step(
        doc,
        counter,
        "在当前数据集的四元组列表右上角点击“+ 新增四元组”，弹出“新增知识四元组”窗口。填入起始实体、实体类型、关系、置信度、目标实体、数据来源和原文证据后点击“保存四元组”写入数据集；列表行尾也支持编辑和删除单条记录，如图 {fig} 所示。",
        "m2_03_kg_quadruple_crud.png",
        "新增营养知识四元组记录",
    )
    add_step(
        doc,
        counter,
        "点击“03 查询与统计分析”切换至检索与统计页面。页面汇总了实体节点数、四元组总数、平均置信度与类别数，以柱状图和横向条形图展示置信度区间分布及高频核心实体，下方支持多条件组合筛选，如图 {fig} 所示。",
        "m2_04_kg_query_stats.png",
        "营养知识图谱查询与统计分析",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“营养数据管理”子页，可查看当前营养计算数据集包含的食材、食谱与长尾食材数量，支持恢复默认数据、导入 JSON 数据，或成对导入食材营养表 CSV 与食谱组成表 CSV，如图 {fig} 所示。",
        "m2_05_nutrition_data.png",
        "营养数据管理与表格导入",
    )
    add_step(
        doc,
        counter,
        "向下滚动至“USDA 食材来源目录”区域，在搜索框中输入食材名称（如“Broccoli”），表格会实时检索对应食材编号及每 100 g 的能量、蛋白质、脂肪、碳水、膳食纤维与钠含量，如图 {fig} 所示。",
        "m2_06_usda_catalog.png",
        "检索标准食材营养成分目录",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“知识图谱可视化”子页，画布默认以力导向布局展示当前数据集的局部实体关联网络。点击任意节点可切换中心实体，点击连线可在右侧面板核查关系类型、置信度与原文证据，如图 {fig} 所示。",
        "m2_07_kg_viz_graph.png",
        "知识图谱力导向关联视图",
    )
    add_step(
        doc,
        counter,
        "点击右上角“环形”布局按钮，将“关联跳数”调整为“2 跳间接关联”后点击“关联分析 →”，画布切换为环形结构并展开二跳关联网络，右侧同步更新选中关系的详细来源与统计信息，如图 {fig} 所示。",
        "m2_08_kg_viz_ring_depth2.png",
        "知识图谱环形布局与二跳展开",
    )

    # ---------- 3.4 个性化营养食谱推荐 (7 张图) ----------
    add_h2(doc, "3.4 个性化营养食谱推荐", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏的“个性化营养食谱推荐”，默认进入“个性化食谱推荐”页面。页面上方列出了四套常用饮食模板（高蛋白低钠·长尾偏好、减脂控卡午餐、控钠高纤护心、超严约束），下方可直接填写六项营养目标、选择喜欢的食材（其中少见食材会标出“长尾”）和需要排除的忌口食材，也可以用下方输入框一句话解析填入。点击“开始个性化食谱推荐 →”后，结果区上方会先列出参与本次排序的知识图谱补全线索，如图 {fig} 所示。",
        "m3_01_rec_profile_and_hit.png",
        "配置饮食画像与查看知识图谱补全推理",
    )
    add_step(
        doc,
        counter,
        "向下滚动可看到推荐结果区。左侧按综合得分列出 Top-5 候选食谱、食材克重、营养分与口味分拆解及六项营养对照表，右上角提供了“自拟配方评分 →”和“克重精调与AI定制 →”两个跳转按钮；右侧则画出当前食谱的食材和营养关系图，如图 {fig} 所示。",
        "m3_02_rec_graph_and_table.png",
        "查看 Top-5 推荐食谱与营养关系图",
    )
    add_step(
        doc,
        counter,
        "点击左侧候选列表中的其他食谱（例如“TOP 2 · 豆腐西兰花藜麦 · 图谱补全”）可以切换查看不同方案；点击右侧关系图里的任意食材或营养节点，下方卡片会显示该节点的类型、用量和属性明细，如图 {fig} 所示。",
        "m3_03_rec_switch_candidate.png",
        "切换候选食谱与查看关系图节点详情",
    )
    add_step(
        doc,
        counter,
        "如果填写的条件过严，或者包含食谱库里没有收录的食材（比如点选“超严约束”模板，要求 420 kcal、蛋白质 50 g、脂肪 8 g、钠 200 mg 并搭配黑松露），页面会弹出差距说明和最接近的基础食谱，并给出“适当放宽约束重新推荐”以及“转入‘个性化营养食谱定制’精调克重并生成 →”两个按钮，如图 {fig} 所示。",
        "m3_04_rec_strict_miss.png",
        "超严约束差距说明与定制模块跳转",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“食材搭配预测”子页，可针对单个食材在营养知识图谱中开展潜在搭配预测。页面上方可切换知识库数据集并查看任务与建议统计，左侧列出历史预测记录，右侧展示当前选中任务的推理概览，如图 {fig} 所示。",
        "m3_05_pair_pred_home.png",
        "食材搭配预测主页与任务列表",
    )
    add_step(
        doc,
        counter,
        "点击右上角“+ 新建搭配预测任务”按钮，弹出配置窗口。填写任务名称，选择目标数据集、探索关系与目标食材（如“羽衣甘蓝”），设置最多返回条数后点击“开始预测并查看结果”，系统综合双向共享特征、共同搭配伙伴及历史关系可信度进行推理排序，如图 {fig} 所示。",
        "m3_06_pair_pred_create.png",
        "新建食材搭配预测任务",
    )
    add_step(
        doc,
        counter,
        "预测完成后，页面下方列出按推荐分数排序的候选搭配列表（如“羽衣甘蓝 → 豆腐”“羽衣甘蓝 → 胡萝卜”）。点击左侧任意搭配条目，右侧展示参考食材、共同特点及原文依据，点击“用该搭配推荐食谱 →”可直接把该食材组合带入个性化食谱推荐页面，如图 {fig} 所示。",
        "m3_07_pair_pred_result.png",
        "查看搭配预测依据并一键带入食谱推荐",
    )

    # ---------- 3.5 个性化营养食谱定制 (6 张图) ----------
    add_h2(doc, "3.5 个性化营养食谱定制", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏的“个性化营养食谱定制”（或者从推荐页点按钮跳转过来），默认打开“智能克重与AI定制”子页。在左侧选好基础食谱和生成模型（这里选用本地部署的 Qwen2.5-7B-Instruct），填好六项营养目标与想融入或排除的食材后，点击“自动精调克重并生成定制方案 →”，系统会先算好各食材用量，再由所选模型在右侧输出具体的定制食谱和烹饪步骤，如图 {fig} 所示。",
        "m4_01_ai_custom_refine.png",
        "智能克重精调与大模型定制食谱生成",
    )
    add_step(
        doc,
        counter,
        "向下滚动页面可以拖动各食材的克重滑块手动微调，改完点“按当前克重重算并生成”就能刷新营养结果和方案；下面同步列出了六项营养逐项验算结果以及用到的基础食谱信息，方便核对数值是否达标，如图 {fig} 所示。",
        "m4_02_ai_custom_verify.png",
        "手动微调克重与六项营养逐项验算",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“自拟配方评分评估”子页，用户可自由组合食材定制配方。在左侧输入食谱名称（如“豆腐菠菜营养米饭”）、添加食材行并配置各食材克重与份数，在右侧设置每份六项营养目标，核对后点击“核验搭配依据并评分 →”提交评估，如图 {fig} 所示。",
        "m4_03_diy_input.png",
        "录入自拟定制食谱与营养目标",
    )
    add_step(
        doc,
        counter,
        "提交评估后，页面下方生成评分报告，分别展示基于系统营养食谱库与知识图谱索引算出的“食谱搭配证据支持分”（本例达 84.3 分、3/3 组搭配均已核验）和“营养目标匹配分”，并附结果解读说明，如图 {fig} 所示。",
        "m4_04_diy_score_result.png",
        "查看自拟配方搭配支持分与营养匹配分",
    )
    add_step(
        doc,
        counter,
        "继续向下滚动可核查“相关参考食谱”“食材搭配证据”与“六项营养逐项验算”三张明细卡片，逐对查看食材共现来源食谱以及每项营养指标的实际值、目标值与偏差比例，如图 {fig} 所示。",
        "m4_05_diy_evidence_and_check.png",
        "核查参考食谱依据与六项营养达标明细",
    )
    add_step(
        doc,
        counter,
        "切换至二级导航栏的“食谱效果对比”子页，用户可输入对比名称、食谱数量与各项指标（或点击“试用示例数据”填入对照数据），点击“查看对比结果”后，下方以柱形进度条直观展示引入知识图谱搭配补偿前后的指标提升情况，如图 {fig} 所示。",
        "m4_06_evaluation_compare.png",
        "食谱推荐效果对比分析",
    )

    # ---------- 3.6 个性化营养食谱问答 (6 张图，含 4 张真机模型多维度实测图) ----------
    add_h2(doc, "3.6 个性化营养食谱问答", page_break_before=True)
    add_step(
        doc,
        counter,
        "点击顶部导航栏的“个性化营养食谱问答”进入三栏式对话工作台。左侧为历史对话记录与搜索栏，中间为问答交互区与快捷提问入口，右上角可实时切换大模型中心内的可用模型，右侧为“回答依据”面板，如图 {fig} 所示。",
        "m5_01_qa_welcome.png",
        "个性化营养食谱问答工作台主页",
    )
    add_step(
        doc,
        counter,
        "点击主区域右上角的模型选择下拉框，系统实时加载大模型中心内所有可用云端 API 模型、营养领域专用模型及本地已就绪开源模型（如 Qwen2.5-7B-Instruct、FoodyLLM-8B 等），选中本地已部署模型时下方提示“本地 GPU 服务已就绪，可直接实时推理”，如图 {fig} 所示。",
        "m5_02_qa_model_dropdown.png",
        "展开并切换同步自大模型中心的问答模型",
    )
    add_step(
        doc,
        counter,
        "在下拉框中选中本机已就绪的 Qwen2.5-7B-Instruct 模型，先测试带多项数值限制的晚餐推荐（要求每份约 550 kcal、蛋白质不少于 35 g、钠不超过 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼）。模型参考右侧检索到的候选食谱，给出了“鸡肉羽衣甘蓝米饭”的食材克重、六项营养数值（551.72 kcal、蛋白质 46.36 g、钠 128.76 mg）和推荐理由，如图 {fig} 所示。",
        "m5_03_qa_dim1_multi_constraint.png",
        "本地模型问答示例一：多约束晚餐推荐",
    )
    add_step(
        doc,
        counter,
        "点击左侧“+ 新建对话”，接着询问减脂期选藜麦还是白米饭更合适，请模型结合系统食谱数据对比能量、蛋白质和膳食纤维。Qwen2.5-7B-Instruct 对照右侧检索出的“鸡肉番茄藜麦碗”“豆腐西兰花藜麦”等食谱，分条列出了两种主食的营养差别，并补充了搭配鸡胸肉和绿叶蔬菜的建议，如图 {fig} 所示。",
        "m5_04_qa_dim2_staple_compare.png",
        "本地模型问答示例二：减脂期主食营养对比",
    )
    add_step(
        doc,
        counter,
        "再新建一条对话，询问羽衣甘蓝和鹰嘴豆这类平时较少用到的食材怎么搭配才能做到高蛋白、低钠。模型结合右侧检索出的含羽衣甘蓝和鹰嘴豆的候选食谱，给出了具体的克重配比与搭配说明，如图 {fig} 所示。",
        "m5_05_qa_dim3_longtail_pairing.png",
        "本地模型问答示例三：长尾食材搭配咨询",
    )
    add_step(
        doc,
        counter,
        "最后测试控钠和高纤维饮食调整需求，询问每餐钠控制在 300 mg 以下同时提高膳食纤维时，豆腐和菠菜类食谱应该怎么改。模型直接选中了右侧低钠高纤维的“豆腐西兰花藜麦”（每份膳食纤维 8.9 g、钠 66.86 mg），并提出了减少橄榄油用量、加大菠菜比例以及水煮去钠等调整建议；左侧列表保留了全部历史会话，支持按关键词搜索和删除，如图 {fig} 所示。",
        "m5_06_qa_dim4_low_sodium_fiber.png",
        "本地模型问答示例四：控钠高纤维膳食调整",
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved DOCX: {OUT_DOCX} (total figures: {counter.n})", flush=True)

    all_text = "\n".join(p.text for p in doc.paragraphs)
    for bad in ("模拟", "演示", "CRUD", "环境配置", "系统内置", "#", "UKGE", "Food.com"):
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

    # Copy convenient top-level copies to D:\第三个工作\
    shutil.copy2(OUT_DOCX, WORK_ROOT / OUT_DOCX.name)
    shutil.copy2(OUT_PDF, WORK_ROOT / OUT_PDF.name)
    print(f"[OK] Copied DOCX & PDF to {WORK_ROOT}", flush=True)


if __name__ == "__main__":
    build_manual()
    export_pdf_and_update_toc()
