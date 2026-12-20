"""Evidence-backed, deterministic link candidate tasks for uploaded knowledge graphs."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

import kg_service

METHOD = "共享邻居相似度与已观察关系置信度排序"


def _tables(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS prediction_tasks (
            id INTEGER PRIMARY KEY,
            dataset_id INTEGER NOT NULL REFERENCES datasets(id),
            name TEXT NOT NULL,
            target_name TEXT NOT NULL,
            target_type TEXT NOT NULL,
            relation TEXT NOT NULL,
            method TEXT NOT NULL,
            created_at TEXT NOT NULL,
            candidate_count INTEGER NOT NULL,
            result_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_prediction_tasks_dataset ON prediction_tasks(dataset_id, id);
    """)


def entities(dataset_id=None, q="", relation="", limit=30):
    if not isinstance(q, str) or len(q) > 200:
        raise ValueError("检索词过长")
    if not isinstance(relation, str) or len(relation) > 200:
        raise ValueError("关系类型无效")
    with kg_service.connect() as db:
        _, selected = kg_service._selected(db, dataset_id)
        if selected is None:
            return []
        rel_cond = " AND relation=?" if relation.strip() else ""
        sql = f"""WITH ent AS (
            SELECT head AS name, head_type AS type FROM triples WHERE dataset_id=?{rel_cond}
            UNION ALL
            SELECT tail AS name, tail_type AS type FROM triples WHERE dataset_id=?{rel_cond}
        ) SELECT name, type, COUNT(*) AS degree FROM ent WHERE 1=1"""
        params = [selected, relation.strip(), selected, relation.strip()] if relation.strip() else [selected, selected]
        if q.strip():
            sql += " AND name LIKE ? ESCAPE '\\'"
            params.append("%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        sql += " GROUP BY name,type ORDER BY degree DESC,name LIMIT ?"
        params.append(limit)
        return [dict(row) for row in db.execute(sql, params)]


def _compatible_types(target_type: str) -> tuple[str, ...]:
    if target_type in ("食材", "长尾食材"):
        return ("食材", "长尾食材")
    return (target_type,)


def _predict_pairing_two_hop(db, dataset_id, target_name, target_type, relation, max_candidates):
    """Fallback for symmetric pairing relations when an entity lacks non-pairing attributes."""
    all_pairs = [dict(row) for row in db.execute(
        """SELECT id,head,head_type,relation,tail,tail_type,confidence,evidence,source
           FROM triples WHERE dataset_id=? AND relation=?
           ORDER BY confidence DESC,id DESC LIMIT 4000""",
        (dataset_id, relation),
    )]
    adj: dict[tuple[str, str], dict[tuple[str, str], dict]] = {}
    for row in all_pairs:
        a = (row["head"], row["head_type"])
        b = (row["tail"], row["tail_type"])
        adj.setdefault(a, {})[b] = row
        adj.setdefault(b, {})[a] = row

    target_key = (target_name, target_type)
    direct = adj.get(target_key, {})
    if not direct:
        return [], "目标食材在当前知识库中尚无搭配记录，无法推理间接搭配。"

    direct_keys = set(direct.keys())
    candidates: dict[tuple[str, str], dict] = {}
    seen_support: dict[tuple[str, str], set[str]] = {}

    # 1) Collaborative filtering: similar entities S sharing direct partners with target
    for other_key, other_partners in adj.items():
        if other_key == target_key:
            continue
        shared_partners = direct_keys & set(other_partners.keys())
        if not shared_partners:
            continue
        sim = len(shared_partners) / len(direct_keys | set(other_partners.keys()))
        shared_examples = [
            {"relation": f"共同{relation}", "entity": p[0], "entity_type": p[1]}
            for p in sorted(shared_partners)[:4]
        ]
        for cand_key, row in other_partners.items():
            if cand_key == target_key or cand_key in direct_keys:
                continue
            score = round(0.70 * sim + 0.30 * row["confidence"], 4)
            if not math.isfinite(score):
                continue
            item = candidates.setdefault(cand_key, {
                "tail": cand_key[0], "tail_type": cand_key[1],
                "score": 0.0, "support_count": 0, "references": [],
                "status": "待核查",
            })
            if other_key[0] not in seen_support.setdefault(cand_key, set()):
                seen_support[cand_key].add(other_key[0])
                item["support_count"] += 1
            item["score"] = max(item["score"], score)
            if len(item["references"]) < 5:
                item["references"].append({
                    "reference_id": row["id"],
                    "similar_entity": other_key[0],
                    "shared_neighbors": shared_examples,
                    "similarity": round(sim, 4),
                    "observed_confidence": row["confidence"],
                    "source": row["source"],
                    "evidence": row["evidence"],
                })

    # 2) Direct 2-hop bridge (target - partner - candidate) if collaborative filtering was sparse
    if not candidates:
        for partner_key, edge1 in direct.items():
            for cand_key, edge2 in adj.get(partner_key, {}).items():
                if cand_key == target_key or cand_key in direct_keys:
                    continue
                conf = min(edge1["confidence"], edge2["confidence"])
                score = round(0.65 * conf, 4)
                item = candidates.setdefault(cand_key, {
                    "tail": cand_key[0], "tail_type": cand_key[1],
                    "score": 0.0, "support_count": 0, "references": [],
                    "status": "待核查",
                })
                if partner_key[0] not in seen_support.setdefault(cand_key, set()):
                    seen_support[cand_key].add(partner_key[0])
                    item["support_count"] += 1
                item["score"] = max(item["score"], score)
                if len(item["references"]) < 5:
                    item["references"].append({
                        "reference_id": edge2["id"],
                        "similar_entity": partner_key[0],
                        "shared_neighbors": [{"relation": f"桥接{relation}", "entity": partner_key[0], "entity_type": partner_key[1]}],
                        "similarity": round(conf, 4),
                        "observed_confidence": edge2["confidence"],
                        "source": edge2["source"],
                        "evidence": edge2["evidence"],
                    })

    ranked = sorted(candidates.values(), key=lambda item: (-item["score"], -item["support_count"], item["tail"]))
    for index, item in enumerate(ranked[:max_candidates], 1):
        item["rank"] = index
        item["references"].sort(key=lambda ref: (-ref["similarity"], -ref["observed_confidence"]))
    result = ranked[:max_candidates]
    note = "已基于共同搭配伙伴与关系置信度发现潜在食材搭配。" if result else "当前知识库中暂无更多可推理的新搭配候选。"
    return result, note


def _predict(db, dataset_id, target_name, target_type, relation, max_candidates):
    is_pairing = "搭配" in relation
    existing = {
        (row["tail"], row["tail_type"])
        for row in db.execute(
            "SELECT tail,tail_type FROM triples WHERE dataset_id=? AND head=? AND head_type=? AND relation=?",
            (dataset_id, target_name, target_type, relation),
        )
    }
    if is_pairing:
        existing |= {
            (row["head"], row["head_type"])
            for row in db.execute(
                "SELECT head,head_type FROM triples WHERE dataset_id=? AND tail=? AND tail_type=? AND relation=?",
                (dataset_id, target_name, target_type, relation),
            )
        }
    # Collect both outgoing and incoming neighbor features so tail-only long-tail entities still participate
    target_features = {
        ("out", row["relation"], row["tail"], row["tail_type"])
        for row in db.execute(
            "SELECT relation,tail,tail_type FROM triples WHERE dataset_id=? AND head=? AND head_type=? AND relation<>?",
            (dataset_id, target_name, target_type, relation),
        )
    } | {
        ("in", row["relation"], row["head"], row["head_type"])
        for row in db.execute(
            "SELECT relation,head,head_type FROM triples WHERE dataset_id=? AND tail=? AND tail_type=? AND relation<>?",
            (dataset_id, target_name, target_type, relation),
        )
    }
    if not target_features:
        if is_pairing:
            return _predict_pairing_two_hop(db, dataset_id, target_name, target_type, relation, max_candidates)
        return [], "目标实体缺少其他关系，无法找到有共享邻居的相似实体。"
    compat = _compatible_types(target_type)
    type_marks = ",".join("?" for _ in compat)
    reference_rows = [dict(row) for row in db.execute(
        f"""SELECT id,head,head_type,relation,tail,tail_type,confidence,evidence,source
           FROM triples WHERE dataset_id=? AND relation=? AND head_type IN ({type_marks}) AND head<>?
           ORDER BY confidence DESC,id DESC LIMIT 4000""",
        (dataset_id, relation, *compat, target_name),
    )]
    similar_heads = list(dict.fromkeys(row["head"] for row in reference_rows))[:300]
    if not similar_heads:
        if is_pairing:
            return _predict_pairing_two_hop(db, dataset_id, target_name, target_type, relation, max_candidates)
        return [], "没有其他同类型实体的该类真实关系可供参考。"
    placeholders = ",".join("?" for _ in similar_heads)
    related_features: dict[str, set[tuple[str, str, str, str]]] = {head: set() for head in similar_heads}
    for row in db.execute(
        f"SELECT head,relation,tail,tail_type FROM triples WHERE dataset_id=? AND relation<>? AND head IN ({placeholders})",
        (dataset_id, relation, *similar_heads),
    ):
        related_features[row["head"]].add(("out", row["relation"], row["tail"], row["tail_type"]))
    for row in db.execute(
        f"SELECT tail,relation,head,head_type FROM triples WHERE dataset_id=? AND relation<>? AND tail IN ({placeholders})",
        (dataset_id, relation, *similar_heads),
    ):
        related_features[row["tail"]].add(("in", row["relation"], row["head"], row["head_type"]))
    candidates: dict[tuple[str, str], dict] = {}
    seen_support: dict[tuple[str, str], set[str]] = {}
    for row in reference_rows:
        if row["head"] not in related_features:
            continue
        key = (row["tail"], row["tail_type"])
        if key in existing or key == (target_name, target_type):
            continue
        features = related_features[row["head"]]
        shared = target_features & features
        if not shared:
            continue
        similarity = len(shared) / len(target_features | features)
        score = round(0.75 * similarity + 0.25 * row["confidence"], 4)
        if not math.isfinite(score):
            continue
        shared_examples = [
            {"relation": (item[1] if item[0] == "out" else f"被{item[1]}"), "entity": item[2], "entity_type": item[3]}
            for item in sorted(shared)[:4]
        ]
        support = {
            "reference_id": row["id"],
            "similar_entity": row["head"],
            "shared_neighbors": shared_examples,
            "similarity": round(similarity, 4),
            "observed_confidence": row["confidence"],
            "source": row["source"],
            "evidence": row["evidence"],
        }
        item = candidates.setdefault(key, {
            "tail": row["tail"], "tail_type": row["tail_type"],
            "score": 0.0, "support_count": 0, "references": [],
            "status": "待核查",
        })
        if row["head"] not in seen_support.setdefault(key, set()):
            seen_support[key].add(row["head"])
            item["support_count"] += 1
        item["score"] = max(item["score"], score)
        if len(item["references"]) < 5:
            item["references"].append(support)
    ranked = sorted(candidates.values(), key=lambda item: (-item["score"], -item["support_count"], item["tail"]))
    for index, item in enumerate(ranked[:max_candidates], 1):
        item["rank"] = index
        item["references"].sort(key=lambda ref: (-ref["similarity"], -ref["observed_confidence"]))
    result = ranked[:max_candidates]
    if not result and is_pairing:
        return _predict_pairing_two_hop(db, dataset_id, target_name, target_type, relation, max_candidates)
    return result, ("已找到有共享邻居支持的候选关系。" if result else "未找到满足共享邻居条件的候选关系。")


def create_task(payload):
    if not isinstance(payload, dict):
        raise ValueError("任务内容格式错误")
    name = payload.get("name")
    target_name = payload.get("target_name")
    target_type = payload.get("target_type")
    relation = payload.get("relation")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        raise ValueError("任务名称须为 1–100 个字符")
    for field_name, value in (("目标实体", target_name), ("实体类型", target_type), ("关系类型", relation)):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
            raise ValueError(f"{field_name}无效")
    try:
        dataset_id = int(payload.get("dataset_id"))
        max_candidates = int(payload.get("max_candidates", 10))
    except (TypeError, ValueError) as exc:
        raise ValueError("数据集或候选数量无效") from exc
    if not 1 <= max_candidates <= 30:
        raise ValueError("候选数量须在 1–30 之间")
    with kg_service.connect() as db:
        _tables(db)
        datasets, selected = kg_service._selected(db, dataset_id)
        if selected is None:
            raise ValueError("请先上传知识数据集")
        dataset = next(item for item in datasets if item["id"] == selected)
        if not db.execute(
            "SELECT 1 FROM triples WHERE dataset_id=? AND ((head=? AND head_type=?) OR (tail=? AND tail_type=?)) LIMIT 1",
            (selected, target_name.strip(), target_type.strip(), target_name.strip(), target_type.strip()),
        ).fetchone():
            raise ValueError("目标实体不在所选数据集中")
        if not db.execute(
            "SELECT 1 FROM triples WHERE dataset_id=? AND relation=? LIMIT 1",
            (selected, relation.strip()),
        ).fetchone():
            raise ValueError("关系类型不在所选数据集中")
        candidates, note = _predict(
            db, selected, target_name.strip(), target_type.strip(), relation.strip(), max_candidates
        )
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        result = {
            "dataset": dataset, "target_name": target_name.strip(), "target_type": target_type.strip(),
            "relation": relation.strip(), "method": METHOD, "note": note,
            "existing_count": db.execute(
                "SELECT COUNT(*) FROM triples WHERE dataset_id=? AND head=? AND head_type=? AND relation=?",
                (selected, target_name.strip(), target_type.strip(), relation.strip()),
            ).fetchone()[0],
            "candidates": candidates,
        }
        cursor = db.execute(
            """INSERT INTO prediction_tasks(dataset_id,name,target_name,target_type,relation,method,created_at,candidate_count,result_json)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (selected, name.strip(), target_name.strip(), target_type.strip(), relation.strip(),
             METHOD, created_at, len(candidates), json.dumps(result, ensure_ascii=False)),
        )
        result.update({"id": cursor.lastrowid, "name": name.strip(), "created_at": created_at})
        return result


def list_tasks(dataset_id=None):
    with kg_service.connect() as db:
        _tables(db)
        sql = """SELECT t.id,t.dataset_id,d.name AS dataset_name,t.name,t.target_name,t.target_type,
                        t.relation,t.method,t.created_at,t.candidate_count
                 FROM prediction_tasks AS t JOIN datasets AS d ON d.id=t.dataset_id"""
        params = []
        if dataset_id not in (None, ""):
            try:
                selected = int(dataset_id)
            except (TypeError, ValueError) as exc:
                raise ValueError("数据集编号无效") from exc
            sql += " WHERE t.dataset_id=?"
            params.append(selected)
        sql += " ORDER BY t.id DESC LIMIT 50"
        return [dict(row) for row in db.execute(sql, params)]


def get_task(task_id):
    try:
        task_id = int(task_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("任务编号无效") from exc
    with kg_service.connect() as db:
        _tables(db)
        row = db.execute("SELECT * FROM prediction_tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            return None
        result = json.loads(row["result_json"])
        result.update({"id": row["id"], "name": row["name"], "created_at": row["created_at"]})
        return result
