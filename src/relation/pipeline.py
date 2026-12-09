"""Tìm quan hệ giữa các thực thể đã gom (người, tổ chức, địa điểm), qua ba bước lọc rồi ghi cạnh.

1. Model trên máy chấm mọi cặp ứng viên (không tốn tiền); dưới LOCAL_MIN thì bỏ.
2. Jev trả lời "có quan hệ trực tiếp không"; dưới GATE_MIN thì bỏ.
3. Jev chọn loại và chiều; tổng xác suất các đáp án là quan hệ dưới TYPE_MIN thì bỏ.
4. Cạnh người – tổ chức có thêm chức vụ và mốc thời gian (attributes.py), khi có truyền model tìm chức vụ.

Mỗi cặp loại node dùng một hồ sơ (relations.PROFILES) với nhãn, câu quy tắc và đáp án riêng; ba bước chạy lần lượt
từng hồ sơ. Ba ngưỡng đo trên 240 cặp mẫu người – người bằng nhãn máy, chưa phải nhãn người, và chưa kiểm chứng cho
các hồ sơ khác. Mọi điểm đã tính nằm trong cache, nên cùng input chạy lại không nạp model, không gọi Jev và ghi ra giống
hệt từng byte.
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
from src.entity import kinds as node_kinds
from src.entity.cache import JsonlCache
from src.entity.kinds import PERSON
from src.relation import attributes, jev, local, pairs, relations

ROOT = Path(__file__).resolve().parents[2]
LOCAL_MIN, GATE_MIN, TYPE_MIN = 0.5, 0.8, 0.9
CHUNK = 200                             # ghi cache model trên máy sau mỗi lô
EXAMPLES = 3
# token mỗi cặp đo trên mẫu, chỉ để ước tính tiền trước khi gọi
GATE_TOKENS, TYPE_TOKENS, TYPE_SHARE = 127, 387, 0.43
ATTRIBUTE_TOKENS = 237                  # mỗi cạnh cần hỏi chức vụ, thời gian (đo trên 100 cạnh)


class RelationError(Exception):
    """Không tìm được quan hệ; thông báo nêu cách sửa."""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def folder(out):
    return Path(out) / "relation"


def membership_mark(membership):
    """Mã của kết quả gom mà một lần chạy dựa vào (dòng gom của mọi loại đã chọn)."""
    rows = sorted(f"{row['node_id']}\t{node_kinds.group_id(row)}" for row in membership)
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()[:16]


def _tokens_of(profile):
    """Số token một câu hỏi chọn loại của hồ sơ, theo số đáp án; hồ sơ người – người là số đã đo."""
    answers = len(profile.options) + len(profile.negative)
    base = len(relations.PERSON_PERSON.options) + len(relations.PERSON_PERSON.negative)
    return round(TYPE_TOKENS * answers / base)


def estimate_usd(waiting):
    """Tiền Jev ước tính cho các cặp chưa hỏi gì. waiting: {khóa hồ sơ: số cặp}."""
    return sum(count * (GATE_TOKENS + TYPE_SHARE * _tokens_of(relations.PROFILE_BY_KEY[key]))
               for key, count in waiting.items()) * jev.USD_PER_TOKEN


def estimate_attributes_usd(edges):
    """Tiền Jev ước tính cho chừng này cạnh còn chờ hỏi chức vụ, thời gian."""
    return edges * ATTRIBUTE_TOKENS * jev.USD_PER_TOKEN


def _inputs(data, out, kinds):
    wanted = {"nodes.jsonl": "tách node", "id_map.jsonl": "tách node"}
    wanted.update({node_kinds.group_files(kind)[1]: f"gom {node_kinds.KINDS[kind].local_entity} "
                                                    f"(group --type {kind})" for kind in kinds})
    for name, step in wanted.items():
        if not (Path(out) / name).is_file():
            raise RelationError(f"chưa có {Path(out) / name}: chạy bước {step} trước")
    try:
        records = {record["id"]: record for record in read_jsonl(data)}
    except (OSError, ValueError, KeyError) as error:
        raise RelationError(f"không đọc được data {data}: {error}") from error
    nodes, id_rows, *groups = (files.read_rows(Path(out) / name) for name in wanted)
    return records, nodes, id_rows, [row for rows in groups for row in rows]


def _once(load):
    """Hàm nạp chỉ chạy một lần dù gọi nhiều lần (model nạp cho hồ sơ đầu, các hồ sơ sau dùng lại)."""
    box = []

    def get():
        if not box:
            box.append(load())
        return box[0]
    return get


def _local_scores(found, profile, store, load_scorer, progress):
    """Điểm của model trên máy cho từng cặp của một hồ sơ; chỉ nạp model khi còn cặp chưa có điểm."""
    keys = [store.key(local.cache_key(profile), pair.text, pair.spans) for pair in found]
    missing = [(key, pair) for key, pair in zip(keys, found) if store.get(key) is None]
    extra = () if profile is relations.PERSON_PERSON else (profile,)
    if missing:
        score = load_scorer()
        for start in range(0, len(missing), CHUNK):
            chunk = missing[start:start + CHUNK]
            results = score([(pair.text, pair.spans, *extra) for _, pair in chunk])
            store.put({key: value for (key, _), value in zip(chunk, results, strict=True)})
            progress(f"model trên máy ({profile.title}): {start + len(chunk)}/{len(missing)} cặp")
    return [store.get(key) for key in keys]


def _jev_step(stage, question, profile, chosen, send, caches, now, progress):
    """{pair_id: (câu trả lời, lúc nhận)}; send None thì chỉ lấy câu đã có trong cache."""
    asked = {pair.pair_id: question(pairs.passage(pair), pair.name_a, pair.name_b) for pair in chosen}
    if send is None:
        return jev.known(asked, profile.rule, caches[0])
    label = {"gate": "Jev hỏi có quan hệ không", "type": "Jev hỏi quan hệ gì"}[stage]
    named = None if profile is relations.PERSON_PERSON else profile.key         # sổ gọi cũ không ghi hồ sơ
    return jev.ask(asked, profile.rule, send, *caches, stage, now,
                   lambda done, total: progress(f"{label} ({profile.title}): {done}/{total} cặp"), named)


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
    """(cạnh, đầu nguồn, đầu đích). Quan hệ đối xứng đi từ id nhóm nhỏ hơn."""
    ends = [(pair.end_a, pair.node_a[0]), (pair.end_b, pair.node_b[0])]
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
    profile = relations.PROFILE_BY_KEY[pair.profile]
    kind = None if answer is None else relations.read_type(answer[0].get("probabilities") or {}, profile)
    status, edge, source, target, evidence = _status(score, gate, kind), None, None, None, None
    if status == "edge":
        evidence = pairs.evidence(pair, record)
        if evidence is None:
            status = "no_evidence"
        else:
            edge, source, target = _edge(pair, kind, evidence, answer[1])
    row = {"pair_id": pair.pair_id, "end_a": pair.end_a, "end_b": pair.end_b, "kind_a": pair.kind_a,
           "kind_b": pair.kind_b, "profile": pair.profile, "name_a": pair.name_a,
           "name_b": pair.name_b, "node_a": list(pair.node_a), "node_b": list(pair.node_b),
           "record_id": pair.record_id, "records": pair.records, "shared": pair.shared, "title": pair.title,
           "sentences": [{"field": part.field, "text": part.text, "a": [list(s) for s in part.a],
                          "b": [list(s) for s in part.b]} for part in pair.parts],
           "local": score, "gate": gate, "type": kind, "status": status, "source_end": source,
           "target_end": target,
           "evidence": None if edge is None else {"field": evidence[0], "text": evidence[1]}}
    return row, edge


def _role_spans(sentences, store, load_roles, progress):
    """Cụm chức vụ của từng câu; chỉ nạp model khi còn câu chưa có trong cache."""
    keys = [store.key(local.role_key(), sentence) for sentence in sentences]
    missing = {key: sentence for key, sentence in zip(keys, sentences) if store.get(key) is None}
    if missing:
        find, items = load_roles(), list(missing.items())
        for start in range(0, len(items), CHUNK):
            chunk = items[start:start + CHUNK]
            results = find([sentence for _, sentence in chunk])
            store.put({key: value for (key, _), value in zip(chunk, results, strict=True)})
            progress(f"model trên máy tìm chức vụ: {start + len(chunk)}/{len(items)} câu")
    return [store.get(key) for key in keys]


def _fill(made, load_roles, store, send, caches, now, progress):
    """Điền role, start_date, end_date cho cạnh thuộc phạm vi, tại chỗ trong made; trả về số đếm cho summary."""
    wanted = [(row, edge) for row, edge in made if edge is not None and edge["relation_type"] in attributes.SCOPE]
    sentences = [edge["provenance"]["evidence"] for _, edge in wanted]
    asked, candidates = {}, []
    for number, ((row, edge), spans) in enumerate(zip(wanted, _role_spans(sentences, store, load_roles, progress))):
        found_roles = attributes.roles(spans, (row["name_a"], row["name_b"]))
        found_dates = attributes.dates(sentences[number])
        about = {"title": row["title"], "sentence": sentences[number], "name_a": row["name_a"],
                 "name_b": row["name_b"], "kind": edge["relation_type"]}
        mine = attributes.questions(about, found_roles, found_dates)
        asked.update({f"{number}/{name}": question for name, question in mine.items()})
        candidates.append((found_roles, found_dates, list(mine)))
    if send is None:
        answers = jev.known(asked, attributes.RULE, caches[0])
    else:
        answers = jev.ask(asked, attributes.RULE, send, *caches, "attributes", now,
                          lambda done, total: progress(f"Jev hỏi chức vụ, thời gian: {done}/{total} câu"),
                          wanted[0][0]["profile"] if wanted else None)
    counts = {"edges": len(wanted), **dict.fromkeys(attributes.KEYS, 0), "questions": len(asked), "waiting": 0}
    for number, ((row, edge), (found_roles, found_dates, names)) in enumerate(zip(wanted, candidates)):
        mine = {name: answers[f"{number}/{name}"][0] for name in names if f"{number}/{name}" in answers}
        values = attributes.values(mine, found_roles, found_dates)
        counts["waiting"] += len(mine) < len(names)
        for key in attributes.KEYS:
            counts[key] += values[key] is not None
        edge["attributes"] = values
        row["attributes"] = {"roles": found_roles, "dates": found_dates, "answers": mine, "values": values}
    return counts


def _check(edges, ontology, nodes, id_rows):
    """Mọi cạnh phải qua luật kiểm cạnh của contract; không qua là lỗi của bước này."""
    found = validate.load_ontology(ontology)
    kind_of = {node["node_id"]: node["node_type"] for node in nodes}
    flags = {}
    for row in id_rows:
        flags.setdefault(row["record_id"], set()).update(row.get("flags") or ())
    id_map = ids.record_map(id_rows)
    for edge in edges:
        types = {edge[side]["node_id"]: kind_of[edge[side]["node_id"]] for side in ("source", "target")}
        reasons = validate.validate_edge(edge, found, types, id_map, None, flags)
        if reasons:
            raise RelationError(f"cạnh {edge['relation_type']} của dòng {edge['provenance']['record_id']} không "
                                f"hợp lệ: {'; '.join(reasons)}")


def _by_profile(rows, calls):
    """{khóa hồ sơ: số cặp ở từng bước, token và tiền}, theo thứ tự hồ sơ; chỉ hồ sơ có cặp hoặc đã trả tiền."""
    paid = jev.spent_by_profile(calls, relations.PERSON_PERSON.key)
    found = {}
    for key in relations.PROFILE_BY_KEY:
        mine = [row for row in rows if row["profile"] == key]
        if not mine and key not in paid:
            continue
        tokens = paid.get(key, {})
        found[key] = {
            "pairs": len(mine), "local_passed": sum(row["local"]["score"] >= LOCAL_MIN for row in mine),
            "gate_passed": sum(row["gate"] is not None and row["gate"] >= GATE_MIN for row in mine),
            "edges": sum(row["status"] == "edge" for row in mine),
            "waiting": sum(row["status"] in ("waiting_gate", "waiting_type") for row in mine),
            "tokens": tokens, "usd": sum(tokens.values()) * jev.USD_PER_TOKEN}
    return found


def _summary(rows, counts, edges, calls, membership, limit, kinds, filled):
    states = Counter(row["status"] for row in rows)
    scored = [row for row in rows if row["local"]["score"] >= LOCAL_MIN]
    gated = [row for row in scored if row["gate"] is not None]
    passed = [row for row in gated if row["gate"] >= GATE_MIN]
    typed = [row for row in passed if row["type"] is not None]
    waiting = states["waiting_gate"] + states["waiting_type"]
    ends = {row[key] for row in rows if row["status"] == "edge" for key in ("source_end", "target_end")}
    tokens = jev.spent(calls)
    return {
        "complete": limit is None and not waiting and not (filled or {}).get("waiting"), "limit": limit,
        "kinds": list(kinds), **({} if filled is None else {"attributes": filled}),
        "thresholds": {"local": LOCAL_MIN, "gate": GATE_MIN, "type": TYPE_MIN},
        "local_model": f"{local.REPO}@{local.REVISION[:12]}", "jev_model": jev.MODEL,
        "counts": {**counts, "pairs": len(rows), "local_passed": len(scored), "gate_answered": len(gated),
                   "gate_passed": len(passed), "type_answered": len(typed),
                   "type_passed": sum(row["type"]["relation_sum"] >= TYPE_MIN for row in typed),
                   "edges": len(edges), "no_evidence": states["no_evidence"], "waiting": waiting},
        "edges_by_type": dict(sorted(Counter(edge["relation_type"] for edge in edges).items())),
        "by_profile": _by_profile(rows, calls),
        "entities_with_relation": len(ends), "tokens": tokens,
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
        metric("rows_with_two_entities", counts["rows_with_two_entities"],
               "dòng có từ hai thực thể khác nhóm (người, tổ chức, địa điểm)"),
        metric("pairs_candidate", counts["pairs"], "cặp thực thể khác nhóm từng cùng dòng, mỗi cặp một lần"),
        metric("pairs_after_local_filter", counts["local_passed"], f"model trên máy cho từ {LOCAL_MIN}"),
        metric("pairs_after_gate", counts["gate_passed"], f"Jev có/không cho từ {GATE_MIN}"),
        metric("edges", counts["edges"], f"tổng xác suất đáp án là quan hệ từ {TYPE_MIN}, có câu bằng chứng"),
        *(metric(f"edges_by_type/{name}", count, "đếm trong edges.jsonl")
          for name, count in summary["edges_by_type"].items()),
        *(metric(f"edges_by_profile/{key}", found["edges"], "đếm theo cặp loại node của hai đầu")
          for key, found in summary["by_profile"].items()),
        metric("entities_with_relation", summary["entities_with_relation"], "thực thể có ít nhất một cạnh"),
        metric("pairs_without_evidence", counts["no_evidence"], "qua ba bước nhưng không trích được nguyên văn"),
        metric("jev_input_tokens", sum(summary["tokens"].values()), "tổng mọi lần gọi đã trả tiền, kể cả chạy thử"),
        metric("jev_cost_usd", round(summary["usd"], 6), "token vào nhân giá niêm yết"),
        *(metric(f"edges_with/{key}", summary["attributes"][key],
                 f"cạnh {', '.join(attributes.SCOPE)} có giá trị này (trên {summary['attributes']['edges']} cạnh)")
          for key in attributes.KEYS if "attributes" in summary),
        metric("edge_precision", None, "chưa gán nhãn", 0),
        metric("edge_recall", None, "chưa gán nhãn", 0),
    ]
    return {"branch": "feat/relation", "commit": _commit(), "metrics": metrics}


def _asked(profile, chosen, store, caches, load_scorer, send, now, progress):
    """{pair_id: (điểm model trên máy, điểm có/không, câu trả lời loại)} của các cặp một hồ sơ, qua ba bước."""
    progress(f"{profile.title}: {len(chosen)} cặp")
    scores = _local_scores(chosen, profile, store, load_scorer, progress)
    likely = [pair for pair, score in zip(chosen, scores) if score["score"] >= LOCAL_MIN]
    gates = {key: value[0]["noul"] for key, value in
             _jev_step("gate", relations.gate_question, profile, likely, send, caches, now, progress).items()}
    direct = [pair for pair in likely if gates.get(pair.pair_id, 0.0) >= GATE_MIN]
    ask = lambda passage, name_a, name_b: relations.type_question(passage, name_a, name_b, profile)  # noqa: E731
    answers = _jev_step("type", ask, profile, direct, send, caches, now, progress)
    return {pair.pair_id: (score, gates.get(pair.pair_id), answers.get(pair.pair_id))
            for pair, score in zip(chosen, scores)}


def run(data, out, ontology, load_scorer, send, limit=None, now=_now, progress=lambda line: None, kinds=(PERSON,),
        to=None, roles=None):
    """Chạy cả luồng, ghi kết quả, trả về summary.

    load_scorer: () -> model trên máy. send: (body) -> trả lời của Jev; None thì không gọi Jev.
    limit: chỉ làm chừng này cặp đầu, ghi vào out/relation/trial/. out/edges.jsonl và out/reports/relation.json chỉ
    được ghi khi chạy đủ và không cặp nào còn chờ Jev.
    kinds: các loại node được chọn; chỉ cặp mà cả hai đầu thuộc loại được chọn mới được xét, và mỗi loại cần có file
    gom của nó trong out/. Chỉ chọn người thì kết quả giống bản chỉ có người.
    to: ghi kết quả vào thư mục này thay cho out/ (để ước tính hoặc xem trước, không đụng kết quả đang có). Cache vẫn
    dùng chung ở out/relation/cache, nên không trả tiền hai lần.
    roles: () -> model tìm cụm chức vụ; None thì không điền thuộc tính, cạnh để attributes rỗng.
    """
    kinds = node_kinds.parse(kinds)
    records, nodes, id_rows, membership = _inputs(data, out, kinds)
    found, counts = pairs.candidates(records, nodes, membership, id_rows, kinds)
    found = found[:limit]
    progress(f"{len(found)} cặp ứng viên")
    base = folder(out)
    store = JsonlCache(base / "cache" / "local.jsonl")
    caches = (JsonlCache(base / "cache" / "jev.jsonl"), JsonlCache(base / "cache" / "jev_calls.jsonl"))
    load_scorer, results = _once(load_scorer), {}
    for profile in relations.PROFILE_BY_KEY.values():
        chosen = [pair for pair in found if pair.profile == profile.key]
        if chosen:
            results.update(_asked(profile, chosen, store, caches, load_scorer, send, now, progress))
    made = [_row(pair, records[pair.record_id], *results[pair.pair_id]) for pair in found]
    filled = None if roles is None else _fill(made, roles, JsonlCache(base / "cache" / "roles.jsonl"), send, caches,
                                              now, progress)
    rows, edges = [row for row, _ in made], [edge for _, edge in made if edge is not None]
    _check(edges, ontology, nodes, id_rows)
    summary = _summary(rows, counts, edges, caches[1], membership, limit, kinds, filled)
    where = Path(to) if to is not None else base if limit is None else base / "trial"
    whole = Path(out if to is None else to)
    wanted = {where / "pairs.jsonl": files.jsonl(rows),
              where / "summary.json": json.dumps(summary, ensure_ascii=False, indent=1) + "\n"}
    if summary["complete"]:
        wanted[whole / "edges.jsonl"] = files.jsonl(edges)
        wanted[whole / "reports" / "relation.json"] = \
            json.dumps(_report(records, summary), ensure_ascii=False, indent=1) + "\n"
    files.write_files(wanted)
    return summary


def update_ontology(path, edges):
    """Ghi số cạnh và dòng ví dụ của các loại quan hệ đã trích vào relation_types.yaml; chỉ đổi hai dòng đó của mỗi loại."""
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
