"""Deterministic portion optimization including Nutri20K Algorithm 1 (TGO-IQD)."""

from __future__ import annotations

import math

from core import LABELS, NUTRIENTS, Engine

NUTRI_TAG_MAP = {
    "energy_kcal": "high_energy",
    "protein_g": "high_protein",
    "fat_g": "high_fat",
    "carbs_g": "high_carbs",
    "fiber_g": "high_fiber",
    "sodium_mg": "high_sodium",
}

NUTRI_TAG_CN = {
    "high_energy": "高能量 (high_energy)",
    "high_protein": "高蛋白 (high_protein)",
    "high_fat": "高脂肪 (high_fat)",
    "high_carbs": "高碳水 (high_carbs)",
    "high_fiber": "高膳食纤维 (high_fiber)",
    "high_sodium": "高钠 (high_sodium)",
    "low_sodium": "低钠 (low_sodium)",
}


def ingredient_nutri_tags(ingredient: dict) -> list[str]:
    """Derive USDA-style hasNutriTag labels for an ingredient (NCKG schema)."""
    p = ingredient.get("per_100g", {})
    tags: list[str] = []
    if p.get("energy_kcal", 0) >= 160:
        tags.append("high_energy")
    if p.get("protein_g", 0) >= 8:
        tags.append("high_protein")
    if p.get("fat_g", 0) >= 10:
        tags.append("high_fat")
    if p.get("carbs_g", 0) >= 15:
        tags.append("high_carbs")
    if p.get("fiber_g", 0) >= 2.2:
        tags.append("high_fiber")
    if p.get("sodium_mg", 0) >= 60:
        tags.append("high_sodium")
    elif p.get("sodium_mg", 0) <= 20:
        tags.append("low_sodium")
    return tags


def _constraint_deviation(key: str, value: float, target: float, constraint: dict | None = None) -> tuple[float, float]:
    """Return (relative_deviation, signed_gap_to_goal) for a nutrient constraint.

    signed_gap_to_goal > 0 means current value needs to INCREASE; < 0 means DECREASE.
    Supports Nutri20K RNI constraint forms: lte (<=), gte (>=), range ([l, u]), eq (=).
    """
    if constraint and isinstance(constraint, dict):
        op = constraint.get("op")
        if op == "lte":
            upper = float(constraint.get("max", target))
            if upper <= 0:
                return 0.0, 0.0
            if value <= upper:
                return 0.0, 0.0
            return (value - upper) / upper, upper - value
        if op == "gte":
            lower = float(constraint.get("min", target))
            if lower <= 0:
                return 0.0, 0.0
            if value >= lower:
                return 0.0, 0.0
            return (lower - value) / lower, lower - value
        if op == "range":
            low = float(constraint.get("min", target))
            high = float(constraint.get("max", target))
            mid = (low + high) / 2.0
            if low <= value <= high:
                return 0.0, 0.0
            if value < low and low > 0:
                return (low - value) / low, mid - value
            if value > high and high > 0:
                return (value - high) / high, mid - value
            return 0.0, 0.0

    # Default directional rules when no explicit constraint object is passed
    if target <= 0:
        return 0.0, 0.0
    if key == "fiber_g":
        if value >= target:
            return 0.0, 0.0
        return (target - value) / target, target - value
    if key == "sodium_mg":
        if value <= target:
            return 0.0, 0.0
        return (value - target) / target, target - value
    return abs(value - target) / target, target - value


def verify_recipe(
    engine: Engine,
    source: dict,
    grams_list: list[float],
    targets: dict,
    tolerance: float = 0.05,
    constraints: dict | None = None,
):
    result_recipe = {
        "servings": source["servings"],
        "ingredients": [{"id": p["id"], "grams": round(g, 1)} for p, g in zip(source["ingredients"], grams_list)],
    }
    actual = engine.nutrition(result_recipe)
    deviations = {}
    for key, target in targets.items():
        if key not in NUTRIENTS or target <= 0:
            continue
        dev, _ = _constraint_deviation(key, actual[key], float(target), (constraints or {}).get(key))
        deviations[key] = round(dev, 4)
    max_dev = max(deviations.values()) if deviations else 0.0
    passed = all(v <= tolerance for v in deviations.values()) if deviations else True
    return actual, deviations, max_dev, passed


def _culinary_bounds(ingredient: dict, original_grams: float) -> tuple[float, float]:
    """Category-aware culinary portion bounds so oil/vegetables stay realistic."""
    cat = (ingredient.get("category") or "").lower()
    name = (ingredient.get("name") or "").lower()
    if any(w in cat or w in name for w in ("油", "脂", "酱", "调味", "盐", "oil", "sauce")):
        low = max(0.0, min(2.0, round(original_grams * 0.25, 1)))
        high = min(25.0, max(18.0, round(original_grams * 2.0, 1)))
        return low, max(low, high)
    if any(w in cat or w in name for w in ("菜", "蔬", "菌", "菇", "vegetable", "mushroom", "kale", "spinach")):
        low = max(15.0, round(original_grams * 0.3, 1))
        high = min(260.0, max(200.0, round(original_grams * 2.5, 1)))
        return low, max(low, high)
    low = max(15.0, round(original_grams * 0.3, 1))
    high = min(300.0, max(220.0, round(original_grams * 2.5, 1)))
    return low, max(low, high)


def tgo_iqd_optimize(
    engine: Engine,
    ingredient_ids: list[str],
    targets: dict,
    constraints: dict | None = None,
    servings: int = 1,
    max_iter: int = 100,
    tolerance: float = 0.05,
    init_grams: list[float] | None = None,
    recipe_name: str = "TGO-IQD 定制食谱",
    source_id: str = "tgo_iqd",
) -> dict:
    """Nutri20K Algorithm 1: Two-Phase Greedy Optimization for Ingredient Quantity Determination (TGO-IQD).

    Phase 1: Scale all ingredient quantities proportionally to align total energy with target energy.
    Phase 2: Iteratively identify the nutrient j* with maximum relative deviation, select a candidate
             ingredient i* via hasNutriTag (or highest density for j*), update q_{i*} with decayed
             step factor alpha <- 0.95 * alpha until all constraints are within +/-5% or k == K_max.
    """
    valid_ids = [iid for iid in ingredient_ids if iid in engine.ingredients]
    if not valid_ids:
        raise ValueError("食材子图为空，无法执行两阶段贪心优化")
    clean: dict[str, float] = {}
    for key, value in (targets or {}).items():
        if key not in NUTRIENTS or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            continue
        clean[key] = float(value)
    if not clean:
        raise ValueError("至少填写一项有效营养目标")

    n_ing = len(valid_ids)
    ings = [engine.ingredients[iid] for iid in valid_ids]
    tags_by_idx = [ingredient_nutri_tags(ing) for ing in ings]

    # Line 1: Initialization q <- 50 * 1 (or recipe baseline), alpha <- 1.0, k <- 0, K_max <- 100
    if init_grams and len(init_grams) == n_ing:
        q_init = [float(x) for x in init_grams]
    else:
        q_init = [10.0 if any(w in (ing.get("category") or "") or w in ing["name"] for w in ("油", "脂")) else 50.0 for ing in ings]

    bounds = [_culinary_bounds(ing, max(g, 50.0)) for ing, g in zip(ings, q_init)]
    vectors = [
        {key: ing["per_100g"][key] / (100.0 * servings) for key in NUTRIENTS}
        for ing in ings
    ]

    def calc_nutrients(q_vec: list[float]) -> dict[str, float]:
        return {
            key: round(sum(vectors[i][key] * q_vec[i] for i in range(n_ing)), 2)
            for key in NUTRIENTS
        }

    def eval_state(q_vec: list[float]):
        nut = calc_nutrients(q_vec)
        devs: dict[str, float] = {}
        gaps: dict[str, float] = {}
        for key, tgt in clean.items():
            d, gap = _constraint_deviation(key, nut[key], tgt, (constraints or {}).get(key))
            devs[key] = d
            gaps[key] = gap
        max_dev = max(devs.values()) if devs else 0.0
        mare = sum(devs.values()) / len(devs) if devs else 0.0
        return nut, devs, gaps, max_dev, mare

    init_nut, _, _, init_max_dev, init_mare = eval_state(q_init)

    # Phase 1 (Lines 2-3): Energy alignment scaling q <- (nt_ene / n_ene) * q
    q = q_init[:]
    target_energy = clean.get("energy_kcal")
    init_energy = init_nut["energy_kcal"]
    scale_factor = 1.0
    if target_energy and init_energy > 0:
        scale_factor = target_energy / init_energy
        q = [
            round(min(bounds[i][1], max(bounds[i][0], q[i] * scale_factor)), 2)
            for i in range(n_ing)
        ]

    p1_nut, p1_devs, _, p1_max_dev, p1_mare = eval_state(q)
    phase1_info = {
        "init_energy": round(init_energy, 2),
        "target_energy": round(target_energy, 2) if target_energy else None,
        "scale_factor": round(scale_factor, 3),
        "before_grams": {valid_ids[i]: round(q_init[i], 1) for i in range(n_ing)},
        "after_grams": {valid_ids[i]: round(q[i], 1) for i in range(n_ing)},
        "nutrition_before": init_nut,
        "nutrition_after": p1_nut,
        "max_dev_before": round(init_max_dev, 4),
        "max_dev_after": round(p1_max_dev, 4),
        "mare_before": round(init_mare, 4),
        "mare_after": round(p1_mare, 4),
    }

    # Phase 2 (Lines 4-12): Multi-nutrient greedy iterative refinement
    alpha = 1.0
    best_q = q[:]
    best_max_dev = p1_max_dev
    best_mare = p1_mare
    steps_log: list[dict] = []
    convergence: list[dict] = [
        {"iter": 0, "stage": "初始化", "max_dev": round(init_max_dev * 100, 2), "mare": round(init_mare * 100, 2)},
        {"iter": 0.5, "stage": "阶段一(能量缩放)", "max_dev": round(p1_max_dev * 100, 2), "mare": round(p1_mare * 100, 2)},
    ]

    iterations = 0
    for k in range(1, max_iter + 1):
        nut, devs, gaps, max_dev, mare = eval_state(q)
        if max_dev < best_max_dev - 1e-6 or (abs(max_dev - best_max_dev) <= 1e-6 and mare < best_mare):
            best_q = q[:]
            best_max_dev = max_dev
            best_mare = mare

        if max_dev <= tolerance:
            break

        # Line 6: Annotate nutrient target index j* with maximum deviation
        j_star = max(devs.keys(), key=lambda key: devs[key])
        gap = gaps[j_star]
        need_increase = gap > 0
        target_tag = NUTRI_TAG_MAP.get(j_star, "")

        # Line 8-9: Select candidate ingredient i* via hasNutriTag(n_{j*}^{high}) in NCKG
        tagged = [i for i in range(n_ing) if target_tag in tags_by_idx[i] and vectors[i][j_star] > 1e-6]
        non_zero = [i for i in range(n_ing) if vectors[i][j_star] > 1e-6]
        pool = tagged if tagged else non_zero

        # Among hasNutriTag candidates, greedily choose the one whose update minimizes overall deviation
        chosen_idx: int | None = None
        delta_q = 0.0
        best_step_obj = float("inf")
        for candidate_group in (pool, [i for i in non_zero if i not in pool]):
            for idx in candidate_group:
                lo, hi = bounds[idx]
                if need_increase and q[idx] >= hi - 0.1:
                    continue
                if not need_increase and q[idx] <= lo + 0.1:
                    continue
                raw_delta = alpha * (gap / vectors[idx][j_star])
                new_val = min(hi, max(lo, q[idx] + raw_delta))
                actual_delta = new_val - q[idx]
                if abs(actual_delta) < 0.05:
                    continue
                trial = q[:]
                trial[idx] = round(new_val, 2)
                _, _, _, t_max, t_mare = eval_state(trial)
                step_obj = t_max + 0.45 * t_mare
                if step_obj < best_step_obj:
                    best_step_obj = step_obj
                    chosen_idx = idx
                    delta_q = actual_delta
            if chosen_idx is not None:
                break

        if chosen_idx is None:
            # All candidates hit bounds for j*; decay alpha and exit if tiny
            alpha *= 0.95
            if alpha < 0.05:
                break
            continue

        # Line 10-11: Update candidate ingredient quantity
        old_val = q[chosen_idx]
        q[chosen_idx] = round(old_val + delta_q, 2)
        iterations = k

        after_nut, _, _, after_max_dev, after_mare = eval_state(q)
        if after_max_dev < best_max_dev - 1e-6 or (abs(after_max_dev - best_max_dev) <= 1e-6 and after_mare < best_mare):
            best_q = q[:]
            best_max_dev = after_max_dev
            best_mare = after_mare

        used_tag = target_tag if target_tag in tags_by_idx[chosen_idx] else f"最高密度({j_star})"
        steps_log.append({
            "iter": k,
            "alpha": round(alpha, 3),
            "nutrient_key": j_star,
            "nutrient_label": LABELS[j_star],
            "prev_dev_pct": round(devs[j_star] * 100, 1),
            "ingredient_id": valid_ids[chosen_idx],
            "ingredient_name": ings[chosen_idx]["name"],
            "nutri_tag": NUTRI_TAG_CN.get(used_tag, used_tag),
            "old_grams": round(old_val, 1),
            "delta_grams": round(delta_q, 1),
            "new_grams": round(q[chosen_idx], 1),
            "max_dev_pct": round(after_max_dev * 100, 2),
            "mare_pct": round(after_mare * 100, 2),
        })
        convergence.append({
            "iter": k,
            "stage": f"迭代 {k}",
            "max_dev": round(after_max_dev * 100, 2),
            "mare": round(after_mare * 100, 2),
        })

        # Line 12: Decay step-size factor alpha <- 0.95 * alpha
        alpha *= 0.95

    # Finalize using best_q rounded to 0.1 g and explicitly re-verify
    final_grams = [round(g, 1) for g in best_q]
    # If TGO-IQD finished slightly outside tolerance because of coupled nutrients, run brief fine polish
    final_nut, final_devs, _, final_max_dev, final_mare = eval_state(final_grams)
    if final_max_dev > tolerance:
        polish = best_q[:]
        polish_score = final_max_dev + 0.35 * final_mare
        for step in (0.12, 0.05, 0.02, 0.01):
            for _ in range(30):
                improved = False
                for i in range(n_ing):
                    lo, hi = bounds[i]
                    for direction in (-1, 1):
                        cand = polish[:]
                        cand[i] = min(hi, max(lo, cand[i] + direction * max(2.0, cand[i] * step)))
                        _, _, _, c_max, c_mare = eval_state(cand)
                        c_score = c_max + 0.35 * c_mare
                        if c_score + 1e-6 < polish_score:
                            polish, polish_score = cand, c_score
                            improved = True
                if not improved:
                    break
        cand_rounded = [round(g, 1) for g in polish]
        c_nut, c_devs, _, c_max, c_mare = eval_state(cand_rounded)
        if c_max < final_max_dev - 1e-4 or (abs(c_max - final_max_dev) <= 1e-4 and c_mare < final_mare):
            final_grams = cand_rounded
            final_nut, final_devs, final_max_dev, final_mare = c_nut, c_devs, c_max, c_mare
            iterations += 1
            convergence.append({
                "iter": iterations,
                "stage": "收敛精修",
                "max_dev": round(final_max_dev * 100, 2),
                "mare": round(final_mare * 100, 2),
            })

    # Recompute exact engine.nutrition on displayed grams
    result_recipe = {
        "servings": servings,
        "ingredients": [{"id": valid_ids[i], "grams": final_grams[i]} for i in range(n_ing)],
    }
    verified_nut = engine.nutrition(result_recipe)
    verified_devs = {}
    for key, tgt in clean.items():
        d, _ = _constraint_deviation(key, verified_nut[key], tgt, (constraints or {}).get(key))
        verified_devs[key] = round(d, 4)
    verified_max = round(max(verified_devs.values()), 4) if verified_devs else 0.0
    verified_mare = round(sum(verified_devs.values()) / len(verified_devs), 4) if verified_devs else 0.0

    # Keep a concise yet informative slice of Phase 2 steps for UI display (first 12 + last 6 if long)
    if len(steps_log) > 18:
        display_steps = steps_log[:12] + steps_log[-6:]
    else:
        display_steps = steps_log

    return {
        "source_id": source_id,
        "source_name": recipe_name,
        "servings": servings,
        "ingredients": [
            {
                "id": valid_ids[i],
                "name": ings[i]["name"],
                "init_grams": round(q_init[i], 1),
                "phase1_grams": round(phase1_info["after_grams"][valid_ids[i]], 1),
                "grams": final_grams[i],
                "tags": [NUTRI_TAG_CN.get(t, t) for t in tags_by_idx[i]],
            }
            for i in range(n_ing)
        ],
        "nutrition": verified_nut,
        "targets": clean,
        "constraints": constraints or {},
        "deviations": verified_devs,
        "max_deviation": verified_max,
        "mare": verified_mare,
        "passed": all(v <= tolerance for v in verified_devs.values()) if verified_devs else True,
        "tolerance": tolerance,
        "iterations": iterations,
        "phase1": phase1_info,
        "phase2_steps": display_steps,
        "total_phase2_steps": len(steps_log),
        "convergence": convergence,
        "method": "两阶段贪心优化算法（TGO-IQD：阶段一能量缩放 + 阶段二 hasNutriTag 贪心迭代，±5% 容差验算）",
    }


def generate(
    engine: Engine,
    recipe_id: str,
    targets: dict,
    tolerance: float = 0.05,
    source_override: dict | None = None,
    constraints: dict | None = None,
) -> dict:
    if source_override is not None:
        source = source_override
    else:
        if not isinstance(recipe_id, str):
            raise ValueError("请选择基础食谱")
        source = next((r for r in engine.recipes if r["id"] == recipe_id), None)
        if source is None:
            raise ValueError("基础食谱不存在")
    if not isinstance(targets, dict) or not targets:
        raise ValueError("至少填写一项营养目标")
    clean = {}
    for key, value in targets.items():
        if key not in NUTRIENTS or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"营养目标 {key} 必须是正数")
        clean[key] = float(value)

    parts = source["ingredients"]
    return tgo_iqd_optimize(
        engine=engine,
        ingredient_ids=[p["id"] for p in parts],
        targets=clean,
        constraints=constraints,
        servings=source["servings"],
        max_iter=100,
        tolerance=tolerance,
        init_grams=[float(p["grams"]) for p in parts],
        recipe_name=source["name"],
        source_id=recipe_id or source.get("id", "custom"),
    )
