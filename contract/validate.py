"""Quy tắc kiểm cạnh dùng chung (docs/contract.md mục 2.9).

Bước 2 (loại node sơ bộ theo path_groups.csv):
  python3 -m contract.validate --ontology ontology --edges out/edges.jsonl \
      --data data/branch_B.jsonl --path-groups contract/path_groups.csv
Bước 4 (loại node cuối cùng):
  python3 -m contract.validate --ontology ontology --edges out/edges.jsonl \
      --nodes out/nodes.jsonl --id-map out/id_map.jsonl --mention-map out/mention_map.jsonl
"""
import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from contract import ids
from contract.make_path_groups import path_levels, read_jsonl, read_path_groups

METHODS = {"metadata", "llm", "model", "manual"}
ENDPOINT_IDS = ("record_id", "node_id", "mention_id")
PERSON = "Person"
UNCLASSIFIED = "Other"          # bản ghi không node nào đã tách đại diện được, chưa phân loại (docs/contract.md mục 2.2)
MISMATCH_FLAG = "name_description_mismatch"
COMPOSITE_FLAG = "composite_name"
RECORD_FLAGS = Path(__file__).resolve().parent / "record_flags.csv"
DESCRIPTION_FIELDS = {"description", "attrs.description"}


@dataclass(frozen=True)
class Ontology:
    node_types: frozenset
    relations: dict


def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or []


def load_ontology(directory):
    directory = Path(directory)
    node_types = frozenset(
        item["name"]
        for filename in ("node_types.yaml", "mention_types.yaml")
        for item in _load_yaml(directory / filename)
    )
    relations = {item["name"]: item for item in _load_yaml(directory / "relation_types.yaml")}
    return Ontology(node_types, relations)


def preliminary_types(records, path_group_rows, record_flag_rows=()):
    """record_id -> loại node sơ bộ theo nhóm attrs.path và record_flags.csv (docs/contract.md mục 2.12).

    Thứ tự ưu tiên: cột node_type của bản ghi, rồi cờ composite_name (là Person), rồi loại của nhóm.
    """
    by_group = {(r["level1"], r["level2"]): r["node_type"] for r in path_group_rows}
    by_record = {}
    for row in record_flag_rows:
        if row.get("node_type"):
            by_record[row["record_id"]] = row["node_type"]
        elif COMPOSITE_FLAG in (row.get("flags") or "").split("|"):
            by_record[row["record_id"]] = "Person"
    return {
        record["id"]: by_record.get(record["id"])
        or by_group.get(path_levels((record.get("attrs") or {}).get("path")), "unknown")
        for record in records
    }


def read_record_flags(path):
    """Các dòng của record_flags.csv; chấp nhận file có BOM."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _endpoint_problem(endpoint):
    found = [key for key in ENDPOINT_IDS if isinstance(endpoint, dict) and key in endpoint]
    if len(found) != 1:
        return "phải có đúng một trong record_id, node_id hoặc mention_id"
    if found[0] != "mention_id":
        return None if endpoint[found[0]] else f"{found[0]} rỗng"
    missing = [k for k in ("mention_id", "name", "node_type") if not endpoint.get(k)]
    return f"mention thiếu {', '.join(missing)}" if missing else None


def _provenance_reasons(provenance):
    if not isinstance(provenance, dict):
        return ["thiếu provenance"]
    reasons = [f"provenance thiếu {k}" for k in ("record_id", "field") if not provenance.get(k)]
    method = provenance.get("method")
    if method not in METHODS:
        reasons.append(f"provenance.method không hợp lệ: {method!r}")
    confidence = provenance.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        reasons.append(f"provenance.confidence phải trong [0, 1]: {confidence!r}")
    if method != "metadata" and not provenance.get("evidence"):
        reasons.append("cạnh từ văn bản thiếu provenance.evidence")
    return reasons


def _flag_reasons(provenance, flags):
    if not isinstance(provenance, dict) or provenance.get("field") not in DESCRIPTION_FIELDS:
        return []
    if MISMATCH_FLAG not in flags.get(provenance.get("record_id"), ()):
        return []
    return [f"mô tả của bản ghi bị cờ {MISMATCH_FLAG}"]


def type_allowed(node_type, allowed):
    """Loại node có đứng được ở một đầu quan hệ không. Other thỏa mọi đầu nhận ít nhất một loại khác Person."""
    return node_type in allowed or (node_type == UNCLASSIFIED and any(t != PERSON for t in allowed))


def validate_edge(edge, ontology, types=None, id_map=None, mention_map=None, flags=None):
    """Danh sách lý do cạnh không hợp lệ; rỗng nghĩa là hợp lệ.

    types: ID sau khi áp map -> loại node. Thiếu hoặc 'unknown' thì không kiểm loại bản ghi.
    flags: record_id -> cờ lỗi dữ liệu trong id_map.
    """
    types = types or {}
    reasons = []
    relation = ontology.relations.get(edge.get("relation_type"))
    if relation is None:
        reasons.append(f"quan hệ không có trong ontology: {edge.get('relation_type')!r}")

    resolved = {}
    for side in ("source", "target"):
        endpoint = edge.get(side)
        problem = _endpoint_problem(endpoint)
        if problem:
            reasons.append(f"{side}: {problem}")
            continue
        mentioned = endpoint.get("node_type") if "mention_id" in endpoint else None
        if mentioned and mentioned not in ontology.node_types:
            reasons.append(f"{side}: loại node chưa khai báo: {mentioned}")
        try:
            resolved[side] = ids.resolve_endpoint(endpoint, id_map, mention_map)
        except ValueError as error:
            reasons.append(f"{side}: {error}")
            continue
        node_type = types.get(resolved[side]) or mentioned
        if relation and node_type and node_type != "unknown" and not type_allowed(node_type, relation[side]["types"]):
            reasons.append(f"{side}: loại {node_type} không được phép cho {edge['relation_type']}")

    if len(resolved) == 2 and resolved["source"] == resolved["target"]:
        reasons.append("cạnh tự nối chính mình")
    provenance = edge.get("provenance")
    return reasons + _provenance_reasons(provenance) + _flag_reasons(provenance, flags or {})


def _read_map(path, key, value):
    return {row[key]: row[value] for row in read_jsonl(path)} if path else {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ontology", required=True)
    parser.add_argument("--edges", required=True)
    parser.add_argument("--data")
    parser.add_argument("--path-groups")
    parser.add_argument("--record-flags", default=str(RECORD_FLAGS),
                        help="chỉ dùng khi có --data và --path-groups")
    parser.add_argument("--nodes")
    parser.add_argument("--id-map")
    parser.add_argument("--mention-map")
    args = parser.parse_args(argv)

    types = {}
    if args.data and args.path_groups:
        types = preliminary_types(read_jsonl(args.data), read_path_groups(args.path_groups),
                                  read_record_flags(args.record_flags))
    if args.nodes:
        types = {node["node_id"]: node["node_type"] for node in read_jsonl(args.nodes)}
    id_map = ids.record_map(read_jsonl(args.id_map)) if args.id_map else {}
    flags = _read_map(args.id_map, "record_id", "flags")
    mention_map = _read_map(args.mention_map, "mention_id", "target_id")
    ontology = load_ontology(args.ontology)

    total = invalid = 0
    for edge in read_jsonl(args.edges):
        total += 1
        reasons = validate_edge(edge, ontology, types, id_map, mention_map, flags)
        if reasons:
            invalid += 1
            print(f"cạnh {total}: {'; '.join(reasons)}")
    print(f"{total - invalid}/{total} cạnh hợp lệ")
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
