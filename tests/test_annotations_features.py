import json
import os
from pathlib import Path
import tempfile
import unittest

import assistant_service
from core import Engine
import kg_service
import model_service


class AnnotationFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_model_db = os.environ.get("NUTRI_MODEL_DB")
        self.old_kg_db = kg_service.DB_PATH
        os.environ["NUTRI_MODEL_DB"] = str(Path(self.tmp.name) / "models.sqlite")
        kg_service.DB_PATH = Path(self.tmp.name) / "kg.sqlite"
        demo_path = Path(__file__).resolve().parent.parent / "data" / "demo.json"
        self.engine = Engine(json.loads(demo_path.read_text(encoding="utf-8")))

    def tearDown(self):
        if self.old_model_db is None:
            os.environ.pop("NUTRI_MODEL_DB", None)
        else:
            os.environ["NUTRI_MODEL_DB"] = self.old_model_db
        kg_service.DB_PATH = self.old_kg_db
        self.tmp.cleanup()

    def test_model_center_crud_and_catalog_sync(self):
        listing = model_service.list_models()
        self.assertEqual(listing["summary"]["api_count"], 7)
        self.assertEqual(listing["summary"]["local_count"], 18)
        self.assertEqual(listing["summary"]["nutrition_domain_count"], 8)
        local_names = [m["name"] for m in listing["local_models"]]
        for expected in ("FoodyLLM-8B", "FoodSEM-LLM", "KERL-Nutri", "Food-R1", "FoodLMM", "FoodSky"):
            self.assertIn(expected, local_names[:8])

        created = model_service.create_model({
            "name": "custom-nutri-llm",
            "model_type": "api",
            "description": "测试模型",
            "api_key": "sk-test-1234567890",
            "base_url": "https://api.example.com/v1",
            "provider": "custom",
            "status": "available",
        })
        self.assertTrue(created["has_api_key"])
        self.assertIn("...", created["api_key_masked"])

        catalog = assistant_service.model_catalog()
        self.assertTrue(any(m["label"] == "custom-nutri-llm" for m in catalog["models"]))
        self.assertFalse(any(m["provider"] == "系统内置" for m in catalog["models"]))
        default_item = next(m for m in catalog["models"] if m["id"] == catalog["default"])
        self.assertIn("deepseek", default_item["label"].lower())

        updated = model_service.update_model(created["id"], {
            "name": "custom-nutri-llm-v2",
            "model_type": "api",
            "description": "更新描述",
            "api_key": "",
            "keep_existing_key": True,
            "base_url": "https://api.example.com/v1",
            "provider": "custom",
            "status": "disabled",
        })
        self.assertEqual(updated["name"], "custom-nutri-llm-v2")
        self.assertTrue(updated["has_api_key"])
        self.assertEqual(updated["status"], "disabled")

        after_delete = model_service.delete_model(created["id"])
        self.assertFalse(any(m["id"] == created["id"] for m in after_delete["items"]))

        # Verify Nutrition LLM dedicated metadata create & edit
        self.assertEqual(len(listing["nutrition_models"]), 8)
        foody = next(m for m in listing["nutrition_models"] if m["name"] == "FoodyLLM-8B")
        self.assertTrue(foody["is_nutrition_llm"])
        self.assertIn("Llama-3-8B", foody["base_backbone"])
        self.assertIn("营养估算", foody["nutrition_tasks"])
        self.assertTrue(foody["source_ref"].startswith("https://huggingface.co/"))

        nutri_created = model_service.create_model({
            "name": "NutriChat-8B",
            "model_type": "local",
            "description": "面向个性化膳食与营养分析微调的领域大模型",
            "base_url": "http://127.0.0.1:11434",
            "provider": "营养领域 · HuggingFace",
            "status": "available",
            "is_nutrition_llm": True,
            "base_backbone": "Qwen2.5-7B LoRA",
            "nutrition_tasks": "营养估算, 膳食推荐, 营养师问答",
            "source_ref": "https://huggingface.co/example/NutriChat-8B",
        })
        self.assertTrue(nutri_created["is_nutrition_llm"])
        self.assertEqual(nutri_created["base_backbone"], "Qwen2.5-7B LoRA")
        self.assertIn("膳食推荐", nutri_created["nutrition_tasks"])

        nutri_updated = model_service.update_model(nutri_created["id"], {
            "name": "NutriChat-8B-v2",
            "model_type": "local",
            "description": "更新营养微调参数与任务标签",
            "base_url": "http://127.0.0.1:11435",
            "provider": "营养领域 · 本地微调",
            "status": "available",
            "is_nutrition_llm": True,
            "base_backbone": "Qwen2.5-7B-Instruct LoRA",
            "nutrition_tasks": "营养估算, 健康评级, 食谱生成",
            "source_ref": "https://huggingface.co/example/NutriChat-8B-v2",
        })
        self.assertTrue(nutri_updated["is_nutrition_llm"])
        self.assertEqual(nutri_updated["base_url"], "http://127.0.0.1:11435")
        self.assertEqual(nutri_updated["base_backbone"], "Qwen2.5-7B-Instruct LoRA")
        self.assertIn("食谱生成", nutri_updated["nutrition_tasks"])
        model_service.delete_model(nutri_updated["id"])

    def test_kg_validate_and_quadruple_crud(self):
        valid_csv = "head,relation,tail,confidence,evidence,source,head_type,tail_type\n菠菜,富含,铁,0.9,文献记录,测试,食材,营养素\n"
        check_ok = kg_service.validate_dataset({"filename": "ok.csv", "content": valid_csv})
        self.assertTrue(check_ok["valid"])
        self.assertEqual(check_ok["valid_rows"], 1)
        self.assertEqual(len(check_ok["preview"]), 1)

        bad_csv = "head,relation,tail,confidence\n菠菜,富含,铁,1.5\n"
        check_bad = kg_service.validate_dataset({"filename": "bad.csv", "content": bad_csv})
        self.assertFalse(check_bad["valid"])
        self.assertEqual(check_bad["error_rows"], 1)

        # Pure 3-column recipe triples (no confidence column) -> LLM assigns [0, 1] confidence
        triple_only_csv = (
            "head,relation,tail,evidence,head_type,tail_type\n"
            "香煎鸡胸配藜麦沙拉,包含食材,鸡胸肉,鸡胸肉提供高蛋白,食谱,食材\n"
            "豆腐,推荐搭配,香菇,鲜味互补且低钠,食材,食材\n"
        )
        check_llm = kg_service.validate_dataset({
            "filename": "recipe_triples.csv",
            "content": triple_only_csv,
            "use_llm_confidence": True,
        })
        self.assertTrue(check_llm["valid"])
        self.assertTrue(check_llm["llm_scored"])
        self.assertTrue(bool(check_llm["model_used"]))
        self.assertEqual(check_llm["valid_rows"], 2)
        for row in check_llm["preview"]:
            self.assertGreaterEqual(row["confidence"], 0.0)
            self.assertLessEqual(row["confidence"], 1.0)
            self.assertTrue(row["confidence_by_llm"])

        llm_imported = kg_service.import_dataset({
            "filename": "recipe_triples.csv",
            "content": triple_only_csv,
            "dataset_name": "食谱三元组LLM评估集",
            "source": "食谱三元组导入",
            "use_llm_confidence": True,
        })
        self.assertEqual(llm_imported["edge_count"], 2)
        self.assertGreater(llm_imported["average_confidence"], 0.5)

        imported = kg_service.import_dataset({
            "filename": "ok.csv",
            "content": valid_csv,
            "dataset_name": "测试营养图谱",
            "source": "单元测试",
        })
        did = imported["dataset"]["id"]

        created = kg_service.create_triple({
            "dataset_id": did,
            "head": "豆腐",
            "relation": "搭配示例",
            "tail": "青椒",
            "confidence": 0.88,
            "head_type": "食材",
            "tail_type": "食材",
            "source": "测试录入",
            "evidence": "家常高蛋白组合",
        })
        self.assertEqual(created["head"], "豆腐")

        updated = kg_service.update_triple(created["id"], {
            "head": "豆腐",
            "relation": "推荐搭配",
            "tail": "西兰花",
            "confidence": 0.93,
            "head_type": "食材",
            "tail_type": "食材",
            "source": "测试修改",
            "evidence": "更新依据",
        })
        self.assertEqual(updated["tail"], "西兰花")

        filtered = kg_service.triples(did, q="", page=1, page_size=20, relation="推荐搭配", min_confidence=0.9)
        self.assertEqual(filtered["total"], 1)

        after_del = kg_service.delete_triple(created["id"])
        self.assertEqual(after_del["edge_count"], 1)
        self.assertTrue(len(after_del["top_entities"]) >= 1)

        # Fuzzy query + batch delete triples
        t1 = kg_service.create_triple({
            "dataset_id": did,
            "head": "鸡胸肉西兰花藜麦碗",
            "relation": "包含食材",
            "tail": "西兰花",
            "confidence": 0.94,
            "head_type": "食谱",
            "tail_type": "绿叶蔬菜",
            "source": "测试录入",
            "evidence": "高蛋白低脂搭配",
        })
        t2 = kg_service.create_triple({
            "dataset_id": did,
            "head": "豆腐西兰花藜麦",
            "relation": "包含食材",
            "tail": "西兰花",
            "confidence": 0.92,
            "head_type": "食谱",
            "tail_type": "绿叶蔬菜",
            "source": "测试录入",
            "evidence": "低钠高纤维素食组合",
        })
        fuzzy = kg_service.triples(did, q="西兰花", page=1, page_size=20)
        self.assertEqual(fuzzy["total"], 2)
        after_batch = kg_service.batch_delete_triples([t1["id"], t2["id"]])
        self.assertEqual(after_batch["edge_count"], 1)

    def test_recipe_qa_hit_miss_and_rag_refining(self):
        # 1. KG Hit case
        hit = assistant_service.predict_recipe_qa(
            "推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐、不吃三文鱼的食谱",
            self.engine,
        )
        self.assertTrue(hit["kg_hit"])
        self.assertTrue(len(hit["matched_recipes"]) >= 1)
        self.assertTrue(len(hit["subgraph"]["nodes"]) >= 5)
        self.assertTrue(len(hit["subgraph"]["edges"]) >= 4)
        self.assertEqual(len(hit["subgraphs"]), len(hit["matched_recipes"]))

        # 2. KG Miss case
        miss = assistant_service.predict_recipe_qa(
            "我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、搭配黑松露和鸡胸肉的减脂增肌餐",
            self.engine,
        )
        self.assertFalse(miss["kg_hit"])
        self.assertTrue(len(miss["miss_reasons"]) >= 1)
        self.assertIsNotNone(miss["closest_recipe"])

        # 3. Refining + RAG generation
        rag = assistant_service.rag_generate_recipe(
            question=miss["question"],
            engine=self.engine,
            recipe_id=miss["closest_recipe"]["id"],
            targets={"energy_kcal": 500, "protein_g": 42, "fat_g": 12, "carbs_g": 55, "fiber_g": 4, "sodium_mg": 150},
            likes=miss["parsed"]["likes"],
            dislikes=miss["parsed"]["dislikes"],
            model_id="knowledge",
        )
        self.assertIn("generated_text", rag)
        self.assertIn("refined", rag)
        self.assertTrue(len(rag["refined"]["ingredients"]) >= 1)

    def test_parsing_energy_unit_and_compound_negation(self):
        targets, likes, dislikes = assistant_service.parse_request(
            "推荐一份约 550 kcal、蛋白质 35 g、低钠 500 mg、喜欢豆腐和羽衣甘蓝、不吃三文鱼和鸡胸肉的食谱",
            self.engine,
        )
        self.assertEqual(targets.get("energy_kcal"), 550.0)
        self.assertEqual(targets.get("protein_g"), 35.0)
        self.assertEqual(targets.get("sodium_mg"), 500.0)
        self.assertIn("tofu", likes)
        self.assertIn("kale", likes)
        self.assertIn("salmon", dislikes)
        self.assertIn("chicken", dislikes)
        self.assertNotIn("chicken", likes)

        neg_targets, _, _ = assistant_service.parse_request("不要高蛋白也不要低脂", self.engine)
        self.assertNotIn("protein_g", neg_targets)
        self.assertNotIn("fat_g", neg_targets)

    def test_kg_quadruple_feeds_recommendation_scoring(self):
        csv_data = "head,relation,tail,confidence,evidence,source,head_type,tail_type\n羽衣甘蓝,推荐搭配,鸡胸肉,0.96,测试图谱反哺,单元测试,长尾食材,食材\n"
        kg_service.import_dataset({
            "filename": "feedback.csv",
            "content": csv_data,
            "dataset_name": "反哺测试图谱",
            "source": "单元测试",
        })
        kg_edges = assistant_service._load_kg_pairing_edges()
        recs = self.engine.recommend({"energy_kcal": 550}, ["kale"], [], kg_pairs=kg_edges)
        chicken_rec = next(
            r for r in recs
            if any(p["name"] == "鸡胸肉" for p in r["ingredients"])
            and all(p["name"] != "羽衣甘蓝" for p in r["ingredients"])
        )
        self.assertTrue(any(link.get("origin") == "kg" and link["matched"] == "鸡胸肉" for link in chicken_rec["inferred_links"]))

    def test_refining_culinary_bounds_and_preference_injection(self):
        rag = assistant_service.rag_generate_recipe(
            question="我想要能量 420 kcal、蛋白质 50 g、脂肪 8 g、低钠 200 mg、喜欢羽衣甘蓝的鸡胸肉餐",
            engine=self.engine,
            recipe_id="r1",
            targets={"energy_kcal": 420, "protein_g": 50, "fat_g": 8, "sodium_mg": 200},
            likes=["kale"],
            dislikes=["salmon"],
            model_id="knowledge",
        )
        parts = {p["id"]: p["grams"] for p in rag["refined"]["ingredients"]}
        # Culinary bounds prevent extreme oil (>20g) or mushroom/veg (>250g)
        if "oil" in parts:
            self.assertLessEqual(parts["oil"], 20.0)
        for ing_id, grams in parts.items():
            self.assertLessEqual(grams, 300.0)
        # Preferred ingredient (kale) injected into refined recipe
        self.assertIn("kale", parts)

    def test_bidirectional_link_prediction_supports_tail_only_entity(self):
        import prediction_service
        csv_data = "\n".join([
            "head,relation,tail,confidence,evidence,source,head_type,tail_type",
            "菜品A,包含,菠菜,0.9,共现,测试,食谱,食材",
            "菜品A,包含,羽衣甘蓝,0.9,共现,测试,食谱,食材",
            "菠菜,搭配示例,豆腐,0.85,经典搭配,测试,食材,食材",
        ])
        imported = kg_service.import_dataset({
            "filename": "bidir.csv",
            "content": csv_data,
            "dataset_name": "双向邻域测试",
            "source": "单元测试",
        })
        did = imported["dataset"]["id"]
        task = prediction_service.create_task({
            "name": "入边长尾预测",
            "dataset_id": did,
            "target_name": "羽衣甘蓝",
            "target_type": "食材",
            "relation": "搭配示例",
            "max_candidates": 5,
        })
        self.assertTrue(any(c["tail"] == "豆腐" for c in task["candidates"]))

    def test_nutri20k_task_a_sparql_and_task_b_tgo_iqd(self):
        # Task A: Diabetes retrieval-based subgraph QA with range/upper/lower RNI bounds
        qa_a = assistant_service.predict_recipe_qa(
            "为了控制糖尿病，我需要一份能量 ≤ 520 kcal、蛋白质 20–40 g、脂肪 ≤ 16 g、碳水 40–65 g、膳食纤维 ≥ 5 g、钠 ≤ 500 mg 的餐食，喜欢鸡胸肉和藜麦，避免花生和三文鱼。",
            self.engine,
        )
        self.assertEqual(qa_a["task_mode"], "task_a")
        self.assertTrue(qa_a["kg_hit"])
        self.assertEqual(qa_a["parsed"]["health_status"], "糖尿病")
        self.assertIn("SELECT DISTINCT ?recipe", qa_a["sparql_query"])
        self.assertIn("FILTER EXISTS", qa_a["sparql_query"])
        self.assertIn("FILTER NOT EXISTS", qa_a["sparql_query"])
        self.assertTrue(any(e["relation"].startswith("hasIngredient") for e in qa_a["subgraph"]["edges"]))
        self.assertTrue(any(e["relation"] == "hasNutrient" for e in qa_a["subgraph"]["edges"]))

        # Task B: Hypertension strict range constraints -> Task A miss -> Ingredient subgraph + TGO-IQD
        qa_b = assistant_service.predict_recipe_qa(
            "为了控制高血压，我需要一份严格达标的定制食谱：能量 500–550 kcal、蛋白质 22–26 g、脂肪 18–22 g、碳水 55–65 g、膳食纤维 8–12 g、钠 ≤ 400 mg，喜欢三文鱼，绝对不吃豆腐和菠菜。",
            self.engine,
        )
        self.assertEqual(qa_b["task_mode"], "task_b")
        self.assertFalse(qa_b["kg_hit"])
        self.assertIsNotNone(qa_b["task_b"])
        tb = qa_b["task_b"]
        self.assertTrue(3 <= len(tb["ingredient_ids"]) <= 6)
        self.assertNotIn("tofu", tb["ingredient_ids"])
        self.assertNotIn("spinach", tb["ingredient_ids"])
        self.assertIn("hasNutriTag", tb["sparql_query"])
        tgo = tb["tgo_iqd"]
        self.assertTrue(tgo["passed"], f"Expected TGO-IQD to pass, got deviations={tgo['deviations']}, nut={tgo['nutrition']}")
        self.assertLessEqual(tgo["max_deviation"], 0.05)
        self.assertTrue(len(tgo["phase2_steps"]) >= 1)
        self.assertIn("scale_factor", tgo["phase1"])


if __name__ == "__main__":
    unittest.main()
