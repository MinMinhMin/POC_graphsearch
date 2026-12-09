"""Dựng graph mong đợi từ các lô file theo docs/contract.md mục 2.10, dùng để kiểm fixtures."""
import json

from contract import ids, merge, validate
from contract.make_path_groups import read_jsonl


def _replace_node(nodes, node):
    """Node của lô mới thay mọi node cũ có chung source_ids."""
    for key in [k for k, old in nodes.items() if set(old["source_ids"]) & set(node["source_ids"])]:
        del nodes[key]
    nodes[node["node_id"]] = node


def build_graph(directories, ontology):
    """(node theo ID, quan hệ theo khóa, cạnh bị loại) sau khi nạp lần lượt từng lô."""
    nodes, id_map, flags, mention_map, edges = {}, {}, {}, {}, []
    for directory in directories:
        for node in read_jsonl(directory / "nodes.jsonl"):
            _replace_node(nodes, node)
        for row in read_jsonl(directory / "id_map.jsonl"):
            id_map[row["record_id"]] = row["node_id"]
            flags[row["record_id"]] = row["flags"]
        for row in read_jsonl(directory / "mention_map.jsonl"):
            mention_map[row["mention_id"]] = row["target_id"]
        edges.extend(read_jsonl(directory / "edges.jsonl"))

    types = {node_id: node["node_type"] for node_id, node in nodes.items()}
    groups, rejected, mentions = {}, [], {}
    for edge in edges:
        for side in ("source", "target"):
            if "mention_id" in edge[side]:
                target = ids.resolve_endpoint(edge[side], id_map, mention_map)
                mentions.setdefault(target, []).append((edge[side], edge["provenance"]))
        if validate.validate_edge(edge, ontology, types, id_map, mention_map, flags):
            rejected.append(edge)
            continue
        key = ids.relation_key(
            edge["relation_type"],
            ids.resolve_endpoint(edge["source"], id_map, mention_map),
            ids.resolve_endpoint(edge["target"], id_map, mention_map),
            edge["attributes"]["start_date"],
            ontology.relations[edge["relation_type"]]["symmetric"],
        )
        groups.setdefault(key, []).append(edge)

    graph_nodes = {node_id: {**node, "external": False} for node_id, node in nodes.items()}
    for _, source, target, _ in groups:
        for node_id in (source, target):
            if node_id not in graph_nodes:
                graph_nodes[node_id] = merge.external_node(node_id, mentions[node_id])
    relationships = {
        key: (merge.merge_attributes(items), merge.merge_provenance([e["provenance"] for e in items]))
        for key, items in groups.items()
    }
    return graph_nodes, relationships, rejected


def read_graph(path):
    """(node theo ID, quan hệ theo khóa) của một graph.json."""
    graph = json.loads(path.read_text(encoding="utf-8"))
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    relationships = {
        (r["relation_type"], r["source_id"], r["target_id"], r["attributes"]["start_date"]):
            (r["attributes"], r["provenance"])
        for r in graph["relationships"]
    }
    if len(nodes) != len(graph["nodes"]) or len(relationships) != len(graph["relationships"]):
        raise ValueError(f"{path}: trùng node hoặc trùng khóa quan hệ")
    return nodes, relationships
