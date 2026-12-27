import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import Engine  # noqa: E402
from csv_import import parse_csv_dataset, parse_nutrition_recipe_table_csv  # noqa: E402
from generator import generate  # noqa: E402


class ImportGenerateTest(unittest.TestCase):
    def test_csv_template_roundtrip(self):
        ingredients = (ROOT / "templates" / "ingredients.csv").read_text(encoding="utf-8")
        recipes = (ROOT / "templates" / "recipe_parts.csv").read_text(encoding="utf-8")
        engine = Engine(parse_csv_dataset(ingredients, recipes, "template"))
        self.assertEqual(engine.summary()["ingredient_count"], 2)
        self.assertEqual(engine.summary()["recipe_count"], 1)

    def test_multi_column_recipe_table_csv_import(self):
        table_text = (ROOT / "templates" / "营养食谱多列表.csv").read_text(encoding="utf-8")
        parsed = parse_nutrition_recipe_table_csv(table_text, "营养食谱多列表")
        engine = Engine(parsed)
        self.assertEqual(engine.summary()["recipe_count"], 5)
        self.assertGreaterEqual(engine.summary()["ingredient_count"], 10)
        zh_csv = (
            "食谱名称,份数,食材名称,食材类别,克重,能量,蛋白质,脂肪,碳水,膳食纤维,钠\n"
            "鸡胸藜麦碗,1,鸡胸肉,禽肉蛋白,150,165,31,3.6,0,0,74\n"
            "鸡胸藜麦碗,1,藜麦,全谷物,120,120,4.4,1.9,21.3,2.8,7\n"
        )
        zh_engine = Engine(parse_nutrition_recipe_table_csv(zh_csv, "中文表头"))
        self.assertEqual(zh_engine.summary()["recipe_count"], 1)
        self.assertEqual(zh_engine.summary()["ingredient_count"], 2)

    def test_missing_nutrient_rejected(self):
        ingredients = "id,name,energy_kcal\na,食材,10\n"
        recipes = (ROOT / "templates" / "recipe_parts.csv").read_text(encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "缺少列"):
            parse_csv_dataset(ingredients, recipes)

    def test_generator_verifies_displayed_grams(self):
        engine = Engine(json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8")))
        source = engine.recipes[0]
        result = generate(engine, source["id"], engine.nutrition(source))
        self.assertTrue(result["passed"])
        self.assertEqual(result["nutrition"], engine.nutrition({"servings": result["servings"], "ingredients": result["ingredients"]}))

    def test_generator_reports_infeasible_goal(self):
        engine = Engine(json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8")))
        result = generate(engine, "r1", {"fiber_g": 1000})
        self.assertFalse(result["passed"])
        self.assertGreater(result["max_deviation"], 0.05)


if __name__ == "__main__":
    unittest.main()
