"""Import explicit nutrient-density and recipe-part CSV tables."""

from __future__ import annotations

import csv
import io

from core import NUTRIENTS, validated_data


def _rows(content: str, required: set[str], label: str) -> list[dict]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError(f"请上传 {label} CSV")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff"), newline=""))
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValueError(f"{label} 缺少列：{', '.join(sorted(required - set(reader.fieldnames or [])))}")
    rows = list(reader)
    if not rows or any(None in row for row in rows):
        raise ValueError(f"{label} 为空或列数不一致")
    return rows


def parse_csv_dataset(ingredient_csv: str, recipe_csv: str, source: str = "用户提供的 CSV") -> dict:
    if not isinstance(source, str):
        raise ValueError("数据来源必须是文字")
    ingredient_rows = _rows(ingredient_csv, {"id", "name", *NUTRIENTS}, "食材表")
    recipe_rows = _rows(recipe_csv, {"recipe_id", "recipe_name", "servings", "ingredient_id", "grams"}, "食谱组成表")
    ingredients = []
    for line, row in enumerate(ingredient_rows, 2):
        try:
            nutrient = {key: float(row[key]) for key in NUTRIENTS}
        except (TypeError, ValueError) as exc:
            raise ValueError(f"食材表第 {line} 行营养值无效") from exc
        ingredients.append({"id": row["id"].strip(), "name": row["name"].strip(), "category": (row.get("category") or "").strip(), "per_100g": nutrient})
    recipes = {}
    for line, row in enumerate(recipe_rows, 2):
        key = row["recipe_id"].strip()
        try:
            servings = int(row["servings"])
            grams = float(row["grams"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"食谱组成表第 {line} 行份数或克数无效") from exc
        name = row["recipe_name"].strip()
        item = recipes.setdefault(key, {"id": key, "name": name, "servings": servings, "ingredients": []})
        if item["name"] != name or item["servings"] != servings:
            raise ValueError(f"食谱 {key} 的名称或份数不一致")
        item["ingredients"].append({"id": row["ingredient_id"].strip(), "grams": grams})
    data = {"metadata": {"title": "导入的营养食谱数据", "source": source[:300], "notice": "营养计算取决于上传数据的准确性。"}, "ingredients": ingredients, "recipes": list(recipes.values())}
    return validated_data(data)


_COLUMN_ALIASES = {
    "recipe_id": ("recipe_id", "食谱编号", "食谱ID", "菜谱编号"),
    "recipe_name": ("recipe_name", "食谱名称", "菜谱名称", "食谱名"),
    "servings": ("servings", "份数"),
    "ingredient_id": ("ingredient_id", "食材编号", "食材ID"),
    "ingredient_name": ("ingredient_name", "食材名称", "食材名", "name"),
    "category": ("category", "食材类别", "类别"),
    "grams": ("grams", "克重", "克数", "用量(g)", "用量"),
    "energy_kcal": ("energy_kcal", "能量", "能量(kcal)", "热量", "热量(kcal)"),
    "protein_g": ("protein_g", "蛋白质", "蛋白质(g)"),
    "fat_g": ("fat_g", "脂肪", "脂肪(g)"),
    "carbs_g": ("carbs_g", "碳水化合物", "碳水", "碳水(g)"),
    "fiber_g": ("fiber_g", "膳食纤维", "纤维", "膳食纤维(g)"),
    "sodium_mg": ("sodium_mg", "钠", "钠(mg)"),
}


def _resolve_col(columns: list[str], canonical: str) -> str | None:
    col_set = {c.strip(): c for c in columns if c}
    for alias in _COLUMN_ALIASES[canonical]:
        if alias in col_set:
            return col_set[alias]
    return None


def parse_nutrition_recipe_table_csv(table_csv: str, source: str = "营养食谱多列表导入") -> dict:
    """Parse a single multi-column nutrition recipe CSV into validated ingredients + recipes."""
    if not isinstance(source, str):
        raise ValueError("数据来源必须是文字")
    if not isinstance(table_csv, str) or not table_csv.strip():
        raise ValueError("请上传营养食谱多列表 CSV 文件")
    reader = csv.DictReader(io.StringIO(table_csv.lstrip("\ufeff"), newline=""))
    fieldnames = [f.strip() for f in (reader.fieldnames or []) if f]
    if not fieldnames:
        raise ValueError("CSV 缺少表头")

    col_map = {key: _resolve_col(fieldnames, key) for key in _COLUMN_ALIASES}
    required_keys = ("recipe_name", "ingredient_name", "grams", *NUTRIENTS)
    missing = [k for k in required_keys if not col_map[k]]
    if missing:
        raise ValueError(f"营养食谱多列表缺少必需列：{', '.join(missing)}")

    rows = list(reader)
    if not rows:
        raise ValueError("营养食谱多列表为空")

    ingredients_by_id: dict[str, dict] = {}
    recipes_by_id: dict[str, dict] = {}
    auto_recipe_idx = 0
    auto_ing_idx = 0
    recipe_name_to_id: dict[str, str] = {}
    ing_name_to_id: dict[str, str] = {}

    for line, raw in enumerate(rows, 2):
        r_name = str(raw.get(col_map["recipe_name"]) or "").strip()
        i_name = str(raw.get(col_map["ingredient_name"]) or "").strip()
        if not r_name or not i_name:
            raise ValueError(f"第 {line} 行缺少食谱名称或食材名称")

        r_id = str(raw.get(col_map["recipe_id"]) or "").strip() if col_map["recipe_id"] else ""
        if not r_id:
            if r_name not in recipe_name_to_id:
                auto_recipe_idx += 1
                recipe_name_to_id[r_name] = f"r{auto_recipe_idx}"
            r_id = recipe_name_to_id[r_name]

        i_id = str(raw.get(col_map["ingredient_id"]) or "").strip() if col_map["ingredient_id"] else ""
        if not i_id:
            if i_name not in ing_name_to_id:
                auto_ing_idx += 1
                ing_name_to_id[i_name] = f"ing_{auto_ing_idx}"
            i_id = ing_name_to_id[i_name]

        try:
            servings = int(float(raw.get(col_map["servings"]) or 1)) if col_map["servings"] else 1
            grams = float(raw.get(col_map["grams"]))
            nutrient = {key: float(raw.get(col_map[key])) for key in NUTRIENTS}
        except (TypeError, ValueError) as exc:
            raise ValueError(f"第 {line} 行份数、克重或六项营养数值无效") from exc

        category = str(raw.get(col_map["category"]) or "常规食材").strip() if col_map["category"] else "常规食材"
        if i_id not in ingredients_by_id:
            ingredients_by_id[i_id] = {
                "id": i_id,
                "name": i_name,
                "category": category or "常规食材",
                "per_100g": nutrient,
            }

        recipe = recipes_by_id.setdefault(r_id, {"id": r_id, "name": r_name, "servings": max(1, servings), "ingredients": []})
        if recipe["name"] != r_name:
            raise ValueError(f"食谱编号 {r_id} 在第 {line} 行对应多个不同名称")
        recipe["ingredients"].append({"id": i_id, "grams": grams})

    data = {
        "metadata": {
            "title": "导入的营养食谱多列表数据",
            "source": source[:300] or "营养食谱多列表导入",
            "notice": "已按多列结构解析食材营养密度与食谱克重组成。",
        },
        "ingredients": list(ingredients_by_id.values()),
        "recipes": list(recipes_by_id.values()),
    }
    return validated_data(data)


_MAPPING_ALIASES = {
    "ingredient_id": ("id", "ingredient_id", "食材编号", "食材ID"),
    "ingredient_name": ("name", "ingredient_name", "食材名称", "食材名"),
    "category": ("category", "食材类别", "类别"),
    "unit_grams": ("unit_grams", "基准计算量", "基准计算量(g)", "计算量", "计算量(g)", "参考克重"),
    "energy_kcal": ("energy_kcal", "能量", "能量(kcal)", "热量", "热量(kcal)"),
    "protein_g": ("protein_g", "蛋白质", "蛋白质(g)"),
    "fat_g": ("fat_g", "脂肪", "脂肪(g)"),
    "carbs_g": ("carbs_g", "碳水化合物", "碳水", "碳水(g)"),
    "fiber_g": ("fiber_g", "膳食纤维", "纤维", "膳食纤维(g)"),
    "sodium_mg": ("sodium_mg", "钠", "钠(mg)"),
}


def parse_ingredient_mapping_csv(mapping_csv: str, base_dataset: dict, source: str = "自定义食材-营养映射表") -> dict:
    """Parse an ingredient-to-nutrition mapping table CSV (with explicit calculation base grams) and merge with base recipes."""
    if not isinstance(mapping_csv, str) or not mapping_csv.strip():
        raise ValueError("请上传食材-营养映射表 CSV 文件")
    reader = csv.DictReader(io.StringIO(mapping_csv.lstrip("\ufeff"), newline=""))
    fieldnames = [f.strip() for f in (reader.fieldnames or []) if f]
    if not fieldnames:
        raise ValueError("食材-营养映射表缺少表头")

    col_set = {c.strip(): c for c in fieldnames}
    col_map: dict[str, str | None] = {}
    for canonical, aliases in _MAPPING_ALIASES.items():
        col_map[canonical] = next((col_set[a] for a in aliases if a in col_set), None)

    required_keys = ("ingredient_name", *NUTRIENTS)
    missing = [k for k in required_keys if not col_map[k]]
    if missing:
        raise ValueError(f"食材-营养映射表缺少必需列：{', '.join(missing)}")

    rows = list(reader)
    if not rows:
        raise ValueError("食材-营养映射表内容为空")

    merged_ingredients: dict[str, dict] = {
        item["id"]: {
            "id": item["id"],
            "name": item["name"],
            "category": item.get("category", "常规食材"),
            "per_100g": dict(item["per_100g"]),
        }
        for item in base_dataset.get("ingredients", [])
    }
    name_to_existing_id = {item["name"]: item["id"] for item in merged_ingredients.values()}
    imported_count = 0
    for line, raw in enumerate(rows, 2):
        i_name = str(raw.get(col_map["ingredient_name"]) or "").strip()
        if not i_name:
            raise ValueError(f"映射表第 {line} 行缺少食材名称")
        raw_id = str(raw.get(col_map["ingredient_id"]) or "").strip() if col_map["ingredient_id"] else ""
        i_id = raw_id or name_to_existing_id.get(i_name) or f"map_{line - 1}"
        try:
            unit_g = float(raw.get(col_map["unit_grams"]) or 100) if col_map["unit_grams"] else 100.0
            if unit_g <= 0:
                raise ValueError("基准计算量须大于 0")
            scale = 100.0 / unit_g
            nutrient = {key: round(float(raw.get(col_map[key])) * scale, 4) for key in NUTRIENTS}
        except (TypeError, ValueError) as exc:
            raise ValueError(f"映射表第 {line} 行基准计算量或营养数值无效") from exc
        category = str(raw.get(col_map["category"]) or "常规食材").strip() if col_map["category"] else "常规食材"
        merged_ingredients[i_id] = {
            "id": i_id,
            "name": i_name,
            "category": category or "常规食材",
            "per_100g": nutrient,
        }
        name_to_existing_id[i_name] = i_id
        imported_count += 1

    data = {
        "metadata": {
            "title": f"已导入食材-营养映射表（共 {len(merged_ingredients)} 种食材）",
            "source": (source or "自定义食材-营养映射表")[:300],
            "notice": f"已导入 {imported_count} 条食材-营养映射记录（统一折算为每 100 g 可食部基准量），并保留系统标准食谱用于相似对比。",
        },
        "ingredients": list(merged_ingredients.values()),
        "recipes": list(base_dataset.get("recipes", [])),
    }
    return validated_data(data)
