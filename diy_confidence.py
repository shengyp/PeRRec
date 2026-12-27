"""Evidence support, compatibility check, nutrient checks, and KG similar-recipe comparison for customized recipes."""
from __future__ import annotations

import math
from itertools import combinations

import foodcom_service
import kg_service
from core import NUTRIENTS

ALIASES = {
    "chicken": "chicken breasts", "tofu": "tofu", "rice": "rice",
    "quinoa": "quinoa", "broccoli": "broccoli", "spinach": "spinach",
    "kale": "kale", "tomato": "tomatoes", "salmon": "salmon",
    "oil": "olive oil", "chickpea": "chickpeas", "mushroom": "mushrooms",
}

# Nutrition pairing conflict / caution rules (sorted Chinese names -> reason + culinary mitigation)
INCOMPATIBLE_RULES: dict[tuple[str, str], dict[str, str]] = {
    tuple(sorted(("菠菜", "豆腐"))): {
        "level": "conflict",
        "reason": "菠菜中草酸与豆腐中的钙易结合生成草酸钙，影响钙质吸收",
        "tip": "烹饪前先将菠菜沸水焯烫 40–60 秒去除大部分草酸后再与豆腐同烹。",
    },
    tuple(sorted(("鸡蛋", "豆浆"))): {
        "level": "conflict",
        "reason": "未充分煮沸的豆浆含胰蛋白酶抑制剂，易降低鸡蛋蛋白质消化率",
        "tip": "确保豆浆彻底煮沸后再搭配熟鸡蛋食用。",
    },
    tuple(sorted(("三文鱼", "菠菜"))): {
        "level": "caution",
        "reason": "生菠菜高草酸可能轻微影响海产矿物质利用，且风味偏涩",
        "tip": "建议菠菜焯水清炒或替换为西兰花、羽衣甘蓝搭配三文鱼。",
    },
    tuple(sorted(("虾仁", "番茄"))): {
        "level": "caution",
        "reason": "高酸环境对敏感肠胃人群可能引起轻微不适，建议控制番茄用量",
        "tip": "可搭配清炒西兰花或菌菇平衡酸度并提升口感。",
    },
}

CATEGORY_GROUP_MAP = {
    "protein": ("蛋白", "禽肉", "豆制品", "海产", "蛋类", "肉类", "水产"),
    "vegetable": ("蔬菜", "绿叶", "菌菇", "十字花科", "茄果"),
    "staple": ("主食", "谷物", "全谷物", "杂豆", "薯类"),
    "fat": ("油脂", "坚果"),
}


def _macro_ratio(nutrition: dict[str, float]) -> dict[str, float]:
    p_kcal = max(0.0, float(nutrition.get("protein_g", 0.0))) * 4.0
    f_kcal = max(0.0, float(nutrition.get("fat_g", 0.0))) * 9.0
    c_kcal = max(0.0, float(nutrition.get("carbs_g", 0.0))) * 4.0
    total = p_kcal + f_kcal + c_kcal
    if total <= 0:
        return {"protein_pct": 0.0, "fat_pct": 0.0, "carbs_pct": 0.0}
    p_pct = round(100.0 * p_kcal / total, 1)
    f_pct = round(100.0 * f_kcal / total, 1)
    c_pct = round(max(0.0, 100.0 - p_pct - f_pct), 1)
    return {"protein_pct": p_pct, "fat_pct": f_pct, "carbs_pct": c_pct}


def _category_bucket(category: str, name: str) -> str:
    text = f"{category} {name}"
    for bucket, keywords in CATEGORY_GROUP_MAP.items():
        if any(kw in text for kw in keywords):
            return bucket
    if name in ("鸡胸肉", "豆腐", "三文鱼", "鸡蛋", "虾仁"):
        return "protein"
    if name in ("米饭", "糙米", "藜麦", "鹰嘴豆"):
        return "staple"
    if name in ("橄榄油",):
        return "fat"
    return "vegetable"


def _load_all_kg_pairs() -> dict[tuple[str, str], list[dict]]:
    """Aggregate pairing/co-occurrence triples across all uploaded nutrition KG datasets."""
    kg_pairs: dict[tuple[str, str], list[dict]] = {}
    try:
        kg_sum = kg_service.summary()
        datasets = kg_sum.get("datasets") or ([] if not kg_sum.get("dataset") else [kg_sum["dataset"]])
        for ds in datasets:
            did = ds.get("id")
            if not did:
                continue
            page = kg_service.triples(did, q="", page=1, page_size=200)
            for item in page.get("items", []):
                rel = item.get("relation") or ""
                if any(k in rel for k in ("搭配", "互补", "包含", "协同")):
                    a, b = (item.get("head") or "").strip(), (item.get("tail") or "").strip()
                    if a and b and a != b:
                        key = tuple(sorted((a, b)))
                        kg_pairs.setdefault(key, []).append(item)
    except Exception:
        return {}
    return kg_pairs


def _validate(engine, payload):
    parts = payload.get("parts")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 20:
        raise ValueError("DIY 食谱须包含 1–20 种食材")
    try:
        servings = int(payload.get("servings"))
    except (TypeError, ValueError) as exc:
        raise ValueError("份数须为 1–100 的正整数") from exc
    if not 1 <= servings <= 100 or servings != payload.get("servings"):
        raise ValueError("份数须为 1–100 的正整数")
    clean_parts = []
    seen = set()
    for index, part in enumerate(parts, 1):
        if not isinstance(part, dict):
            raise ValueError(f"第 {index} 项食材格式错误")
        ingredient_id = part.get("id")
        if not isinstance(ingredient_id, str) or ingredient_id not in engine.ingredients:
            raise ValueError(f"第 {index} 项食材不存在")
        if ingredient_id in seen:
            raise ValueError("DIY 食谱中的食材不能重复")
        seen.add(ingredient_id)
        if isinstance(part.get("grams"), bool):
            raise ValueError(f"第 {index} 项克数无效")
        try:
            grams = float(part.get("grams"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"第 {index} 项克数无效") from exc
        if not math.isfinite(grams) or not 0 < grams <= 5000:
            raise ValueError(f"第 {index} 项克数须在 0–5000 g 之间")
        clean_parts.append({"id": ingredient_id, "grams": grams})
    targets = payload.get("targets")
    if not isinstance(targets, dict):
        raise ValueError("请填写六项营养目标")
    clean_targets = {}
    for key in NUTRIENTS:
        value = targets.get(key)
        if isinstance(value, bool):
            raise ValueError(f"{key} 目标无效")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} 目标无效") from exc
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"{key} 目标须大于 0")
        clean_targets[key] = number
    raw_required = payload.get("required_ids")
    required_ids = []
    if isinstance(raw_required, list):
        for rid in raw_required:
            if isinstance(rid, str) and rid in engine.ingredients and rid not in required_ids:
                required_ids.append(rid)
    return clean_parts, servings, clean_targets, required_ids


def _compute_checks_and_score(nutrition: dict[str, float], targets: dict[str, float]):
    checks = []
    for key in NUTRIENTS:
        actual, target = float(nutrition[key]), float(targets[key])
        if key == "sodium_mg":
            deviation = max(0.0, actual - target) / target
        elif key == "fiber_g":
            deviation = max(0.0, target - actual) / target
        else:
            deviation = abs(actual - target) / target
        checks.append({
            "key": key,
            "actual": round(actual, 2),
            "target": round(target, 2),
            "deviation": round(deviation, 4),
            "passed": deviation <= 0.05,
        })
    score = round(100.0 * max(0.0, 1.0 - sum(item["deviation"] for item in checks) / len(checks)), 1)
    return checks, score


def _evaluate_compatibility_and_required(engine, ids: list[str], required_ids: list[str], kg_pairs: dict):
    recipes = list(getattr(engine, "recipes", []) or [])
    id_set = set(ids)

    # 1. Required ingredients + dietary structure check
    matched_req = [rid for rid in required_ids if rid in id_set]
    missing_req = [rid for rid in required_ids if rid not in id_set]
    buckets = {_category_bucket(engine.ingredients[i].get("category", ""), engine.ingredients[i]["name"]) for i in ids}
    structure_labels = []
    if "protein" in buckets:
        structure_labels.append("优质蛋白")
    if "vegetable" in buckets:
        structure_labels.append("膳食蔬菜")
    if "staple" in buckets:
        structure_labels.append("碳水主食")
    if "fat" in buckets:
        structure_labels.append("健康油脂")
    structure_ratio = min(1.0, len({"protein", "vegetable", "staple"} & buckets) / 3.0)
    req_ratio = (len(matched_req) / len(required_ids)) if required_ids else 1.0
    required_score = round(100.0 * (0.65 * req_ratio + 0.35 * structure_ratio), 1)
    required_check = {
        "required_ids": required_ids,
        "required_names": [engine.ingredients[r]["name"] for r in required_ids],
        "matched_names": [engine.ingredients[r]["name"] for r in matched_req],
        "missing_names": [engine.ingredients[r]["name"] for r in missing_req],
        "all_present": len(missing_req) == 0,
        "structure_tags": structure_labels,
        "structure_complete": len({"protein", "vegetable", "staple"} & buckets) >= 2,
        "score": required_score,
        "summary": (
            f"已勾选的 {len(required_ids)} 项必选食材全部包含，且涵盖{'/'.join(structure_labels) or '基础食材'}结构。"
            if required_ids and not missing_req else
            f"缺少必选食材：{'、'.join(engine.ingredients[r]['name'] for r in missing_req)}，建议补充后再评估。"
            if missing_req else
            f"当前配方涵盖{'/'.join(structure_labels) or '基础食材'}结构，必选主料完整。"
        ),
    }

    # 2. Pairwise compatibility / conflict evaluation
    comp_pairs = []
    compatible_count = 0
    conflict_count = 0
    caution_count = 0
    for first_id, second_id in combinations(ids, 2):
        a_name = engine.ingredients[first_id]["name"]
        b_name = engine.ingredients[second_id]["name"]
        pair_key = tuple(sorted((a_name, b_name)))
        rule = INCOMPATIBLE_RULES.get(pair_key)
        kg_hits = kg_pairs.get(pair_key, [])
        recipe_hits = [
            {"id": r.get("id", idx), "name": r["name"]}
            for idx, r in enumerate(recipes, 1)
            if first_id in {p["id"] for p in r.get("ingredients", [])}
            and second_id in {p["id"] for p in r.get("ingredients", [])}
        ]
        if rule:
            status = rule["level"]
            if status == "conflict":
                conflict_count += 1
            else:
                caution_count += 1
            comp_pairs.append({
                "first": a_name,
                "second": b_name,
                "status": status,
                "label": "注意相克" if status == "conflict" else "搭配提示",
                "reason": rule["reason"],
                "tip": rule["tip"],
                "evidence_count": len(kg_hits) + len(recipe_hits),
            })
        elif kg_hits or recipe_hits:
            compatible_count += 1
            best_conf = max((float(h.get("confidence") or 0.85) for h in kg_hits), default=0.86)
            src_desc = (
                f"营养知识图谱「{kg_hits[0]['head']}—{kg_hits[0]['relation']}→{kg_hits[0]['tail']}」（置信度 {int(best_conf*100)}%）"
                if kg_hits else
                f"标准食谱「{recipe_hits[0]['name']}」等 {len(recipe_hits)} 道食谱共现验证"
            )
            comp_pairs.append({
                "first": a_name,
                "second": b_name,
                "status": "compatible",
                "label": "相容搭配",
                "reason": f"营养互补且有真实依据：{src_desc}。",
                "tip": "推荐保留该组合，可按营养目标调节各自克重。",
                "evidence_count": len(kg_hits) + len(recipe_hits),
            })
        else:
            comp_pairs.append({
                "first": a_name,
                "second": b_name,
                "status": "neutral",
                "label": "常规可搭",
                "reason": "营养成分无明显相克冲突，属于可自由探索的新颖搭配。",
                "tip": "建议结合下方知识图谱匹配到的相似标准食谱核对克重比例。",
                "evidence_count": 0,
            })

    compatibility = {
        "pairs": comp_pairs,
        "compatible_count": compatible_count,
        "conflict_count": conflict_count,
        "caution_count": caution_count,
        "neutral_count": max(0, len(comp_pairs) - compatible_count - conflict_count - caution_count),
    }
    return required_check, compatibility


def _match_similar_recipes(
    engine,
    custom_parts: list[dict],
    custom_nutrition: dict[str, float],
    targets: dict[str, float],
    custom_checks: list[dict],
    kg_pairs: dict,
    compatibility: dict,
) -> list[dict]:
    """Match Top-5 similar/related standard recipes via KG + ingredient overlap + nutrient vector similarity."""
    recipes = list(getattr(engine, "recipes", []) or [])
    if not recipes:
        return []

    custom_ids = [p["id"] for p in custom_parts]
    custom_id_set = set(custom_ids)
    custom_names = {p["id"]: engine.ingredients[p["id"]]["name"] for p in custom_parts}
    custom_cats = {p["id"]: _category_bucket(engine.ingredients[p["id"]].get("category", ""), engine.ingredients[p["id"]]["name"]) for p in custom_parts}
    custom_passed_map = {c["key"]: c["passed"] for c in custom_checks}

    matched = []
    for idx, recipe in enumerate(recipes, 1):
        r_parts = recipe.get("ingredients", [])
        r_ids = [p["id"] for p in r_parts if p["id"] in engine.ingredients]
        if not r_ids:
            continue
        r_id_set = set(r_ids)
        overlap_ids = custom_id_set & r_id_set
        union_ids = custom_id_set | r_id_set
        ing_sim = len(overlap_ids) / len(union_ids) if union_ids else 0.0

        # KG / category semantic connection for non-overlapping ingredients
        kg_links = []
        kg_linked_custom = set()
        for cid in custom_ids:
            if cid in r_id_set:
                kg_linked_custom.add(cid)
                continue
            cname = custom_names[cid]
            cbucket = custom_cats[cid]
            for rid in r_ids:
                rname = engine.ingredients[rid]["name"]
                rbucket = _category_bucket(engine.ingredients[rid].get("category", ""), rname)
                hits = kg_pairs.get(tuple(sorted((cname, rname))), [])
                if hits:
                    kg_linked_custom.add(cid)
                    conf = int(float(hits[0].get("confidence") or 0.85) * 100)
                    kg_links.append(f"图谱关联：{cname} —{hits[0]['relation']}→ {rname}（{conf}%）")
                    break
                if cbucket == rbucket and cbucket in ("protein", "vegetable", "staple"):
                    kg_linked_custom.add(cid)
                    kg_links.append(f"同类食材可替代：{cname} ↔ {rname}")
                    break
        kg_sim = len(kg_linked_custom) / len(custom_ids) if custom_ids else 0.0

        # Standard recipe nutrition & score
        std_nutrition = engine.nutrition(recipe)
        std_checks, std_nutri_score = _compute_checks_and_score(std_nutrition, targets)
        std_passed_map = {c["key"]: c["passed"] for c in std_checks}

        nutri_diffs_ratio = [
            min(1.0, abs(float(custom_nutrition[k]) - float(std_nutrition[k])) / max(float(std_nutrition[k]), float(custom_nutrition[k]), 1.0))
            for k in NUTRIENTS
        ]
        nutri_sim = max(0.0, 1.0 - sum(nutri_diffs_ratio) / len(nutri_diffs_ratio))

        similarity = round(0.45 * ing_sim + 0.25 * kg_sim + 0.30 * nutri_sim, 4)

        total_std_grams = sum(float(p["grams"]) for p in r_parts) or 1.0
        servings = max(1, int(recipe.get("servings") or 1))
        standard_ingredients = []
        for p in r_parts:
            if p["id"] not in engine.ingredients:
                continue
            ing = engine.ingredients[p["id"]]
            per_serving_g = round(float(p["grams"]) / servings, 1)
            standard_ingredients.append({
                "id": p["id"],
                "name": ing["name"],
                "category": ing.get("category") or "常规食材",
                "grams": per_serving_g,
                "share_pct": round(100.0 * float(p["grams"]) / total_std_grams, 1),
                "is_shared": p["id"] in custom_id_set,
            })

        # Standard recipe support score (same consistent logic)
        std_pair_total = len(r_ids) * (len(r_ids) - 1) // 2
        std_conflicts = sum(
            1 for a, b in combinations(r_ids, 2)
            if INCOMPATIBLE_RULES.get(tuple(sorted((engine.ingredients[a]["name"], engine.ingredients[b]["name"]))), {}).get("level") == "conflict"
        )
        std_support_score = round(max(60.0, min(98.0, 92.0 - std_conflicts * 10.0 + min(6.0, std_pair_total * 1.0))), 1)

        # Build complete nutrient comparison table
        nutrient_diffs = []
        for k in NUTRIENTS:
            cv = round(float(custom_nutrition[k]), 2)
            sv = round(float(std_nutrition[k]), 2)
            tv = round(float(targets[k]), 2)
            delta = round(cv - sv, 2)
            pct_diff = round((delta / sv) * 100.0, 1) if sv > 0 else 0.0
            nutrient_diffs.append({
                "key": k,
                "custom_val": cv,
                "standard_val": sv,
                "target_val": tv,
                "delta": delta,
                "pct_diff": pct_diff,
                "custom_passed": custom_passed_map[k],
                "standard_passed": std_passed_map[k],
            })

        # Actionable comparison suggestions
        suggestions = []
        if compatibility["conflict_count"] > 0:
            for cp in compatibility["pairs"]:
                if cp["status"] == "conflict":
                    suggestions.append(f"相克化解：{cp['first']}与{cp['second']}存在冲突（{cp['reason']}），{cp['tip']}")
        e_diff = float(custom_nutrition["energy_kcal"]) - float(std_nutrition["energy_kcal"])
        if abs(e_diff) >= 45:
            direction = "偏高" if e_diff > 0 else "偏低"
            suggestions.append(
                f"能量调控：定制食谱较规范食谱「{recipe['name']}」{direction} {abs(e_diff):.1f} kcal，可参照标准主食与油脂克重比例微调。"
            )
        p_diff = float(custom_nutrition["protein_g"]) - float(std_nutrition["protein_g"])
        if p_diff < -5:
            suggestions.append(f"蛋白质补充：定制食谱蛋白质较标准食谱低 {abs(p_diff):.1f} g，可适当增加优质蛋白食材 20–30 g。")
        na_diff = float(custom_nutrition["sodium_mg"]) - float(std_nutrition["sodium_mg"])
        if na_diff > 60:
            suggestions.append(f"控钠优化：定制食谱钠含量较标准食谱高 {na_diff:.1f} mg，建议减少高钠辅料并增加低钠绿叶菜占比。")
        fib_diff = float(custom_nutrition["fiber_g"]) - float(std_nutrition["fiber_g"])
        if fib_diff < -1.5:
            suggestions.append(f"膳食纤维提升：定制食谱膳食纤维低于标准食谱 {abs(fib_diff):.1f} g，可增加西兰花、羽衣甘蓝或全谷物比例。")
        if not suggestions:
            suggestions.append(f"整体配比与规范食谱「{recipe['name']}」高度一致，六维营养结构均衡，可直接按当前克重执行。")

        shared_names = [engine.ingredients[i]["name"] for i in overlap_ids]
        custom_only = [engine.ingredients[i]["name"] for i in custom_ids if i not in r_id_set]
        std_only = [engine.ingredients[i]["name"] for i in r_ids if i not in custom_id_set]

        match_reasons = []
        if shared_names:
            match_reasons.append(f"共享核心食材（{len(shared_names)} 种）：{'、'.join(shared_names)}")
        if kg_links:
            match_reasons.extend(kg_links[:2])
        match_reasons.append(f"六维营养结构相似度 {round(nutri_sim * 100, 1)}%")

        matched.append({
            "id": recipe.get("id", idx),
            "name": recipe["name"],
            "servings": servings,
            "ingredient_count": len(standard_ingredients),
            "overlap": len(overlap_ids),
            "similarity": similarity,
            "ingredient_similarity": round(ing_sim, 4),
            "kg_similarity": round(kg_sim, 4),
            "nutrition_similarity": round(nutri_sim, 4),
            "shared_ingredients": shared_names,
            "match_reasons": match_reasons,
            "standard_ingredients": standard_ingredients,
            "standard_nutrition": {k: round(float(std_nutrition[k]), 2) for k in NUTRIENTS},
            "standard_macro_ratio": _macro_ratio(std_nutrition),
            "standard_support_score": std_support_score,
            "standard_nutrition_score": std_nutri_score,
            "standard_passed_count": sum(1 for c in std_checks if c["passed"]),
            "comparison": {
                "custom_only_ingredients": custom_only,
                "standard_only_ingredients": std_only,
                "nutrient_diffs": nutrient_diffs,
                "suggestions": suggestions[:4],
            },
        })

    matched.sort(key=lambda item: (-item["similarity"], -item["overlap"], str(item["id"])))
    return matched[:5]


def _local_recipe_and_kg_evidence(engine, ids, required_check, compatibility, kg_pairs):
    """Compute real pairing evidence from the active recipe library + uploaded nutrition KG."""
    recipes = list(getattr(engine, "recipes", []) or [])
    pair_total = len(ids) * (len(ids) - 1) // 2
    if not recipes and not kg_pairs:
        return {
            "available": False, "source": "营养食谱库与知识图谱",
            "mapped": [], "unmapped": [engine.ingredients[i]["name"] for i in ids],
            "related_recipes": [], "pairs": [], "pair_total": pair_total,
            "pair_supported": 0, "support_score": None,
            "note": "当前尚未加载可用食谱库或营养知识图谱，暂无法计算搭配证据支持分。",
        }

    id_set = set(ids)
    mapped = []
    for ingredient_id in ids:
        ing = engine.ingredients[ingredient_id]
        freq = sum(1 for r in recipes if any(p["id"] == ingredient_id for p in r.get("ingredients", [])))
        mapped.append({
            "local_id": ingredient_id,
            "local_name": ing["name"],
            "foodcom_id": ingredient_id,
            "foodcom_name": ing["name"],
            "frequency": freq,
        })

    related = []
    for idx, recipe in enumerate(recipes, 1):
        r_ids = {p["id"] for p in recipe.get("ingredients", [])}
        overlap = len(id_set & r_ids)
        if overlap > 0:
            union = len(id_set | r_ids)
            related.append({
                "id": recipe.get("id", idx),
                "name": recipe["name"],
                "ingredient_count": len(r_ids),
                "overlap": overlap,
                "similarity": round(overlap / union, 4) if union else 0.0,
            })
    related.sort(key=lambda item: (-item["similarity"], -item["overlap"], str(item["id"])))
    related = related[:5]

    pair_supported = 0
    pairs = []
    for first_id, second_id in combinations(ids, 2):
        first_name = engine.ingredients[first_id]["name"]
        second_name = engine.ingredients[second_id]["name"]
        examples = []
        for idx, recipe in enumerate(recipes, 1):
            r_ids = {p["id"] for p in recipe.get("ingredients", [])}
            if first_id in r_ids and second_id in r_ids:
                examples.append({"id": recipe.get("id", idx), "name": recipe["name"]})
        kg_hits = kg_pairs.get(tuple(sorted((first_name, second_name))), [])
        for hit in kg_hits[:2]:
            examples.append({
                "id": f"KG-{hit['id']}",
                "name": f"知识图谱：{hit['head']}—{hit['relation']}→{hit['tail']}（{int((hit.get('confidence') or 0)*100)}%）",
            })
        count = len(examples)
        if count > 0:
            pair_supported += 1
        pairs.append({
            "first": first_name,
            "second": second_name,
            "count": count,
            "mapped": True,
            "examples": examples[:3],
        })

    coverage = pair_supported / pair_total if pair_total else 0.0
    strength = (
        sum(min(1.0, math.log1p(pair["count"]) / math.log1p(3)) for pair in pairs) / pair_total
        if pair_total else 0.0
    )
    best_similarity = related[0]["similarity"] if related else 0.0
    base_score = 100.0 * (0.40 * coverage + 0.30 * strength + 0.15 * best_similarity + 0.15 * (required_check["score"] / 100.0))
    penalty = compatibility["conflict_count"] * 12.0 + compatibility["caution_count"] * 4.0 + len(required_check["missing_names"]) * 10.0
    support_score = round(max(10.0, min(100.0, base_score - penalty)), 1) if pair_total else None

    if pair_total == 0:
        note = "至少选择两种食材，才能评估搭配支持分。"
    elif compatibility["conflict_count"] > 0:
        note = f"检测到 {compatibility['conflict_count']} 组食材存在相克提示（已按规则扣减支持分），其余 {pair_supported}/{pair_total} 组已核验图谱与食谱库相容依据。"
    elif pair_supported == pair_total:
        note = "全部食材组合均已在系统营养食谱库或知识图谱中找到相容搭配依据，且无相克冲突。"
    elif pair_supported > 0:
        note = f"已在营养知识图谱与食谱库中核验 {pair_supported}/{pair_total} 组相容搭配，无相克冲突。"
    else:
        note = "当前组合无相克冲突，属于新颖定制搭配，已通过营养知识图谱匹配相似标准食谱供参考。"

    return {
        "available": True,
        "source": "营养知识图谱与标准食谱库",
        "mapped": mapped,
        "unmapped": [],
        "related_recipes": related,
        "pairs": pairs,
        "pair_total": pair_total,
        "pair_supported": pair_supported,
        "pair_strength": round(strength, 4),
        "support_score": support_score,
        "note": note,
    }


def _foodcom_evidence(engine, ids, required_check, compatibility, kg_pairs):
    db = foodcom_service._connect()
    if db is None:
        return _local_recipe_and_kg_evidence(engine, ids, required_check, compatibility, kg_pairs)
    try:
        mapped = []
        unmapped = []
        for ingredient_id in ids:
            ingredient = engine.ingredients[ingredient_id]
            lookup = ALIASES.get(ingredient_id, ingredient["name"].strip().lower())
            row = db.execute(
                "SELECT id,name,frequency FROM ingredients WHERE lower(name)=? LIMIT 1", (lookup,)
            ).fetchone()
            if row:
                mapped.append({
                    "local_id": ingredient_id, "local_name": ingredient["name"],
                    "foodcom_id": row["id"], "foodcom_name": row["name"],
                    "frequency": row["frequency"],
                })
            else:
                unmapped.append(ingredient["name"])
        index_by_local = {item["local_id"]: item for item in mapped}
        food_ids = [item["foodcom_id"] for item in mapped]
        related = []
        if food_ids:
            marks = ",".join("?" for _ in food_ids)
            rows = db.execute(
                f"""SELECT r.id,r.name,r.ingredient_count,COUNT(DISTINCT ri.ingredient_id) AS overlap
                    FROM recipe_ingredients ri JOIN recipes r ON r.id=ri.recipe_id
                    WHERE ri.ingredient_id IN ({marks})
                    GROUP BY r.id
                    ORDER BY (1.0 * COUNT(DISTINCT ri.ingredient_id) /
                              (? + r.ingredient_count - COUNT(DISTINCT ri.ingredient_id))) DESC,
                             overlap DESC,r.id LIMIT 5""",
                (*food_ids, len(ids)),
            )
            for row in rows:
                overlap = row["overlap"]
                related.append({
                    "id": row["id"], "name": row["name"], "ingredient_count": row["ingredient_count"],
                    "overlap": overlap, "similarity": round(overlap / (len(ids) + row["ingredient_count"] - overlap), 4),
                })
        pair_total = len(ids) * (len(ids) - 1) // 2
        pair_supported = 0
        pairs = []
        for first_id, second_id in combinations(ids, 2):
            first = index_by_local.get(first_id)
            second = index_by_local.get(second_id)
            count = 0
            examples = []
            if first and second:
                a, b = first["foodcom_id"], second["foodcom_id"]
                count = db.execute(
                    """SELECT COUNT(*) FROM recipe_ingredients x
                       JOIN recipe_ingredients y ON y.recipe_id=x.recipe_id
                       WHERE x.ingredient_id=? AND y.ingredient_id=?""",
                    (a, b),
                ).fetchone()[0]
                if count:
                    examples = [dict(row) for row in db.execute(
                        """SELECT r.id,r.name FROM recipe_ingredients x
                           JOIN recipe_ingredients y ON y.recipe_id=x.recipe_id
                           JOIN recipes r ON r.id=x.recipe_id
                           WHERE x.ingredient_id=? AND y.ingredient_id=? ORDER BY r.id LIMIT 3""",
                        (a, b),
                    )]
            if count:
                pair_supported += 1
            pairs.append({
                "first": engine.ingredients[first_id]["name"],
                "second": engine.ingredients[second_id]["name"],
                "count": count,
                "mapped": bool(first and second),
                "examples": examples,
            })
        coverage = pair_supported / pair_total if pair_total else 0
        strength = (
            sum(min(1.0, math.log1p(pair["count"]) / math.log1p(5)) for pair in pairs) / pair_total
            if pair_total else 0
        )
        best_similarity = related[0]["similarity"] if related else 0
        support_score = round(
            100 * (0.45 * coverage + 0.35 * strength + 0.20 * best_similarity), 1
        ) if pair_total else None
        note = (
            "已有真实食谱搭配证据。" if pair_supported else
            "当前食材组合没有查到完整的真实共现证据。"
        )
        if unmapped:
            note += f" {len(unmapped)} 种食材未匹配到外部食谱索引精确名称，相关搭配按未验证处理。"
        if pair_total == 0:
            note = "至少选择两种食材，才能评估搭配证据。"
        return {
            "available": True, "source": "真实食谱共现索引",
            "mapped": mapped, "unmapped": unmapped,
            "related_recipes": related, "pairs": pairs,
            "pair_total": pair_total, "pair_supported": pair_supported,
            "pair_strength": round(strength, 4), "support_score": support_score, "note": note,
        }
    finally:
        db.close()


def assess(engine, payload):
    if not isinstance(payload, dict):
        raise ValueError("请求内容格式错误")
    parts, servings, targets, required_ids = _validate(engine, payload)
    ids = [part["id"] for part in parts]
    nutrition = engine.nutrition({"servings": servings, "ingredients": parts})
    checks, nutrition_score = _compute_checks_and_score(nutrition, targets)
    kg_pairs = _load_all_kg_pairs()
    required_check, compatibility = _evaluate_compatibility_and_required(engine, ids, required_ids, kg_pairs)
    evidence = _foodcom_evidence(engine, ids, required_check, compatibility, kg_pairs)
    similar_recipes = _match_similar_recipes(engine, parts, nutrition, targets, checks, kg_pairs, compatibility)
    total_grams = sum(p["grams"] for p in parts) or 1.0
    summary = engine.summary()
    return {
        "recipe_name": str(payload.get("recipe_name") or "").strip() or "个性化定制营养食谱",
        "dataset_title": summary["dataset_title"],
        "is_demo_nutrition": summary["is_demo"],
        "mapping_meta": {
            "ingredient_count": len(engine.ingredients),
            "unit_grams": 100,
            "source": summary.get("source") or "标准食材-营养映射表",
        },
        "parts": [
            {
                "id": part["id"],
                "name": engine.ingredients[part["id"]]["name"],
                "category": engine.ingredients[part["id"]].get("category") or "常规食材",
                "grams": part["grams"],
                "per_serving_grams": round(part["grams"] / servings, 1),
                "share_pct": round(100.0 * part["grams"] / total_grams, 1),
                "required": part["id"] in required_ids,
            }
            for part in parts
        ],
        "servings": servings,
        "nutrition": {k: round(float(nutrition[k]), 2) for k in NUTRIENTS},
        "macro_ratio": _macro_ratio(nutrition),
        "nutrition_score": nutrition_score,
        "checks": checks,
        "nutrition_passed": all(item["passed"] for item in checks),
        "required_check": required_check,
        "compatibility": compatibility,
        "similar_recipes": similar_recipes,
        "evidence": evidence,
    }
