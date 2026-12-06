"""Dựng graph từ các file của một lô nạp (TASK_SPLIT.md mục 2.9, 2.10).

Phần này không biết gì về database: nhận dữ liệu, trả graph và cạnh bị loại.
Loại node, loại quan hệ đọc từ ontology, không viết cứng ở đây.

State là toàn bộ đầu vào đã nạp (nodes, id_map, mention_map, edges, membership, persons, derived). Nạp thêm lô là
gộp lô vào state rồi dựng lại từ đầu, nên kết quả luôn bằng dựng một lần từ hợp mọi lô (mục 2.10).

Người đã gom (mục 2.10, docs/handoff/graph-query.md mục 4): mỗi dòng persons.jsonl là MỘT node Person (node_id = person_id), các node
thành viên (`record~pN`) không xuất riêng; attributes là {"members": {node_id: attributes}} và, khi nạp kèm bản ghi, {"derived": ...}
(src/graph/derive.py). Cạnh được kiểm trên node_id TRƯỚC, đổi đầu sang person_id SAU; đổi xong mà hai đầu là một người thì loại;
quan hệ đối xứng sắp hai đầu sau khi đổi. Lô không có membership/persons (fixtures, mockb, realb) dựng như cũ.
"""
import hashlib
import json
from pathlib import Path

from contract import ids, merge
from contract.make_path_groups import read_jsonl
from contract.validate import load_ontology, validate_edge

FILES = {"nodes": "nodes.jsonl", "id_map": "id_map.jsonl",
         "mention_map": "mention_map.jsonl", "edges": "edges.jsonl",
         "membership": "membership.jsonl", "persons": "persons.jsonl"}
# derived: person_id -> thuộc tính suy ra (derive.py), không đọc từ file của lô mà tính lúc nạp kèm bản ghi (cli load --records).
KINDS = (*FILES, "derived")


def empty_state():
    return {kind: {} for kind in KINDS}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def edge_key(edge):
    """Hai dòng cạnh giống hệt nhau chỉ tính một lần."""
    return hashlib.sha1(canonical(edge).encode("utf-8")).hexdigest()


def read_batch(directory):
    """Đọc các file đầu vào của một lô (FILES); file thiếu coi như rỗng. Trả (batch, danh sách file đã đọc)."""
    directory = Path(directory)
    batch, found = {}, []
    for kind, filename in FILES.items():
        path = directory / filename
        batch[kind] = list(read_jsonl(path)) if path.exists() else []
        if path.exists():
            found.append(filename)
    return batch, found


def id_map_key(row):
    """Một bản ghi có thể có nhiều node (`record~pN`): khóa là cặp (record_id, node_id), không chỉ record_id."""
    return f"{row['record_id']}|{row['node_id']}"


def apply_batch(state, batch, derived=None):
    """State mới sau khi nạp lô. Không sửa state cũ.

    Node cũ có chung source_ids với BẤT KỲ node nào của lô bị thay (xóa một lần cho cả lô: một bản ghi có hai node người thì
    node thứ hai không được xóa node thứ nhất); id_map của các bản ghi trong lô thay toàn bộ dòng cũ của bản ghi đó;
    mention_map thay dòng cùng khóa. membership.jsonl và persons.jsonl của lô là bản đầy đủ, thay bản cũ; phải đi cùng nhau.
    derived: person_id -> thuộc tính suy ra, thay bản cũ khi có (None: giữ bản cũ).
    """
    new = {kind: dict(state.get(kind, {})) for kind in KINDS}
    sources = {sid for node in batch["nodes"] for sid in node["source_ids"]}
    incoming = {node["node_id"] for node in batch["nodes"]}
    for node_id in [i for i, old in new["nodes"].items() if i in incoming or sources & set(old["source_ids"])]:
        del new["nodes"][node_id]
    for node in batch["nodes"]:
        new["nodes"][node["node_id"]] = node
    records = {row["record_id"] for row in batch["id_map"]}
    for key in [k for k, old in new["id_map"].items() if old["record_id"] in records]:
        del new["id_map"][key]
    for row in batch["id_map"]:
        new["id_map"][id_map_key(row)] = row
    for row in batch["mention_map"]:
        new["mention_map"][row["mention_id"]] = row
    for edge in batch["edges"]:
        new["edges"][edge_key(edge)] = edge
    if bool(batch.get("membership")) != bool(batch.get("persons")):
        raise ValueError("membership.jsonl và persons.jsonl phải đi cùng nhau trong một lô")
    if batch.get("membership"):
        new["membership"] = {row["node_id"]: row for row in batch["membership"]}
        new["persons"] = {row["person_id"]: row for row in batch["persons"]}
    if derived is not None:
        new["derived"] = dict(derived)
    return new


def person_map(state):
    """node_id thành viên -> person_id. Báo lỗi khi bảng gom không khớp nodes hoặc persons (thà không nạp còn hơn nạp sai)."""
    person_of = {node_id: row["person_id"] for node_id, row in state.get("membership", {}).items()}
    grouped = {}
    for node_id, person_id in person_of.items():
        if state["nodes"].get(node_id, {}).get("node_type") != "Person":
            raise ValueError(f"membership: {node_id} không phải node Person trong nodes.jsonl")
        grouped.setdefault(person_id, set()).add(node_id)
    persons = state.get("persons", {})
    if set(grouped) != set(persons) or any(set(persons[p]["node_ids"]) != grouped[p] for p in persons):
        raise ValueError("membership.jsonl và persons.jsonl không khớp nhau")
    return person_of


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
    id_map = ids.record_map(state["id_map"].values())
    flags = {}
    for row in state["id_map"].values():  # cờ của bản ghi gộp từ mọi dòng của nó
        flags.setdefault(row["record_id"], [])
        flags[row["record_id"]] += [f for f in row.get("flags", []) if f not in flags[row["record_id"]]]
    mention_map = {r["mention_id"]: r["target_id"] for r in state["mention_map"].values()}
    person_of = person_map(state)

    def final_id(endpoint):
        found = _endpoint_id(endpoint, id_map, mention_map)
        return person_of.get(found, found)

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
        if not reasons and final_id(edge["source"]) == final_id(edge["target"]):
            reasons.append("source và target là cùng một người sau khi gom (persons.jsonl)")
        edge_reasons[key] = reasons
        if not reasons:
            accepted.append(edge)

    groups = {}
    for edge in accepted:
        relation = ontology.relations[edge["relation_type"]]
        source, target = final_id(edge["source"]), final_id(edge["target"])
        symmetric = bool(relation.get("symmetric"))  # sắp hai đầu SAU khi đổi sang person_id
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
    graph_nodes = {i: {**node, "external": False} for i, node in nodes.items() if i not in person_of}
    derived = state.get("derived", {})
    for person_id, person in state.get("persons", {}).items():
        attributes = {"members": {i: nodes[i]["attributes"] for i in person["node_ids"]}}
        if derived.get(person_id):
            attributes["derived"] = derived[person_id]
        graph_nodes[person_id] = {"node_id": person_id, "node_type": "Person", "name": person["name"],
                                  "aliases": person["aliases"], "attributes": attributes,
                                  "source_ids": person["source_ids"], "external": False}
    external = sorted(used - set(graph_nodes))  # đầu cạnh không phải node của lô cũng không phải người đã gom
    graph_nodes = [node for _, node in sorted(graph_nodes.items())]
    graph_nodes += [merge.external_node(i, observations[i]) for i in external]

    rejected = [{"edge": state["edges"][key], "reason": "; ".join(reasons)}
                for key, reasons in edge_reasons.items() if reasons]
    graph = {"ontology_version": version, "nodes": graph_nodes, "relationships": relationships}
    return graph, rejected, edge_reasons


def build(state, ontology_dir):
    """Tiện ích: đọc ontology từ thư mục rồi dựng graph."""
    return build_graph(state, load_ontology(ontology_dir), ontology_version(ontology_dir))
