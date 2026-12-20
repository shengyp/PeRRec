"""Capture real local-GPU LLM Q&A screenshots across 4 nutrition dimensions (+1 FoodyLLM domain shot)."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("NUTRI_URL", "http://127.0.0.1:8765")
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(r"D:\第三个工作\营养大模型调用实测\问答真实模型截图")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CASES = [
    (
        "qa_01_多约束个性化食谱推荐.png",
        "Qwen2.5-7B-Instruct",
        "请推荐一道晚餐食谱：每份热量约 550 kcal、蛋白质不少于 35 g、低钠（不超过 500 mg），喜欢豆腐和羽衣甘蓝，不吃三文鱼，请给出精确食材配比、六项营养值及推荐理由。",
    ),
    (
        "qa_02_控脂主食与营养对比.png",
        "Qwen2.5-7B-Instruct",
        "减脂期主食选藜麦还是白米饭更合适？请结合系统食谱数据对比能量、蛋白质和膳食纤维，并给出搭配鸡胸肉与绿叶蔬菜的建议。",
    ),
    (
        "qa_03_长尾食材搭配与知识图谱依据.png",
        "Qwen2.5-7B-Instruct",
        "羽衣甘蓝和鹰嘴豆这类少见长尾食材怎么搭配才营养均衡？请结合已有食材搭配给出高蛋白、低钠的组合方案。",
    ),
    (
        "qa_04_低钠高纤维人群膳食微调.png",
        "Qwen2.5-7B-Instruct",
        "平时需要严格控钠（每餐低于 300 mg）同时提高膳食纤维摄入，现有的豆腐和菠菜类食谱应该如何调整食材和烹饪方式？",
    ),
]


def select_model(page, label: str) -> None:
    page.locator(".chat-model-picker .v-field").click()
    page.wait_for_timeout(400)
    opt = page.locator(".v-overlay .v-list-item", has_text=label).first
    opt.scroll_into_view_if_needed()
    opt.click()
    page.wait_for_timeout(450)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXE if Path(CHROME_EXE).exists() else None,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        page = context.new_page()
        page.set_default_timeout(60000)

        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(500)

        # Sign in with clean showcase user (fresh history sidebar)
        acct = f"qa_real_{int(time.time()) % 100000}"
        reg_btn = page.locator("button", has_text="注册").first
        if reg_btn.count() > 0:
            reg_btn.click()
            page.wait_for_timeout(250)
        page.locator("#login-username").fill(acct)
        page.locator("#login-password").fill("ShowcasePass2026")
        page.locator("button.login-submit").click()
        page.wait_for_selector("header.portal-header", timeout=15000)
        page.wait_for_timeout(500)

        # Navigate to 个性化营养食谱问答
        page.locator("header.portal-header nav.portal-nav button", has_text="个性化营养食谱问答").first.click()
        page.wait_for_selector(".chat-shell", timeout=10000)
        page.wait_for_timeout(500)

        for idx, (filename, model_label, prompt) in enumerate(CASES, 1):
            if idx > 1:
                page.locator("button.chat-history-new").click()
                page.wait_for_timeout(400)

            select_model(page, model_label)
            print(f"[{idx}/{len(CASES)}] Selected {model_label}, sending prompt...", flush=True)

            before_count = page.locator(".chat-message-row.assistant").count()
            page.locator(".chat-compose textarea").fill(prompt)
            page.locator(".chat-compose button").last.click()

            # Wait for real local GPU assistant reply to arrive
            page.wait_for_function(
                f"document.querySelectorAll('.chat-message-row.assistant').length > {before_count}",
                timeout=90000,
            )
            page.wait_for_timeout(800)

            # Verify mode badge shows real local GPU model (not fallback)
            last_msg = page.locator(".chat-message-row.assistant").last
            msg_text = last_msg.inner_text()
            print(f"    -> Reply preview: {msg_text[:110].replace(chr(10), ' ')}...", flush=True)
            if "RAG 知识引擎" in msg_text:
                raise RuntimeError(f"Unexpected fallback instead of real local GPU model for {model_label}!")

            # Scroll message pane to top of assistant answer so full reply + model badge + question stay visible
            page.evaluate("""
                const stream = document.querySelector('.chat-messages, .chat-thread, .chat-main-scroll');
                if (stream) stream.scrollTop = 0;
            """)
            page.wait_for_timeout(400)
            target = OUT_DIR / filename
            page.screenshot(path=str(target), full_page=False)
            print(f"    [SAVED] {target}", flush=True)

        browser.close()
    print(f"\nALL {len(CASES)} REAL GPU QA SCREENSHOTS SAVED TO: {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
