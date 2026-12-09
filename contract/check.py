"""Kiểm cấu trúc và liên kết giữa các file của một thư mục (docs/contract.md mục 2.11).

  python3 -m contract.check --dir out --data data/branch_B.jsonl
  python3 -m contract.check --dir fixtures
  python3 -m contract.check --dir fixtures/update --ontology fixtures
  python3 -m contract.check --dir queries
  python3 -m contract.check --dir eval/relation --data data/branch_B.jsonl

Chỉ kiểm file có mặt trong thư mục. Loại node hai đầu cạnh trong edges.jsonl do contract.validate kiểm.
--ontology mặc định là chính thư mục nếu có relation_types.yaml, không thì ontology/.
--data mặc định là records.jsonl trong thư mục nếu có.
Nếu thư mục có id_map.jsonl: mọi cờ khai trong --record-flags (mặc định contract/record_flags.csv)
cho bản ghi nằm trong id_map phải có trong flags của dòng đó.
Mã thoát: 0 đạt, 1 có lỗi, 2 không có file nào để kiểm.
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema
import yaml

from contract import ids, merge
from contract.make_path_groups import read_jsonl
from contract.validate import DESCRIPTION_FIELDS, MISMATCH_FLAG, type_allowed

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = Path(__file__).resolve().parent / "schemas"
RECORD_FLAGS = Path(__file__).resolve().parent / "record_flags.csv"
ONTOLOGY_FILES = {
    "node_types.yaml": "node_types",
    "mention_types.yaml": "node_types",
    "relation_types.yaml": "relation_types",
}
ROW_FILES = {
    "records.jsonl": "record",
    "nodes.jsonl": "node",
    "id_map.jsonl": "id_map",
    "edges.jsonl": "edge",
    "mention_map.jsonl": "mention_map",
    "rejected_edges.jsonl": "rejected_edge",
    "candidates.jsonl": "candidate",
}
LABEL_SCHEMAS = {"entity": "entity_label", "relation": "relation_label"}
OTHER_FILES = ("labels.jsonl", "graph.json", "scenarios.yaml")
SHOWN = 50


@dataclass
class Result:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    checked: list = field(default_factory=list)


@dataclass
class Types:
    record_types: set
    node_types: set
    relations: dict


def field_texts(record, name):
    """Các chuỗi trong trường nguồn (đường dẫn chấm, ví dụ attrs.where); None nếu không có trường."""
    value = record
    for part in name.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]


def _canonical(edge):
    return json.dumps(edge, ensure_ascii=False, sort_keys=True)


def _resolved_key(edge, relations, id_map, mention_map):
    relation = relations.get(edge["relation_type"])
    return ids.relation_key(
        edge["relation_type"],
        ids.resolve_endpoint(edge["source"], id_map, mention_map),
        ids.resolve_endpoint(edge["target"], id_map, mention_map),
        edge["attributes"].get("start_date"),
        bool(relation and relation["symmetric"]),
    )


class _Checker:
    def __init__(self, directory):
        self.directory = directory.resolve()
        self.result = Result()
        self._validators = {}

    def error(self, where, message):
        self.result.errors.append(f"{where}: {message}")

    def duplicates(self, where, values, label):
        for value, count in Counter(values).items():
            if count > 1:
                self.error(where, f"trùng {label}: {value}")

    def _seen(self, path, name):
        if path.resolve().is_relative_to(self.directory):
            self.result.checked.append(name)

    def matches(self, schema, instance, where):
        if schema not in self._validators:
            text = (SCHEMAS / f"{schema}.schema.json").read_text(encoding="utf-8")
            self._validators[schema] = jsonschema.Draft202012Validator(json.loads(text))
        found = list(self._validators[schema].iter_errors(instance))
        for problem in found[:3]:
            at = "/".join(str(part) for part in problem.absolute_path)
            self.error(where, f"sai cấu trúc{' tại ' + at if at else ''}: {problem.message[:200]}")
        return not found

    def rows(self, name, schema):
        """[(số dòng, dòng)] đúng schema; None nếu không có file."""
        path = self.directory / name
        if not path.is_file():
            return None
        self._seen(path, name)
        good = []
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError as error:
                    self.error(f"{name}:{number}", f"JSON không hợp lệ: {error}")
                    continue
                if self.matches(schema, row, f"{name}:{number}"):
                    good.append((number, row))
        return good

    def document(self, path, name, schema):
        """Nội dung file JSON hoặc YAML đúng schema; None nếu không có hoặc hỏng."""
        if not path.is_file():
            return None
        self._seen(path, name)
        kind = "YAML" if path.suffix == ".yaml" else "JSON"
        try:
            text = path.read_text(encoding="utf-8")
            data = (yaml.safe_load(text) or []) if kind == "YAML" else json.loads(text)
        except (ValueError, yaml.YAMLError) as error:
            self.error(name, f"{kind} không hợp lệ: {' '.join(str(error).split())[:200]}")
            return None
        return data if self.matches(schema, data, name) else None

    def ontology(self, directory):
        found = {}
        for name, schema in ONTOLOGY_FILES.items():
            if not (directory / name).is_file():
                self.error(name, f"không có trong {directory}")
                continue
            found[name] = self.document(directory / name, name, schema)
        if len(found) < len(ONTOLOGY_FILES) or any(items is None for items in found.values()):
            return None

        for name, items in found.items():
            self.duplicates(name, [item["name"] for item in items], "tên")
        record_types = {item["name"] for item in found["node_types.yaml"]}
        mention_types = {item["name"] for item in found["mention_types.yaml"]}
        for name in sorted(record_types & mention_types):
            self.result.warnings.append(
                f"{name} có ở cả node_types.yaml và mention_types.yaml; nên bỏ khỏi mention_types.yaml")
        node_types = record_types | mention_types
        relations = {item["name"]: item for item in found["relation_types.yaml"]}
        for name, relation in relations.items():
            for side in ("source", "target"):
                for node_type in sorted(set(relation[side]["types"]) - node_types):
                    self.error("relation_types.yaml", f"{name} dùng loại node chưa khai báo: {node_type}")
        return Types(record_types, node_types, relations)

    def scenarios(self, items, types):
        self.duplicates("scenarios.yaml", [item["id"] for item in items], "id kịch bản")
        for item in items:
            if types is None or item["status"] != "supported":
                continue
            for step in item["relation_chain"]:
                if step.lstrip("^") not in types.relations:
                    self.error("scenarios.yaml", f"{item['id']} dùng quan hệ chưa khai báo: {step.lstrip('^')}")

    def entity(self, nodes, id_rows, record_ids, types):
        if nodes is not None:
            self.duplicates("nodes.jsonl", [node["node_id"] for _, node in nodes], "node_id")
            for number, node in nodes:
                where = f"nodes.jsonl:{number}"
                if types and node["node_type"] not in types.record_types:
                    self.error(where, f"node_type không có trong node_types.yaml: {node['node_type']}")
                if not ids.is_node_id_of(node["node_id"], node["source_ids"]):
                    self.error(where, "node_id phải là record_id nhỏ nhất trong source_ids, hoặc node tách ra "
                                      "<record_id>~p|o|l<số>")
        if id_rows is None:
            return
        self.duplicates("id_map.jsonl", [f"{row['record_id']} -> {row['node_id']}" for _, row in id_rows],
                        "dòng (record_id, node_id)")
        subjects = Counter(row["record_id"] for _, row in id_rows if row.get("role", "subject") == "subject")
        for record_id, count in sorted(subjects.items()):
            if count > 1:
                self.error("id_map.jsonl", f"bản ghi {record_id} có {count} dòng subject, chỉ được một")
        if nodes is not None:
            known = {node["node_id"] for _, node in nodes}
            members = defaultdict(set)
            for number, row in id_rows:
                members[row["node_id"]].add(row["record_id"])
                if row["node_id"] not in known:
                    self.error(f"id_map.jsonl:{number}", f"node_id không có trong nodes.jsonl: {row['node_id']}")
            for number, node in nodes:
                if set(node["source_ids"]) != members.get(node["node_id"], set()):
                    self.error(f"nodes.jsonl:{number}", "source_ids không khớp id_map.jsonl")
        if record_ids is not None:
            mapped = {row["record_id"] for _, row in id_rows}
            for ids_found, message in ((record_ids - mapped, "thiếu {} bản ghi của data"),
                                       (mapped - record_ids, "có {} record_id không có trong data")):
                if ids_found:
                    self.error("id_map.jsonl", f"{message.format(len(ids_found))}, ví dụ {sorted(ids_found)[:3]}")

    def record_flags(self, path, id_rows):
        """Cờ khai trong record_flags.csv phải có trong id_map.jsonl (docs/contract.md mục 2.12)."""
        name = "record_flags.csv"
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                absent = {"record_id", "flags"} - set(reader.fieldnames or ())
                if absent:
                    self.error(name, f"thiếu cột: {', '.join(sorted(absent))}")
                    return
                declared = {row["record_id"]: [x for x in (row["flags"] or "").split("|") if x] for row in reader}
        except (OSError, ValueError, csv.Error) as error:
            self.error(name, f"không đọc được: {error}")
            return
        for number, row in id_rows:
            for flag in declared.get(row["record_id"], ()):
                if flag not in row["flags"]:
                    self.error(f"id_map.jsonl:{number}", f"thiếu cờ {flag} đã khai trong {name}")

    def edges(self, edges, id_rows, record_ids, records):
        mapping = ids.record_map(row for _, row in id_rows) if id_rows is not None else {}
        nodes_known = {row["node_id"] for _, row in id_rows} if id_rows is not None else None
        known = set(mapping) | nodes_known if id_rows is not None else record_ids
        for number, edge in edges:
            where = f"edges.jsonl:{number}"
            provenance = edge["provenance"]
            for side in ("source", "target"):
                endpoint = edge[side]
                if "node_id" in endpoint:
                    if nodes_known is not None and endpoint["node_id"] not in nodes_known:
                        self.error(where, f"{side}: node_id không tồn tại: {endpoint['node_id']}")
                elif "record_id" in endpoint:
                    key = endpoint["record_id"]
                    if known is not None and key not in known and (id_rows is not None or ids.record_of_node(key) not in known):
                        self.error(where, f"{side}: record_id không tồn tại: {key}")
                    elif mapping.get(key, key) is None:
                        self.error(where, f"{side}: bản ghi {key} ứng với nhiều node người, phải ghi node_id")
                elif endpoint["mention_id"] != ids.mention_id(
                        endpoint["node_type"], endpoint["name"], provenance["record_id"]):
                    self.error(where, f"{side}: mention_id không theo quy tắc trong ids.py")
            if record_ids is None:
                continue
            record = records.get(provenance["record_id"])
            if record is None:
                if provenance["method"] != "manual":
                    self.error(where, f"provenance.record_id không có trong data: {provenance['record_id']}")
                continue
            texts = field_texts(record, provenance["field"])
            if texts is None:
                self.error(where, f"provenance.field không có trong bản ghi: {provenance['field']}")
            elif provenance["method"] != "metadata" and not any(provenance["evidence"] in t for t in texts):
                self.error(where, "evidence không trích nguyên văn từ trường nguồn")

    def mention_map(self, rows, edges, nodes):
        self.duplicates("mention_map.jsonl", [row["mention_id"] for _, row in rows], "mention_id")
        mentions = None if edges is None else {
            edge[side]["mention_id"]: edge[side]["node_type"]
            for _, edge in edges for side in ("source", "target") if "mention_id" in edge[side]
        }
        node_ids = None if nodes is None else {node["node_id"] for _, node in nodes}
        mapping = {row["mention_id"]: row["target_id"] for _, row in rows}
        for number, row in rows:
            where = f"mention_map.jsonl:{number}"
            source, target = row["mention_id"], row["target_id"]
            if mentions is not None and source not in mentions:
                self.error(where, f"mention_id không có trong edges.jsonl: {source}")
            if target.startswith("m:"):
                if mentions is not None and target not in mentions:
                    self.error(where, f"target_id không có trong edges.jsonl: {target}")
                elif mentions is not None and source in mentions and mentions[source] != mentions[target]:
                    self.error(where, f"nối hai mention khác loại: {mentions[source]} -> {mentions[target]}")
            elif node_ids is not None and target not in node_ids:
                self.error(where, f"target_id không có trong nodes.jsonl: {target}")
            try:
                ids.resolve_endpoint({"mention_id": source}, None, mapping)
            except ValueError as error:
                self.error(where, str(error))

    def rejected(self, rows, edges):
        known = {_canonical(edge) for _, edge in edges}
        for number, row in rows:
            if _canonical(row["edge"]) not in known:
                self.error(f"rejected_edges.jsonl:{number}", "cạnh bị loại không có trong edges.jsonl")

    def graph(self, graph, types, nodes, id_rows, edges, mention_rows, rejected_rows):
        name = "graph.json"
        self.duplicates(name, [node["node_id"] for node in graph["nodes"]], "node_id")
        by_id = {node["node_id"]: node for node in graph["nodes"]}
        for node_id, node in by_id.items():
            if types and node["node_type"] not in types.node_types:
                self.error(name, f"node {node_id}: loại chưa khai báo: {node['node_type']}")
            if node["external"]:
                if not node_id.startswith("m:") or node["source_ids"]:
                    self.error(name, f"node ngoài {node_id} phải dùng mention_id đại diện và source_ids rỗng")
            elif not node["source_ids"] or node_id != min(node["source_ids"]):
                self.error(name, f"node {node_id}: node_id phải là record_id nhỏ nhất trong source_ids")

        flags = {row["record_id"]: row["flags"] for _, row in id_rows or []}
        evidence, used = {}, set()
        for relationship in graph["relationships"]:
            kind, source, target = (relationship[k] for k in ("relation_type", "source_id", "target_id"))
            label = f"{kind} {source} -> {target}"
            used.update((source, target))
            relation = types.relations.get(kind) if types else None
            if types and relation is None:
                self.error(name, f"{label}: quan hệ chưa khai báo")
            for side, node_id in (("source", source), ("target", target)):
                if node_id not in by_id:
                    self.error(name, f"{label}: {node_id} không có trong nodes")
                elif relation and not type_allowed(by_id[node_id]["node_type"], relation[side]["types"]):
                    self.error(name, f"{label}: loại {by_id[node_id]['node_type']} không được phép ở {side}")
            if source == target:
                self.error(name, f"{label}: tự nối chính mình")
            symmetric = bool(relation and relation["symmetric"])
            if symmetric and source > target:
                self.error(name, f"{label}: quan hệ đối xứng phải có source_id nhỏ hơn target_id")
            key = ids.relation_key(kind, source, target, relationship["attributes"].get("start_date"), symmetric)
            if key in evidence:
                self.error(name, f"{label}: trùng khóa quan hệ")
            observed = [merge.provenance_key(p) for p in relationship["provenance"]]
            if len(observed) != len(set(observed)):
                self.error(name, f"{label}: bằng chứng bị lặp")
            evidence.setdefault(key, set()).update(observed)
            for item in relationship["provenance"]:
                if item["field"] in DESCRIPTION_FIELDS and MISMATCH_FLAG in flags.get(item["record_id"], ()):
                    self.error(name, f"{label}: dùng mô tả của bản ghi bị cờ {MISMATCH_FLAG}")

        for node_id, node in by_id.items():
            if node["external"] and node_id not in used:
                self.error(name, f"node ngoài {node_id} không có quan hệ nào")
        for _, node in nodes or []:
            found = by_id.get(node["node_id"])
            if found is None or found["external"] or found["node_type"] != node["node_type"]:
                self.error(name, f"thiếu hoặc khác loại so với nodes.jsonl: {node['node_id']}")

        if edges is None or id_rows is None or mention_rows is None:
            return
        id_map = ids.record_map(row for _, row in id_rows)
        mention_map = {row["mention_id"]: row["target_id"] for _, row in mention_rows}
        skipped = {_canonical(row["edge"]) for _, row in rejected_rows or []}
        for number, edge in edges:
            if _canonical(edge) in skipped:
                continue
            try:
                key = _resolved_key(edge, types.relations if types else {}, id_map, mention_map)
            except ValueError:
                continue  # mention_map bị vòng, đã báo ở trên
            if merge.provenance_key(edge["provenance"]) not in evidence.get(key, ()):
                self.error(name, f"thiếu cạnh {edge['relation_type']} ở dòng {number} của edges.jsonl: "
                                 "không có trong graph và không nằm trong rejected_edges.jsonl")

    def load_data(self, path, wanted):
        """(mọi record_id, bản ghi theo ID cho các ID trong wanted)."""
        record_ids, records = set(), {}
        try:
            for record in read_jsonl(path):
                record_ids.add(record["id"])
                if record["id"] in wanted:
                    records[record["id"]] = record
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.error(str(path), f"không đọc được data: {error}")
            return None, {}
        return record_ids, records


def check_directory(directory, ontology_dir=None, data=None, record_flags=None):
    directory = Path(directory)
    checker = _Checker(directory)
    known = [*ONTOLOGY_FILES, *ROW_FILES, *OTHER_FILES]
    reports = sorted(directory.glob("reports/*.json"))
    if not reports and not any((directory / name).is_file() for name in known):
        return checker.result
    if ontology_dir is None:
        ontology_dir = directory if (directory / "relation_types.yaml").is_file() else ROOT / "ontology"
    if data is None and (directory / "records.jsonl").is_file():
        data = directory / "records.jsonl"

    types = checker.ontology(Path(ontology_dir))
    rows = {name: checker.rows(name, schema) for name, schema in ROW_FILES.items()}
    if (directory / "labels.jsonl").is_file():
        schema = LABEL_SCHEMAS.get(directory.resolve().name)
        if schema:
            checker.rows("labels.jsonl", schema)
        else:
            checker.result.warnings.append("labels.jsonl chỉ được kiểm khi nằm trong thư mục entity/ hoặc relation/")
    for path in reports:
        checker.document(path, f"reports/{path.name}", "report")

    nodes, id_rows, edges = rows["nodes.jsonl"], rows["id_map.jsonl"], rows["edges.jsonl"]
    mention_rows, rejected_rows = rows["mention_map.jsonl"], rows["rejected_edges.jsonl"]
    record_ids, records = None, {}
    if data is not None:
        record_ids, records = checker.load_data(data, {e["provenance"]["record_id"] for _, e in edges or []})

    checker.entity(nodes, id_rows, record_ids, types)
    if id_rows is not None:
        checker.record_flags(Path(record_flags or RECORD_FLAGS), id_rows)
    if edges is not None:
        checker.edges(edges, id_rows, record_ids, records)
    if mention_rows is not None:
        checker.mention_map(mention_rows, edges, nodes)
    if rejected_rows is not None and edges is not None:
        checker.rejected(rejected_rows, edges)
    graph = checker.document(directory / "graph.json", "graph.json", "graph")
    if graph is not None:
        checker.graph(graph, types, nodes, id_rows, edges, mention_rows, rejected_rows)
    scenarios = checker.document(directory / "scenarios.yaml", "scenarios.yaml", "scenarios")
    if scenarios is not None:
        checker.scenarios(scenarios, types)
    return checker.result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--ontology")
    parser.add_argument("--data")
    parser.add_argument("--record-flags")
    args = parser.parse_args(argv)

    result = check_directory(args.dir, args.ontology, args.data, args.record_flags)
    if not result.checked:
        print(f"không có file nào để kiểm trong {args.dir}")
        return 2
    print("đã kiểm: " + ", ".join(result.checked))
    for warning in result.warnings:
        print(f"cảnh báo: {warning}")
    for error in result.errors[:SHOWN]:
        print(f"lỗi: {error}")
    if len(result.errors) > SHOWN:
        print(f"... còn {len(result.errors) - SHOWN} lỗi nữa")
    print(f"{len(result.errors)} lỗi, {len(result.warnings)} cảnh báo")
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
