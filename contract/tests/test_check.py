import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from contract import check, ids
from contract.make_path_groups import read_jsonl

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"


class CleanDirectories(unittest.TestCase):
    def assertClean(self, directory, *expected_files):
        result = check.check_directory(directory)
        self.assertEqual(result.errors, [])
        self.assertLessEqual(set(expected_files), set(result.checked))

    def test_fixtures(self):
        self.assertClean(FIXTURES, "records.jsonl", "nodes.jsonl", "id_map.jsonl", "edges.jsonl",
                         "mention_map.jsonl", "rejected_edges.jsonl", "graph.json", "scenarios.yaml")

    def test_fixture_update_batch(self):
        result = check.check_directory(FIXTURES / "update", ontology_dir=FIXTURES)
        self.assertEqual(result.errors, [])

    def test_queries_and_main_ontology(self):
        self.assertClean(ROOT / "queries", "scenarios.yaml")
        self.assertClean(ROOT / "ontology", "node_types.yaml", "relation_types.yaml")


class Workspace(unittest.TestCase):
    """Bản sao fixtures để mỗi test làm hỏng đúng một chỗ."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.dir = self.tmp / "batch"
        shutil.copytree(FIXTURES, self.dir, ignore=shutil.ignore_patterns("update"))

    def rows(self, name):
        return list(read_jsonl(self.dir / name))

    def write(self, name, rows):
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        (self.dir / name).write_text(text, encoding="utf-8")

    def change_rows(self, name, change):
        rows = self.rows(name)
        change(rows)
        self.write(name, rows)

    def change_graph(self, change):
        path = self.dir / "graph.json"
        graph = json.loads(path.read_text(encoding="utf-8"))
        change(graph)
        path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")

    def change_yaml(self, name, change):
        path = self.dir / name
        items = yaml.safe_load(path.read_text(encoding="utf-8"))
        change(items)
        path.write_text(yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def assertError(self, *fragments):
        errors = check.check_directory(self.dir).errors
        self.assertTrue(any(all(f in e for f in fragments) for e in errors), errors)


class Structure(Workspace):
    def test_missing_field_is_reported_with_file_and_line(self):
        self.change_rows("edges.jsonl", lambda rows: rows[1].pop("attributes"))
        self.assertError("edges.jsonl:2", "attributes")

    def test_broken_json_is_reported_not_raised(self):
        (self.dir / "nodes.jsonl").write_text("{oops\n", encoding="utf-8")
        self.assertError("nodes.jsonl:1", "JSON")

    def test_broken_yaml_is_reported_not_raised(self):
        (self.dir / "relation_types.yaml").write_text("- name: [\n", encoding="utf-8")
        self.assertError("relation_types.yaml", "YAML")

    def test_broken_graph_is_reported_not_raised(self):
        (self.dir / "graph.json").write_text('{"nodes": 1}', encoding="utf-8")
        self.assertError("graph.json")

    def test_report_files_are_checked(self):
        (self.dir / "reports").mkdir()
        (self.dir / "reports" / "graph.json").write_text('{"branch": "x"}', encoding="utf-8")
        self.assertError("reports/graph.json", "metrics")

    def test_labels_schema_follows_the_directory_name(self):
        for kind, row in [
            ("entity", {"record_id": "a", "expected_node_type": "Person", "same_entity_as": [], "labeler": ""}),
            ("relation", {"record_id": "a", "expected": [], "labeler": ""}),
        ]:
            directory = self.tmp / kind
            directory.mkdir()
            (directory / "labels.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = check.check_directory(directory, ontology_dir=FIXTURES)
            self.assertEqual((result.errors, result.checked.count("labels.jsonl")), ([], 1), kind)


class OntologyLinks(Workspace):
    def test_relation_using_an_undeclared_node_type(self):
        self.change_yaml("relation_types.yaml", lambda items: items[0]["target"].update(types=["Bank"]))
        self.assertError("relation_types.yaml", "Bank")

    def test_type_in_both_type_files_is_only_a_warning(self):
        self.change_yaml("node_types.yaml", lambda items: items.append({**items[0], "name": "Company"}))
        result = check.check_directory(self.dir)
        self.assertEqual(result.errors, [])
        self.assertTrue(any("Company" in w for w in result.warnings), result.warnings)

    def test_duplicate_relation_name(self):
        self.change_yaml("relation_types.yaml", lambda items: items.append(dict(items[0])))
        self.assertError("relation_types.yaml", "works_for")

    def test_supported_scenario_must_use_declared_relations(self):
        self.change_yaml("scenarios.yaml", lambda items: items[0].update(relation_chain=["likes"]))
        self.assertError("scenarios.yaml", "likes")

    def test_unsupported_scenario_may_name_a_missing_relation(self):
        self.change_yaml("scenarios.yaml", lambda items: items[0].update(
            relation_chain=["likes"], status="unsupported", reason="chưa có quan hệ"))
        self.assertEqual(check.check_directory(self.dir).errors, [])

    def test_duplicate_scenario_id(self):
        self.change_yaml("scenarios.yaml", lambda items: items.append(dict(items[0])))
        self.assertError("scenarios.yaml", "F01")


class EntityLinks(Workspace):
    def test_id_map_pointing_to_a_missing_node(self):
        self.change_rows("id_map.jsonl", lambda rows: rows[0].update(node_id="nope"))
        self.assertError("id_map.jsonl", "nope")

    def test_source_ids_disagree_with_id_map(self):
        self.change_rows("nodes.jsonl", lambda rows: rows[0]["source_ids"].pop())
        self.assertError("nodes.jsonl", "source_ids")

    def test_node_id_must_be_the_smallest_source_id(self):
        self.change_rows("nodes.jsonl", lambda rows: rows[0].update(node_id=rows[0]["source_ids"][1]))
        self.assertError("nodes.jsonl", "nhỏ nhất")

    def test_record_missing_from_id_map(self):
        self.change_rows("id_map.jsonl", lambda rows: rows.pop())
        self.assertError("id_map.jsonl", "fx-0002")

    def test_node_type_not_in_node_types(self):
        self.change_rows("nodes.jsonl", lambda rows: rows[0].update(node_type="Company"))
        self.assertError("nodes.jsonl", "Company")

    def test_mention_map_target_that_does_not_exist(self):
        self.change_rows("mention_map.jsonl", lambda rows: rows[0].update(target_id="m:0000"))
        self.assertError("mention_map.jsonl", "m:0000")

    def test_mention_map_cycle(self):
        def loop(rows):
            first = rows[1]
            rows.append({**first, "mention_id": first["target_id"], "target_id": first["mention_id"]})
        self.change_rows("mention_map.jsonl", loop)
        self.assertError("mention_map.jsonl", "vòng")


class PersonNodes(Workspace):
    """Nhiều node một bản ghi: node người tách ra có dạng <record_id>~p<số> (docs/contract.md mục 2.4)."""
    RECORD = "c6eef33a-2514-4af5-b1ac-bbf6aeabfc35"        # đầu quan hệ trỏ theo record_id trong fixtures

    def setUp(self):
        super().setUp()
        (self.dir / "graph.json").unlink()

    def add_person(self, node_id=None, role="mentioned", repeat=1):
        node_id = node_id or ids.person_node_id(self.RECORD, 1)
        self.change_rows("nodes.jsonl", lambda rows: rows.append(
            {"node_id": node_id, "node_type": "Person", "name": "Người được nhắc", "aliases": [],
             "attributes": {}, "source_ids": [self.RECORD]}))

        def add(rows):
            flags = next(r for r in rows if r["record_id"] == self.RECORD)["flags"]
            rows.extend([{"record_id": self.RECORD, "node_id": node_id, "method": "rule", "confidence": 0.9,
                          "reason": "tách từ mô tả", "flags": flags, "role": role}] * repeat)
        self.change_rows("id_map.jsonl", add)

    def errors(self):
        return check.check_directory(self.dir).errors

    def test_extra_person_node_of_a_record_is_accepted(self):
        self.add_person()
        self.assertEqual(self.errors(), [])

    def test_person_node_id_must_belong_to_its_record(self):
        self.add_person("zzz~p1")
        self.assertError("nodes.jsonl", "node_id")

    def test_same_record_and_node_twice(self):
        self.add_person(repeat=2)
        self.assertError("id_map.jsonl", "trùng")

    def test_a_record_has_at_most_one_subject(self):
        self.add_person(role="subject")
        self.assertError("id_map.jsonl", "subject")

    def test_edge_to_a_record_without_subject_must_name_the_node(self):
        self.add_person()
        self.change_rows("id_map.jsonl", lambda rows: [
            r.update(role="mentioned") for r in rows if r["record_id"] == self.RECORD])
        self.assertError("edges.jsonl", "nhiều node")
        self.change_rows("edges.jsonl", lambda rows: [
            e[side].update(record_id=ids.person_node_id(self.RECORD, 1))
            for e in rows for side in ("source", "target") if e[side].get("record_id") == self.RECORD])
        self.assertFalse([e for e in self.errors() if "nhiều node" in e or "không tồn tại" in e])


class EdgeLinks(Workspace):
    def test_mention_id_not_following_the_id_rule(self):
        self.change_rows("edges.jsonl", lambda rows: rows[0]["target"].update(name="Khác"))
        self.assertError("edges.jsonl:1", "mention_id")

    def test_evidence_that_is_not_in_the_source_field(self):
        self.change_rows("edges.jsonl", lambda rows: rows[1]["provenance"].update(evidence="bịa ra"))
        self.assertError("edges.jsonl:2", "nguyên văn")

    def test_record_endpoint_that_does_not_exist(self):
        self.change_rows("edges.jsonl", lambda rows: rows[1].update(source={"record_id": "ghost"}))
        self.assertError("edges.jsonl:2", "ghost")

    def test_rejected_edge_that_is_not_in_edges(self):
        self.change_rows("rejected_edges.jsonl", lambda rows: rows[0]["edge"].update(relation_type="owns"))
        self.assertError("rejected_edges.jsonl:1")

    def test_edges_alone_can_be_checked_against_data(self):
        directory = self.tmp / "only_edges"
        directory.mkdir()
        shutil.copy(FIXTURES / "edges.jsonl", directory)
        result = check.check_directory(directory, ontology_dir=FIXTURES, data=FIXTURES / "records.jsonl")
        self.assertEqual(result.errors, [])


class NodeEnds(Workspace):
    """Cạnh giữa hai node người, do một mô hình học tìm ra."""

    def only_edges(self, source, target):
        directory = self.tmp / "relations"
        directory.mkdir()
        record = self.rows("records.jsonl")[0]
        shutil.copy(self.dir / "id_map.jsonl", directory)
        edge = {"relation_type": "spouse_of", "source": source, "target": target, "attributes": {},
                "provenance": {"record_id": record["id"], "field": "canonical_name",
                               "evidence": record["canonical_name"], "method": "model", "confidence": 0.9,
                               "extracted_at": ""}}
        (directory / "edges.jsonl").write_text(json.dumps(edge, ensure_ascii=False) + "\n", encoding="utf-8")
        return check.check_directory(directory, ontology_dir=FIXTURES, data=FIXTURES / "records.jsonl").errors

    def test_ends_naming_existing_nodes_are_accepted(self):
        first, second = sorted({row["node_id"] for row in self.rows("id_map.jsonl")})[:2]
        errors = self.only_edges({"node_id": first}, {"node_id": second})
        self.assertEqual([e for e in errors if e.startswith("edges.jsonl")], [])

    def test_a_node_end_that_does_not_exist_is_reported(self):
        first = self.rows("id_map.jsonl")[0]["node_id"]
        errors = self.only_edges({"node_id": first}, {"node_id": "ghost~p1"})
        self.assertTrue(any("ghost~p1" in e and "không tồn tại" in e for e in errors), errors)


class GraphLinks(Workspace):
    def relationship(self, graph, relation_type):
        return next(r for r in graph["relationships"] if r["relation_type"] == relation_type)

    def test_relationship_pointing_to_a_missing_node(self):
        self.change_graph(lambda g: g["relationships"][0].update(target_id="m:0000"))
        self.assertError("graph.json", "m:0000")

    def test_same_symmetric_relationship_stored_twice(self):
        def reverse(graph):
            spouse = self.relationship(graph, "spouse_of")
            graph["relationships"].append(
                {**spouse, "source_id": spouse["target_id"], "target_id": spouse["source_id"]})
        self.change_graph(reverse)
        self.assertError("graph.json", "trùng khóa")
        self.assertError("graph.json", "đối xứng")

    def test_accepted_edge_missing_from_graph(self):
        self.change_graph(lambda g: g["relationships"].remove(self.relationship(g, "owns")))
        self.assertError("graph.json", "owns", "edges.jsonl")

    def test_evidence_from_a_flagged_description(self):
        rejected = next(r["edge"] for r in self.rows("rejected_edges.jsonl")
                        if r["edge"]["provenance"]["record_id"] == "fx-0002")
        self.change_graph(lambda g: g["relationships"][0]["provenance"].append(rejected["provenance"]))
        self.assertError("graph.json", "name_description_mismatch")

    def test_external_node_without_any_relationship(self):
        self.change_graph(lambda g: g["nodes"].append(
            {**g["nodes"][-1], "node_id": "m:lonely", "name": "Lẻ loi"}))
        self.assertError("graph.json", "m:lonely")

    def test_node_from_nodes_file_missing_in_graph(self):
        def drop(graph):
            graph["nodes"] = [n for n in graph["nodes"] if n["node_id"] != "fx-0002"]
        self.change_graph(drop)
        self.assertError("graph.json", "fx-0002")

    def unclassify(self, side):
        """Đổi một đầu của quan hệ owns (Person -> Company) thành loại Other."""
        self.change_yaml("node_types.yaml", lambda items: items.append({**items[0], "name": "Other"}))

        def change(graph):
            key = self.relationship(graph, "owns")[side]
            next(n for n in graph["nodes"] if n["node_id"] == key)["node_type"] = "Other"
        self.change_graph(change)
        return [e for e in check.check_directory(self.dir).errors if "không được phép" in e]

    def test_unclassified_node_may_be_the_company(self):
        self.assertEqual(self.unclassify("target_id"), [])

    def test_unclassified_node_may_not_be_the_person(self):
        self.assertTrue(self.unclassify("source_id"))

    def test_endpoint_type_not_allowed_for_the_relation(self):
        self.change_graph(lambda g: self.relationship(g, "owns").update(relation_type="hosts"))
        self.assertError("graph.json", "hosts", "Person")


class RecordFlagLinks(Workspace):
    HEADER = "record_id,flags,node_type,reason\n"

    def flags_file(self, text, encoding="utf-8"):
        path = self.tmp / "record_flags.csv"
        path.write_text(text, encoding=encoding)
        return path

    def errors(self, path):
        return check.check_directory(self.dir, record_flags=path).errors

    def test_missing_declared_flag(self):
        errors = self.errors(self.flags_file(self.HEADER + "fx-0001,name_noise,,x\n"))
        self.assertTrue(any("id_map.jsonl:" in e and "name_noise" in e for e in errors), errors)

    def test_only_the_absent_flag_is_named(self):
        errors = self.errors(self.flags_file(self.HEADER + "fx-0002,name_description_mismatch|test_record,,x\n"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("test_record", errors[0])
        self.assertNotIn("name_description_mismatch", errors[0])

    def test_present_flag_unknown_id_and_type_only_rows_pass(self):
        text = self.HEADER + "fx-0002,name_description_mismatch,,x\nkhong-co,name_noise,,x\nfx-0001,,Event,x\n"
        self.assertEqual(self.errors(self.flags_file(text)), [])

    def test_file_saved_with_bom(self):
        errors = self.errors(self.flags_file(self.HEADER + "fx-0001,name_noise,,x\n", encoding="utf-8-sig"))
        self.assertTrue(any("name_noise" in e for e in errors), errors)

    def test_broken_flags_file_is_reported(self):
        for path in (self.flags_file("id,flags\nfx-0001,name_noise\n"), self.tmp / "missing.csv"):
            errors = self.errors(path)
            self.assertTrue(any(e.startswith("record_flags.csv") for e in errors), errors)

    def test_cli_option(self):
        path = self.flags_file(self.HEADER + "fx-0001,name_noise,,x\n")
        result = subprocess.run([sys.executable, "-m", "contract.check", "--dir", str(self.dir),
                                 "--record-flags", str(path)], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("name_noise", result.stdout)


class CommandLine(Workspace):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "contract.check", *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_exit_codes(self):
        ok = self.run_cli("--dir", str(self.dir))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("0 lỗi", ok.stdout)
        self.change_rows("edges.jsonl", lambda rows: rows[1].pop("attributes"))
        bad = self.run_cli("--dir", str(self.dir))
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertIn("edges.jsonl:2", bad.stdout)

    def test_nothing_to_check_is_not_a_pass(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        for target in (empty, self.tmp / "missing"):
            result = self.run_cli("--dir", str(target))
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
