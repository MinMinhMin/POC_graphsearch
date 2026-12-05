"""Tìm quan hệ giữa các người đã gom, qua ba bước lọc rồi ghi cạnh.

1. Model trên máy chấm mọi cặp ứng viên (không tốn tiền); dưới LOCAL_MIN thì bỏ.
2. Jev trả lời "có quan hệ trực tiếp không"; dưới GATE_MIN thì bỏ.
3. Jev chọn loại và chiều; tổng xác suất các đáp án là quan hệ dưới TYPE_MIN thì bỏ.

Ba ngưỡng đo trên 240 cặp mẫu bằng nhãn máy, chưa phải nhãn người. Mọi điểm đã tính nằm trong cache, nên cùng input
chạy lại không nạp model, không gọi Jev và ghi ra giống hệt từng byte.
"""
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

from contract import ids, validate
from contract.make_path_groups import read_jsonl
from src.entity import files
from src.entity.cache import JsonlCache
from src.relation import jev, local, pairs, relations

ROOT = Path(__file__).resolve().parents[2]
LOCAL_MIN, GATE_MIN, TYPE_MIN = 0.5, 0.8, 0.9
CHUNK = 200                             # ghi cache model trên máy sau mỗi lô
EXAMPLES = 3
# token mỗi cặp đo trên mẫu, chỉ để ước tính tiền trước khi gọi
GATE_TOKENS, TYPE_TOKENS, TYPE_SHARE = 127, 387, 0.43


class RelationError(Exception):
    """Không tìm được quan hệ; thông báo nêu cách sửa."""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def folder(out):
    return Path(out) / "relation"


def membership_mark(membership):
    """Mã của kết quả gom người mà một lần chạy dựa vào."""
    rows = sorted(f"{row['node_id']}\t{row['person_id']}" for row in membership)
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()[:16]


def estimate_usd(waiting):
    """Tiền Jev ước tính cho chừng này cặp chưa hỏi gì."""
    return waiting * (GATE_TOKENS + TYPE_SHARE * TYPE_TOKENS) * jev.USD_PER_TOKEN


def _inputs(data, out):
    wanted = {"nodes.jsonl": "tách node người", "id_map.jsonl": "tách node người", "membership.jsonl": "gom người"}
    for name, step in wanted.items():
        if not (Path(out) / name).is_file():
            raise RelationError(f"chưa có {Path(out) / name}: chạy bước {step} trước")
    try:
        records = {record["id"]: record for record in read_jsonl(data)}
    except (OSError, ValueError, KeyError) as error:
        raise RelationError(f"không đọc được data {data}: {error}") from error
    return records, *(files.read_rows(Path(out) / name) for name in wanted)


def _local_scores(found, store, load_scorer, progress):
    """Điểm của model trên máy cho từng cặp; chỉ nạp model khi còn cặp chưa có điểm."""
    keys = [store.key(local.cache_key(), pair.text, pair.spans) for pair in found]
    missing = [(key, pair) for key, pair in zip(keys, found) if store.get(key) is None]
    if missing:
        score = load_scorer()
        for start in range(0, len(missing), CHUNK):
            chunk = missing[start:start + CHUNK]
            results = score([(pair.text, pair.spans) for _, pair in chunk])
            store.put({key: value for (key, _), value in zip(chunk, results, strict=True)})
            progress(f"model trên máy: {start + len(chunk)}/{len(missing)} cặp")
    return [store.get(key) for key in keys]


def _jev_step(stage, question, chosen, send, caches, now, progress):
    """{pair_id: (câu trả lời, lúc nhận)}; send None thì chỉ lấy câu đã có trong cache."""
    asked = {pair.pair_id: question(pairs.passage(pair), pair.name_a, pair.name_b) for pair in chosen}
    if send is None:
        return jev.known(asked, relations.RULE, caches[0])
    label = {"gate": "Jev hỏi có quan hệ không", "type": "Jev hỏi quan hệ gì"}[stage]
    return jev.ask(asked, relations.RULE, send, *caches, stage, now,
                   lambda done, total: progress(f"{label}: {done}/{total} cặp"))


def _status(score, gate, kind):
    if score["score"] < LOCAL_MIN:
        return "local_low"
    if gate is None:
        return "waiting_gate"
    if gate < GATE_MIN:
        return "gate_low"
    if kind is None:
        return "waiting_type"
    return "type_low" if kind["relation_sum"] < TYPE_MIN else "edge"


def _edge(pair, kind, evidence, at):
    """(cạnh, người nguồn, người đích). Quan hệ đối xứng đi từ person_id nhỏ hơn."""
    ends = [(pair.person_a, pair.node_a[0]), (pair.person_b, pair.node_b[0])]
    if relations.KINDS[kind["kind"]].symmetric:
        ends.sort()
    elif kind["source"] == "B":
        ends.reverse()
    (source, source_node), (target, target_node) = ends
    edge = {"relation_type": kind["kind"], "source": {"node_id": source_node}, "target": {"node_id": target_node},
            "attributes": {},
            "provenance": {"record_id": pair.record_id, "field": evidence[0], "evidence": evidence[1],
                           "method": "model", "confidence": round(min(max(kind["probability"], 0.0), 1.0), 4),
                           "extracted_at": at}}
    return edge, source, target


def _row(pair, record, score, gate, answer):
    """(dòng của pairs.jsonl, cạnh hoặc None)."""
    kind = None if answer is None else relations.read_type(answer[0].get("probabilities") or {})
    status, edge, source, target, evidence = _status(score, gate, kind), None, None, None, None
    if status == "edge":
        evidence = pairs.evidence(pair, record)
        if evidence is None:
            status = "no_evidence"
        else:
            edge, source, target = _edge(pair, kind, evidence, answer[1])
    row = {"pair_id": pair.pair_id, "person_a": pair.person_a, "person_b": pair.person_b, "name_a": pair.name_a,
           "name_b": pair.name_b, "node_a": list(pair.node_a), "node_b": list(pair.node_b),
           "record_id": pair.record_id, "records": pair.records, "shared": pair.shared, "title": pair.title,
           "sentences": [{"field": part.field, "text": part.text, "a": [list(s) for s in part.a],
                          "b": [list(s) for s in part.b]} for part in pair.parts],
           "local": score, "gate": gate, "type": kind, "status": status, "source_person": source,
           "target_person": target,
           "evidence": None if edge is None else {"field": evidence[0], "text": evidence[1]}}
    return row, edge


def _check(edges, ontology, id_rows):
    """Mọi cạnh phải qua luật kiểm cạnh của contract; không qua là lỗi của bước này."""
    found = validate.load_ontology(ontology)
    flags = {}
    for row in id_rows:
        flags.setdefault(row["record_id"], set()).update(row.get("flags") or ())
    id_map = ids.record_map(id_rows)
    for edge in edges:
        types = {edge[side]["node_id"]: pairs.PERSON for side in ("source", "target")}
        reasons = validate.validate_edge(edge, found, types, id_map, None, flags)
        if reasons:
            raise RelationError(f"cạnh {edge['relation_type']} của dòng {edge['provenance']['record_id']} không "
                                f"hợp lệ: {'; '.join(reasons)}")


def _summary(rows, counts, edges, calls, membership, limit):
    states = Counter(row["status"] for row in rows)
    scored = [row for row in rows if row["local"]["score"] >= LOCAL_MIN]
    gated = [row for row in scored if row["gate"] is not None]
    passed = [row for row in gated if row["gate"] >= GATE_MIN]
    typed = [row for row in passed if row["type"] is not None]
    waiting = states["waiting_gate"] + states["waiting_type"]
    people = {row[key] for row in rows if row["status"] == "edge" for key in ("source_person", "target_person")}
    tokens = jev.spent(calls)
    return {
        "complete": limit is None and not waiting, "limit": limit,
        "thresholds": {"local": LOCAL_MIN, "gate": GATE_MIN, "type": TYPE_MIN},
        "local_model": f"{local.REPO}@{local.REVISION[:12]}", "jev_model": jev.MODEL,
        "counts": {**counts, "pairs": len(rows), "local_passed": len(scored), "gate_answered": len(gated),
                   "gate_passed": len(passed), "type_answered": len(typed),
                   "type_passed": sum(row["type"]["relation_sum"] >= TYPE_MIN for row in typed),
                   "edges": len(edges), "no_evidence": states["no_evidence"], "waiting": waiting},
        "edges_by_type": dict(sorted(Counter(edge["relation_type"] for edge in edges).items())),
        "people_with_relation": len(people), "tokens": tokens,
        "usd": sum(tokens.values()) * jev.USD_PER_TOKEN, "membership": membership_mark(membership),
    }


def _commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _report(records, summary):
    counts = summary["counts"]

    def metric(name, value, how, sample_size=None):
        return {"name": name, "value": value, "sample_size": sample_size, "how": how}

    metrics = [
        metric("records_scanned", len(records), "số bản ghi trong data"),
        metric("rows_with_two_people", counts["rows_with_two_people"], "dòng có từ hai người khác nhau"),
        metric("pairs_candidate", counts["pairs"], "cặp người khác nhau từng cùng dòng, mỗi cặp một lần"),
        metric("pairs_after_local_filter", counts["local_passed"], f"model trên máy cho từ {LOCAL_MIN}"),
        metric("pairs_after_gate", counts["gate_passed"], f"Jev có/không cho từ {GATE_MIN}"),
        metric("edges", counts["edges"], f"tổng xác suất đáp án là quan hệ từ {TYPE_MIN}, có câu bằng chứng"),
        *(metric(f"edges_by_type/{name}", count, "đếm trong edges.jsonl")
          for name, count in summary["edges_by_type"].items()),
        metric("people_with_relation", summary["people_with_relation"], "người có ít nhất một cạnh"),
        metric("pairs_without_evidence", counts["no_evidence"], "qua ba bước nhưng không trích được nguyên văn"),
        metric("jev_input_tokens", sum(summary["tokens"].values()), "tổng mọi lần gọi đã trả tiền, kể cả chạy thử"),
        metric("jev_cost_usd", round(summary["usd"], 6), "token vào nhân giá niêm yết"),
        metric("edge_precision", None, "chưa gán nhãn", 0),
        metric("edge_recall", None, "chưa gán nhãn", 0),
    ]
    return {"branch": "feat/relation", "commit": _commit(), "metrics": metrics}


def run(data, out, ontology, load_scorer, send, limit=None, now=_now, progress=lambda line: None):
    """Chạy cả luồng, ghi kết quả, trả về summary.

    load_scorer: () -> model trên máy. send: (body) -> trả lời của Jev; None thì không gọi Jev.
    limit: chỉ làm chừng này cặp đầu, ghi vào out/relation/trial/. out/edges.jsonl và out/reports/relation.json chỉ
    được ghi khi chạy đủ và không cặp nào còn chờ Jev.
    """
    records, nodes, id_rows, membership = _inputs(data, out)
    found, counts = pairs.candidates(records, nodes, membership, id_rows)
    found = found[:limit]
    progress(f"{len(found)} cặp người ứng viên")
    base = folder(out)
    scores = _local_scores(found, JsonlCache(base / "cache" / "local.jsonl"), load_scorer, progress)
    caches = (JsonlCache(base / "cache" / "jev.jsonl"), JsonlCache(base / "cache" / "jev_calls.jsonl"))
    likely = [pair for pair, score in zip(found, scores) if score["score"] >= LOCAL_MIN]
    gates = {key: value[0]["noul"] for key, value in
             _jev_step("gate", relations.gate_question, likely, send, caches, now, progress).items()}
    direct = [pair for pair in likely if gates.get(pair.pair_id, 0.0) >= GATE_MIN]
    answers = _jev_step("type", relations.type_question, direct, send, caches, now, progress)
    made = [_row(pair, records[pair.record_id], score, gates.get(pair.pair_id), answers.get(pair.pair_id))
            for pair, score in zip(found, scores)]
    rows, edges = [row for row, _ in made], [edge for _, edge in made if edge is not None]
    _check(edges, ontology, id_rows)
    summary = _summary(rows, counts, edges, caches[1], membership, limit)
    where = base if limit is None else base / "trial"
    wanted = {where / "pairs.jsonl": files.jsonl(rows),
              where / "summary.json": json.dumps(summary, ensure_ascii=False, indent=1) + "\n"}
    if summary["complete"]:
        wanted[Path(out) / "edges.jsonl"] = files.jsonl(edges)
        wanted[Path(out) / "reports" / "relation.json"] = \
            json.dumps(_report(records, summary), ensure_ascii=False, indent=1) + "\n"
    files.write_files(wanted)
    return summary


def update_ontology(path, edges):
    """Ghi số cạnh và dòng ví dụ của các loại người – người vào relation_types.yaml; chỉ đổi hai dòng đó của mỗi loại."""
    path = Path(path)
    examples = {name: [] for name in relations.KINDS}
    for edge in edges:
        examples[edge["relation_type"]].append(edge["provenance"]["record_id"])
    lines, current, replaced_list = [], None, False
    for line in path.read_text(encoding="utf-8").splitlines():
        if replaced_list and line.startswith("  - "):       # phần còn lại của danh sách viết nhiều dòng
            continue
        replaced_list = False
        if line.startswith("- name:"):
            current = line.partition(":")[2].strip()
        elif current in examples and line.startswith("  evidence_count:"):
            line = f"  evidence_count: {len(examples[current])}"
        elif current in examples and line.startswith("  example_record_ids:"):
            shown = yaml.safe_dump(sorted(set(examples[current]))[:EXAMPLES], default_flow_style=True, width=1000)
            line, replaced_list = f"  example_record_ids: {shown.strip()}", True
        lines.append(line)
    files.write_files({path: "\n".join(lines) + "\n"})
