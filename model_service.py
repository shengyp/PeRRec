"""SQLite-backed LLM Model Center for API and locally deployed models."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

DB_PATH = Path(os.environ.get("NUTRI_MODEL_DB", Path(__file__).resolve().parent / "data" / "models.sqlite"))

NUTRITION_DOMAIN_MODELS = [
    (
        "FoodyLLM-8B", "local",
        "基于 Llama-3-8B LoRA 微调，食谱营养估算、健康评级与食品实体识别（Matej/FoodyLLM）",
        "", "http://127.0.0.1:11434", "营养领域 · HuggingFace", "available",
        1, "Llama-3-8B LoRA", "营养估算, 健康评级, 食品实体识别", "https://huggingface.co/Matej/FoodyLLM",
    ),
    (
        "FoodSEM-LLM", "local",
        "基于 Llama-3-8B 微调，食品命名实体链接与标准食品本体对齐（arXiv:2509.22125）",
        "", "http://127.0.0.1:11434", "营养领域 · HuggingFace", "available",
        1, "Llama-3-8B LoRA", "食品实体识别, 知识图谱对齐, 标准本体链接", "https://huggingface.co/Matej/FoodSEM-LLM",
    ),
    (
        "KERL-Nutri", "local",
        "融合食物知识图谱与 Phi-3-mini LoRA，个性化食谱推荐与营养分析（ACL 2025）",
        "", "http://127.0.0.1:11434", "营养领域 · ACL 2025", "available",
        1, "Phi-3-mini LoRA", "膳食推荐, 知识图谱对齐, 营养估算", "https://arxiv.org/abs/2505.14629",
    ),
    (
        "Food-R1", "local",
        "华科 HUSTVL 强化学习多任务食品视觉语言模型，热量与营养推理（arXiv:2606.04986）",
        "", "http://127.0.0.1:11434", "营养领域 · HUSTVL", "available",
        1, "Qwen2.5-VL + RL", "营养估算, 多模态食材识别, 热量推理", "https://github.com/hustvl/Food-R1",
    ),
    (
        "food-Qwen2-VL-2B", "local",
        "基于 Qwen2-VL-2B 食品领域后训练的多模态食谱与营养分析模型（AdaptLLM）",
        "", "http://127.0.0.1:11434", "营养领域 · AdaptLLM", "available",
        1, "Qwen2-VL-2B-Instruct", "多模态食材识别, 营养估算, 营养标签预测", "https://huggingface.co/AdaptLLM/food-Qwen2-VL-2B-Instruct",
    ),
    (
        "FoodLMM", "local",
        "复旦/SMU 通用食品多模态助手，支持食材识别、食谱生成与营养估算（IEEE TMM）",
        "", "http://127.0.0.1:11434", "营养领域 · IEEE TMM", "available",
        1, "LLaVA-7B", "多模态食材识别, 食谱生成, 营养估算", "https://github.com/YuehaoYin/FoodLMM",
    ),
    (
        "NutriGen-Llama3-8B", "local",
        "结合 USDA 营养数据库的个性化膳食计划生成模型（arXiv:2502.20601）",
        "", "http://127.0.0.1:11434", "营养领域 · USDA", "available",
        1, "Llama-3-8B", "膳食推荐, 食谱生成, 营养估算", "https://arxiv.org/abs/2502.20601",
    ),
    (
        "FoodSky", "local",
        "中科院计算所中文食品与营养大模型，食谱生成、膳食推荐与营养师问答（arXiv:2406.10261）",
        "", "http://127.0.0.1:11434", "营养领域 · 中科院计算所", "available",
        1, "InternLM2 / 中文食品语料", "食谱生成, 膳食推荐, 营养师问答", "https://arxiv.org/abs/2406.10261",
    ),
]

NUTRITION_META_BY_NAME = {
    row[0]: {
        "is_nutrition_llm": row[7],
        "base_backbone": row[8],
        "nutrition_tasks": row[9],
        "source_ref": row[10],
    }
    for row in NUTRITION_DOMAIN_MODELS
}

LEGACY_PLACEHOLDER_MODELS = (
    "NutriGraph-KG-7B",
    "NutriGraph-QA-8B",
    "NutriGraph-Recipe-7B",
)

DEFAULT_MODELS = [
    # API models (7)
    ("gpt-3.5-turbo", "api", "OpenAI 的 gpt-3.5-turbo 模型", "", "https://api.openai.com/v1", "openai", "available", 0, "", "", ""),
    ("gpt-4-turbo", "api", "OpenAI 的 gpt-4-turbo 通用对话模型", "", "https://api.openai.com/v1", "openai", "available", 0, "", "", ""),
    ("GLM-4-Flash", "api", "智谱 GLM-4-Flash 快速响应模型", "", "https://open.bigmodel.cn/api/paas/v4", "zhipu", "available", 0, "", "", ""),
    ("GLM-4.7-Flash", "api", "智谱 GLM-4.7-Flash 轻量化推理模型", "", "https://open.bigmodel.cn/api/paas/v4", "zhipu", "available", 0, "", "", ""),
    ("deepseek-v3.2", "api", "DeepSeek V3.2 通用问答与食谱生成模型", "", "https://api.deepseek.com/v1", "deepseek", "available", 0, "", "", ""),
    ("gemini-2.5-pro", "api", "Google Gemini 2.5 Pro 复杂分析模型", "", "https://generativelanguage.googleapis.com/v1beta/openai", "google", "available", 0, "", "", ""),
    ("kimi-k2.5", "api", "月之暗面 Kimi K2.5 长文本问答模型", "", "https://api.moonshot.cn/v1", "moonshot", "available", 0, "", "", ""),
    # Nutrition & Food Domain LLMs (8)
    *NUTRITION_DOMAIN_MODELS,
    # General local deployed models (10)
    ("Baichuan2-7B", "local", "百川 2 代 7B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Baichuan2-13B", "local", "百川 2 代 13B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Qwen3-8B", "local", "通义千问 Qwen3-8B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Qwen3-14B", "local", "通义千问 Qwen3-14B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("ChatGLM3-6B", "local", "智谱 ChatGLM3-6B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("GLM-4-9B", "local", "智谱 GLM-4-9B 本地部署模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Llama-3-Chinese-8B-Instruct-v3", "local", "Llama-3 中文指令微调 8B 本地模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Qwen2.5-7B-Instruct", "local", "通义千问 Qwen2.5-7B 指令模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("Qwen2.5-14B-Instruct", "local", "通义千问 Qwen2.5-14B 指令模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
    ("DeepSeek-R1-Distill-Qwen-7B", "local", "DeepSeek-R1 蒸馏 7B 本地推理模型", "", "http://127.0.0.1:11434", "Ollama / 本地部署", "available", 0, "", "", ""),
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _mask_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return api_key[:4] + "..." + api_key[-4:]


def _serialize(row: sqlite3.Row, include_secret: bool = False) -> dict:
    cols = set(row.keys())
    provider = row["provider"] or ""
    is_nutrition = bool(row["is_nutrition_llm"]) if "is_nutrition_llm" in cols else provider.startswith("营养领域")
    if provider.startswith("营养领域"):
        is_nutrition = True
    item = {
        "id": row["id"],
        "name": row["name"],
        "model_type": row["model_type"],
        "description": row["description"],
        "base_url": row["base_url"],
        "provider": provider,
        "status": row["status"],
        "is_nutrition_llm": is_nutrition,
        "base_backbone": row["base_backbone"] if "base_backbone" in cols else "",
        "nutrition_tasks": row["nutrition_tasks"] if "nutrition_tasks" in cols else "",
        "source_ref": row["source_ref"] if "source_ref" in cols else "",
        "has_api_key": bool(row["api_key"]),
        "api_key_masked": _mask_key(row["api_key"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_secret:
        item["api_key"] = row["api_key"]
    return item


def _ensure_nutrition_columns(db: sqlite3.Connection) -> None:
    existing_cols = {row["name"] for row in db.execute("PRAGMA table_info(llm_models)").fetchall()}
    migrations = [
        ("is_nutrition_llm", "INTEGER NOT NULL DEFAULT 0"),
        ("base_backbone", "TEXT NOT NULL DEFAULT ''"),
        ("nutrition_tasks", "TEXT NOT NULL DEFAULT ''"),
        ("source_ref", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            db.execute(f"ALTER TABLE llm_models ADD COLUMN {col_name} {col_def}")


@contextmanager
def connect():
    db_path = Path(os.environ.get("NUTRI_MODEL_DB", str(DB_PATH)))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS llm_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            model_type TEXT NOT NULL CHECK(model_type IN ('api', 'local')),
            description TEXT NOT NULL DEFAULT '',
            api_key TEXT NOT NULL DEFAULT '',
            base_url TEXT NOT NULL DEFAULT '',
            provider TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available', 'disabled')),
            is_nutrition_llm INTEGER NOT NULL DEFAULT 0,
            base_backbone TEXT NOT NULL DEFAULT '',
            nutrition_tasks TEXT NOT NULL DEFAULT '',
            source_ref TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS model_center_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)
    _ensure_nutrition_columns(db)
    seeded = db.execute("SELECT value FROM model_center_meta WHERE key='seeded'").fetchone()
    if not seeded:
        now = _now()
        db.executemany(
            """INSERT OR IGNORE INTO llm_models(
                   name, model_type, description, api_key, base_url, provider, status,
                   is_nutrition_llm, base_backbone, nutrition_tasks, source_ref, created_at, updated_at
               )
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [(*row, now, now) for row in DEFAULT_MODELS],
        )
        db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('seeded', '1')")
        db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('nutrition_domain_v1', '1')")
        db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('nutrition_meta_v2', '1')")
        db.commit()
    else:
        migrated = db.execute("SELECT value FROM model_center_meta WHERE key='nutrition_domain_v1'").fetchone()
        if not migrated:
            now = _now()
            db.executemany("DELETE FROM llm_models WHERE name=?", [(n,) for n in LEGACY_PLACEHOLDER_MODELS])
            db.executemany(
                """INSERT OR IGNORE INTO llm_models(
                       name, model_type, description, api_key, base_url, provider, status,
                       is_nutrition_llm, base_backbone, nutrition_tasks, source_ref, created_at, updated_at
                   )
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [(*row, now, now) for row in NUTRITION_DOMAIN_MODELS],
            )
            db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('nutrition_domain_v1', '1')")
            db.commit()
        meta_v2 = db.execute("SELECT value FROM model_center_meta WHERE key='nutrition_meta_v2'").fetchone()
        if not meta_v2:
            for name, meta in NUTRITION_META_BY_NAME.items():
                db.execute(
                    """UPDATE llm_models
                       SET is_nutrition_llm=1,
                           base_backbone=CASE WHEN base_backbone='' THEN ? ELSE base_backbone END,
                           nutrition_tasks=CASE WHEN nutrition_tasks='' THEN ? ELSE nutrition_tasks END,
                           source_ref=CASE WHEN source_ref='' THEN ? ELSE source_ref END
                       WHERE name=?""",
                    (meta["base_backbone"], meta["nutrition_tasks"], meta["source_ref"], name),
                )
            db.execute("UPDATE llm_models SET is_nutrition_llm=1 WHERE provider LIKE '营养领域%'")
            db.execute("INSERT OR REPLACE INTO model_center_meta(key, value) VALUES('nutrition_meta_v2', '1')")
            db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _validate_payload(payload: dict, partial_secret: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("模型参数必须是 JSON 对象")
    name = payload.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValueError("模型名称须为 1–100 个字符")
    model_type = payload.get("model_type")
    if model_type not in ("api", "local"):
        raise ValueError("模型类型必须为 api 或 local")
    status = payload.get("status", "available")
    if status not in ("available", "disabled"):
        raise ValueError("模型状态必须为 available 或 disabled")
    description = str(payload.get("description") or "").strip()[:500]
    raw_provider = str(payload.get("provider") or "").strip()[:80]
    is_nutrition_llm = bool(payload.get("is_nutrition_llm")) or raw_provider.startswith("营养领域")
    if raw_provider:
        provider = raw_provider
    elif is_nutrition_llm:
        provider = "营养领域 · 本地微调" if model_type == "local" else "营养领域 · API"
    else:
        provider = "openai" if model_type == "api" else "Ollama / 本地部署"
    base_url = str(payload.get("base_url") or ("" if model_type == "api" else "http://127.0.0.1:11434")).strip()[:300]
    if base_url and not base_url.startswith(("https://", "http://")):
        raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
    base_backbone = str(payload.get("base_backbone") or "").strip()[:120]
    nutrition_tasks = str(payload.get("nutrition_tasks") or "").strip()[:240]
    source_ref = str(payload.get("source_ref") or "").strip()[:300]
    if source_ref and "://" in source_ref and not source_ref.startswith(("https://", "http://")):
        raise ValueError("模型来源链接必须以 http:// 或 https:// 开头")
    api_key = payload.get("api_key")
    if api_key is None:
        clean_key = None if partial_secret else ""
    else:
        clean_key = str(api_key).strip()[:300]
    return {
        "name": name.strip(),
        "model_type": model_type,
        "description": description,
        "api_key": clean_key,
        "base_url": base_url.rstrip("/"),
        "provider": provider,
        "status": status,
        "is_nutrition_llm": 1 if is_nutrition_llm else 0,
        "base_backbone": base_backbone,
        "nutrition_tasks": nutrition_tasks,
        "source_ref": source_ref,
    }


def list_models(include_secret: bool = False) -> dict:
    with connect() as db:
        rows = db.execute(
            """SELECT * FROM llm_models
               ORDER BY model_type ASC,
                        CASE WHEN is_nutrition_llm = 1 OR provider LIKE '营养领域%' THEN 0 ELSE 1 END ASC,
                        id ASC"""
        ).fetchall()
    items = [_serialize(row, include_secret=include_secret) for row in rows]
    nutrition_models = [item for item in items if item["is_nutrition_llm"]]
    api_models = [item for item in items if item["model_type"] == "api"]
    local_models = [item for item in items if item["model_type"] == "local"]
    return {
        "nutrition_models": nutrition_models,
        "api_models": api_models,
        "local_models": local_models,
        "items": items,
        "summary": {
            "total": len(items),
            "api_count": len(api_models),
            "local_count": len(local_models),
            "nutrition_domain_count": len(nutrition_models),
            "available_count": sum(1 for item in items if item["status"] == "available"),
        },
    }


def get_model(model_id: int, include_secret: bool = False) -> dict | None:
    try:
        mid = int(model_id)
    except (TypeError, ValueError):
        return None
    with connect() as db:
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
    return _serialize(row, include_secret=include_secret) if row else None


def create_model(payload: dict) -> dict:
    data = _validate_payload(payload, partial_secret=False)
    now = _now()
    with connect() as db:
        if db.execute("SELECT 1 FROM llm_models WHERE name=?", (data["name"],)).fetchone():
            raise ValueError(f"模型名称“{data['name']}”已存在")
        cursor = db.execute(
            """INSERT INTO llm_models(
                   name, model_type, description, api_key, base_url, provider, status,
                   is_nutrition_llm, base_backbone, nutrition_tasks, source_ref, created_at, updated_at
               )
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data["name"], data["model_type"], data["description"], data["api_key"] or "",
                data["base_url"], data["provider"], data["status"],
                data["is_nutrition_llm"], data["base_backbone"], data["nutrition_tasks"], data["source_ref"],
                now, now,
            ),
        )
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _serialize(row)


def update_model(model_id: int, payload: dict) -> dict:
    try:
        mid = int(model_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("模型编号无效") from exc
    data = _validate_payload(payload, partial_secret=True)
    now = _now()
    with connect() as db:
        existing = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
        if not existing:
            raise ValueError("模型不存在")
        if db.execute("SELECT 1 FROM llm_models WHERE name=? AND id<>?", (data["name"], mid)).fetchone():
            raise ValueError(f"模型名称“{data['name']}”已被占用")
        api_key = existing["api_key"] if data["api_key"] in (None, "") and payload.get("keep_existing_key", True) else (data["api_key"] or "")
        db.execute(
            """UPDATE llm_models
               SET name=?, model_type=?, description=?, api_key=?, base_url=?, provider=?, status=?,
                   is_nutrition_llm=?, base_backbone=?, nutrition_tasks=?, source_ref=?, updated_at=?
               WHERE id=?""",
            (
                data["name"], data["model_type"], data["description"], api_key,
                data["base_url"], data["provider"], data["status"],
                data["is_nutrition_llm"], data["base_backbone"], data["nutrition_tasks"], data["source_ref"],
                now, mid,
            ),
        )
        row = db.execute("SELECT * FROM llm_models WHERE id=?", (mid,)).fetchone()
    return _serialize(row)


def delete_model(model_id: int) -> dict:
    try:
        mid = int(model_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("模型编号无效") from exc
    with connect() as db:
        existing = db.execute("SELECT 1 FROM llm_models WHERE id=?", (mid,)).fetchone()
        if not existing:
            raise ValueError("模型不存在")
        db.execute("DELETE FROM llm_models WHERE id=?", (mid,))
    return list_models()
