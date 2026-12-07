"""Log vết cho hướng D (chưng cất cross-encoder/bi-encoder nhỏ sau này). Tắt mặc định.

Bật bằng GRAPH_DISTILL_LOG=<đường dẫn .jsonl> (ví dụ out/distill/traces.jsonl). Mỗi câu trả lời có kết quả thêm một dòng:
  masked_question            câu hỏi với thực thể thành [ENTITY], giữ trật tự từ và từ hỏi
  start_type, chain, parser, used_alternative
  candidates                 [{"chain", "label"}] top ứng viên của hướng B (ví dụ âm khó); rỗng với bộ phân tích khác
  ontology_relations_count   dấu vân tay của lược đồ
Không ghi tên thực thể, node_id, hay dữ liệu nào trên graph. Không che được thực thể thì bỏ cả dòng.
"chain" là chuỗi máy đã chạy và có kết quả, KHÔNG phải nhãn đã duyệt: lọc hoặc duyệt trước khi huấn luyện.
"""
import json
import os
import sys
from pathlib import Path

from src.graph import nl, ranker

ENV = "GRAPH_DISTILL_LOG"


def build_record(question, plan, out, ontology):
    """Bản ghi của một kết quả engine, hoặc None khi không đủ điều kiện."""
    data, start = out.get("plan") or {}, out.get("start") or {}
    chain = data.get("chain")
    if out.get("status") != "answered" or not chain or not (out.get("result") or {}).get("rows"):
        return None
    if nl.check_chain(chain, ontology, {start.get("node_type")}) is not None:
        return None
    # Tên và bí danh chỉ dùng để che tại chỗ, không được ghi ra
    names = [n for n in (plan.entity, start.get("name"), *(start.get("aliases") or [])) if n]
    masked = ranker.mask_entities(question, ranker.locate_entity(question, names), names)
    if masked is None:
        return None
    documents = ranker.candidate_documents(plan.ranked, ontology)
    return {
        "masked_question": masked,
        "start_type": start.get("node_type"),
        "chain": list(chain),
        "parser": data.get("parser"),
        "used_alternative": bool(data.get("used_alternative")),
        "candidates": [{"chain": list(c.chain), "label": label} for c, label in zip(plan.ranked, documents)],
        "ontology_relations_count": len(ontology.relations),
    }


def record(question, plan, out, ontology):
    """Ghi một dòng nếu được bật. Lỗi khi ghi log không được làm hỏng câu trả lời."""
    path = os.environ.get(ENV)
    if not path:
        return False
    try:
        row = build_record(question, plan, out, ontology)
        if row is None:
            return False
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
    except Exception as error:  # noqa: BLE001
        print(f"không ghi được log chưng cất ({type(error).__name__})", file=sys.stderr)
        return False
