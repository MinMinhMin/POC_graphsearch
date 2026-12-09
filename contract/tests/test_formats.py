"""Kiểm file khởi đầu trên main: schema, ontology, fixtures, kịch bản truy vấn."""
import json
import unittest
from itertools import islice
from pathlib import Path

import jsonschema
import yaml

from contract import ids, validate
from contract.make_path_groups import read_jsonl, read_path_groups
from contract.tests.reference_graph import build_graph, read_graph

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "contract" / "schemas"
FIXTURES = ROOT / "fixtures"
UPDATE = FIXTURES / "update"
SYNTHETIC = "fx-"  # tiền tố ID của bản ghi giả trong fixtures
DATA = ROOT / "data" / "branch_B.jsonl"

POC_RELATIONS = {"works_for", "owns", "participates_in", "subsidiary_of", "develops", "organizes", "hosts"}
POC_NODE_TYPES = {"Person", "Company", "Event", "Project"}
BASE_SCHEMAS = {
    "record", "node_types", "relation_types", "node", "id_map", "candidate", "edge", "mention_map",
    "graph", "rejected_edge", "scenarios", "entity_label", "relation_label", "report",
}


def scenario(**changes):
    base = {"id": "X", "group": "", "question": "q?", "relation_chain": ["works_for"], "params": {},
            "query": "", "expected": [], "status": "supported", "reason": ""}
    return [{**base, **changes}]


def schema(name):
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def lines(name, directory=FIXTURES):
    return list(read_jsonl(directory / name))


def field_value(record, field):
    for part in field.split("."):
        record = record[part]
    return record


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


class Schemas(unittest.TestCase):
    def check(self, name, instance):
        jsonschema.Draft202012Validator(schema(name)).validate(instance)

    def test_every_schema_is_well_formed(self):
        found = sorted(SCHEMAS.glob("*.schema.json"))
        self.assertLessEqual(BASE_SCHEMAS, {path.name.removesuffix(".schema.json") for path in found})
        for path in found:
            jsonschema.Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))

    def test_ontology_on_main_and_in_fixtures(self):
        for directory in (ROOT / "ontology", FIXTURES):
            self.check("node_types", load_yaml(directory / "node_types.yaml"))
            self.check("node_types", load_yaml(directory / "mention_types.yaml"))
            self.check("relation_types", load_yaml(directory / "relation_types.yaml"))

    def test_scenarios(self):
        for directory in (ROOT / "queries", FIXTURES):
            self.check("scenarios", load_yaml(directory / "scenarios.yaml"))

    def test_unsupported_scenario_may_have_no_relation_chain(self):
        self.check("scenarios", scenario(relation_chain=[], status="unsupported", reason="không phải chuỗi quan hệ"))

    def test_supported_scenario_needs_a_relation_chain(self):
        with self.assertRaises(jsonschema.ValidationError):
            self.check("scenarios", scenario(relation_chain=[]))

    def test_unsupported_scenario_needs_a_reason(self):
        with self.assertRaises(jsonschema.ValidationError):
            self.check("scenarios", scenario(status="unsupported", reason=""))

    def test_fixture_files(self):
        for directory in (FIXTURES, UPDATE):
            for filename, name in [
                ("records.jsonl", "record"), ("nodes.jsonl", "node"), ("id_map.jsonl", "id_map"),
                ("edges.jsonl", "edge"), ("mention_map.jsonl", "mention_map"),
                ("rejected_edges.jsonl", "rejected_edge"),
            ]:
                rows = lines(filename, directory)
                if directory == FIXTURES:
                    self.assertTrue(rows, filename)
                for row in rows:
                    self.check(name, row)
            self.check("graph", json.loads((directory / "graph.json").read_text(encoding="utf-8")))

    @unittest.skipUnless(DATA.exists(), "chưa có data/branch_B.jsonl")
    def test_real_data_matches_record_schema(self):
        validator = jsonschema.Draft202012Validator(schema("record"))
        for row in islice(read_jsonl(DATA), 2000):
            validator.validate(row)


class MainOntology(unittest.TestCase):
    """Ontology trên main được mở rộng tự do; chỉ giữ phần khởi đầu và tính nhất quán."""

    def test_keeps_poc_examples_and_declares_every_type_used(self):
        ontology = validate.load_ontology(ROOT / "ontology")
        self.assertLessEqual(POC_RELATIONS, set(ontology.relations))
        self.assertLessEqual(POC_NODE_TYPES, ontology.node_types)
        for relation in ontology.relations.values():
            for side in ("source", "target"):
                self.assertLessEqual(set(relation[side]["types"]), ontology.node_types)

    def test_path_groups_only_say_person_or_other(self):
        used = {row["node_type"] for row in read_path_groups(ROOT / "contract" / "path_groups.csv")}
        self.assertLessEqual(used, {"Person", "Other", "unknown"})

    def test_path_group_types_are_declared_node_types(self):
        declared = {item["name"] for item in load_yaml(ROOT / "ontology" / "node_types.yaml")}
        used = {row["node_type"] for row in read_path_groups(ROOT / "contract" / "path_groups.csv")}
        self.assertLessEqual(used, declared | {"unknown"})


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
        real = {k: v for k, v in self.records.items() if not k.startswith(SYNTHETIC)}
        found = {r["id"]: r for r in read_jsonl(DATA) if r["id"] in real}
        self.assertEqual(found, real)

    def test_mention_ids_follow_the_id_rule(self):
        for edge in self.edges + lines("edges.jsonl", UPDATE):
            for side in ("source", "target"):
                endpoint = edge[side]
                if "mention_id" in endpoint:
                    expected = ids.mention_id(endpoint["node_type"], endpoint["name"], edge["provenance"]["record_id"])
                    self.assertEqual(endpoint["mention_id"], expected, endpoint["name"])

    def test_mention_map_points_to_existing_targets(self):
        for source, target in self.mention_map.items():
            self.assertIn(source, self.mentions)
            self.assertTrue(target in self.nodes or target in self.mentions, target)

    def test_evidence_from_records_is_verbatim(self):
        records = {**self.records, **{r["id"]: r for r in lines("records.jsonl", UPDATE)}}
        checked = 0
        for edge in self.edges + lines("edges.jsonl", UPDATE):
            record = records.get(edge["provenance"]["record_id"])
            if record:
                self.assertIn(edge["provenance"]["evidence"], field_value(record, edge["provenance"]["field"]))
                checked += 1
        self.assertGreaterEqual(checked, 3)

    def test_evidence_from_poc_is_verbatim(self):
        # nhãn "POC.md" của đề bài nằm trong provenance và mention_id của fixtures; đề bài nay ở docs/brief.md
        poc = (ROOT / "docs/brief.md").read_text(encoding="utf-8")
        quoted = [e for e in self.edges if e["provenance"]["record_id"] == "POC.md"]
        self.assertTrue(quoted)
        for edge in quoted:
            self.assertIn(edge["provenance"]["evidence"], poc)

    def test_all_edges_pass_step_2_with_preliminary_types(self):
        groups = read_path_groups(FIXTURES / "path_groups.csv")
        types = validate.preliminary_types(self.records.values(), groups)
        for edge in self.edges:
            self.assertEqual(validate.validate_edge(edge, self.ontology, types), [])

    def test_step_4_rejects_exactly_the_listed_edges(self):
        _, _, rejected = build_graph([FIXTURES], self.ontology)
        self.assertEqual(rejected, [row["edge"] for row in lines("rejected_edges.jsonl")])

    def test_graph_follows_the_merge_rules(self):
        nodes, relationships, _ = build_graph([FIXTURES], self.ontology)
        self.assertEqual(read_graph(FIXTURES / "graph.json"), (nodes, relationships))

    def relationships(self, relation_type):
        return [r for r in self.graph["relationships"] if r["relation_type"] == relation_type]

    def test_every_fixture_relation_type_has_a_relationship(self):
        used = {r["relation_type"] for r in self.graph["relationships"]}
        self.assertEqual(set(self.ontology.relations) - used, set())

    def test_symmetric_observations_in_both_directions_become_one_relationship(self):
        spouses = self.relationships("spouse_of")
        self.assertEqual(len(spouses), 1)
        self.assertLess(spouses[0]["source_id"], spouses[0]["target_id"])
        self.assertEqual(len(spouses[0]["provenance"]), 2)

    def test_edge_from_a_flagged_description_is_rejected_and_creates_no_node(self):
        names = {n["name"] for n in self.graph["nodes"]}
        self.assertNotIn("Công ty Mẫu B", names)
        self.assertIn("Công ty Mẫu C", names)
        reasons = [row["reason"] for row in lines("rejected_edges.jsonl")]
        self.assertTrue(any("name_description_mismatch" in reason for reason in reasons), reasons)

    def test_start_date_separates_relationships_and_conflicting_roles_are_recorded(self):
        jobs = {r["attributes"]["start_date"]: r["attributes"]
                for r in self.relationships("works_for") if r["source_id"] == "fx-0001"}
        self.assertEqual(set(jobs), {None, "2010"})
        self.assertEqual(jobs[None]["role"], "Giám đốc")
        self.assertEqual(jobs[None]["conflicts"], {"role": ["Chủ tịch"]})

    def test_fixture_scenarios_are_answerable_on_fixture_graph(self):
        names = {n["node_id"]: n["name"] for n in self.graph["nodes"]}
        for item in load_yaml(FIXTURES / "scenarios.yaml"):
            if item["status"] != "supported":
                continue
            current = {k for k, name in names.items() if name in item["params"].values()}
            for step in item["relation_chain"]:
                relation = step.lstrip("^")
                pairs = [(r["source_id"], r["target_id"]) for r in self.relationships(relation)]
                if self.ontology.relations[relation]["symmetric"]:
                    pairs += [(b, a) for a, b in pairs]
                elif step.startswith("^"):
                    pairs = [(b, a) for a, b in pairs]
                current = {b for a, b in pairs if a in current}
            self.assertEqual(sorted(names[k] for k in current), sorted(item["expected"]), item["id"])


class FixtureUpdateBatch(unittest.TestCase):
    """fixtures/update/ là lô nạp thứ hai; fixtures/update/graph.json là graph sau cả hai lần nạp."""

    @classmethod
    def setUpClass(cls):
        cls.ontology = validate.load_ontology(FIXTURES)
        cls.before_nodes, cls.before = read_graph(FIXTURES / "graph.json")
        cls.after_nodes, cls.after = read_graph(UPDATE / "graph.json")

    def only(self, relationships, relation_type, source, start_date=None):
        found = [value for (kind, src, _, start), value in relationships.items()
                 if (kind, src, start) == (relation_type, source, start_date)]
        self.assertEqual(len(found), 1, (relation_type, source, start_date))
        return found[0]

    def company(self, nodes):
        return next(n for n in nodes.values() if n["name"] == "Công ty Mẫu A")

    def test_base_then_update_gives_the_expected_graph(self):
        nodes, relationships, rejected = build_graph([FIXTURES, UPDATE], self.ontology)
        self.assertEqual((nodes, relationships), (self.after_nodes, self.after))
        self.assertEqual(rejected, [row["edge"] for row in lines("rejected_edges.jsonl")])
        self.assertEqual(lines("rejected_edges.jsonl", UPDATE), [])

    def test_update_creates_only_what_is_new(self):
        self.assertEqual(set(self.after_nodes) - set(self.before_nodes), {"fx-0004"})
        new = set(self.after) - set(self.before)
        self.assertEqual([(kind, source) for kind, source, _, _ in new], [("participates_in", "fx-0004")])
        self.assertLessEqual(set(self.before), set(self.after))

    def test_update_adds_evidence_without_duplicating_it(self):
        organizer = self.company(self.before_nodes)["node_id"]
        self.assertEqual(len(self.only(self.after, "organizes", organizer)[1]), 1)
        self.assertEqual(len(self.only(self.before, "owns", "fx-0001", "2015")[1]), 1)
        self.assertEqual(len(self.only(self.after, "owns", "fx-0001", "2015")[1]), 2)

    def test_update_changes_node_aliases_and_attributes(self):
        self.assertEqual(self.after_nodes["fx-0001"]["source_ids"], ["fx-0001", "fx-0003"])
        self.assertEqual(self.company(self.after_nodes)["aliases"], ["Tập đoàn Mẫu A"])
        attributes = self.only(self.after, "works_for", "fx-0001")[0]
        self.assertEqual(attributes["role"], "Tổng giám đốc")
        self.assertEqual(attributes["conflicts"], {"role": ["Giám đốc", "Chủ tịch"]})


if __name__ == "__main__":
    unittest.main()
