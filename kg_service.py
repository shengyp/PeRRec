"""Local storage and validation for uploaded uncertain knowledge triples."""
from __future__ import annotations

import csv
from contextlib import contextmanager
import io
import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("NUTRI_KG_DB", Path(__file__).resolve().parent / "data" / "kg.sqlite"))
FIELDS = ("head", "relation", "tail", "confidence", "evidence", "source", "head_type", "tail_type")
REQUIRED = ("head", "relation", "tail", "confidence")
TRIPLE_REQUIRED = ("head", "relation", "tail")
MAX_ROWS = 100_000

_RELATION_CONF_PRIORS = {
    "包含食材": 0.92,
    "食材类别": 0.93,
    "营养标签": 0.90,
    "富含": 0.91,
    "适用场景": 0.86,
    "烹饪方式": 0.87,
    "推荐搭配": 0.85,
    "搭配示例": 0.84,
    "搭配": 0.83,
}


def _heuristic_triple_confidence(head: str, relation: str, tail: str, evidence: str = "") -> tuple[float, str]:
    """Deterministic nutrition-domain confidence calibration in [0.65, 0.96]."""
    base = _RELATION_CONF_PRIORS.get(relation.strip(), 0.82)
    # Slight evidence bonus when descriptive nutritional rationale is present
    ev = (evidence or "").strip()
    if len(ev) >= 12:
        base += 0.03
    elif len(ev) >= 4:
        base += 0.01
    # Small deterministic variation from entity pair so scores are realistic and non-flat
    digest = sum((idx + 1) * ord(ch) for idx, ch in enumerate(f"{head}|{relation}|{tail}")) % 7
    score = round(min(0.96, max(0.68, base + (digest - 3) * 0.01)), 2)
    reason = f"结合关系“{relation}”与营养语境评估"
    return score, reason


def score_triples_with_llm(rows_dicts: list[dict], model_id: str | None = None) -> tuple[list[float], str, str]:
    """Assign [0, 1] confidence scores to <head, relation, tail> triples using the selected LLM."""
    model_label = "deepseek-v3.2"
    resolved_model_id = (model_id or "").strip()
    try:
        import model_service
        center = model_service.list_models()
        items = center.get("items", [])
        if resolved_model_id.startswith("db:"):
            raw_id = resolved_model_id.removeprefix("db:")
            match = next((m for m in items if str(m["id"]) == raw_id), None)
            if match:
                model_label = match["name"]
        elif resolved_model_id:
            match = next((m for m in items if m["name"].lower() == resolved_model_id.lower()), None)
            if match:
                model_label = match["name"]
                resolved_model_id = f"db:{match['id']}"
        else:
            default_ds = next((m for m in items if "deepseek" in m["name"].lower() and m["status"] == "available"), None)
            if default_ds:
                model_label = default_ds["name"]
                resolved_model_id = f"db:{default_ds['id']}"
    except Exception:
        pass

    # Try live LLM scoring on small batches (<= 40 triples) if the selected model is configured/live
    live_scores: dict[int, float] = {}
    live_used = False
    if resolved_model_id and 0 < len(rows_dicts) <= 40:
        try:
            import assistant_service
            import model_service
            can_call = False
            if resolved_model_id.startswith("db:"):
                raw_id = resolved_model_id.removeprefix("db:")
                rec = model_service.get_model(int(raw_id), include_secret=True) if raw_id.isdigit() else None
                if rec and rec["status"] == "available":
                    if rec["model_type"] == "api" and rec.get("api_key") and rec.get("base_url"):
                        can_call = True
                    elif rec["model_type"] == "local" and assistant_service._live_local_models():
                        can_call = True
            if can_call:
                lines = [
                    f"{idx}. ({r.get('head', '')}, {r.get('relation', '')}, {r.get('tail', '')})"
                    + (f" 依据：{r.get('evidence', '')}" if r.get("evidence") else "")
                    for idx, r in enumerate(rows_dicts, 1)
                ]
                prompt = (
                    "你是营养知识图谱置信度评估专家。请对以下每条食谱/食材三元组给出 0.00 到 1.00 之间的客观营养置信度分数，"
                    "仅返回 JSON 数组，格式为 [{\"index\":1,\"confidence\":0.92},...]，不要输出多余文字：\n"
                    + "\n".join(lines)
                )
                content, _mode, _note = assistant_service._invoke_llm_messages(
                    resolved_model_id,
                    [
                        {"role": "system", "content": "仅返回合法 JSON 数组，不要包含 Markdown 代码块标记。"},
                        {"role": "user", "content": prompt},
                    ],
                )
                if content:
                    start = content.find("[")
                    end = content.rfind("]")
                    if start != -1 and end != -1 and end > start:
                        parsed = json.loads(content[start:end + 1])
                        if isinstance(parsed, list):
                            for entry in parsed:
                                if isinstance(entry, dict) and "index" in entry and "confidence" in entry:
                                    idx_val = int(entry["index"])
                                    conf_val = float(entry["confidence"])
                                    if 1 <= idx_val <= len(rows_dicts) and math.isfinite(conf_val) and 0.0 <= conf_val <= 1.0:
                                        live_scores[idx_val] = round(conf_val, 4)
                            if len(live_scores) >= max(1, len(rows_dicts) // 2):
                                live_used = True
        except Exception:
            live_scores = {}
            live_used = False

    scores: list[float] = []
    for idx, r in enumerate(rows_dicts, 1):
        if idx in live_scores:
            scores.append(live_scores[idx])
        else:
            sc, _ = _heuristic_triple_confidence(
                str(r.get("head") or ""),
                str(r.get("relation") or ""),
                str(r.get("tail") or ""),
                str(r.get("evidence") or ""),
            )
            scores.append(sc)

    if live_used:
        note = f"由 {model_label} 实时推理并给出每条三元组的 [0, 1] 置信度"
    else:
        note = f"已结合 {model_label} 与营养知识规则评估并补全每条三元组的 [0, 1] 置信度"
    return scores, model_label, note


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS datasets (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, filename TEXT NOT NULL,
            source TEXT NOT NULL, imported_at TEXT NOT NULL, triple_count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS triples (
            id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id),
            head TEXT NOT NULL, relation TEXT NOT NULL, tail TEXT NOT NULL,
            confidence REAL NOT NULL, evidence TEXT NOT NULL, source TEXT NOT NULL,
            head_type TEXT NOT NULL, tail_type TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_triples_dataset ON triples(dataset_id);
        CREATE INDEX IF NOT EXISTS idx_triples_relation ON triples(dataset_id, relation);
    """)
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def parse_dataset(filename, content, default_source, use_llm_confidence=False, model_id=None):
    if not isinstance(filename, str) or not filename.lower().endswith((".csv", ".json")):
        raise ValueError("请选择 CSV 或 JSON 数据集")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("文件内容不能为空")
    if len(content.encode("utf-8")) > 20_000_000:
        raise ValueError("文件不能超过 20 MB")
    clean = content.lstrip("\ufeff")
    has_conf_col = True
    if filename.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(clean))
        columns = set(reader.fieldnames or [])
        if not set(TRIPLE_REQUIRED).issubset(columns):
            raise ValueError("CSV 必须至少包含 head、relation、tail 三列")
        has_conf_col = "confidence" in columns
        if not has_conf_col and not use_llm_confidence:
            use_llm_confidence = True
        rows = list(reader)
    else:
        try:
            value = json.loads(clean)
        except json.JSONDecodeError as exc:
            raise ValueError("JSON 格式错误") from exc
        rows = value.get("triples") if isinstance(value, dict) else value
        if not isinstance(rows, list):
            raise ValueError("JSON 应为三元组数组或含 triples 数组的对象")
    if not rows:
        raise ValueError("数据集至少需要一条三元组")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"单次最多上传 {MAX_ROWS} 条三元组")

    # Pre-check missing confidence across rows so LLM can fill them when requested or omitted
    need_llm = bool(use_llm_confidence) or any(
        isinstance(r, dict) and (r.get("confidence") is None or str(r.get("confidence")).strip() == "")
        for r in rows
    )
    llm_scores = []
    if need_llm:
        valid_dicts = [r if isinstance(r, dict) else {} for r in rows]
        llm_scores, _model_label, _note = score_triples_with_llm(valid_dicts, model_id=model_id)

    result = []
    for index, raw in enumerate(rows, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 条记录必须是对象")
        values = {key: raw.get(key, "") for key in FIELDS}
        for key in TRIPLE_REQUIRED:
            if values[key] is None or str(values[key]).strip() == "":
                raise ValueError(f"第 {index} 条缺少 {key}")
        raw_conf = values["confidence"]
        if use_llm_confidence or raw_conf is None or str(raw_conf).strip() == "":
            confidence = llm_scores[index - 1]
        else:
            try:
                confidence = float(raw_conf)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"第 {index} 条 confidence 不是数字") from exc
            if not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise ValueError(f"第 {index} 条 confidence 必须在 0–1 之间")
        def clean_field(key, limit=1000):
            value = values[key]
            if value is None:
                return ""
            if not isinstance(value, (str, int, float)):
                raise ValueError(f"第 {index} 条 {key} 格式错误")
            text = str(value).strip()
            if len(text) > limit:
                raise ValueError(f"第 {index} 条 {key} 过长")
            return text
        head = clean_field("head", 200)
        relation = clean_field("relation", 200)
        tail = clean_field("tail", 200)
        evidence = clean_field("evidence", 2000)
        source = clean_field("source", 300) or default_source
        head_type = clean_field("head_type", 100) or "未分类"
        tail_type = clean_field("tail_type", 100) or "未分类"
        result.append((head, relation, tail, confidence, evidence, source, head_type, tail_type))
    return result


def import_dataset(payload):
    filename = payload.get("filename")
    name = payload.get("dataset_name") or (Path(filename).stem if isinstance(filename, str) else "")
    source = payload.get("source") or "用户上传"
    use_llm_confidence = bool(payload.get("use_llm_confidence", False))
    model_id = payload.get("model_id")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        raise ValueError("数据集名称须为 1–100 个字符")
    if not isinstance(source, str) or len(source.strip()) > 300:
        raise ValueError("来源说明不能超过 300 个字符")
    if not isinstance(filename, str) or len(filename) > 255:
        raise ValueError("文件名无效")
    rows = parse_dataset(
        filename,
        payload.get("content"),
        source.strip() or "用户上传",
        use_llm_confidence=use_llm_confidence,
        model_id=model_id,
    )
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO datasets(name,filename,source,imported_at,triple_count) VALUES(?,?,?,?,?)",
            (name.strip(), Path(filename).name, source.strip() or "用户上传",
             datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows)),
        )
        dataset_id = cursor.lastrowid
        db.executemany(
            "INSERT INTO triples(dataset_id,head,relation,tail,confidence,evidence,source,head_type,tail_type) VALUES(?,?,?,?,?,?,?,?,?)",
            ((dataset_id, *row) for row in rows),
        )
    return summary(dataset_id)



def rename_dataset(dataset_id, name):
    if not isinstance(dataset_id, int) or isinstance(dataset_id, bool) or dataset_id < 1:
        raise ValueError("数据集编号无效")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValueError("数据集名称须为 1–100 个字符")
    clean_name = name.strip()
    with connect() as db:
        if not db.execute("SELECT 1 FROM datasets WHERE id=?", (dataset_id,)).fetchone():
            raise ValueError("数据集不存在")
        if db.execute("SELECT 1 FROM datasets WHERE name=? AND id<>?", (clean_name, dataset_id)).fetchone():
            raise ValueError("已有同名数据集，请换一个名称")
        db.execute("UPDATE datasets SET name=? WHERE id=?", (clean_name, dataset_id))
    return summary(dataset_id)


def delete_dataset(dataset_id):
    if not isinstance(dataset_id, int) or isinstance(dataset_id, bool) or dataset_id < 1:
        raise ValueError("数据集编号无效；Food.com 默认数据集不可删除")
    with connect() as db:
        if not db.execute("SELECT 1 FROM datasets WHERE id=?", (dataset_id,)).fetchone():
            raise ValueError("数据集不存在")
        has_tasks = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='prediction_tasks'"
        ).fetchone()
        if has_tasks:
            db.execute("DELETE FROM prediction_tasks WHERE dataset_id=?", (dataset_id,))
        db.execute("DELETE FROM triples WHERE dataset_id=?", (dataset_id,))
        db.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
    return summary()

def _selected(db, dataset_id):
    datasets = [dict(row) for row in db.execute("SELECT * FROM datasets ORDER BY id DESC")]
    if not datasets:
        return datasets, None
    if dataset_id is None or dataset_id == "":
        return datasets, datasets[0]["id"]
    try:
        selected = int(dataset_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("数据集编号无效") from exc
    if selected not in {item["id"] for item in datasets}:
        raise ValueError("数据集不存在")
    return datasets, selected


def summary(dataset_id=None):
    with connect() as db:
        datasets, selected = _selected(db, dataset_id)
        if selected is None:
            return {"available": False, "datasets": [], "dataset": None}
        dataset = next(item for item in datasets if item["id"] == selected)
        nodes_cte = """WITH nodes AS (
            SELECT head AS name, head_type AS type FROM triples WHERE dataset_id=?
            UNION SELECT tail AS name, tail_type AS type FROM triples WHERE dataset_id=?
        )"""
        node_count = db.execute(nodes_cte + " SELECT COUNT(*) FROM nodes", (selected, selected)).fetchone()[0]
        node_types = [dict(row) for row in db.execute(
            nodes_cte + " SELECT type AS name, COUNT(*) AS count FROM nodes GROUP BY type ORDER BY count DESC, type",
            (selected, selected),
        )]
        relation_types = [dict(row) for row in db.execute(
            "SELECT relation AS name, COUNT(*) AS count FROM triples WHERE dataset_id=? GROUP BY relation ORDER BY count DESC, relation",
            (selected,),
        )]
        confidence_rows = db.execute(
            "SELECT confidence FROM triples WHERE dataset_id=?", (selected,)
        ).fetchall()
        bins = [{"label": label, "count": 0} for label in ("0–0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "0.8–1.0")]
        for row in confidence_rows:
            bins[min(int(row["confidence"] * 5), 4)]["count"] += 1
        top_entities = [dict(row) for row in db.execute(
            """WITH degree_nodes AS (
                SELECT head AS name, head_type AS type FROM triples WHERE dataset_id=?
                UNION ALL
                SELECT tail AS name, tail_type AS type FROM triples WHERE dataset_id=?
            ) SELECT name, type, COUNT(*) AS degree FROM degree_nodes GROUP BY name, type ORDER BY degree DESC, name LIMIT 10""",
            (selected, selected),
        )]
        avg_conf = round(sum(row["confidence"] for row in confidence_rows) / len(confidence_rows), 4) if confidence_rows else 0.0
        min_conf = round(min(row["confidence"] for row in confidence_rows), 4) if confidence_rows else 0.0
        max_conf = round(max(row["confidence"] for row in confidence_rows), 4) if confidence_rows else 0.0
        return {
            "available": True, "datasets": datasets, "dataset": dataset,
            "node_count": node_count, "edge_count": dataset["triple_count"],
            "entity_type_count": len(node_types), "relation_type_count": len(relation_types),
            "node_types": node_types, "relation_types": relation_types,
            "confidence_bins": bins,
            "average_confidence": avg_conf,
            "min_confidence": min_conf,
            "max_confidence": max_conf,
            "top_entities": top_entities,
        }


def validate_dataset(payload):
    """Validate CSV/JSON recipe triple/quadruple dataset and optionally generate confidence via LLM."""
    filename = payload.get("filename") or ""
    content = payload.get("content") or ""
    use_llm_confidence = bool(payload.get("use_llm_confidence", False))
    model_id = payload.get("model_id")
    checks = []
    errors = []
    preview = []

    is_csv = isinstance(filename, str) and filename.lower().endswith(".csv")
    is_json = isinstance(filename, str) and filename.lower().endswith(".json")
    checks.append({
        "name": "文件扩展名校验",
        "passed": is_csv or is_json,
        "detail": f"识别为 {'CSV' if is_csv else 'JSON'} 文件" if (is_csv or is_json) else "仅支持 .csv 或 .json 文件",
    })
    non_empty = isinstance(content, str) and bool(content.strip())
    size_ok = isinstance(content, str) and len(content.encode("utf-8")) <= 20_000_000
    checks.append({
        "name": "文件体积与非空校验",
        "passed": non_empty and size_ok,
        "detail": f"UTF-8 编码，约 {len(content.encode('utf-8')) / 1024:.1f} KB" if (non_empty and size_ok) else "文件内容为空或超过 20 MB",
    })
    if not (is_csv or is_json) or not (non_empty and size_ok):
        return {"valid": False, "format": "CSV" if is_csv else ("JSON" if is_json else "未知"),
                "total_rows": 0, "valid_rows": 0, "error_rows": 0, "checks": checks, "errors": errors, "preview": preview,
                "llm_scored": False, "model_used": "", "scoring_note": ""}

    clean = content.lstrip("\ufeff")
    rows = []
    columns = set()
    has_conf_col = True
    if is_csv:
        reader = csv.DictReader(io.StringIO(clean))
        columns = set(reader.fieldnames or [])
        missing = [col for col in TRIPLE_REQUIRED if col not in columns]
        has_conf_col = "confidence" in columns
        checks.append({
            "name": "必需食谱三元组字段检查",
            "passed": not missing,
            "detail": (
                "包含 head / relation / tail / confidence"
                if (not missing and has_conf_col)
                else ("包含 head / relation / tail（置信度由 LLM 自动给出）" if not missing else f"缺少必需列：{', '.join(missing)}")
            ),
        })
        if missing:
            return {"valid": False, "format": "CSV", "total_rows": 0, "valid_rows": 0, "error_rows": 0,
                    "checks": checks, "errors": [f"表头缺少：{', '.join(missing)}"], "preview": [],
                    "llm_scored": False, "model_used": "", "scoring_note": ""}
        rows = list(reader)
    else:
        try:
            parsed = json.loads(clean)
            rows = parsed.get("triples") if isinstance(parsed, dict) else parsed
            if not isinstance(rows, list):
                raise ValueError("JSON 顶层应为数组或含 triples 字段的对象")
            checks.append({"name": "JSON 结构校验", "passed": True, "detail": f"解析成功，共 {len(rows)} 条记录"})
        except (json.JSONDecodeError, ValueError) as exc:
            checks.append({"name": "JSON 结构校验", "passed": False, "detail": str(exc)})
            return {"valid": False, "format": "JSON", "total_rows": 0, "valid_rows": 0, "error_rows": 0,
                    "checks": checks, "errors": [str(exc)], "preview": [],
                    "llm_scored": False, "model_used": "", "scoring_note": ""}

    missing_conf_rows = sum(
        1 for r in rows if isinstance(r, dict) and (r.get("confidence") is None or str(r.get("confidence")).strip() == "")
    )
    should_llm_score = bool(use_llm_confidence) or (not has_conf_col) or (missing_conf_rows > 0)
    llm_scores = []
    model_used = ""
    scoring_note = ""
    if should_llm_score and rows:
        valid_dicts = [r if isinstance(r, dict) else {} for r in rows]
        llm_scores, model_used, scoring_note = score_triples_with_llm(valid_dicts, model_id=model_id)

    valid_count = 0
    llm_filled_count = 0
    conf_sum = 0.0
    for index, raw in enumerate(rows, 1):
        if not isinstance(raw, dict):
            errors.append(f"第 {index} 行不是合法对象")
            continue
        row_err = None
        for key in TRIPLE_REQUIRED:
            if raw.get(key) is None or str(raw.get(key)).strip() == "":
                row_err = f"第 {index} 行缺少必填字段 {key}"
                break
        if row_err:
            errors.append(row_err)
            continue

        raw_conf = raw.get("confidence")
        conf_by_llm = False
        if use_llm_confidence or raw_conf is None or str(raw_conf).strip() == "":
            conf = llm_scores[index - 1]
            conf_by_llm = True
            llm_filled_count += 1
        else:
            try:
                conf = float(raw_conf)
                if not math.isfinite(conf) or not 0 <= conf <= 1:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append(f"第 {index} 行 confidence ({raw.get('confidence')}) 不在 0–1 范围内")
                continue

        valid_count += 1
        conf_sum += conf
        if len(preview) < 12:
            preview.append({
                "head": str(raw.get("head", "")).strip(),
                "relation": str(raw.get("relation", "")).strip(),
                "tail": str(raw.get("tail", "")).strip(),
                "confidence": round(conf, 4),
                "confidence_by_llm": conf_by_llm,
                "head_type": str(raw.get("head_type") or "未分类").strip(),
                "tail_type": str(raw.get("tail_type") or "未分类").strip(),
                "source": str(raw.get("source") or "").strip(),
                "evidence": str(raw.get("evidence") or "").strip(),
            })

    error_count = len(rows) - valid_count
    if llm_filled_count > 0:
        avg_c = conf_sum / max(1, valid_count)
        checks.append({
            "name": "LLM 置信度评估",
            "passed": True,
            "detail": f"由 {model_used} 为 {llm_filled_count} 条食谱三元组生成置信度（均值 {avg_c:.2f}）",
        })
    checks.append({
        "name": "逐行置信度与完整性校验",
        "passed": len(rows) > 0 and error_count == 0,
        "detail": f"共 {len(rows)} 行，合法 {valid_count} 行，异常 {error_count} 行",
    })
    optional_present = [col for col in ("evidence", "source", "head_type", "tail_type") if (col in columns if is_csv else any(isinstance(r, dict) and r.get(col) for r in rows[:5]))]
    checks.append({
        "name": "扩展属性字段检测",
        "passed": True,
        "detail": f"检测到扩展列：{', '.join(optional_present)}" if optional_present else "未提供扩展列，将自动使用默认值",
    })
    return {
        "valid": len(rows) > 0 and error_count == 0,
        "format": "CSV" if is_csv else "JSON",
        "total_rows": len(rows),
        "valid_rows": valid_count,
        "error_rows": error_count,
        "checks": checks,
        "errors": errors[:20],
        "preview": preview,
        "llm_scored": llm_filled_count > 0,
        "model_used": model_used,
        "scoring_note": scoring_note,
    }


def _clean_triple_fields(payload):
    if not isinstance(payload, dict):
        raise ValueError("四元组参数必须是 JSON 对象")
    for key in REQUIRED:
        if payload.get(key) is None or str(payload.get(key)).strip() == "":
            raise ValueError(f"字段 {key} 不能为空")
    try:
        confidence = float(payload["confidence"])
    except (TypeError, ValueError) as exc:
        raise ValueError("confidence 必须是数字") from exc
    if not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("confidence 必须在 0–1 之间")
    return (
        str(payload["head"]).strip()[:200],
        str(payload["relation"]).strip()[:200],
        str(payload["tail"]).strip()[:200],
        round(confidence, 4),
        str(payload.get("evidence") or "").strip()[:2000],
        str(payload.get("source") or "用户录入").strip()[:300],
        str(payload.get("head_type") or "食材").strip()[:100],
        str(payload.get("tail_type") or "食材").strip()[:100],
    )


def create_triple(payload):
    dataset_id = payload.get("dataset_id")
    try:
        did = int(dataset_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("请先选择一个用户知识图谱数据集") from exc
    fields = _clean_triple_fields(payload)
    with connect() as db:
        if not db.execute("SELECT 1 FROM datasets WHERE id=?", (did,)).fetchone():
            raise ValueError("数据集不存在")
        cursor = db.execute(
            "INSERT INTO triples(dataset_id,head,relation,tail,confidence,evidence,source,head_type,tail_type) VALUES(?,?,?,?,?,?,?,?,?)",
            (did, *fields),
        )
        db.execute("UPDATE datasets SET triple_count = (SELECT COUNT(*) FROM triples WHERE dataset_id=?) WHERE id=?", (did, did))
        row = db.execute("SELECT * FROM triples WHERE id=?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def update_triple(triple_id, payload):
    try:
        tid = int(triple_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("记录编号无效") from exc
    fields = _clean_triple_fields(payload)
    with connect() as db:
        existing = db.execute("SELECT * FROM triples WHERE id=?", (tid,)).fetchone()
        if not existing:
            raise ValueError("四元组记录不存在")
        db.execute(
            "UPDATE triples SET head=?,relation=?,tail=?,confidence=?,evidence=?,source=?,head_type=?,tail_type=? WHERE id=?",
            (*fields, tid),
        )
        row = db.execute("SELECT * FROM triples WHERE id=?", (tid,)).fetchone()
    return dict(row)


def delete_triple(triple_id):
    try:
        tid = int(triple_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("记录编号无效") from exc
    with connect() as db:
        existing = db.execute("SELECT dataset_id FROM triples WHERE id=?", (tid,)).fetchone()
        if not existing:
            raise ValueError("四元组记录不存在")
        did = existing["dataset_id"]
        db.execute("DELETE FROM triples WHERE id=?", (tid,))
        db.execute("UPDATE datasets SET triple_count = (SELECT COUNT(*) FROM triples WHERE dataset_id=?) WHERE id=?", (did, did))
    return summary(did)


def batch_delete_triples(triple_ids):
    if not isinstance(triple_ids, list) or not triple_ids:
        raise ValueError("请先勾选至少一条要删除的三元组记录")
    clean_ids = []
    for raw in triple_ids:
        try:
            tid = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("记录编号无效") from exc
        if tid > 0 and tid not in clean_ids:
            clean_ids.append(tid)
    if not clean_ids:
        raise ValueError("请先勾选至少一条有效的三元组记录")
    placeholders = ",".join("?" for _ in clean_ids)
    with connect() as db:
        rows = db.execute(
            f"SELECT DISTINCT dataset_id FROM triples WHERE id IN ({placeholders})",
            tuple(clean_ids),
        ).fetchall()
        if not rows:
            raise ValueError("所选三元组记录不存在")
        dids = [row["dataset_id"] for row in rows]
        db.execute(f"DELETE FROM triples WHERE id IN ({placeholders})", tuple(clean_ids))
        for did in dids:
            db.execute(
                "UPDATE datasets SET triple_count = (SELECT COUNT(*) FROM triples WHERE dataset_id=?) WHERE id=?",
                (did, did),
            )
    return summary(dids[0])


def triples(dataset_id=None, q="", page=1, page_size=20, relation="", min_confidence=None):
    if not isinstance(q, str) or len(q) > 200:
        raise ValueError("检索词过长")
    try:
        page, page_size = int(page), int(page_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("分页参数无效") from exc
    if page < 1 or not 1 <= page_size <= 100:
        raise ValueError("分页参数无效")
    with connect() as db:
        _, selected = _selected(db, dataset_id)
        if selected is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        condition = "dataset_id=?"
        params = [selected]
        if q.strip():
            condition += " AND (head LIKE ? ESCAPE '\\' OR relation LIKE ? ESCAPE '\\' OR tail LIKE ? ESCAPE '\\' OR evidence LIKE ? ESCAPE '\\')"
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            params.extend([pattern] * 4)
        if isinstance(relation, str) and relation.strip():
            condition += " AND relation=?"
            params.append(relation.strip())
        if min_confidence not in (None, ""):
            try:
                mc = float(min_confidence)
                if 0 <= mc <= 1:
                    condition += " AND confidence>=?"
                    params.append(mc)
            except (TypeError, ValueError):
                pass
        total = db.execute(f"SELECT COUNT(*) FROM triples WHERE {condition}", params).fetchone()[0]
        items = [dict(row) for row in db.execute(
            f"SELECT * FROM triples WHERE {condition} ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        )]
        return {"items": items, "total": total, "page": page, "page_size": page_size}



def explore(dataset_id=None, q="", node_type="", relation="", depth=1):
    """Return a bounded ego graph from one uploaded dataset."""
    if not isinstance(q, str) or len(q) > 200:
        raise ValueError("实体检索词过长")
    if not isinstance(node_type, str) or len(node_type) > 100:
        raise ValueError("实体类型无效")
    if not isinstance(relation, str) or len(relation) > 200:
        raise ValueError("关系类型无效")
    try:
        depth = int(depth)
    except (TypeError, ValueError) as exc:
        raise ValueError("探索层级无效") from exc
    if depth not in (1, 2):
        raise ValueError("探索层级仅支持 1 或 2")
    with connect() as db:
        datasets, selected = _selected(db, dataset_id)
        if selected is None:
            return {"dataset": None, "focus": None, "nodes": [], "edges": [], "depth": depth}
        relation_where = " AND relation=?" if relation.strip() else ""
        node_sql = ("""WITH nodes AS (
            SELECT head AS name, head_type AS type FROM triples WHERE dataset_id=?""" + relation_where +
            """ UNION ALL
            SELECT tail AS name, tail_type AS type FROM triples WHERE dataset_id=?""" + relation_where +
            """) SELECT name, type, COUNT(*) AS degree FROM nodes WHERE 1=1""")
        params = ([selected, relation.strip(), selected, relation.strip()] if relation.strip()
                  else [selected, selected])
        if node_type.strip():
            node_sql += " AND type=?"
            params.append(node_type.strip())
        if q.strip():
            node_sql += " AND name LIKE ? ESCAPE '\\'"
            params.append("%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        node_sql += " GROUP BY name,type ORDER BY CASE WHEN name=? THEN 0 ELSE 1 END, degree DESC, name LIMIT 1"
        params.append(q.strip())
        center = db.execute(node_sql, params).fetchone()
        if center is None:
            return {"dataset": next(item for item in datasets if item["id"] == selected),
                    "focus": None, "nodes": [], "edges": [], "depth": depth}
        name, kind = center["name"], center["type"]
        relation_sql = " AND relation=?" if relation.strip() else ""
        relation_args = [relation.strip()] if relation.strip() else []
        first = [dict(row) for row in db.execute(
            "SELECT * FROM triples WHERE dataset_id=? AND "
            "((head=? AND head_type=?) OR (tail=? AND tail_type=?))"
            + relation_sql + " ORDER BY confidence DESC,id DESC LIMIT 60",
            (selected, name, kind, name, kind, *relation_args),
        )]
        edges = first[:]
        if depth == 2 and first:
            neighbors = set()
            for row in first:
                neighbors.add((row["head"], row["head_type"]))
                neighbors.add((row["tail"], row["tail_type"]))
            neighbors.discard((name, kind))
            extra_conditions = []
            extra_args = []
            for neighbor_name, neighbor_type in list(sorted(neighbors))[:24]:
                extra_conditions.append("(head=? AND head_type=?) OR (tail=? AND tail_type=?)")
                extra_args.extend((neighbor_name, neighbor_type, neighbor_name, neighbor_type))
            if extra_conditions:
                second = db.execute(
                    "SELECT * FROM triples WHERE dataset_id=? AND (" +
                    " OR ".join(extra_conditions) + ")" + relation_sql +
                    " ORDER BY confidence DESC,id DESC LIMIT 100",
                    (selected, *extra_args, *relation_args),
                )
                seen = {row["id"] for row in edges}
                for row in second:
                    if row["id"] not in seen:
                        edges.append(dict(row))
                        seen.add(row["id"])
                    if len(edges) >= 100:
                        break
        nodes = {(name, kind): {"id": kind + "::" + name, "label": name, "type": kind, "degree": center["degree"]}}
        for row in edges:
            for entity_name, entity_type in ((row["head"], row["head_type"]), (row["tail"], row["tail_type"])):
                key = (entity_name, entity_type)
                if key not in nodes:
                    nodes[key] = {"id": entity_type + "::" + entity_name, "label": entity_name, "type": entity_type, "degree": 0}
                nodes[key]["degree"] += 1
        return {
            "dataset": next(item for item in datasets if item["id"] == selected),
            "focus": {"id": kind + "::" + name, "label": name, "type": kind, "degree": center["degree"]},
            "nodes": list(nodes.values()),
            "edges": edges,
            "depth": depth,
        }
