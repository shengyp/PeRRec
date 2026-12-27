"""Capture complete fresh live UI screenshots across Login + all 5 refactored modules for the final Operation Manual."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "功能模块截图_2026-12-20"
OUT_DIR.mkdir(parents=True, exist_ok=True)
REAL_QA_DIR = Path(r"D:\第三个工作\营养大模型调用实测\问答真实模型截图")
BASE_URL = os.environ.get("NUTRI_URL", "http://127.0.0.1:8765")
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
SAMPLE_CSV = ROOT / "templates" / "食谱三元组模板.csv"


def shot(page, name: str, full_page: bool = False):
    page.wait_for_timeout(450)
    target = OUT_DIR / name
    page.screenshot(path=str(target), full_page=full_page)
    print(f"[OK] {name}", flush=True)


def click_nav(page, text: str):
    page.locator("header.portal-header nav.portal-nav button", has_text=text).first.click()
    page.wait_for_timeout(600)


def click_subtab(page, text: str):
    page.locator("nav.portal-section-nav button.portal-subtab", has_text=text).first.click()
    page.wait_for_timeout(550)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXE if Path(CHROME_EXE).exists() else None,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        page = context.new_page()
        page.set_default_timeout(30000)

        # ==================== 3.1 系统登录 + 3.2 营养大模型中心 ====================
        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(600)

        if page.locator("button.portal-signout").count() > 0:
            page.locator("button.portal-signout").click()
            page.wait_for_timeout(500)

        reg_btn = page.locator("button", has_text="注册").first
        if reg_btn.count() > 0:
            reg_btn.click()
            page.wait_for_timeout(250)
        page.locator("#login-username").fill("manual_user01")
        page.locator("#login-password").fill("ManualPass123")
        shot(page, "m1_01_login.png")

        page.locator("button.login-submit").click()
        page.wait_for_timeout(900)
        if page.locator("header.portal-header").count() == 0:
            page.locator("button", has_text="登录").first.click()
            page.wait_for_timeout(250)
            page.locator("#login-username").fill("manual_user01")
            page.locator("#login-password").fill("ManualPass123")
            page.locator("button.login-submit").click()
            page.wait_for_selector("header.portal-header", timeout=15000)
        page.wait_for_timeout(700)

        # m1_02: 营养大模型中心主页（含 8 个营养领域专用大模型专区）
        click_nav(page, "营养大模型中心")
        page.wait_for_timeout(500)
        shot(page, "m1_02_model_center_home.png")

        # m1_03: 界面 1 — 添加营养领域 LLM 界面
        page.locator("button", has_text="添加营养 LLM").first.click()
        page.wait_for_timeout(450)
        modal = page.locator(".mc-modal")
        modal.locator("input").nth(0).fill("NutriChat-8B")
        modal.locator("input").nth(1).fill("Qwen2.5-7B-Instruct LoRA")
        modal.locator("input").nth(2).fill("营养领域 · HuggingFace")
        modal.locator("button.mc-chip", has_text="食谱生成").click()
        modal.locator("button.mc-chip", has_text="健康评级").click()
        modal.locator("input").nth(5).fill("https://huggingface.co/Matej/FoodyLLM")
        modal.locator("textarea").first.fill("面向营养估算、健康评级与个性化食谱推荐微调的营养领域大语言模型")
        shot(page, "m1_03_add_model_type.png")
        modal.locator("button", has_text="取消").click()
        page.wait_for_timeout(300)

        # m1_04: 编辑 API 模型（deepseek-v3.2）
        ds_card = page.locator(".mc-card", has_text="deepseek-v3.2").first
        ds_card.scroll_into_view_if_needed()
        ds_card.locator("button.mc-icon-btn.edit").click()
        page.wait_for_timeout(450)
        shot(page, "m1_04_edit_api_model.png")
        page.locator(".mc-modal button", has_text="取消").click()
        page.wait_for_timeout(300)

        # m1_05: 界面 2 — 编辑营养领域 LLM 配置界面（FoodyLLM-8B）
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        foody_card = page.locator(".mc-card", has_text="FoodyLLM-8B").first
        foody_card.scroll_into_view_if_needed()
        foody_card.locator("button.mc-icon-btn.edit").click()
        page.wait_for_timeout(450)
        shot(page, "m1_05_edit_local_model.png")
        page.locator(".mc-modal button", has_text="取消").click()
        page.wait_for_timeout(300)

        # m1_06: 关键词筛选营养领域模型（Nutrition / Food）
        page.evaluate("window.scrollTo(0, 0)")
        page.locator("input.mc-search").fill("Food")
        page.wait_for_timeout(450)
        shot(page, "m1_06_model_search.png")

        # m1_07: 删除模型确认对话框
        first_card = page.locator(".mc-card").first
        first_card.locator("button.mc-icon-btn.del").click()
        page.wait_for_timeout(400)
        shot(page, "m1_07_model_delete_confirm.png")
        page.locator(".mc-modal button", has_text="取消").click()
        page.locator("input.mc-search").fill("")
        page.wait_for_timeout(300)

        # ==================== 3.3 营养食谱知识管理 (8 张) ====================
        click_nav(page, "营养食谱知识管理")
        page.wait_for_timeout(600)
        shot(page, "m2_01_kg_home.png")

        page.locator(".kg-view-tabs button").nth(1).click()
        page.wait_for_timeout(500)
        file_input = page.locator("input[type='file']").first
        if file_input.count() > 0 and SAMPLE_CSV.exists():
            file_input.set_input_files(str(SAMPLE_CSV))
            page.wait_for_selector(".kg-subgraph-card", timeout=15000)
            page.wait_for_timeout(400)
        page.evaluate("window.scrollTo(0, 260)")
        page.wait_for_timeout(300)
        shot(page, "m2_02_kg_upload_check.png")
        page.locator(".kg-subgraph-card").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        shot(page, "m2_02b_kg_upload_subgraph.png")

        page.evaluate("window.scrollTo(0, 900)")
        page.wait_for_timeout(350)
        add_q_btn = page.locator("button", has_text="新增四元组").first
        if add_q_btn.count() > 0:
            add_q_btn.click()
            page.wait_for_timeout(450)
            q_modal = page.locator(".kg-modal, [role='dialog']").last
            q_inputs = q_modal.locator("input")
            if q_inputs.count() >= 6:
                q_inputs.nth(0).fill("羽衣甘蓝")
                q_inputs.nth(1).fill("长尾食材")
                q_inputs.nth(2).fill("搭配示例")
                q_inputs.nth(3).fill("0.91")
                q_inputs.nth(4).fill("藜麦")
                q_inputs.nth(5).fill("食材")
            if q_modal.locator("textarea").count() > 0:
                q_modal.locator("textarea").first.fill("高纤维低钠轻食组合，适合长尾食材营养补全推荐")
            shot(page, "m2_03_kg_quadruple_crud.png")
            q_modal.locator("button", has_text="取消").first.click()
            page.wait_for_timeout(300)

        page.evaluate("window.scrollTo(0, 0)")
        page.locator(".kg-view-tabs button").nth(2).click()
        page.wait_for_timeout(650)
        shot(page, "m2_04_kg_query_stats.png")

        click_subtab(page, "营养数据管理")
        page.wait_for_timeout(550)
        shot(page, "m2_05_nutrition_data.png")

        page.evaluate("window.scrollTo(0, 680)")
        page.wait_for_timeout(450)
        usda_input = page.locator("input[placeholder*='食材'], input[placeholder*='搜索'], input[placeholder*='Broccoli']").last
        if usda_input.count() > 0:
            usda_input.fill("Broccoli")
            page.wait_for_timeout(650)
        shot(page, "m2_06_usda_catalog.png")

        page.evaluate("window.scrollTo(0, 0)")
        click_subtab(page, "知识图谱可视化")
        page.wait_for_timeout(1200)
        shot(page, "m2_07_kg_viz_graph.png")

        ring_btn = page.locator("button", has_text="环形").first
        if ring_btn.count() > 0:
            ring_btn.click()
            page.wait_for_timeout(500)
        depth_sel = page.locator("select").last
        if depth_sel.count() > 0:
            try:
                depth_sel.select_option("2")
            except Exception:
                pass
        analyze_btn = page.locator("button", has_text="关联分析").first
        if analyze_btn.count() > 0:
            analyze_btn.click()
            page.wait_for_timeout(1100)
        shot(page, "m2_08_kg_viz_ring_depth2.png")

        # ==================== 3.4 个性化营养食谱推荐 (8 张：覆盖 Task A 检索 + Task B 两阶段贪心 + 搭配预测) ====================
        page.evaluate("window.scrollTo(0, 0)")
        click_nav(page, "个性化营养食谱推荐")
        page.wait_for_selector(".rp-parse-card", timeout=10000)
        page.wait_for_timeout(1200)
        # m3_01: Task A 糖尿病案例 — 用户问题 + 语义解析槽位 + NCKG SPARQL 查询转化 + 分流横幅
        shot(page, "m3_01_rec_profile_and_hit.png")

        # m3_02: Task A 命中结果 — 左边排序答案（S(r)=0.7r_n+0.3r_p）与六项 RNI 核验 + 右边食谱中心检索子图
        page.evaluate("window.scrollTo(0, 560)")
        page.wait_for_timeout(500)
        nodes = page.locator("g.rp-svg-node")
        if nodes.count() > 2:
            nodes.nth(2).click()
            page.wait_for_timeout(350)
        shot(page, "m3_02_rec_graph_and_table.png")

        # m3_03: 切换 Task B 高血压案例 — 展示问题解析、SPARQL、未命中分流、阶段一能量缩放与阶段二收敛曲线 + 右侧食材子图
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(300)
        page.locator(".rp-preset-btn", has_text="高血压两阶段贪心生成").first.click()
        page.wait_for_selector(".rp-conv-svg", timeout=10000)
        page.wait_for_timeout(600)
        page.evaluate("window.scrollTo(0, 720)")
        page.wait_for_timeout(450)
        shot(page, "m3_03_rec_switch_candidate.png")

        # m3_04: Task B 向下滚动 — 完整展示贪心迭代明细表、最终生成定制食谱（q* 锁定与六项 RNI ±5% 验算）及食材子图 SPARQL
        page.evaluate("window.scrollTo(0, 1280)")
        page.wait_for_timeout(450)
        shot(page, "m3_04_rec_strict_miss.png")

        # m3_05: 切换子页“食材搭配预测”主页
        page.evaluate("window.scrollTo(0, 0)")
        click_subtab(page, "食材搭配预测")
        page.wait_for_timeout(700)
        shot(page, "m3_05_pair_pred_home.png")

        # m3_06: 新建食材搭配预测任务弹窗（无 UKGE，选择鸡蛋验证双向+二跳推理）
        new_task_btn = page.locator("button", has_text="新建搭配预测").first
        if new_task_btn.count() > 0:
            new_task_btn.click()
            page.wait_for_timeout(500)
            lp_modal = page.locator(".lp-modal")
            lp_modal.locator("input").nth(0).fill("羽衣甘蓝搭配关系预测")
            kale_btn = lp_modal.locator(".lp-entity-list button", has_text="羽衣甘蓝").first
            if kale_btn.count() > 0:
                kale_btn.click()
            else:
                lp_modal.locator(".lp-entity-list button").first.click()
            page.wait_for_timeout(350)
            shot(page, "m3_06_pair_pred_create.png")
            lp_modal.locator("button.lp-primary").click()
            page.wait_for_timeout(1000)

        # m3_07: 查看预测搭配排序结果、图谱依据与“用该搭配推荐食谱 →”一键带入按钮
        page.evaluate("window.scrollTo(0, 320)")
        page.wait_for_timeout(450)
        shot(page, "m3_07_pair_pred_result.png")

        # ==================== 3.5 个性化营养食谱定制 (6 张) ====================
        page.evaluate("window.scrollTo(0, 0)")
        click_nav(page, "个性化营养食谱定制")
        page.wait_for_selector(".rc-grid", timeout=10000)
        page.wait_for_timeout(600)

        # m4_01: 智能克重与AI定制 — 选择本地真实 GPU 模型 Qwen2.5-7B-Instruct 生成定制方案
        model_sel = page.locator(".rc-controls select").nth(1)
        if model_sel.count() > 0:
            # Find option containing Qwen2.5-7B-Instruct
            qwen_val = page.evaluate("""
                () => {
                    const sel = document.querySelectorAll('.rc-controls select')[1];
                    if (!sel) return null;
                    const opt = Array.from(sel.options).find(o => o.text.includes('Qwen2.5-7B-Instruct'));
                    return opt ? opt.value : null;
                }
            """)
            if qwen_val:
                model_sel.select_option(qwen_val)
                page.wait_for_timeout(250)
        page.locator(".rc-actions button.rc-btn-primary").click()
        page.wait_for_selector(".rc-output", timeout=90000)
        page.wait_for_timeout(700)
        shot(page, "m4_01_ai_custom_refine.png")

        # m4_02: 向下滚动展示克重滑块、六项营养逐项验算与生成参考依据
        page.evaluate("window.scrollTo(0, 360)")
        page.wait_for_timeout(400)
        shot(page, "m4_02_ai_custom_verify.png")

        # m4_03: 切换子页“自拟配方评分评估” — 录入豆腐 160g + 菠菜 130g + 米饭 180g
        page.evaluate("window.scrollTo(0, 0)")
        click_subtab(page, "自拟配方评分评估")
        page.wait_for_timeout(550)
        name_input = page.locator("label.dc-name input").first
        if name_input.count() > 0:
            name_input.fill("豆腐菠菜营养米饭")
        add_ing_btn = page.locator("button", has_text="添加食材").first
        while page.locator(".dc-part-row").count() < 3 and add_ing_btn.count() > 0:
            add_ing_btn.click()
            page.wait_for_timeout(150)
        # Select 豆腐 / 菠菜 / 米饭 cleanly
        page.evaluate("""
            () => {
                const rows = document.querySelectorAll('.dc-part-row');
                const wanted = [['豆腐', 160], ['菠菜', 130], ['米饭', 180]];
                rows.forEach((row, idx) => {
                    if (idx >= wanted.length) return;
                    const sel = row.querySelector('select');
                    const num = row.querySelector('input[type="number"]');
                    if (sel) {
                        const opt = Array.from(sel.options).find(o => o.text.includes(wanted[idx][0]));
                        if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event('change')); }
                    }
                    if (num) {
                        num.value = String(wanted[idx][1]);
                        num.dispatchEvent(new Event('input'));
                    }
                });
            }
        """)
        page.wait_for_timeout(400)
        shot(page, "m4_03_diy_input.png")

        # m4_04: 提交核验并查看真实搭配支持分（84.3 / 100）与营养匹配分
        page.locator("button.dc-primary").click()
        page.wait_for_selector(".dc-results", timeout=10000)
        page.wait_for_timeout(600)
        page.evaluate("window.scrollTo(0, 560)")
        page.wait_for_timeout(400)
        shot(page, "m4_04_diy_score_result.png")

        # m4_05: 查看相关参考食谱、两两食材搭配依据与六项营养逐项验算
        page.evaluate("window.scrollTo(0, 1120)")
        page.wait_for_timeout(400)
        shot(page, "m4_05_diy_evidence_and_check.png")

        # m4_06: 食谱效果对比子页
        page.evaluate("window.scrollTo(0, 0)")
        click_subtab(page, "食谱效果对比")
        page.wait_for_timeout(500)
        ex_btn = page.locator("button", has_text="试用示例数据").first
        if ex_btn.count() > 0:
            ex_btn.click()
            page.wait_for_timeout(300)
        gen_btn = page.locator("button", has_text="查看对比结果").first
        if gen_btn.count() > 0:
            gen_btn.click()
            page.wait_for_timeout(450)
        page.evaluate("window.scrollTo(0, 440)")
        page.wait_for_timeout(350)
        shot(page, "m4_06_evaluation_compare.png")

        # ==================== 3.6 个性化营养食谱问答 (2 张界面 + 4 张真实模型多维度图) ====================
        page.evaluate("window.scrollTo(0, 0)")
        click_nav(page, "个性化营养食谱问答")
        page.wait_for_selector(".chat-shell", timeout=10000)
        page.wait_for_timeout(600)
        shot(page, "m5_01_qa_welcome.png")

        page.locator(".chat-model-picker .v-field").click()
        page.wait_for_timeout(450)
        shot(page, "m5_02_qa_model_dropdown.png")
        page.keyboard.press("Escape")

        browser.close()

    # Copy our 4 verified real RTX 5070 Ti Qwen2.5-7B-Instruct multi-dimension QA screenshots
    qa_copies = [
        ("qa_01_多约束个性化食谱推荐.png", "m5_03_qa_dim1_multi_constraint.png"),
        ("qa_02_控脂主食与营养对比.png", "m5_04_qa_dim2_staple_compare.png"),
        ("qa_03_长尾食材搭配与知识图谱依据.png", "m5_05_qa_dim3_longtail_pairing.png"),
        ("qa_04_低钠高纤维人群膳食微调.png", "m5_06_qa_dim4_low_sodium_fiber.png"),
    ]
    for src_name, dst_name in qa_copies:
        src = REAL_QA_DIR / src_name
        dst = OUT_DIR / dst_name
        if not src.exists():
            raise FileNotFoundError(f"Missing real QA screenshot: {src}")
        shutil.copy2(src, dst)
        print(f"[COPIED REAL GPU SHOT] {dst_name}", flush=True)

    print(f"ALL FRESH SCREENSHOTS SAVED TO: {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
