"""Đưa dataset mockb về khớp data/branch_B.jsonl đã dọn bản ghi trùng (2026-12-06).

  python eval/graph/mockb/dedupe_mockb.py            # sửa tại chỗ eval/graph/mockb, ghi dedupe_map.jsonl
  python eval/graph/mockb/dedupe_mockb.py --check    # không ghi; thoát 1 nếu mockb còn id không có trong branch_B

Vì sao cần: mockb dựng từ branch_B còn 111.335 bản ghi, trong đó 10.182 bản ghi trùng hẳn (cùng tên, cùng mô tả, cùng path)
với một bản ghi khác. Sau khi dọn, 315 trong 796 bản ghi của mockb (41 trong 123 bản ghi silver) không còn tồn tại; bản trùng
còn sống có id khác. Hệ quả nếu không sửa: 187 trong 216 "tên trùng" của mockb chỉ là bản sao của cùng một bản ghi (không còn
trong data thật), các hub bị thổi phồng (Đội tuyển bóng đá quốc gia Việt Nam 57 người, thực chỉ 31), đáp án bench lặp tên.

Cách sửa (giữ nguyên tập người đã chọn nên SPEC viết tay vẫn dùng được; không chọn lại từ đầu như make_mockb.py):
  1. Mỗi bản ghi của mockb: còn trong branch_B thì giữ id; không còn thì đổi sang bản sống sót có cùng (tên, mô tả, path).
  2. Các node có chung một bản ghi sau bước 1 gộp thành một node (node_id cũ giữ lại nếu còn hợp lệ).
  3. Cạnh: đổi record_id theo bước 1, bỏ dòng giống hệt nhau.
Idempotent: chạy lần hai không đổi gì. `make_mockb.py` vẫn là mô tả cách chọn người của mockb v1 (cần branch_B chưa dọn).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract import ids  # noqa: E402
from src.graph import gold  # noqa: E402

DATA = ROOT / "data/branch_B.jsonl"
OUT = ROOT / "eval/graph/mockb"


def key_of(record, depth):
    path = (record.get("attrs") or {}).get("path")
    full = (record["canonical_name"], record.get("description") or "", path)
    return full[:depth] if depth < 3 else full


def survivor_index(branch_b):
    """depth (3: tên+mô tả+path, 2: tên+mô tả, 1: tên) -> khóa -> id nhỏ nhất còn sống."""
    index = {d: {} for d in (3, 2, 1)}
    for record in sorted(branch_b, key=lambda r: r["id"]):
        for depth in index:
            index[depth].setdefault(key_of(record, depth), record["id"])
    return index


def canonical_ids(old_records, branch_b):
    """old record id -> (id còn sống, lý do). Không có bản sống sót thì không có trong kết quả."""
    alive = {r["id"] for r in branch_b}
    index = survivor_index(branch_b)
    result, unresolved = {}, []
    for record in old_records:
        if record["id"] in alive:
            result[record["id"]] = (record["id"], "giữ")
            continue
        for depth, why in ((3, "bản trùng hẳn (tên, mô tả, path)"), (2, "bản trùng tên và mô tả"),
                           (1, "chỉ trùng tên")):
            found = index[depth].get(key_of(record, depth))
            if found and (depth > 1 or sum(1 for r in branch_b if r["canonical_name"] == record["canonical_name"]) == 1):
                result[record["id"]] = (found, why)
                break
        else:
            unresolved.append(record["id"])
    return result, unresolved


def dedupe(dataset, branch_b):
    old_records = dataset["records"]
    mapping, unresolved = canonical_ids(old_records, branch_b)
    if unresolved:
        raise SystemExit(f"{len(unresolved)} bản ghi không có bản sống sót trong branch_B: {unresolved[:5]}")
    by_alive = {r["id"]: r for r in branch_b}

    # node -> tập id bản ghi sau khi đổi; node chung bản ghi thì gộp (union-find theo id bản ghi).
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    node_sources = {}
    for node in dataset["nodes"]:
        sources = sorted({mapping[s][0] for s in node["source_ids"] if s in mapping})
        if not sources:
            raise SystemExit(f"node {node['node_id']} không còn bản ghi nào")
        node_sources[node["node_id"]] = sources
        for other in sources[1:]:
            parent[find(other)] = find(sources[0])
        find(sources[0])

    groups = {}
    for node in dataset["nodes"]:
        groups.setdefault(find(node_sources[node["node_id"]][0]), []).append(node)

    new_nodes, node_of_record = [], {}
    for members in groups.values():
        sources = sorted({s for m in members for s in node_sources[m["node_id"]]})
        preferred = [m["node_id"] for m in members if mapping.get(m["node_id"], (None,))[0] == m["node_id"]
                     and m["node_id"] in sources]
        node_id = preferred[0] if preferred else sources[0]
        first = members[0]
        aliases = sorted({a for m in members for a in m.get("aliases") or []} | {m["name"] for m in members[1:]
                                                                                   if m["name"] != first["name"]})
        attributes = {}
        for m in members:
            for k, v in (m.get("attributes") or {}).items():
                if v is not None and k not in attributes:
                    attributes[k] = v
        new_nodes.append({**first, "node_id": node_id, "aliases": aliases, "attributes": attributes,
                          "source_ids": sources})
        for s in sources:
            node_of_record[s] = node_id
    new_nodes.sort(key=lambda n: n["node_id"])

    old_id_map = {r["record_id"]: r for r in dataset["id_map"]}
    new_id_map = []
    for record_id in sorted(node_of_record):
        olds = [r for o, r in old_id_map.items() if mapping.get(o, (None,))[0] == record_id]
        flags = sorted({f for r in olds for f in r.get("flags") or []})
        base = next((r for r in olds if r["record_id"] == record_id), olds[0] if olds else {})
        row = {"record_id": record_id, "node_id": node_of_record[record_id], "method": base.get("method", "identity"),
               "confidence": base.get("confidence", 1.0), "reason": base.get("reason", ""), "flags": flags}
        moved = [o for o, (n, _) in mapping.items() if n == record_id and o != record_id]
        if moved:
            row["reason"] = (row["reason"] + "; " if row["reason"] else "") + "dedupe branch_B: gộp bản trùng " + \
                ", ".join(m[:8] for m in sorted(moved))
        new_id_map.append(row)

    new_mention = {}    # mention_id cũ -> mới (mention của người có hash theo record_id nguồn nên đổi theo)

    def remap(endpoint, old_record):
        if "record_id" in endpoint and endpoint["record_id"] in mapping:
            return {"record_id": mapping[endpoint["record_id"]][0]}
        if endpoint.get("node_type") == "Person" and old_record in mapping:
            old = endpoint["mention_id"]
            if old != ids.mention_id("Person", endpoint["name"], old_record):
                raise SystemExit(f"mention {old} không đúng quy tắc ids.mention_id với record {old_record}")
            new_mention[old] = ids.mention_id("Person", endpoint["name"], mapping[old_record][0])
            return {**endpoint, "mention_id": new_mention[old]}
        return endpoint

    new_edges, seen = [], set()
    for edge in dataset["edges"]:
        old_record = edge["provenance"]["record_id"]
        edge = {**edge, "source": remap(edge["source"], old_record), "target": remap(edge["target"], old_record)}
        provenance = {**edge["provenance"]}
        provenance["record_id"] = mapping.get(old_record, (old_record,))[0]
        edge["provenance"] = provenance
        dump = json.dumps(edge, sort_keys=True, ensure_ascii=False)
        if dump not in seen:
            seen.add(dump)
            new_edges.append(edge)

    node_after = {n["node_id"]: node_of_record[node_sources[n["node_id"]][0]] for n in dataset["nodes"]}
    new_mention_map, seen_rows = [], set()
    for row in dataset["mention_map"]:
        row = {**row, "mention_id": new_mention.get(row["mention_id"], row["mention_id"]),
               "target_id": node_after.get(row["target_id"], row["target_id"])}
        dump = json.dumps(row, sort_keys=True, ensure_ascii=False)
        if dump not in seen_rows:
            seen_rows.add(dump)
            new_mention_map.append(row)

    new_records = [by_alive[r] for r in sorted({mapping[r["id"]][0] for r in old_records})]
    changes = [{"old_id": o, "new_id": n, "reason": why} for o, (n, why) in sorted(mapping.items()) if o != n]
    return {"records": new_records, "nodes": new_nodes, "id_map": new_id_map, "mention_map": new_mention_map,
            "edges": new_edges}, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    branch_b = gold.read_jsonl(DATA)
    alive = {r["id"] for r in branch_b}
    dataset = {"records": gold.read_jsonl(OUT / "records.jsonl"), "nodes": gold.read_jsonl(OUT / "nodes.jsonl"),
               "id_map": gold.read_jsonl(OUT / "id_map.jsonl"), "edges": gold.read_jsonl(OUT / "edges.jsonl"),
               "mention_map": gold.read_jsonl(OUT / "mention_map.jsonl")}
    stale = [r["id"] for r in dataset["records"] if r["id"] not in alive]
    if args.check:
        print(f"{len(stale)} bản ghi của mockb không còn trong branch_B")
        sys.exit(1 if stale else 0)
    if not stale:
        print("mockb đã khớp branch_B, không đổi gì")
        return
    before = {k: len(v) for k, v in dataset.items()}
    result, changes = dedupe(dataset, branch_b)
    for name, filename in (("records", "records.jsonl"), ("nodes", "nodes.jsonl"), ("id_map", "id_map.jsonl"),
                           ("edges", "edges.jsonl"), ("mention_map", "mention_map.jsonl")):
        gold.write_jsonl(OUT / filename, result[name])
    gold.write_jsonl(OUT / "dedupe_map.jsonl", changes)
    after = {k: len(v) for k, v in result.items()}
    print(f"đã sửa {OUT.relative_to(ROOT)}: {len(changes)} bản ghi đổi id. Trước {before}, sau {after}")


if __name__ == "__main__":
    main()
