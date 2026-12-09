"""Dựng graph.json (docs/contract.md 2.7) từ các file của một thư mục kết quả, theo quy tắc mục 2.10, không cần graph
database. Mỗi nhóm đã gom là một node; loại chưa gom thì mỗi node đứng riêng; cạnh bị loại ghi kèm lý do.

`feat/graph-query` có bộ nạp riêng cho database (src/graph/); file này chỉ dùng để xuất và giao nộp từ kết quả tách,
gom, tìm quan hệ. Hai bên cùng theo mục 2.10 và dùng chung contract/merge.py."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from contract import ids, merge
from contract.validate import load_ontology, validate_edge
from src.entity import files, kinds

ONTOLOGY_FILES = ("node_types.yaml", "mention_types.yaml", "relation_types.yaml")


class ExportError(Exception):
    pass


def _groups(out, nodes):
    """(node_id thành viên -> mã nhóm, mã nhóm -> node của nhóm) cho mọi loại đã gom."""
    member_of, grouped = {}, {}
    for kind in kinds.ORDER:
        listed_file, membership_file = kinds.group_files(kind)[:2]
        listed, membership = files.read_rows(out / listed_file), files.read_rows(out / membership_file)
        key, noun = kinds.KINDS[kind].id_key, kinds.KINDS[kind].local_entity
        stale = ExportError(f"Kết quả gom {noun} không khớp bộ node đang có: gom lại loại này rồi xuất.")
        if bool(listed) != bool(membership):
            raise stale
        found = {}
        for row in membership:
            if nodes.get(row["node_id"], {}).get("node_type") != kind:
                raise stale
            member_of[row["node_id"]] = row[key]
            found.setdefault(row[key], set()).add(row["node_id"])
        if found != {row[key]: set(row["node_ids"]) for row in listed}:
            raise stale
        for row in listed:
            grouped[row[key]] = {"node_id": row[key], "node_type": kind, "name": row["name"], "aliases": row["aliases"],
                                 "attributes": {"members": {i: nodes[i]["attributes"] for i in row["node_ids"]}},
                                 "source_ids": row["source_ids"], "external": False}
    return member_of, grouped


def _resolve(endpoint, id_map, mention_map):
    try:
        return ids.resolve_endpoint(endpoint, id_map, mention_map)
    except ValueError:
        return None


def build(out, ontology_dir):
    """(graph, cạnh bị loại) của thư mục kết quả out."""
    out = Path(out)
    nodes = {node["node_id"]: node for node in files.read_rows(out / "nodes.jsonl")}
    if not nodes:
        raise ExportError("Chưa có node nào: chạy bước “Tách node” trước.")
    ontology = load_ontology(ontology_dir)
    id_rows = files.read_rows(out / "id_map.jsonl")
    id_map = ids.record_map(id_rows)
    flags = {}
    for row in id_rows:
        flags.setdefault(row["record_id"], set()).update(row.get("flags") or [])
    mention_map = {row["mention_id"]: row["target_id"] for row in files.read_rows(out / "mention_map.jsonl")}
    edges = files.read_rows(out / "edges.jsonl")
    member_of, grouped = _groups(out, nodes)
    types = {node_id: node["node_type"] for node_id, node in nodes.items()}

    # Node ngoài data được đặt tên từ mention của mọi cạnh, kể cả cạnh bị loại.
    seen = {}
    for edge in edges:
        for side in ("source", "target"):
            if "mention_id" in edge[side]:
                found = _resolve(edge[side], id_map, mention_map)
                if found is not None and found not in nodes:
                    seen.setdefault(found, []).append((edge[side], edge["provenance"]))
    named = {node_id for node_id, found in seen.items() if any(m["mention_id"] == node_id for m, _ in found)}

    merged, rejected = {}, []
    for edge in edges:
        reasons = validate_edge(edge, ontology, types, id_map, mention_map, flags)
        ends = [_resolve(edge[side], id_map, mention_map) for side in ("source", "target")]
        if not reasons:
            reasons = [f"{side}: không có node {end!r}" for side, end in zip(("source", "target"), ends)
                       if end not in nodes and end not in named]
        source, target = (member_of.get(end, end) for end in ends)
        if not reasons and source == target:
            kind = types.get(ends[0], kinds.PERSON)
            noun = kinds.KINDS[kind].local_entity if kind in kinds.KINDS else "node"
            reasons = [f"source và target là cùng một {noun} sau khi gom"]
        if reasons:
            rejected.append({"edge": edge, "reason": "; ".join(reasons)})
            continue
        symmetric = bool(ontology.relations[edge["relation_type"]].get("symmetric"))
        if symmetric:
            source, target = sorted((source, target))            # sắp sau khi đã đổi sang mã nhóm
        key = ids.relation_key(edge["relation_type"], source, target, edge["attributes"].get("start_date"), symmetric)
        merged.setdefault(key, []).append(edge)

    relationships = [{"relation_type": key[0], "source_id": key[1], "target_id": key[2],
                      "attributes": merge.merge_attributes(found),
                      "provenance": merge.merge_provenance([edge["provenance"] for edge in found])}
                     for key, found in sorted(merged.items(), key=lambda item: json.dumps(item[0]))]
    kept = {node_id: {**node, "external": False} for node_id, node in nodes.items() if node_id not in member_of}
    kept.update(grouped)
    used = {end for r in relationships for end in (r["source_id"], r["target_id"])}
    listed = [kept[node_id] for node_id in sorted(kept)]
    listed += [merge.external_node(node_id, seen[node_id]) for node_id in sorted(used - set(kept))]
    digest = hashlib.sha1()
    for name in ONTOLOGY_FILES:
        path = Path(ontology_dir) / name
        digest.update(path.read_bytes() if path.is_file() else b"")
    return {"ontology_version": digest.hexdigest()[:12], "nodes": listed, "relationships": relationships}, rejected


def write(out, ontology_dir):
    """Ghi graph.json và rejected_edges.jsonl vào out. -> số đếm."""
    graph, rejected = build(out, ontology_dir)
    files.write_files({Path(out) / "graph.json": json.dumps(graph, ensure_ascii=False, indent=1) + "\n",
                       Path(out) / "rejected_edges.jsonl": files.jsonl(rejected)})
    return {"nodes": len(graph["nodes"]), "relationships": len(graph["relationships"]), "rejected": len(rejected),
            "nodes_by_type": dict(Counter(node["node_type"] for node in graph["nodes"]))}
