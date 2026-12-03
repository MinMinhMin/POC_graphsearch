"""Kiểm file khởi đầu trên main: schema, ontology, fixtures, kịch bản truy vấn."""
import json
import unittest
from itertools import islice
from pathlib import Path

import jsonschema
import yaml

from contract import ids, validate
from contract.make_path_groups import read_jsonl, read_path_groups

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "contract" / "schemas"
FIXTURES = ROOT / "fixtures"
DATA = ROOT / "data" / "branch_B.jsonl"

POC_RELATIONS = {"works_for", "owns", "participates_in", "subsidiary_of", "develops", "organizes", "hosts"}


def schema(name):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def lines(name):
    return list(read_jsonl(FIXTURES / name))


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


class Schemas(unittest.TestCase):
    def check(self, name, instance):
        jsonschema.Draft202012Validator(schema(name)).validate(instance)

    def test_every_schema_is_well_formed(self):
        found = sorted(SCHEMAS.glob("*.schema.json"))
        self.assertEqual(len(found), 14)
        for path in found:
            jsonschema.Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))

    def test_ontology_on_main_and_in_fixtures(self):
        for directory in (ROOT / "ontology", FIXTURES):
            self.check("node_types", load_yaml(directory / "node_types.yaml"))
            self.check("node_types", load_yaml(directory / "mention_types.yaml"))
            self.check("relation_types", load_yaml(directory / "relation_types.yaml"))

    def test_scenarios(self):
        self.check("scenarios", load_yaml(ROOT / "queries" / "scenarios.yaml"))

    def test_fixture_files(self):
        for filename, name in [
            ("records.jsonl", "record"), ("nodes.jsonl", "node"), ("id_map.jsonl", "id_map"),
            ("edges.jsonl", "edge"), ("mention_map.jsonl", "mention_map"),
            ("rejected_edges.jsonl", "rejected_edge"),
        ]:
            rows = lines(filename)
            self.assertTrue(rows, filename)
            for row in rows:
                self.check(name, row)
        self.check("graph", json.loads((FIXTURES / "graph.json").read_text(encoding="utf-8")))

    @unittest.skipUnless(DATA.exists(), "chưa có data/branch_B.jsonl")
    def test_real_data_matches_record_schema(self):
        validator = jsonschema.Draft202012Validator(schema("record"))
        for row in islice(read_jsonl(DATA), 2000):
            validator.validate(row)


class InitialOntology(unittest.TestCase):
    def test_only_poc_example_relations_and_every_type_declared(self):
        ontology = validate.load_ontology(ROOT / "ontology")
        self.assertEqual(set(ontology.relations), POC_RELATIONS)
        self.assertEqual(ontology.node_types, {"Person", "Company", "Event", "Project"})
        for relation in ontology.relations.values():
            for side in ("source", "target"):
                self.assertLessEqual(set(relation[side]["types"]), ontology.node_types)


class FixtureConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {r["id"]: r for r in lines("records.jsonl")}
        cls.nodes = {n["node_id"]: n for n in lines("nodes.jsonl")}
        cls.id_rows = lines("id_map.jsonl")
        cls.id_map = {r["record_id"]: r["node_id"] for r in cls.id_rows}
        cls.edges = lines("edges.jsonl")
        cls.mention_map = {r["mention_id"]: r["target_id"] for r in lines("mention_map.jsonl")}
        cls.graph = json.loads((FIXTURES / "graph.json").read_text(encoding="utf-8"))
        cls.ontology = validate.load_ontology(FIXTURES)
        cls.mentions = {
            e[side]["mention_id"]: (e[side], e["provenance"]["record_id"])
            for e in cls.edges for side in ("source", "target") if "mention_id" in e[side]
        }

    def valid_and_rejected(self):
        types = {node_id: n["node_type"] for node_id, n in self.nodes.items()}
        valid, rejected = [], []
        for edge in self.edges:
            bad = validate.validate_edge(edge, self.ontology, types, self.id_map, self.mention_map)
            (rejected if bad else valid).append(edge)
        return valid, rejected

    def test_every_record_belongs_to_exactly_one_node(self):
        self.assertEqual(sorted(r["record_id"] for r in self.id_rows), sorted(self.records))
        for node_id, node in self.nodes.items():
            group = [record for record, target in self.id_map.items() if target == node_id]
            self.assertEqual(ids.node_id(group), node_id)
            self.assertEqual(sorted(node["source_ids"]), sorted(group))
        self.assertEqual(set(self.id_map.values()), set(self.nodes))

    @unittest.skipUnless(DATA.exists(), "chưa có data/branch_B.jsonl")
    def test_records_are_copied_unchanged_from_data(self):
        found = {r["id"]: r for r in read_jsonl(DATA) if r["id"] in self.records}
        self.assertEqual(found, self.records)

    def test_mention_ids_follow_the_id_rule(self):
        for mention_id, (endpoint, record_id) in self.mentions.items():
            self.assertEqual(ids.mention_id(endpoint["node_type"], endpoint["name"], record_id), mention_id)

    def test_mention_map_points_to_existing_targets(self):
        for source, target in self.mention_map.items():
            self.assertIn(source, self.mentions)
            self.assertTrue(target in self.nodes or target in self.mentions, target)

    def test_evidence_from_data_is_verbatim(self):
        checked = 0
        for edge in self.edges:
            record = self.records.get(edge["provenance"]["record_id"])
            if record:
                self.assertIn(edge["provenance"]["evidence"], record[edge["provenance"]["field"]])
                checked += 1
        self.assertGreaterEqual(checked, 3)

    def test_evidence_from_poc_is_verbatim(self):
        poc = (ROOT / "POC.md").read_text(encoding="utf-8")
        quoted = [e for e in self.edges if e["provenance"]["record_id"] == "POC.md"]
        self.assertTrue(quoted)
        for edge in quoted:
            self.assertIn(edge["provenance"]["evidence"], poc)

    def test_all_edges_pass_step_2_with_preliminary_types(self):
        groups = read_path_groups(ROOT / "contract" / "path_groups.csv")
        types = validate.preliminary_types(self.records.values(), groups)
        for edge in self.edges:
            self.assertEqual(validate.validate_edge(edge, self.ontology, types), [])

    def test_step_4_rejects_exactly_the_listed_edges(self):
        _, rejected = self.valid_and_rejected()
        self.assertEqual(rejected, [row["edge"] for row in lines("rejected_edges.jsonl")])

    def test_graph_is_the_valid_edges_merged_by_relation_key(self):
        valid, _ = self.valid_and_rejected()
        expected = {}
        for edge in valid:
            key = ids.relation_key(
                edge["relation_type"],
                ids.resolve_endpoint(edge["source"], self.id_map, self.mention_map),
                ids.resolve_endpoint(edge["target"], self.id_map, self.mention_map),
                edge["attributes"]["start_date"],
                self.ontology.relations[edge["relation_type"]]["symmetric"],
            )
            expected.setdefault(key, []).append(edge["provenance"])
        actual = {
            ids.relation_key(r["relation_type"], r["source_id"], r["target_id"], r["attributes"]["start_date"]):
                r["provenance"]
            for r in self.graph["relationships"]
        }
        self.assertEqual(actual, expected)
        self.assertEqual(len(self.graph["relationships"]), len(actual))

    def test_graph_nodes_are_record_nodes_plus_external_mentions(self):
        graph_nodes = {n["node_id"]: n for n in self.graph["nodes"]}
        self.assertEqual(len(graph_nodes), len(self.graph["nodes"]))
        external = {
            ids.resolve_endpoint(endpoint, self.id_map, self.mention_map)
            for endpoint, _ in self.mentions.values()
        } - set(self.nodes)
        self.assertEqual({k for k, n in graph_nodes.items() if n["external"]}, external)
        self.assertEqual({k for k, n in graph_nodes.items() if not n["external"]}, set(self.nodes))
        for relationship in self.graph["relationships"]:
            self.assertIn(relationship["source_id"], graph_nodes)
            self.assertIn(relationship["target_id"], graph_nodes)

    def test_seed_scenarios_are_answerable_on_fixture_graph(self):
        names = {n["node_id"]: n["name"] for n in self.graph["nodes"]}
        for scenario in load_yaml(ROOT / "queries" / "scenarios.yaml"):
            current = {k for k, name in names.items() if name == scenario["params"]["person"]}
            for step in scenario["relation_chain"]:
                reverse, relation = step.startswith("^"), step.lstrip("^")
                start, end = ("target_id", "source_id") if reverse else ("source_id", "target_id")
                current = {r[end] for r in self.graph["relationships"]
                           if r["relation_type"] == relation and r[start] in current}
            self.assertEqual(sorted(names[k] for k in current), sorted(scenario["expected"]), scenario["id"])


if __name__ == "__main__":
    unittest.main()
