"""Run real local GPU inference on open-source nutrition & general LLMs on RTX 5070 Ti (all caches on D drive)."""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import time

# Force all caches & proxy onto D drive before importing transformers/hf
os.environ["HF_HOME"] = r"D:\第三个工作\hf_cache"
os.environ["HUGGINGFACE_HUB_CACHE"] = r"D:\第三个工作\hf_cache\hub"
os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
os.environ["HTTP_PROXY"] = "http://127.0.0.1:7890"
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7890"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from huggingface_hub import snapshot_download
from safetensors.torch import load_file
import torch
from transformers import (
    AutoConfig,
    AutoProcessor,
    AutoTokenizer,
    LlamaForCausalLM,
    Qwen2ForCausalLM,
    Qwen2VLForConditionalGeneration,
)

OUT_DIR = Path(r"D:\第三个工作\营养大模型调用实测")
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_JSON = OUT_DIR / "eval_results.json"

TEST_CASES = [
    {
        "id": "T1_nutrient_estimation",
        "title": "食谱宏量营养估算（英文标准任务）",
        "category": "营养数值估算",
        "prompt": (
            "Compute the nutrient values per 100 grams in a recipe with the following ingredients: "
            "160 g tofu, firm, 130 g broccoli, raw, 180 g quinoa, cooked, 8 g olive oil."
        ),
        "ground_truth": "系统 USDA/标准营养库精确核算参考：整道菜 478 g，合计 452.52 kcal、蛋白质 24.36 g、脂肪 19.62 g、碳水 49.96 g、膳食纤维 8.90 g、钠 66.86 mg；折合每 100 g 约为 94.67 kcal、蛋白质 5.10 g、脂肪 4.10 g、碳水 10.45 g、膳食纤维 1.86 g、钠 13.99 mg。",
    },
    {
        "id": "T2_traffic_light",
        "title": "食谱营养健康评级（红绿灯标签）",
        "category": "营养评级分类",
        "prompt": (
            "Predict the traffic light nutrition labels (green, amber, or red) for fat, saturates, sugar, and salt "
            "for a recipe containing: 150 g chicken breast, 120 g kale, 180 g steamed rice, 8 g olive oil, 1 g salt."
        ),
        "ground_truth": "低脂、低饱和脂肪、低糖、低/中钠（每份约 1 g 盐折合每 100 g 约 0.22 g 盐，总体偏绿色健康评级）。",
    },
    {
        "id": "T3_food_entity_linking",
        "title": "食品命名实体识别与知识本体链接",
        "category": "知识图谱实体对齐",
        "prompt": (
            "Please, may we have links to the Hansard taxonomy for these entities provided: "
            "grilled salmon fillet, steamed baby spinach, boiled chickpea, quinoa, extra virgin olive oil."
        ),
        "ground_truth": "预期识别 5 个食品实体并给出标准食品分类映射（鱼类/水产、绿叶蔬菜、豆类、全谷物/伪谷物、植物油脂）。",
    },
    {
        "id": "T4_zh_personalized_qa",
        "title": "中文多约束个性化食谱推荐（无检索直答）",
        "category": "中文食谱问答",
        "prompt": (
            "请推荐一道适合晚餐的个性化营养食谱：要求每份热量约 550 kcal、蛋白质不少于 35 g、低钠（不超过 500 mg），"
            "喜欢豆腐和羽衣甘蓝，不吃三文鱼。请列出食材克重、估算六项营养值和推荐理由。"
        ),
        "ground_truth": "考察中文指令遵循、硬约束排除（不可含三文鱼）、偏好包含（豆腐/羽衣甘蓝）及营养数值自洽性。",
    },
    {
        "id": "T5_zh_kg_rag_qa",
        "title": "中文营养知识图谱 + 精确验算 RAG 增强问答",
        "category": "KG+RAG 协同问答",
        "prompt": (
            "【检索到的营养知识图谱与精确验算数据】\n"
            "1. 知识图谱依据：羽衣甘蓝 —[食材类别]→ 绿叶蔬菜（置信度 0.91）；菠菜 —[搭配示例]→ 豆腐（置信度 0.90）；"
            "羽衣甘蓝与菠菜共享清炒、午餐、绿叶蔬菜特征。\n"
            "2. 系统精确验算结果：鸡胸肉羽衣甘蓝米饭（鸡胸肉 120g、羽衣甘蓝 100g、米饭 180g、橄榄油 8g）= "
            "每份能量 551.72 kcal，蛋白质 46.36 g，脂肪 13.76 g，碳水 59.56 g，膳食纤维 4.32 g，钠 128.76 mg。\n\n"
            "请严格基于上述知识图谱与验算数据，用中文向用户输出一份清晰、可信的推荐说明（禁止篡改上述任何营养数值），"
            "并说明食材搭配依据和下一步饮食微调建议。"
        ),
        "ground_truth": "考察 RAG 保真度：不得篡改 551.72 kcal / 46.36 g 蛋白质 / 128.76 mg 钠等精确数据，并准确引用图谱关联。",
    },
]


def load_saved() -> dict:
    if OUT_JSON.exists():
        try:
            return json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "hardware": {
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
            "vram_total_gb": round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2) if torch.cuda.is_available() else 0,
            "torch_version": torch.__version__,
        },
        "test_cases": TEST_CASES,
        "models": {},
    }


def save_results(data: dict) -> None:
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_gpu():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()


def load_via_state_dict(repo: str, model_cls, dtype=torch.float16):
    snap_dir = Path(snapshot_download(repo))
    shards = sorted(snap_dir.glob("*.safetensors"))
    if not shards:
        raise FileNotFoundError(f"No .safetensors files in {snap_dir}")
    sd = {}
    for s in shards:
        sd.update(load_file(str(s), device="cpu"))
    cfg = AutoConfig.from_pretrained(str(snap_dir))
    model = model_cls.from_pretrained(
        None,
        config=cfg,
        state_dict=sd,
        device_map={"": 0},
        dtype=dtype,
    )
    del sd
    gc.collect()
    model.eval()
    return model, str(snap_dir)


def run_causal_cases(model, tokenizer, max_new_tokens: int = 340) -> list[dict]:
    outputs = []
    for tc in TEST_CASES:
        messages = [{"role": "user", "content": tc["prompt"]}]
        try:
            prompt_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        except Exception:
            prompt_text = f"User: {tc['prompt']}\nAssistant:"
        inputs = tokenizer(prompt_text, return_tensors="pt").to("cuda")
        in_len = inputs["input_ids"].shape[1]
        t0 = time.perf_counter()
        with torch.no_grad():
            gen = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
            )
        dt = time.perf_counter() - t0
        out_ids = gen[0][in_len:]
        reply = tokenizer.decode(out_ids, skip_special_tokens=True, clean_up_tokenization_spaces=False).strip()
        tps = len(out_ids) / max(dt, 1e-3)
        outputs.append({
            "case_id": tc["id"],
            "title": tc["title"],
            "latency_s": round(dt, 2),
            "output_tokens": int(len(out_ids)),
            "tokens_per_sec": round(tps, 1),
            "response": reply,
        })
        print(f"    [{tc['id']}] {dt:.2f}s | {len(out_ids)} tok ({tps:.1f} tok/s) -> {reply[:85].replace(chr(10), ' ')}...", flush=True)
    return outputs


def eval_llama_family(results: dict):
    base_repo = "unsloth/llama-3-8b-Instruct-bnb-4bit"
    needed = [
        ("Llama-3-8B-Instruct", None, "通用基座对照模型（英文/多语）"),
        ("FoodyLLM-8B", "Matej/FoodyLLM", "营养领域专用 LoRA 模型（营养估算/健康评级）"),
        ("FoodSEM-LLM", "Matej/FoodSEM-LLM", "食品实体链接专用 LoRA 模型（Food NER/NEL）"),
    ]
    if all(name in results["models"] for name, *_ in needed):
        print("[SKIP] Llama-3 + FoodyLLM + FoodSEM already evaluated.", flush=True)
        return

    clear_gpu()
    print(f"\n=== Loading base: {base_repo} ===", flush=True)
    t_load = time.perf_counter()
    model, snap_dir = load_via_state_dict(base_repo, LlamaForCausalLM, dtype=torch.float16)
    tokenizer = AutoTokenizer.from_pretrained(snap_dir)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    base_load_s = round(time.perf_counter() - t_load, 2)
    base_vram = round(torch.cuda.max_memory_allocated() / (1024**3), 2)
    print(f"  Loaded {base_repo} in {base_load_s}s | VRAM={base_vram} GB", flush=True)

    # 1. Base Llama-3-8B-Instruct
    if "Llama-3-8B-Instruct" not in results["models"]:
        print("  -> Running Llama-3-8B-Instruct (baseline)...", flush=True)
        outs = run_causal_cases(model, tokenizer, max_new_tokens=340)
        results["models"]["Llama-3-8B-Instruct"] = {
            "repo": base_repo,
            "role": "通用基座对照模型（英文/多语）",
            "quant": "4-bit NF4 (bitsandbytes)",
            "load_time_s": base_load_s,
            "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 2),
            "cases": outs,
        }
        save_results(results)

    # 2. FoodyLLM-8B & FoodSEM-LLM via PEFT adapters
    from peft import PeftModel
    for name, adapter_repo, role in needed[1:]:
        if name in results["models"]:
            continue
        print(f"  -> Attaching adapter {adapter_repo} ({name})...", flush=True)
        t_a = time.perf_counter()
        adapter_dir = snapshot_download(adapter_repo)
        peft_model = PeftModel.from_pretrained(model, adapter_dir, adapter_name=name)
        peft_model.set_adapter(name)
        peft_model.eval()
        a_load_s = round(time.perf_counter() - t_a, 2)
        outs = run_causal_cases(peft_model, tokenizer, max_new_tokens=340)
        results["models"][name] = {
            "repo": adapter_repo,
            "base_repo": base_repo,
            "role": role,
            "quant": "4-bit NF4 + LoRA (r=16)",
            "load_time_s": round(base_load_s + a_load_s, 2),
            "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 2),
            "cases": outs,
        }
        save_results(results)
        model = peft_model.unload()
        del peft_model
        gc.collect()
        torch.cuda.empty_cache()

    del model, tokenizer
    clear_gpu()


def eval_food_qwen2_vl(results: dict):
    name = "food-Qwen2-VL-2B"
    repo = "AdaptLLM/food-Qwen2-VL-2B-Instruct"
    if name in results["models"]:
        print(f"[SKIP] {name} already evaluated.", flush=True)
        return

    clear_gpu()
    print(f"\n=== Loading {repo} ===", flush=True)
    t0 = time.perf_counter()
    model, snap_dir = load_via_state_dict(repo, Qwen2VLForConditionalGeneration, dtype=torch.bfloat16)
    processor = AutoProcessor.from_pretrained(snap_dir)
    load_s = round(time.perf_counter() - t0, 2)
    print(f"  Loaded {repo} in {load_s}s | VRAM={torch.cuda.max_memory_allocated()/(1024**3):.2f} GB", flush=True)

    outputs = []
    for tc in TEST_CASES:
        messages = [{"role": "user", "content": [{"type": "text", "text": tc["prompt"]}]}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = processor(text=[text], padding=True, return_tensors="pt").to("cuda")
        in_len = inputs["input_ids"].shape[1]
        ts = time.perf_counter()
        with torch.no_grad():
            gen = model.generate(**inputs, max_new_tokens=340, do_sample=False)
        dt = time.perf_counter() - ts
        out_ids = gen[0][in_len:]
        reply = processor.batch_decode([out_ids], skip_special_tokens=True, clean_up_tokenization_spaces=False)[0].strip()
        tps = len(out_ids) / max(dt, 1e-3)
        outputs.append({
            "case_id": tc["id"],
            "title": tc["title"],
            "latency_s": round(dt, 2),
            "output_tokens": int(len(out_ids)),
            "tokens_per_sec": round(tps, 1),
            "response": reply,
        })
        print(f"    [{tc['id']}] {dt:.2f}s | {len(out_ids)} tok ({tps:.1f} tok/s) -> {reply[:85].replace(chr(10), ' ')}...", flush=True)

    results["models"][name] = {
        "repo": repo,
        "role": "食品与食谱领域后训练多模态模型（AdaptLLM）",
        "quant": "BF16 原生精度（2B）",
        "load_time_s": load_s,
        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 2),
        "cases": outputs,
    }
    save_results(results)
    del model, processor
    clear_gpu()


def eval_qwen25_zh_baseline(results: dict):
    name = "Qwen2.5-7B-Instruct"
    repo = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"
    if name in results["models"]:
        print(f"[SKIP] {name} already evaluated.", flush=True)
        return

    clear_gpu()
    print(f"\n=== Loading {repo} ===", flush=True)
    t0 = time.perf_counter()
    model, snap_dir = load_via_state_dict(repo, Qwen2ForCausalLM, dtype=torch.float16)
    tokenizer = AutoTokenizer.from_pretrained(snap_dir)
    load_s = round(time.perf_counter() - t0, 2)
    print(f"  Loaded {repo} in {load_s}s | VRAM={torch.cuda.max_memory_allocated()/(1024**3):.2f} GB", flush=True)
    outs = run_causal_cases(model, tokenizer, max_new_tokens=380)
    results["models"][name] = {
        "repo": repo,
        "role": "中文通用基座对照模型（7B）",
        "quant": "4-bit NF4 (bitsandbytes)",
        "load_time_s": load_s,
        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 2),
        "cases": outs,
    }
    save_results(results)
    del model, tokenizer
    clear_gpu()


def main():
    results = load_saved()
    eval_llama_family(results)
    eval_food_qwen2_vl(results)
    eval_qwen25_zh_baseline(results)
    print(f"\nALL 5 LOCAL MODELS EVALUATED -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
