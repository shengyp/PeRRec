import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import diy_confidence
import foodcom_service
from core import Engine, NUTRIENTS


class DiyConfidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "foodcom.sqlite"
        db = sqlite3.connect(self.db_path)
        db.executescript("""
            CREATE TABLE ingredients(id INTEGER PRIMARY KEY,name TEXT,frequency INTEGER);
            CREATE TABLE recipes(id INTEGER PRIMARY KEY,name TEXT,minutes INTEGER,ingredient_count INTEGER);
            CREATE TABLE recipe_ingredients(recipe_id INTEGER,ingredient_id INTEGER,PRIMARY KEY(recipe_id,ingredient_id));
            INSERT INTO ingredients VALUES(1,'tofu',2),(2,'spinach',1),(3,'rice',2);
            INSERT INTO recipes VALUES(10,'Tofu spinach rice',25,3),(11,'Tofu rice',15,2);
            INSERT INTO recipe_ingredients VALUES(10,1),(10,2),(10,3),(11,1),(11,3);
        """)
        db.commit()
        db.close()
        self.patch = patch.object(foodcom_service, "DB_PATH", self.db_path)
        self.patch.start()
        demo = json.loads((Path(__file__).resolve().parents[1] / "data" / "demo.json").read_text(encoding="utf-8"))
        self.engine = Engine(demo)

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_real_recipe_support_and_nutrition_are_separate(self):
        parts = [{"id": "tofu", "grams": 180}, {"id": "spinach", "grams": 130}, {"id": "rice", "grams": 180}]
        nutrition = self.engine.nutrition({"servings": 1, "ingredients": parts})
        result = diy_confidence.assess(self.engine, {
            "parts": parts, "servings": 1, "targets": nutrition,
        })
        self.assertEqual(result["nutrition_score"], 100)
        self.assertEqual(result["evidence"]["pair_total"], 3)
        self.assertEqual(result["evidence"]["pair_supported"], 3)
        self.assertEqual(result["evidence"]["related_recipes"][0]["id"], 10)
        self.assertGreater(result["evidence"]["support_score"], 0)
        self.assertTrue(result["is_demo_nutrition"])
        self.assertEqual(result["evidence"]["pairs"][0]["examples"][0]["name"], "Tofu spinach rice")

    def test_unmapped_pair_is_not_claimed_as_observed(self):
        result = diy_confidence.assess(self.engine, {
            "parts": [{"id": "chicken", "grams": 100}, {"id": "spinach", "grams": 100}],
            "servings": 1, "targets": {key: 1 for key in NUTRIENTS},
        })
        self.assertEqual(result["evidence"]["pair_supported"], 0)
        self.assertFalse(result["evidence"]["pairs"][0]["mapped"])
        self.assertIn("鸡胸肉", result["evidence"]["unmapped"])

    def test_missing_foodcom_falls_back_to_local_recipe_and_kg_evidence(self):
        with patch.object(foodcom_service, "DB_PATH", Path(self.temp.name) / "missing.sqlite"):
            result = diy_confidence.assess(self.engine, {
                "parts": [{"id": "tofu", "grams": 100}, {"id": "spinach", "grams": 100}],
                "servings": 1, "targets": {key: 1 for key in NUTRIENTS},
            })
        self.assertTrue(result["evidence"]["available"])
        self.assertIsNotNone(result["evidence"]["support_score"])
        self.assertGreater(result["evidence"]["support_score"], 0)
        self.assertGreater(len(result["evidence"]["related_recipes"]), 0)

    def test_missing_all_sources_does_not_invent_evidence(self):
        empty_engine = Engine({"ingredients": self.engine.data["ingredients"], "recipes": []})
        import kg_service
        with patch.object(foodcom_service, "DB_PATH", Path(self.temp.name) / "missing.sqlite"), \
             patch.object(kg_service, "DB_PATH", Path(self.temp.name) / "empty_kg.sqlite"):
            result = diy_confidence.assess(empty_engine, {
                "parts": [{"id": "tofu", "grams": 100}, {"id": "spinach", "grams": 100}],
                "servings": 1, "targets": {key: 1 for key in NUTRIENTS},
            })
        self.assertFalse(result["evidence"]["available"])
        self.assertIsNone(result["evidence"]["support_score"])
        self.assertEqual(result["evidence"]["related_recipes"], [])

    def test_invalid_recipe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "不能重复"):
            diy_confidence.assess(self.engine, {
                "parts": [{"id": "tofu", "grams": 100}, {"id": "tofu", "grams": 100}],
                "servings": 1, "targets": {key: 1 for key in NUTRIENTS},
            })

    def test_compatibility_conflict_and_kg_similar_recipe_comparison(self):
        with patch.object(foodcom_service, "DB_PATH", Path(self.temp.name) / "missing.sqlite"):
            result = diy_confidence.assess(self.engine, {
                "recipe_name": "自拟菠菜豆腐控脂碗",
                "parts": [
                    {"id": "tofu", "grams": 160},
                    {"id": "spinach", "grams": 120},
                    {"id": "rice", "grams": 170},
                ],
                "required_ids": ["tofu", "spinach"],
                "servings": 1,
                "targets": {"energy_kcal": 480, "protein_g": 26, "fat_g": 12, "carbs_g": 56, "fiber_g": 6, "sodium_mg": 400},
            })
        self.assertTrue(result["required_check"]["all_present"])
        self.assertGreaterEqual(result["compatibility"]["conflict_count"], 1)
        self.assertGreater(len(result["similar_recipes"]), 0)
        top_sim = result["similar_recipes"][0]
        self.assertGreater(len(top_sim["standard_ingredients"]), 0)
        self.assertEqual(len(top_sim["comparison"]["nutrient_diffs"]), 6)
        self.assertIn("standard_nutrition", top_sim)

    def test_ingredient_mapping_csv_import_normalizes_unit_grams(self):
        from csv_import import parse_ingredient_mapping_csv
        csv_text = (
            "食材编号,食材名称,食材类别,基准计算量(g),能量(kcal),蛋白质(g),脂肪(g),碳水(g),膳食纤维(g),钠(mg)\n"
            "oats,燕麦片,全谷物主食,50,190,6.8,3.4,33.2,5.3,3\n"
        )
        merged = parse_ingredient_mapping_csv(csv_text, self.engine.data, "测试映射表")
        oats = next(i for i in merged["ingredients"] if i["id"] == "oats")
        self.assertAlmostEqual(oats["per_100g"]["energy_kcal"], 380.0)
        self.assertEqual(len(merged["recipes"]), len(self.engine.data["recipes"]))


if __name__ == "__main__":
    unittest.main()
