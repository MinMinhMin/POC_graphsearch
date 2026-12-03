"""Dựng graph từ các file của một lô nạp (TASK_SPLIT.md mục 2.9, 2.10).

Phần này không biết gì về database: nhận dữ liệu, trả graph và cạnh bị loại.
Loại node, loại quan hệ đọc từ ontology, không viết cứng ở đây.

State là toàn bộ đầu vào đã nạp (nodes, id_map, mention_map, edges). Nạp thêm lô là
gộp lô vào state rồi dựng lại từ đầu, nên kết quả luôn bằng dựng một lần từ hợp mọi lô (mục 2.10).
"""
import hashlib
import json
from pathlib import Path

from contract import ids, merge
from contract.make_path_groups import read_jsonl
from contract.validate import load_ontology, validate_edge

KINDS = ("nodes", "id_map", "mention_map", "edges")
FILES = {"nodes": "nodes.jsonl", "id_map": "id_map.jsonl",
         "mention_map": "mention_map.jsonl", "edges": "edges.jsonl"}


def empty_state():
    return {kind: {} for kind in KINDS}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def edge_key(edge):
    """Hai dòng cạnh giống hệt nhau chỉ tính một lần."""
    return hashlib.sha1(canonical(edge).encode("utf-8")).hexdigest()


def read_batch(directory):
    """Đọc 4 file đầu vào của một lô; file thiếu coi như rỗng. Trả (batch, danh sách file đã đọc)."""
    directory = Path(directory)
    batch, found = {}, []
    for kind, filename in FILES.items():
        path = directory / filename
        batch[kind] = list(read_jsonl(path)) if path.exists() else []
        if path.exists():
            found.append(filename)
    return batch, found


def apply_batch(state, batch):
    """State mới sau khi nạp lô. Không sửa state cũ.

    Node trong lô thay node cũ có chung source_ids; id_map, mention_map mới thay dòng cũ cùng khóa.
    """
    new = {kind: dict(state[kind]) for kind in KINDS}
    for node in batch["nodes"]:
        sources = set(node["source_ids"])
        for node_id in [i for i, old in new["nodes"].items() if sources & set(old["source_ids"])]:
            del new["nodes"][node_id]
        new["nodes"][node["node_id"]] = node
    for row in batch["id_map"]:
        new["id_map"][row["record_id"]] = row
    for row in batch["mention_map"]:
        new["mention_map"][row["mention_id"]] = row
    for edge in batch["edges"]:
        new["edges"][edge_key(edge)] = edge
    return new


def ontology_version(directory):
    """Dấu vân tay của các file ontology; đổi ontology thì đổi version."""
    digest = hashlib.sha1()
    for name in ("node_types.yaml", "mention_types.yaml", "relation_types.yaml"):
        path = Path(directory) / name
        digest.update(path.read_bytes() if path.exists() else b"")
    return digest.hexdigest()[:12]


def relation_id(relation_type, source_id, target_id, start_date, symmetric):
    return canonical(ids.relation_key(relation_type, source_id, target_id, start_date, symmetric))


def _endpoint_id(endpoint, id_map, mention_map):
    try:
        return ids.resolve_endpoint(endpoint, id_map, mention_map)
    except ValueError:
        return None


def build_graph(state, ontology, version=""):
    """(graph, rejected, edge_reasons).

    rejected: [{"edge": cạnh gốc, "reason": lý do}] cho mọi cạnh bị loại trong state.
    edge_reasons: edge_key -> danh sách lý do (rỗng nghĩa là được chấp nhận).
    """
    nodes = state["nodes"]
    id_map = {r["record_id"]: r["node_id"] for r in state["id_map"].values()}
    flags = {r["record_id"]: r.get("flags", []) for r in state["id_map"].values()}
    mention_map = {r["mention_id"]: r["target_id"] for r in state["mention_map"].values()}
    types = {node_id: node["node_type"] for node_id, node in nodes.items()}

    # Quan sát mention của MỌI cạnh, kể cả cạnh bị loại (mục 2.10), để đặt tên node ngoài.
    observations = {}
    for edge in state["edges"].values():
        for side in ("source", "target"):
            endpoint = edge.get(side) or {}
            if "mention_id" not in endpoint or "provenance" not in edge:
                continue
            final = _endpoint_id(endpoint, id_map, mention_map)
            if final is not None and final not in nodes:
                observations.setdefault(final, []).append((endpoint, edge["provenance"]))
    represented = {node_id for node_id, obs in observations.items()
                   if any(m["mention_id"] == node_id for m, _ in obs)}

    accepted, edge_reasons = [], {}
    for key, edge in state["edges"].items():
        reasons = validate_edge(edge, ontology, types, id_map, mention_map, flags)
        if not reasons:
            for side in ("source", "target"):
                final = _endpoint_id(edge[side], id_map, mention_map)
                if final not in nodes and final not in represented:
                    reasons.append(f"{side}: không có node {final!r} và không có mention đại diện")
        edge_reasons[key] = reasons
        if not reasons:
            accepted.append(edge)

    groups = {}
    for edge in accepted:
        relation = ontology.relations[edge["relation_type"]]
        source = _endpoint_id(edge["source"], id_map, mention_map)
        target = _endpoint_id(edge["target"], id_map, mention_map)
        symmetric = bool(relation.get("symmetric"))
        if symmetric:
            source, target = sorted((source, target))
        rid = relation_id(edge["relation_type"], source, target, edge["attributes"].get("start_date"), symmetric)
        group = groups.setdefault(rid, {"relation_type": edge["relation_type"], "source_id": source,
                                        "target_id": target, "edges": []})
        group["edges"].append(edge)

    relationships = [
        {"relation_type": g["relation_type"], "source_id": g["source_id"], "target_id": g["target_id"],
         "attributes": merge.merge_attributes(g["edges"]),
         "provenance": merge.merge_provenance([e["provenance"] for e in g["edges"]])}
        for _, g in sorted(groups.items())
    ]

    used = {r["source_id"] for r in relationships} | {r["target_id"] for r in relationships}
    graph_nodes = [{**node, "external": False} for _, node in sorted(nodes.items())]
    graph_nodes += [merge.external_node(i, observations[i]) for i in sorted(used - set(nodes))]

    rejected = [{"edge": state["edges"][key], "reason": "; ".join(reasons)}
                for key, reasons in edge_reasons.items() if reasons]
    graph = {"ontology_version": version, "nodes": graph_nodes, "relationships": relationships}
    return graph, rejected, edge_reasons


def build(state, ontology_dir):
    """Tiện ích: đọc ontology từ thư mục rồi dựng graph."""
    return build_graph(state, load_ontology(ontology_dir), ontology_version(ontology_dir))
