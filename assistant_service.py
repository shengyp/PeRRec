"""Grounded nutrition Q&A, LLM Center dispatch, KG subgraph QA, and RAG recipe generation."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from core import Engine, LABELS, NUTRIENTS
from generator import NUTRI_TAG_CN, _constraint_deviation, generate, ingredient_nutri_tags, tgo_iqd_optimize, verify_recipe
import kg_service
import model_service

OLLAMA_URL = os.environ.get("NUTRI_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("NUTRI_OLLAMA_MODEL", "").strip()


def _remote_models() -> list[dict]:
    """Read env-configured model metadata only; API keys never leave the backend."""
    try:
        entries = json.loads(os.environ.get("NUTRI_LLM_PROVIDERS", "[]"))
    except ValueError:
        return []
    if not isinstance(entries, list):
        return []
    result = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        name, endpoint, key_env = item.get("model"), item.get("base_url"), item.get("api_key_env")
        if not all(isinstance(value, str) and value.strip() for value in (name, endpoint, key_env)):
            continue
        if not endpoint.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
            continue
        result.append({
            "id": f"remote:{len(result)}",
            "label": str(item.get("label", name))[:80],
            "provider": str(item.get("provider", "兼容接口"))[:40],
            "available": bool(os.environ.get(key_env)),
            "model": name,
            "base_url": endpoint.rstrip("/"),
            "api_key_env": key_env,
        })
    return result


def model_catalog() -> dict:
    models: list[dict] = []

    # Load models registered in LLM Model Center
    center = model_service.list_models()
    seen_names: set[str] = set()
    for item in center["items"]:
        if item["status"] != "available":
            continue
        seen_names.add(item["name"])
        is_api = item["model_type"] == "api"
        configured = item["has_api_key"] and bool(item["base_url"]) if is_api else bool(item["base_url"])
        models.append({
            "id": f"db:{item['id']}",
            "label": item["name"],
            "provider": item["provider"] or ("API 模型" if is_api else "本地部署模型"),
            "model_type": item["model_type"],
            "available": True,
            "configured": configured,
            "message": (
                "已配置 API 密钥，可直接调用"
                if (is_api and configured)
                else ("API 模型（未填密钥时自动启用营养知识库辅助生成）" if is_api else "本地部署模型（本地服务就绪时直连，否则启用知识库辅助生成）")
            ),
        })

    # Discover live Ollama / local GPU models and mark live status
    try:
        tags_opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if ("127.0.0.1" in OLLAMA_URL or "localhost" in OLLAMA_URL) else urllib.request.build_opener()
        with tags_opener.open(OLLAMA_URL + "/api/tags", timeout=1.5) as response:
            data = json.load(response)
        names = sorted({
            item.get("name")
            for item in data.get("models", [])
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        })
        live_set = set(names)
        for m in models:
            if m.get("model_type") == "local" and m.get("label") in live_set:
                m["message"] = "本地 GPU 服务已就绪，可直接实时推理"
        for name in names:
            if name in seen_names:
                continue
            models.append({
                "id": f"ollama:{name}",
                "label": name,
                "provider": "本地 GPU 模型",
                "model_type": "local",
                "available": True,
                "configured": True,
                "message": "本地 GPU 服务已就绪，可直接实时推理",
            })
        if OLLAMA_MODEL and OLLAMA_MODEL not in names and OLLAMA_MODEL not in seen_names:
            models.append({
                "id": f"ollama:{OLLAMA_MODEL}",
                "label": OLLAMA_MODEL,
                "provider": "Ollama 本地模型",
                "model_type": "local",
                "available": False,
                "configured": False,
                "message": "配置的模型尚未安装",
            })
    except (OSError, ValueError, urllib.error.URLError):
        if OLLAMA_MODEL and OLLAMA_MODEL not in seen_names:
            models.append({
                "id": f"ollama:{OLLAMA_MODEL}",
                "label": OLLAMA_MODEL,
                "provider": "Ollama 本地模型",
                "model_type": "local",
                "available": False,
                "configured": False,
                "message": "无法连接 Ollama",
            })

    for item in _remote_models():
        models.append({
            "id": item["id"],
            "label": item["label"],
            "provider": item["provider"],
            "model_type": "api",
            "available": item["available"],
            "configured": item["available"],
            "message": "已配置密钥；调用时验证连接" if item["available"] else "尚未配置密钥",
        })

    default_model = next(
        (m["id"] for m in models if m["available"] and "deepseek" in m["label"].lower()),
        next((m["id"] for m in models if m["available"]), ""),
    )
    return {"default": default_model, "models": models}


def model_status() -> dict:
    """Legacy endpoint response for older frontend bundles."""
    catalog = model_catalog()
    available = next((m for m in catalog["models"] if m["id"] != "knowledge" and m["available"]), None)
    return {
        "configured": len(catalog["models"]) > 1,
        "available": available is not None,
        "model": available["label"] if available else None,
        "message": "营养大模型中心已就绪" if available else "当前可使用知识检索回答",
    }


def parse_request_detailed(question: str, engine: Engine) -> dict:
    """Parse Nutri20K-style personalized nutrition question into Health_Status, RNI constraints, Likes, and Dislikes."""
    unit_map = {
        "energy_kcal": "kcal",
        "protein_g": "g",
        "fat_g": "g",
        "carbs_g": "g",
        "fiber_g": "g",
        "sodium_mg": "mg",
    }
    name_patterns = {
        "energy_kcal": r"(?:能量|热量|卡路里)",
        "protein_g": r"蛋白(?:质)?",
        "fat_g": r"脂肪",
        "carbs_g": r"(?:碳水化合物|碳水)",
        "fiber_g": r"(?:膳食纤维|纤维)",
        "sodium_mg": r"(?:钠|盐分)",
    }
    unit_patterns = {
        "energy_kcal": r"(?:千卡|大卡|kcal)?",
        "protein_g": r"(?:克|g)?",
        "fat_g": r"(?:克|g)?",
        "carbs_g": r"(?:克|g)?",
        "fiber_g": r"(?:克|g)?",
        "sodium_mg": r"(?:毫克|mg)?",
    }

    # 1. Extract Health_Status
    health_rules = [
        ("糖尿病", ("糖尿病", "控糖", "血糖", "diabetes")),
        ("高血压", ("高血压", "控钠", "降压", "hypertension")),
        ("高血脂", ("高血脂", "降脂", "血脂", "hyperlipidemia")),
        ("减脂控重", ("减脂", "减肥", "控卡", "瘦身")),
        ("增肌训练", ("增肌", "健身", "运动恢复")),
    ]
    health_status = "常规均衡营养管理"
    q_lower = question.lower()
    for label, kws in health_rules:
        if any(kw in question or kw in q_lower for kw in kws):
            health_status = label
            break

    # 2. Extract structured RNI constraints supporting [l, u] range, <= upper, >= lower, and point targets
    targets: dict[str, float] = {}
    constraints: dict[str, dict] = {}

    for key in NUTRIENTS:
        np_pat = name_patterns[key]
        up_pat = unit_patterns[key]
        u_str = unit_map[key]

        # Range: e.g. 能量 500-550 kcal / 蛋白质 22～26 g
        m_range = re.search(
            rf"{np_pat}\s*(?:在|为|控制在|达到|严格命中|命中)?\s*(\d+(?:\.\d+)?)\s*(?:[-–—~～至到])\s*(\d+(?:\.\d+)?)\s*{up_pat}",
            question,
            re.I,
        )
        if m_range:
            lo, hi = float(m_range.group(1)), float(m_range.group(2))
            if lo > hi:
                lo, hi = hi, lo
            if hi > 0:
                mid = round((lo + hi) / 2.0, 2)
                targets[key] = mid
                constraints[key] = {
                    "op": "range",
                    "min": lo,
                    "max": hi,
                    "target": mid,
                    "label": f"{lo:g}–{hi:g} {u_str}",
                }
                continue

        # Upper bound: <= / ≤ / 不超过 / 低于 / 少于 / 低钠 400 mg
        m_lte = re.search(
            rf"{np_pat}\s*(?:<=|≤|<|不超过|低于|少于|不高于|控制在以下|上限)\s*(\d+(?:\.\d+)?)\s*{up_pat}",
            question,
            re.I,
        )
        if m_lte:
            hi = float(m_lte.group(1))
            if hi > 0:
                targets[key] = hi
                constraints[key] = {"op": "lte", "max": hi, "target": hi, "label": f"≤ {hi:g} {u_str}"}
                continue

        # Lower bound: >= / ≥ / 不少于 / 高于 / 不低于 / 至少
        m_gte = re.search(
            rf"{np_pat}\s*(?:>=|≥|>|不少于|不低于|高于|至少|达到以上|下限)\s*(\d+(?:\.\d+)?)\s*{up_pat}",
            question,
            re.I,
        )
        if m_gte:
            lo = float(m_gte.group(1))
            if lo > 0:
                targets[key] = lo
                constraints[key] = {"op": "gte", "min": lo, "target": lo, "label": f"≥ {lo:g} {u_str}"}
                continue

        # Point target
        point_patterns = [rf"{np_pat}\D{{0,8}}(\d+(?:\.\d+)?)\s*{up_pat}"]
        if key == "energy_kcal":
            point_patterns.append(r"(\d+(?:\.\d+)?)\s*(?:千卡|大卡|kcal)")
        for pat in point_patterns:
            m_pt = re.search(pat, question, re.I)
            if m_pt:
                val = float(m_pt.group(1))
                if val > 0:
                    targets[key] = val
                    default_op = "lte" if key == "sodium_mg" else ("gte" if key == "fiber_g" else "eq")
                    prefix = "≤ " if default_op == "lte" else ("≥ " if default_op == "gte" else "≈ ")
                    entry = {"op": default_op, "target": val, "label": f"{prefix}{val:g} {u_str}"}
                    if default_op == "lte":
                        entry["max"] = val
                    elif default_op == "gte":
                        entry["min"] = val
                    constraints[key] = entry
                    break

    def has_positive_keyword(keywords: tuple[str, ...]) -> bool:
        for word in keywords:
            pos = question.find(word)
            if pos == -1:
                continue
            prefix = question[max(0, pos - 4) : pos]
            if not re.search(r"不|不要|别|非|无", prefix):
                return True
        return False

    # Semantic nutrition shortcuts when explicit numbers are omitted
    if "energy_kcal" not in targets:
        if has_positive_keyword(("减脂", "低卡", "轻食", "控卡")):
            targets["energy_kcal"] = 450.0
            constraints["energy_kcal"] = {"op": "lte", "max": 450.0, "target": 450.0, "label": "≤ 450 kcal"}
        elif has_positive_keyword(("增肌", "高能量")):
            targets["energy_kcal"] = 650.0
            constraints["energy_kcal"] = {"op": "eq", "target": 650.0, "label": "≈ 650 kcal"}
    if "protein_g" not in targets and has_positive_keyword(("高蛋白", "增肌", "补蛋白")):
        targets["protein_g"] = 35.0
        constraints["protein_g"] = {"op": "gte", "min": 35.0, "target": 35.0, "label": "≥ 35 g"}
    if "fat_g" not in targets and has_positive_keyword(("低脂", "少油", "减脂")):
        targets["fat_g"] = 15.0
        constraints["fat_g"] = {"op": "lte", "max": 15.0, "target": 15.0, "label": "≤ 15 g"}
    if "carbs_g" not in targets and has_positive_keyword(("低碳", "控糖")):
        targets["carbs_g"] = 45.0
        constraints["carbs_g"] = {"op": "lte", "max": 45.0, "target": 45.0, "label": "≤ 45 g"}
    if "fiber_g" not in targets and has_positive_keyword(("高纤维", "高纤", "膳食纤维")):
        targets["fiber_g"] = 8.0
        constraints["fiber_g"] = {"op": "gte", "min": 8.0, "target": 8.0, "label": "≥ 8 g"}
    if "sodium_mg" not in targets and has_positive_keyword(("低钠", "低盐", "清淡", "高血压")):
        targets["sodium_mg"] = 450.0
        constraints["sodium_mg"] = {"op": "lte", "max": 450.0, "target": 450.0, "label": "≤ 450 mg"}

    # Clause-level negation parsing so "不吃三文鱼和鸡胸肉" puts BOTH into dislikes
    likes: list[str] = []
    dislikes: list[str] = []
    extra_dislikes_names: list[str] = []
    clauses = re.split(r"[，,。；;！？!\n]+", question)
    neg_pattern = re.compile(r"不吃|不要|避免|过敏|禁用|排除|忌口|不加|不含|不能吃")
    pos_pattern = re.compile(r"喜欢|想吃|想要|加入|包含|搭配|偏好|推荐含|含")
    for clause in clauses:
        if not clause.strip():
            continue
        found = []
        for item in engine.ingredients.values():
            idx = clause.find(item["name"])
            if idx != -1:
                found.append((idx, item["id"], item["name"]))
        found.sort(key=lambda x: x[0])
        if found:
            current_neg = False
            last_end = 0
            for idx, ing_id, name in found:
                segment = clause[last_end:idx]
                neg_matches = list(neg_pattern.finditer(segment))
                pos_matches = list(pos_pattern.finditer(segment))
                last_neg = neg_matches[-1].start() if neg_matches else -1
                last_pos = pos_matches[-1].start() if pos_matches else -1
                if last_neg > last_pos:
                    current_neg = True
                elif last_pos > last_neg:
                    current_neg = False
                elif not re.search(r"和|与|及|、|或者|或|还有", segment):
                    current_neg = False
                if current_neg:
                    if ing_id not in dislikes:
                        dislikes.append(ing_id)
                else:
                    if ing_id not in likes and ing_id not in dislikes:
                        likes.append(ing_id)
                last_end = idx + len(name)
        # Also detect general dietary exclusions not in the 12-item table (e.g., 花生, 乳制品, 海鲜)
        for allergen in ("花生", "乳制品", "牛奶", "奶酪", "坚果", "麸质", "海鲜"):
            pos = clause.find(allergen)
            if pos != -1 and neg_pattern.search(clause[:pos]):
                if allergen not in extra_dislikes_names:
                    extra_dislikes_names.append(allergen)

    likes = [x for x in likes if x not in dislikes]
    return {
        "health_status": health_status,
        "targets": targets,
        "constraints": constraints,
        "likes": likes,
        "dislikes": dislikes,
        "extra_dislikes_names": extra_dislikes_names,
    }


def parse_request(question: str, engine: Engine) -> tuple[dict, list[str], list[str]]:
    parsed = parse_request_detailed(question, engine)
    return parsed["targets"], parsed["likes"], parsed["dislikes"]


def _load_kg_pairing_edges() -> list[dict]:
    """Load pairing/complementary quadruples from user KG so CRUD edits directly inform recipe scoring."""
    try:
        kg_sum = kg_service.summary()
        if not kg_sum.get("available") or not kg_sum.get("dataset"):
            return []
        did = kg_sum["dataset"]["id"]
        page = kg_service.triples(did, q="", page=1, page_size=100)
        return [
            item for item in page.get("items", [])
            if (item.get("confidence") or 0) >= 0.5
            and (item.get("head_type") in ("食材", "小众食材", "长尾食材", "未分类") or item.get("tail_type") in ("食材", "小众食材", "长尾食材", "未分类"))
        ]
    except Exception:
        return []


def _invoke_llm_messages(model_id: str, messages: list[dict]) -> tuple[str | None, str, str]:
    """Try invoking a configured LLM. Returns (content_or_None, saved_mode, status_note)."""
    if model_id == "knowledge":
        return None, "knowledge", "内置知识检索引擎"

    if model_id.startswith("db:"):
        raw_id = model_id.removeprefix("db:")
        record = model_service.get_model(int(raw_id), include_secret=True) if raw_id.isdigit() else None
        if record is None or record["status"] != "available":
            raise ValueError("所选模型不可用，请检查营养大模型中心配置")
        if record["model_type"] == "api":
            if not record["api_key"] or not record["base_url"]:
                return None, f"{record['name']} (RAG 知识引擎)", f"模型 {record['name']} 尚未在营养大模型中心填写 API Key，已自动使用营养 RAG 知识引擎生成结果"
            payload = json.dumps({"model": record["name"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
            req = urllib.request.Request(
                record["base_url"].rstrip("/") + "/chat/completions",
                payload,
                {"Content-Type": "application/json", "Authorization": "Bearer " + record["api_key"]},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    result = json.load(resp)
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                if isinstance(content, str) and content.strip():
                    return content.strip(), f"{record['provider']} · {record['name']}", f"由营养大模型中心 API 模型 {record['name']} 实时生成"
            except (OSError, ValueError, urllib.error.URLError) as exc:
                return None, f"{record['name']} (RAG 降级)", f"API 模型 {record['name']} 暂不可达（{exc}），已切换为内置营养 RAG 引擎生成"
            return None, f"{record['name']} (RAG 降级)", f"API 模型 {record['name']} 返回为空，已切换为内置营养 RAG 引擎生成"

        # Local model via Ollama-compatible endpoint
        endpoint = (record["base_url"] or OLLAMA_URL).rstrip("/")
        payload = json.dumps({"model": record["name"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
        req = urllib.request.Request(endpoint + "/api/chat", payload, {"Content-Type": "application/json"}, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if ("127.0.0.1" in endpoint or "localhost" in endpoint) else urllib.request.build_opener()
        try:
            with opener.open(req, timeout=90) as resp:
                result = json.load(resp)
            content = result.get("message", {}).get("content", "")
            if isinstance(content, str) and content.strip():
                return content.strip(), f"本地模型 · {record['name']}", f"由本地部署模型 {record['name']} 实时生成"
        except (OSError, ValueError, urllib.error.URLError):
            return None, f"{record['name']} (RAG 知识引擎)", f"本地模型服务（{endpoint}）未启动或未加载 {record['name']}，已使用内置营养 RAG 引擎生成"
        return None, f"{record['name']} (RAG 知识引擎)", f"本地模型 {record['name']} 未返回内容，已使用内置营养 RAG 引擎生成"

    if model_id.startswith("ollama:"):
        model_name = model_id.removeprefix("ollama:")
        payload = json.dumps({"model": model_name, "messages": messages, "stream": False}, ensure_ascii=False).encode()
        req = urllib.request.Request(OLLAMA_URL + "/api/chat", payload, {"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.load(resp)
            content = result.get("message", {}).get("content", "")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("模型返回了空回答")
            return content.strip(), model_id, f"由本地 Ollama 模型 {model_name} 实时生成"
        except (OSError, ValueError, urllib.error.URLError) as error:
            raise ValueError(f"模型调用失败：{error}") from error

    remote = next((item for item in _remote_models() if item["id"] == model_id), None)
    if remote is None or not remote["available"]:
        raise ValueError("所选模型配置已变更，请刷新模型列表")
    payload = json.dumps({"model": remote["model"], "messages": messages, "stream": False}, ensure_ascii=False).encode()
    req = urllib.request.Request(
        remote["base_url"] + "/chat/completions",
        payload,
        {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ[remote["api_key_env"]]},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.load(resp)
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("模型返回了空回答")
        saved_model = f"{remote['provider']} · {remote['label']} ({remote['model']})"
        return content.strip(), saved_model, f"由外部接口模型 {remote['label']} 实时生成"
    except (OSError, ValueError, urllib.error.URLError) as error:
        raise ValueError(f"模型调用失败：{error}") from error


def _knowledge_fallback_reply(question: str, engine: Engine, recipes: list[dict], note: str = "") -> str:
    if "小众" in question or "长尾" in question or "知识补偿" in question:
        count = len([key for key in engine.ingredients if engine.is_tail(key)])
        base = (
            f"在当前数据集中，小众食材指在食谱中出现次数较少的食材。系统以出现频次的第 25 百分位为阈值，"
            f"目前识别出 {count} 种小众食材。知识补偿会参考较常见且特征相近的食材，提出候选关联；"
            f"这些关联会单独标记为推断，不会改变营养数值。"
        )
        return f"{base}\n\n（{note}）" if note else base
    if not recipes:
        base = "当前食谱库中没有符合排除条件的候选食谱。可以调整偏好，或导入更多食谱数据。"
        return f"{base}\n\n（{note}）" if note else base
    lines = ["根据当前营养知识库与食谱数据，检索到以下候选（每份营养值由程序精确计算）："]
    for index, recipe in enumerate(recipes, 1):
        n = recipe["nutrition"]
        parts = "、".join(f"{p['name']} {p['grams']}g" for p in recipe["ingredients"])
        lines.append(
            f"{index}. {recipe['name']}（{parts}）：约 {n['energy_kcal']} kcal，蛋白质 {n['protein_g']} g，"
            f"脂肪 {n['fat_g']} g，碳水 {n['carbs_g']} g，膳食纤维 {n['fiber_g']} g，钠 {n['sodium_mg']} mg。"
        )
    lines.append("以上候选按营养目标与偏好综合排序；小众食材补偿关联需人工核查。")
    if note:
        lines.append(f"说明：{note}")
    return "\n".join(lines)


def answer(question: str, engine: Engine, history: list[dict] | None = None,
           model_id: str | None = None) -> tuple[str, str, list[dict]]:
    catalog = model_catalog()
    effective_id = model_id or catalog["default"] or "knowledge"
    targets, likes, dislikes = parse_request(question, engine)
    recipes = engine.recommend(targets, likes, dislikes, limit=3, kg_pairs=_load_kg_pairing_edges())
    context = [{
        "name": x["name"],
        "per_serving": x["nutrition"],
        "score": x["score"],
        "ingredients": x["ingredients"],
    } for x in recipes]
    if effective_id == "knowledge":
        return _knowledge_fallback_reply(question, engine, recipes), effective_id, context
    selected = next((item for item in catalog["models"] if item["id"] == effective_id), None)
    if selected is None:
        raise ValueError("所选模型不存在，请刷新模型列表")
    if not selected["available"]:
        raise ValueError(f"模型 {selected['label']} 当前不可用：{selected['message']}")

    clean_q = question.strip()
    is_english_task = bool(re.search(r"[A-Za-z]{3,}", clean_q)) and not re.search(r"[\u4e00-\u9fff]", clean_q)
    greeting_patterns = (
        "你好", "您好", "嗨", "哈喽", "在吗", "你是谁", "介绍一下", "你能做什么", "怎么用", "谢谢", "感谢",
        "hi", "hello", "hey",
    )
    is_smalltalk = (
        len(clean_q) <= 18
        and not targets
        and not likes
        and not dislikes
        and any(g in clean_q.lower() for g in greeting_patterns)
    )

    if is_smalltalk:
        messages = [
            {
                "role": "system",
                "content": "你是“个性化营养食谱推荐系统”的智能助手。请用友好、简洁的简体中文直接回应用户的问候或问题，可以简短说明你支持按热量/蛋白质/低钠和食材偏好推荐食谱、分析营养成分，不要主动输出无关的食谱评测或历史任务。",
            },
            {"role": "user", "content": clean_q},
        ]
    elif is_english_task:
        messages = [{"role": "user", "content": clean_q}]
    else:
        prompt = (
            "请直接针对下面的【用户当前问题】用简体中文作答。不要被上一轮对话的格式（如红绿灯标签等）带偏。\n"
            "若问题涉及食谱推荐或营养数值，请严格依据下方系统检索与精确验算的【候选食谱】作答，禁止篡改或编造营养数值；推断关联不可当成真实食谱事实。\n"
            f"【用户当前问题】{clean_q}\n"
            f"【解析出的约束】{json.dumps({'targets': targets, 'likes': likes, 'dislikes': dislikes}, ensure_ascii=False)}\n"
            f"【系统检索与精确验算候选食谱】{json.dumps(context, ensure_ascii=False)}"
        )
        messages = [{"role": "system", "content": "你是基于营养知识图谱与精确验算引擎的中文食谱问答助手。所有营养数值必须以程序验算结果为准，不可篡改。"}]
        for item in (history or [])[-6:]:
            if item.get("role") in ("user", "assistant"):
                messages.append({"role": item["role"], "content": item.get("content", "")[:1200]})
        messages.append({"role": "user", "content": prompt})

    content, saved_mode, note = _invoke_llm_messages(effective_id, messages)
    if content is None:
        return _knowledge_fallback_reply(question, engine, recipes, note=note), saved_mode, context
    return content, saved_mode, context


def _collect_uploaded_kg_evidence(keywords: list[str], limit: int = 8) -> list[dict]:
    """Query uploaded uncertain KG datasets for triples mentioning target ingredients/recipes."""
    if not keywords:
        return []
    try:
        kg_sum = kg_service.summary()
        if not kg_sum.get("available") or not kg_sum.get("dataset"):
            return []
        dataset_id = kg_sum["dataset"]["id"]
        seen: set[int] = set()
        collected: list[dict] = []
        for kw in keywords[:6]:
            if not kw:
                continue
            page = kg_service.triples(dataset_id, kw, 1, 5)
            for item in page.get("items", []):
                if item["id"] not in seen:
                    seen.add(item["id"])
                    collected.append(item)
                if len(collected) >= limit:
                    return collected
        return collected
    except Exception:
        return []


def _build_task_a_sparql(health_status: str, constraints: dict, likes_names: list[str], dislikes_names: list[str]) -> str:
    """Construct NCKG SPARQL query for Task A: Recipe-centered Subgraph Retrieval (Nutri20K Sec 4.2)."""
    lines = [
        "PREFIX nckg: <http://nutri20k.org/nckg#>",
        f"# 健康场景: {health_status}",
        "SELECT DISTINCT ?recipe ?ingredient ?nutrient ?value WHERE {",
        "  ?recipe a nckg:Recipe ;",
        "          nckg:hasIngredient ?ingredient ;",
        "          nckg:hasNutrient ?nutrient .",
    ]
    if likes_names:
        in_likes = ", ".join(f'"{name}"' for name in likes_names)
        lines.append(f"  FILTER EXISTS {{ ?recipe nckg:hasIngredient ?pref . FILTER(?pref IN ({in_likes})) }}")
    if dislikes_names:
        in_dislikes = ", ".join(f'"{name}"' for name in dislikes_names)
        lines.append(f"  FILTER NOT EXISTS {{ ?recipe nckg:hasIngredient ?excl . FILTER(?excl IN ({in_dislikes})) }}")
    if constraints:
        rni_clauses = []
        for k, c in constraints.items():
            op = c.get("op")
            if op == "range":
                rni_clauses.append(f"(?{k} >= {c['min']:g} && ?{k} <= {c['max']:g})")
            elif op == "lte":
                rni_clauses.append(f"?{k} <= {c['max']:g}")
            elif op == "gte":
                rni_clauses.append(f"?{k} >= {c['min']:g}")
            else:
                rni_clauses.append(f"ABS(?{k} - {c['target']:g}) / {c['target']:g} <= 0.35")
        lines.append("  FILTER(")
        for i in range(0, len(rni_clauses), 2):
            chunk = " && ".join(rni_clauses[i : i + 2])
            suffix = " &&" if i + 2 < len(rni_clauses) else ""
            lines.append(f"    {chunk}{suffix}")
        lines.append("  )")
    lines.append("} LIMIT 100")
    return "\n".join(lines)


def _build_task_b_ingredient_subgraph(
    engine: Engine,
    likes: list[str],
    dislikes: list[str],
    targets: dict,
    uploaded_triples: list[dict],
) -> dict:
    """Construct 3-6 ingredient subgraph via cooccursWith / complements (<=2 hops) + hasNutriTag (Nutri20K Sec 4.3)."""
    dislikes_set = set(dislikes)
    available_ids = [iid for iid in engine.ingredients if iid not in dislikes_set]
    if not available_ids:
        available_ids = list(engine.ingredients.keys())

    # Seed from preferred ingredients (or highest-protein ingredient if none specified)
    seeds = [x for x in likes if x in engine.ingredients and x not in dislikes_set]
    if not seeds:
        seeds = [max(available_ids, key=lambda x: engine.ingredients[x]["per_100g"]["protein_g"])]
    root_id = seeds[0]
    root_name = engine.ingredients[root_id]["name"]

    # Build 2-hop graph from engine.cooccur + uploaded KG pairing edges
    name_to_id = {v["name"]: k for k, v in engine.ingredients.items()}
    kg_edges_by_id: dict[str, list[tuple[str, str, float]]] = {}
    for edge in _load_kg_pairing_edges():
        h_id = name_to_id.get(edge.get("head", ""))
        t_id = name_to_id.get(edge.get("tail", ""))
        if h_id and t_id and h_id != t_id:
            rel = "complements" if any(w in (edge.get("relation") or "") for w in ("互补", "搭配", "补全", "推荐")) else "cooccursWith"
            conf = float(edge.get("confidence") or 0.8)
            kg_edges_by_id.setdefault(h_id, []).append((t_id, rel, conf))
            kg_edges_by_id.setdefault(t_id, []).append((h_id, rel, conf))

    selected: list[str] = []
    edge_records: list[tuple[str, str, str, str]] = []  # (src, dst, rel_label, kind)

    def add_ing(iid: str):
        if iid not in selected and iid in engine.ingredients and iid not in dislikes_set:
            selected.append(iid)

    for s in seeds[:2]:
        add_ing(s)

    # 1-hop observed cooccursWith & KG complements neighbors
    hop1: list[tuple[str, str, str, float]] = []
    for seed in list(selected):
        for nb, cnt in engine.cooccur[seed].most_common():
            if nb not in dislikes_set and nb not in selected:
                hop1.append((seed, nb, f"cooccursWith (共现 {cnt})", float(cnt)))
        for nb, rel, conf in kg_edges_by_id.get(seed, []):
            if nb not in dislikes_set and nb not in selected:
                hop1.append((seed, nb, f"{rel} ({int(conf*100)}%)", conf * 2.5))

    hop1.sort(key=lambda x: -x[3])
    for src, nb, rlabel, _ in hop1:
        if len(selected) >= 4:
            break
        if nb not in selected:
            add_ing(nb)
            edge_records.append((src, nb, rlabel, "observed" if "cooccursWith" in rlabel else "inferred"))

    # 2-hop complementary macronutrient coverage (ensure fiber/carbs/fat/protein can satisfy all 6 RNI targets)
    def has_rich(key: str, thresh: float) -> bool:
        return any(engine.ingredients[i]["per_100g"][key] >= thresh for i in selected)

    needed_nutrients = []
    if targets.get("fiber_g", 0) >= 6 and not has_rich("fiber_g", 5.0):
        needed_nutrients.append("fiber_g")
    if targets.get("carbs_g", 0) >= 35 and not has_rich("carbs_g", 20.0):
        needed_nutrients.append("carbs_g")
    if targets.get("fat_g", 0) >= 12 and not has_rich("fat_g", 20.0):
        needed_nutrients.append("fat_g")
    if targets.get("protein_g", 0) >= 20 and not has_rich("protein_g", 18.0):
        needed_nutrients.append("protein_g")

    for nut_k in needed_nutrients:
        if len(selected) >= 6:
            break
        candidates_2hop = [i for i in available_ids if i not in selected]
        if not candidates_2hop:
            break
        best_ing = max(candidates_2hop, key=lambda i: engine.ingredients[i]["per_100g"][nut_k])
        if engine.ingredients[best_ing]["per_100g"][nut_k] > 0:
            # Link via a 1-hop bridge if available, else root_id
            bridge = next((s for s in selected if engine.cooccur[s].get(best_ing, 0) > 0), root_id)
            add_ing(best_ing)
            edge_records.append((bridge, best_ing, "complements (2跳互补)", "inferred"))

    # Ensure at least 3 ingredients
    if len(selected) < 3:
        for cand in available_ids:
            if len(selected) >= 3:
                break
            if cand not in selected:
                add_ing(cand)
                edge_records.append((root_id, cand, "complements", "inferred"))

    # Build interactive visual subgraph (Ingredient nodes + NutrientTag nodes via hasNutriTag)
    nodes: list[dict] = []
    edges: list[dict] = []
    node_ids: set[str] = set()

    def add_node(nid: str, label: str, ntype: str, attrs: dict):
        if nid not in node_ids:
            node_ids.add(nid)
            nodes.append({"id": nid, "label": label, "type": ntype, "attrs": attrs})

    focus_id = f"ingredient::{root_id}"
    for iid in selected:
        ing = engine.ingredients[iid]
        tags = ingredient_nutri_tags(ing)
        is_root = iid == root_id
        is_tail = engine.is_tail(iid)
        ntype = "中心食材" if is_root else ("小众食材" if is_tail else "食材")
        add_node(f"ingredient::{iid}", ing["name"], ntype, {
            "类别": ing.get("category", "食材"),
            "能量/100g": f"{ing['per_100g']['energy_kcal']} kcal",
            "蛋白/100g": f"{ing['per_100g']['protein_g']} g",
            "脂肪/100g": f"{ing['per_100g']['fat_g']} g",
            "碳水/100g": f"{ing['per_100g']['carbs_g']} g",
            "纤维/100g": f"{ing['per_100g']['fiber_g']} g",
            "钠/100g": f"{ing['per_100g']['sodium_mg']} mg",
            "营养标签": "、".join(NUTRI_TAG_CN.get(t, t) for t in tags) or "均衡",
        })
        # Connect top 1-2 representative NutrientTag nodes via hasNutriTag
        for tag in tags[:2]:
            tid = f"tag::{tag}"
            short_tag = tag
            add_node(tid, short_tag, "营养标签", {"标签含义": NUTRI_TAG_CN.get(tag, tag), "关系": "hasNutriTag"})
            edges.append({
                "id": f"e-tag-{iid}-{tag}",
                "source": f"ingredient::{iid}",
                "target": tid,
                "relation": "hasNutriTag",
                "kind": "target",
            })

    for idx, (src, dst, rlabel, kind) in enumerate(edge_records):
        edges.append({
            "id": f"e-ing-sub-{idx}",
            "source": f"ingredient::{src}",
            "target": f"ingredient::{dst}",
            "relation": rlabel,
            "kind": kind,
        })

    dislikes_names = [engine.ingredients[x]["name"] for x in dislikes if x in engine.ingredients]
    sparql_lines = [
        "PREFIX nckg: <http://nutri20k.org/nckg#>",
        "# Task B: 食材中心子图构建 (2跳内 cooccursWith / complements + hasNutriTag)",
        "SELECT DISTINCT ?ing ?rel ?neighbor ?tag WHERE {",
        f'  BIND("{root_name}" AS ?seed)',
        "  ?seed (nckg:cooccursWith|nckg:complements){1,2} ?neighbor .",
        "  OPTIONAL { ?neighbor nckg:hasNutriTag ?tag . }",
    ]
    if dislikes_names:
        in_dis = ", ".join(f'"{x}"' for x in dislikes_names)
        sparql_lines.append(f"  FILTER NOT EXISTS {{ FILTER(?neighbor IN ({in_dis})) }}")
    sparql_lines.append("} LIMIT 6")

    return {
        "sparql_query": "\n".join(sparql_lines),
        "root_id": root_id,
        "root_name": root_name,
        "ingredient_ids": selected,
        "ingredient_names": [engine.ingredients[i]["name"] for i in selected],
        "subgraph": {"focus": focus_id, "nodes": nodes, "edges": edges},
    }


def _build_recipe_subgraph(question: str, recipe: dict | None, targets: dict, likes_names: list[str],
                           dislikes_names: list[str], uploaded_triples: list[dict], constraints: dict | None = None) -> dict:
    """Build an interactive Recipe-centered NCKG Subgraph for Task A QA evidence (Nutri20K Fig. 1 & Sec 4.2)."""
    nodes: list[dict] = []
    edges: list[dict] = []
    node_ids: set[str] = set()

    def add_node(nid: str, label: str, ntype: str, attrs: dict | None = None):
        if nid not in node_ids:
            node_ids.add(nid)
            nodes.append({"id": nid, "label": label, "type": ntype, "attrs": attrs or {}})

    if recipe is None:
        return {"focus": None, "nodes": [], "edges": []}

    focus_id = f"recipe::{recipe['id']}"
    add_node(focus_id, recipe["name"], "食谱", {
        "适配分 S(r)": recipe["score"],
        "营养贴合 r_n": recipe["nutrition_score"],
        "偏好匹配 r_p": recipe["preference_score"],
        "份数": f"{recipe['servings']} 份",
    })

    for part in recipe["ingredients"]:
        is_tail = part["name"] in recipe.get("tail_ingredients", [])
        ing_id = f"ingredient::{part['name']}"
        add_node(ing_id, part["name"], "小众食材" if is_tail else "食材", {
            "用量": f"{part['grams']} g",
            "类型": "小众食材" if is_tail else "常规食材",
            "是否偏好": "是" if part["name"] in likes_names else "否",
        })
        edges.append({
            "id": f"e-ing-{part['name']}",
            "source": focus_id,
            "target": ing_id,
            "relation": f"hasIngredient ({part['grams']}g)",
            "kind": "observed",
        })

    for key in NUTRIENTS:
        val = recipe["nutrition"][key]
        target_val = targets.get(key)
        c_obj = (constraints or {}).get(key)
        label_name = LABELS[key].split(" ")[0]
        unit = LABELS[key].split(" ")[1] if " " in LABELS[key] else ""
        attr_id = f"nutrient::{key}"
        attrs = {"当前每份": f"{val} {unit}"}
        if c_obj and c_obj.get("label"):
            attrs["RNI 约束"] = c_obj["label"]
        elif target_val is not None:
            attrs["用户目标"] = f"{target_val} {unit}"
        add_node(attr_id, f"{label_name} {val}{unit}", "营养属性", attrs)
        edges.append({
            "id": f"e-nut-{key}",
            "source": focus_id,
            "target": attr_id,
            "relation": "hasNutrient",
            "kind": "target" if target_val is not None else "attribute",
        })

    for link in recipe.get("inferred_links", []):
        req_id = f"tail::{link['requested']}"
        add_node(req_id, link["requested"], "小众食材", {"角色": "用户偏好（小众食材补偿）", "补偿分数": link["score"]})
        matched_id = f"ingredient::{link['matched']}"
        if matched_id in node_ids:
            edges.append({
                "id": f"e-comp-{link['requested']}-{link['matched']}",
                "source": req_id,
                "target": matched_id,
                "relation": f"complements ({link['score']:.2f})",
                "kind": "inferred",
            })

    for triple in uploaded_triples[:4]:
        h_id = f"kg::{triple['head']}"
        t_id = f"kg::{triple['tail']}"
        if f"ingredient::{triple['head']}" in node_ids:
            h_id = f"ingredient::{triple['head']}"
        else:
            add_node(h_id, triple["head"], triple.get("head_type") or "营养实体", {"来源": triple["source"]})
        if f"ingredient::{triple['tail']}" in node_ids:
            t_id = f"ingredient::{triple['tail']}"
        else:
            add_node(t_id, triple["tail"], triple.get("tail_type") or "营养实体", {"来源": triple["source"]})
        edges.append({
            "id": f"e-kg-{triple['id']}",
            "source": h_id,
            "target": t_id,
            "relation": f"{triple['relation']} ({int((triple.get('confidence') or 0) * 100)}%)",
            "kind": "kg",
        })

    return {"focus": focus_id, "nodes": nodes, "edges": edges}


def predict_recipe_qa(question: str, engine: Engine, overrides: dict | None = None) -> dict:
    """Nutri20K Two-Task Prediction Pipeline: Task A (SPARQL Subgraph Retrieval) -> Task B (Ingredient Subgraph + TGO-IQD)."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("请输入个性化的营养问题")
    clean_q = question.strip()
    detailed = parse_request_detailed(clean_q, engine)
    health_status = detailed["health_status"]
    targets = dict(detailed["targets"])
    constraints = dict(detailed["constraints"])
    likes = list(detailed["likes"])
    dislikes = list(detailed["dislikes"])
    extra_dislikes = list(detailed["extra_dislikes_names"])

    # Apply optional user refinements from UI
    if isinstance(overrides, dict):
        if isinstance(overrides.get("targets"), dict):
            targets = {
                k: float(v)
                for k, v in overrides["targets"].items()
                if k in NUTRIENTS and v not in (None, "") and float(v) > 0
            }
            # Refresh constraint targets where user manually overrode numbers
            unit_map = {"energy_kcal": "kcal", "protein_g": "g", "fat_g": "g", "carbs_g": "g", "fiber_g": "g", "sodium_mg": "mg"}
            new_constraints = {}
            for k, val in targets.items():
                if k in constraints and abs(constraints[k].get("target", 0) - val) < 1e-6:
                    new_constraints[k] = constraints[k]
                else:
                    op = "lte" if k == "sodium_mg" else ("gte" if k == "fiber_g" else "eq")
                    prefix = "≤ " if op == "lte" else ("≥ " if op == "gte" else "≈ ")
                    entry = {"op": op, "target": val, "label": f"{prefix}{val:g} {unit_map[k]}"}
                    if op == "lte":
                        entry["max"] = val
                    elif op == "gte":
                        entry["min"] = val
                    new_constraints[k] = entry
            constraints = new_constraints
        if isinstance(overrides.get("likes"), list):
            likes = [x for x in overrides["likes"] if isinstance(x, str) and x in engine.ingredients]
        if isinstance(overrides.get("dislikes"), list):
            dislikes = [x for x in overrides["dislikes"] if isinstance(x, str) and x in engine.ingredients]

    likes_names = [engine.ingredients[x]["name"] for x in likes if x in engine.ingredients]
    dislikes_names = [engine.ingredients[x]["name"] for x in dislikes if x in engine.ingredients] + extra_dislikes

    # Detect unindexed ingredients explicitly mentioned in question (triggers Task B cleanly)
    unknown_mentions: list[str] = []
    for match in re.findall(r"(?:想要|想吃|加入|包含|搭配|用)([\u4e00-\u9fff]{2,6}?)(?:做|的|食谱|餐|菜|，|,|。|、|$)", clean_q):
        token = match.strip()
        if not token or any(w in token for w in ("高蛋白", "低脂", "低钠", "低卡", "减脂", "增肌", "健康", "营养", "清淡", "一份", "一道", "严格", "定制")):
            continue
        if not any(token in ing["name"] or ing["name"] in token for ing in engine.ingredients.values()):
            unknown_mentions.append(token)

    # Task A: Retrieve and rank Recipe-centered subgraphs using S(r) = 0.7 * r_n + 0.3 * r_p
    sparql_task_a = _build_task_a_sparql(health_status, constraints, likes_names, dislikes_names)
    candidates = engine.recommend(targets, likes, dislikes, limit=5, kg_pairs=_load_kg_pairing_edges())

    # Re-evaluate nutrition_score & suitability score S(r) using exact RNI constraints (range / <= / >=)
    if constraints and candidates:
        for cand in candidates:
            devs = []
            for key, tgt in targets.items():
                d, _ = _constraint_deviation(key, cand["nutrition"][key], tgt, constraints.get(key))
                devs.append(d)
            rn = max(0.0, 1.0 - sum(devs) / len(devs)) if devs else 0.5
            rp = cand["preference_score"]
            cand["nutrition_score"] = round(rn, 3)
            cand["score"] = round(0.7 * rn + 0.3 * rp, 3)
            cand["deviation"] = round(sum(devs) / len(devs), 3) if devs else None
        candidates.sort(key=lambda x: (-x["score"], x["id"]))

    # Evaluate whether the top candidate truly satisfies the personalized query in NCKG (Task A vs Task B decision)
    miss_reasons: list[str] = []
    kg_hit = False
    best = candidates[0] if candidates else None
    strict_mode = any(w in clean_q for w in ("严格", "精准达标", "严格达标", "严格命中"))

    if not candidates:
        miss_reasons.append("剔除禁忌/排除食材后，当前营养知识图谱中没有可用的候选食谱。")
    else:
        exceeded: list[str] = []
        dev_limit = 0.15 if strict_mode else 0.35
        for key, target in targets.items():
            actual = best["nutrition"][key]
            c_obj = constraints.get(key)
            dev, _ = _constraint_deviation(key, actual, target, c_obj)
            if dev > dev_limit:
                c_label = c_obj["label"] if c_obj else f"{target}"
                exceeded.append(f"{LABELS[key]} 实际 {actual} 超出目标 {c_label}（偏差 {dev*100:.1f}%）")

        if exceeded:
            miss_reasons.append("现有知识图谱食谱未能满足解析出的 RNI 营养约束：" + "；".join(exceeded[:3]) + "。")
        if likes and best["preference_score"] <= 0:
            miss_reasons.append(f"现有食谱均未包含偏好食材（{'、'.join(likes_names)}），且无足够置信度的小众食材补偿路径。")
        if unknown_mentions:
            miss_reasons.append(f"问题中提到的食材/需求（{'、'.join(unknown_mentions)}）尚未在当前营养 KG 中建立完整食谱映射。")

        threshold = 0.85 if strict_mode else 0.72
        kg_hit = len(miss_reasons) == 0 and (best["nutrition_score"] >= threshold if targets else True) and (best["score"] >= 0.50)
        if not kg_hit and not miss_reasons:
            miss_reasons.append(
                f"最接近食谱「{best['name']}」的综合适配分 S(r)={best['score']:.2f}（营养贴合 {best['nutrition_score']:.2f}），"
                f"低于 Task A 直接检索阈值（{threshold:.2f}），触发 Task B 新食谱生成。"
            )

    keywords = likes_names + ([p["name"] for p in best["ingredients"]] if best else [])
    uploaded_triples = _collect_uploaded_kg_evidence(keywords)
    subgraphs = {}
    if kg_hit:
        for cand in candidates:
            cand_keywords = likes_names + [p["name"] for p in cand["ingredients"]]
            cand_triples = _collect_uploaded_kg_evidence(cand_keywords, limit=6)
            subgraphs[cand["id"]] = _build_recipe_subgraph(clean_q, cand, targets, likes_names, dislikes_names, cand_triples, constraints)
    subgraph = subgraphs.get(best["id"], {"focus": None, "nodes": [], "edges": []}) if (kg_hit and best) else {"focus": None, "nodes": [], "edges": []}

    # Task B: Automatically run Ingredient Subgraph Construction + Algorithm 1 (TGO-IQD) when Task A misses
    task_b = None
    if not kg_hit:
        ing_sub = _build_task_b_ingredient_subgraph(engine, likes, dislikes, targets, uploaded_triples)
        tgo_targets = targets if targets else {"energy_kcal": 525.0, "protein_g": 24.0, "fat_g": 20.0, "carbs_g": 60.0, "fiber_g": 10.0, "sodium_mg": 400.0}
        main_names = [n for n in ing_sub["ingredient_names"] if "油" not in n][:3]
        gen_name = "".join(main_names) + "营养定制碗"
        tgo_result = tgo_iqd_optimize(
            engine=engine,
            ingredient_ids=ing_sub["ingredient_ids"],
            targets=tgo_targets,
            constraints=constraints,
            servings=1,
            max_iter=100,
            tolerance=0.05,
            recipe_name=gen_name,
            source_id="task_b_tgo_iqd",
        )
        task_b = {
            "sparql_query": ing_sub["sparql_query"],
            "root_ingredient": ing_sub["root_name"],
            "ingredient_ids": ing_sub["ingredient_ids"],
            "ingredient_names": ing_sub["ingredient_names"],
            "ingredient_subgraph": ing_sub["subgraph"],
            "generated_name": gen_name,
            "tgo_iqd": tgo_result,
        }

    semantic_elements = {
        "what": "Task A 判别式子图检索" if kg_hit else "Task B 食材子图 + TGO-IQD 两阶段贪心生成",
        "health_status": health_status,
        "how": "、".join(f"{LABELS[k].split(' ')[0]} {c['label']}" for k, c in constraints.items()) if constraints else "默认均衡营养目标",
        "preferences": likes_names,
        "exclusions": dislikes_names,
        "unknown_mentions": unknown_mentions,
    }

    if kg_hit and best:
        answer_summary = (
            f"Task A 判别式检索命中：通过 NCKG SPARQL 检索食谱中心子图并按 S(r)=0.7·r_n+0.3·r_p 排序，"
            f"最优食谱为「{best['name']}」（S(r)={best['score']:.2f}，r_n={best['nutrition_score']:.2f}，r_p={best['preference_score']:.2f}）。"
            f"每份热量 {best['nutrition']['energy_kcal']} kcal、蛋白质 {best['nutrition']['protein_g']} g、"
            f"脂肪 {best['nutrition']['fat_g']} g、碳水 {best['nutrition']['carbs_g']} g、"
            f"膳食纤维 {best['nutrition']['fiber_g']} g、钠 {best['nutrition']['sodium_mg']} mg。"
        )
    else:
        tgo = task_b["tgo_iqd"]
        status_txt = "全部满足 ±5% 容差" if tgo["passed"] else f"最大偏差收敛至 {tgo['max_deviation']*100:.1f}%"
        answer_summary = (
            f"Task A 检索未达标，已自动触发 Task B：从偏好食材「{task_b['root_ingredient']}」构建含 {len(task_b['ingredient_ids'])} 种食材的 NCKG 食材子图，"
            f"经两阶段贪心优化算法（TGO-IQD，阶段一能量缩放 ×{tgo['phase1']['scale_factor']:.2f} + 阶段二 {tgo['iterations']} 轮贪心迭代）"
            f"生成定制食谱「{task_b['generated_name']}」（{status_txt}，MARE={tgo['mare']*100:.1f}%）。"
        )

    return {
        "question": clean_q,
        "task_mode": "task_a" if kg_hit else "task_b",
        "sparql_query": sparql_task_a,
        "parsed": {
            "health_status": health_status,
            "targets": targets,
            "constraints": constraints,
            "likes": likes,
            "likes_names": likes_names,
            "dislikes": dislikes,
            "dislikes_names": dislikes_names,
            "semantic_elements": semantic_elements,
        },
        "kg_hit": kg_hit,
        "miss_reasons": miss_reasons,
        "answer_summary": answer_summary,
        "matched_recipes": candidates if kg_hit else [],
        "closest_recipe": best,
        "fallback_candidates": candidates[:3],
        "subgraph": subgraph,
        "subgraphs": subgraphs,
        "task_b": task_b,
        "kg_evidence": uploaded_triples,
    }


def rag_generate_recipe(
    question: str,
    engine: Engine,
    recipe_id: str,
    targets: dict,
    likes: list[str] | None = None,
    dislikes: list[str] | None = None,
    model_id: str | None = None,
    custom_grams: dict[str, float] | None = None,
    ingredient_ids: list[str] | None = None,
    constraints: dict | None = None,
) -> dict:
    """Refine ingredient grams via TGO-IQD to hit nutrition targets and feed RAG context to LLM to synthesize final recipe."""
    effective_model_id = model_id or model_catalog()["default"] or "knowledge"
    clean_targets = {
        k: float(v)
        for k, v in (targets or {}).items()
        if k in NUTRIENTS and v not in (None, "") and float(v) > 0
    }
    if not clean_targets:
        clean_targets = {"energy_kcal": 550.0, "protein_g": 35.0, "fat_g": 20.0, "carbs_g": 60.0, "fiber_g": 8.0, "sodium_mg": 500.0}

    recipe = next((r for r in engine.recipes if r["id"] == recipe_id), None) if recipe_id else None
    if recipe is None and ingredient_ids:
        valid_ids = [iid for iid in ingredient_ids if iid in engine.ingredients]
        if valid_ids:
            main_names = [engine.ingredients[i]["name"] for i in valid_ids if "油" not in engine.ingredients[i]["name"]][:3]
            recipe = {
                "id": "task_b_tgo_iqd",
                "name": "".join(main_names) + "营养定制碗",
                "servings": 1,
                "ingredients": [{"id": iid, "grams": 50.0} for iid in valid_ids],
            }
    if recipe is None:
        raise ValueError("基础食谱不存在")

    # Build a working recipe that respects dislikes and injects requested liked ingredients if absent
    dislikes_set = set(dislikes or [])
    working_parts = [dict(p) for p in recipe["ingredients"] if p["id"] not in dislikes_set]
    if not working_parts:
        working_parts = [dict(p) for p in recipe["ingredients"]]
    injected_names: list[str] = []
    if not custom_grams:
        existing_ids = {p["id"] for p in working_parts}
        for like_id in (likes or []):
            if like_id in engine.ingredients and like_id not in existing_ids and like_id not in dislikes_set and len(working_parts) < 6:
                ing = engine.ingredients[like_id]
                cat = (ing.get("category") or "").lower()
                init_g = 10.0 if any(w in cat or w in ing["name"] for w in ("油", "脂", "酱")) else (70.0 if any(w in cat for w in ("菜", "蔬", "菌")) else 90.0)
                working_parts.append({"id": like_id, "grams": init_g})
                existing_ids.add(like_id)
                injected_names.append(ing["name"])
    working_recipe = {
        "id": recipe["id"],
        "name": recipe["name"] + (f"（融入{'+'.join(injected_names)}）" if injected_names else ""),
        "servings": recipe["servings"],
        "ingredients": working_parts,
    }

    if custom_grams and isinstance(custom_grams, dict):
        # Match user-provided custom grams (including previously injected ingredients)
        custom_parts = []
        for ing_id, val in custom_grams.items():
            if ing_id in engine.ingredients:
                custom_parts.append({"id": ing_id, "grams": round(max(1.0, float(val)), 1)})
        if custom_parts:
            working_recipe["ingredients"] = custom_parts
        grams_list = [p["grams"] for p in working_recipe["ingredients"]]
        nutrition, deviations, max_dev, passed = verify_recipe(engine, working_recipe, grams_list, clean_targets)
        refined = {
            "source_id": recipe["id"],
            "source_name": working_recipe["name"],
            "servings": working_recipe["servings"],
            "ingredients": [
                {"id": p["id"], "name": engine.ingredients[p["id"]]["name"], "grams": g}
                for p, g in zip(working_recipe["ingredients"], grams_list)
            ],
            "nutrition": nutrition,
            "targets": clean_targets,
            "deviations": deviations,
            "max_deviation": round(max_dev, 4),
            "passed": passed,
            "tolerance": 0.05,
            "iterations": 0,
            "method": "用户手动精调克重 + 逐项营养验算",
        }
    else:
        refined = generate(engine, recipe["id"], clean_targets, source_override=working_recipe, constraints=constraints)

    likes_names = [engine.ingredients[x]["name"] for x in (likes or []) if x in engine.ingredients]
    dislikes_names = [engine.ingredients[x]["name"] for x in (dislikes or []) if x in engine.ingredients]
    ing_names = [p["name"] for p in refined["ingredients"]]
    kg_evidence = _collect_uploaded_kg_evidence(likes_names + ing_names, limit=6)

    rag_context = {
        "user_question": question or "按目标生成个性化营养食谱",
        "nutrition_targets": clean_targets,
        "likes": likes_names,
        "dislikes": dislikes_names,
        "base_recipe": refined["source_name"],
        "refined_ingredients": refined["ingredients"],
        "verified_nutrition": refined["nutrition"],
        "target_passed": refined["passed"],
        "kg_triples": [
            f"{t['head']} -{t['relation']}-> {t['tail']}（置信度 {int((t['confidence'] or 0)*100)}%）"
            for t in kg_evidence
        ],
    }

    prompt = (
        "你是专业个性化营养食谱生成助手。系统在营养知识图谱中未找到直接匹配的食谱，"
        "已完成食材克重精调（Refining）与营养验算。请严格依据以下 RAG 上下文中的精准克重和营养数值生成一份中文食谱方案，"
        "包含：1）推荐食谱标题与定位；2）精准食材清单（禁止擅自改动克重）；3）简要烹饪步骤；4）营养达标分析与偏好/禁忌说明。\n"
        + json.dumps(rag_context, ensure_ascii=False, indent=2)
    )
    messages = [
        {"role": "system", "content": "你是营养食谱 RAG 生成助手。所有营养数值和克重必须严格以程序验算结果为准，禁止编造。"},
        {"role": "user", "content": prompt},
    ]

    llm_text, saved_mode, status_note = _invoke_llm_messages(effective_model_id, messages)
    if llm_text is None:
        parts_lines = "\n".join(f"- {p['name']}：{p['grams']} g" for p in refined["ingredients"])
        nut = refined["nutrition"]
        target_status = "六项营养目标全部通过（偏差均在 ±5% 容差内）" if refined["passed"] else f"已逼近目标（当前最大约束偏差 {refined['max_deviation']*100:.1f}%）"
        pref_text = f"偏好食材：{'、'.join(likes_names)}" if likes_names else "偏好食材：无特别指定"
        excl_text = f"已排除禁忌：{'、'.join(dislikes_names)}" if dislikes_names else "排除食材：无"
        evidence_lines = (
            "\n".join(f"- {line}" for line in rag_context["kg_triples"])
            if rag_context["kg_triples"]
            else "- 已依据营养成分表及基础食谱共现关系构建配比"
        )
        llm_text = (
            f"【定制食谱】{refined['source_name']}（精调版）\n\n"
            f"1. 需求核对\n"
            f"- 饮食需求：{rag_context['user_question']}\n"
            f"- {pref_text}；{excl_text}\n"
            f"- 验算结果：{target_status}\n\n"
            f"2. 调整后的食材用量（{refined['servings']} 份）\n"
            f"{parts_lines}\n\n"
            f"3. 每份精确营养值\n"
            f"- 能量：{nut['energy_kcal']} kcal | 蛋白质：{nut['protein_g']} g | 脂肪：{nut['fat_g']} g\n"
            f"- 碳水化合物：{nut['carbs_g']} g | 膳食纤维：{nut['fiber_g']} g | 钠：{nut['sodium_mg']} mg\n\n"
            f"4. 建议烹饪方式\n"
            f"- 主料按调整后的克重称量清洗；采用少油快炒、清蒸或水煮方式保留膳食纤维与蛋白质，控制用盐量以满足低钠要求。\n\n"
            f"5. 营养参考依据\n"
            f"{evidence_lines}"
        )

    return {
        "refined": refined,
        "rag_context": rag_context,
        "generated_text": llm_text,
        "model_used": saved_mode,
        "llm_status": status_note,
    }
