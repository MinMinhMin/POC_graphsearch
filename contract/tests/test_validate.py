import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from contract import validate

ONTOLOGY = validate.Ontology(
    node_types=frozenset({"Person", "Company", "Event"}),
    relations={
        "works_for": {"source": {"types": ["Person"]}, "target": {"types": ["Company"]}},
        "subsidiary_of": {"source": {"types": ["Company"]}, "target": {"types": ["Company"]}},
    },
)


PEOPLE = validate.Ontology(
    node_types=frozenset({"Person"}),
    relations={"friend_of": {"source": {"types": ["Person"]}, "target": {"types": ["Person"]}}},
)


def mention(mention_id, node_type, name="x"):
    return {"mention_id": mention_id, "name": name, "node_type": node_type}


def edge(relation="works_for", source=None, target=None, **provenance):
    base = {"record_id": "r1", "field": "description", "evidence": "e", "method": "llm",
            "confidence": 0.9, "extracted_at": ""}
    base.update(provenance)
    return {"relation_type": relation, "source": source or {"record_id": "r1"},
            "target": target or mention("m:1", "Company"), "attributes": {}, "provenance": base}


class ValidateEdge(unittest.TestCase):
    def assertReason(self, reasons, fragment):
        self.assertTrue(any(fragment in r for r in reasons), reasons)

    def test_valid_edge_has_no_reasons(self):
        self.assertEqual(validate.validate_edge(edge(), ONTOLOGY, {"r1": "Person"}), [])

    def test_relation_missing_from_ontology(self):
        self.assertReason(validate.validate_edge(edge("likes"), ONTOLOGY), "ontology")

    def test_record_of_wrong_type(self):
        self.assertReason(validate.validate_edge(edge(), ONTOLOGY, {"r1": "Event"}), "source")

    def test_other_means_not_classified_yet(self):
        self.assertTrue(validate.type_allowed("Other", ["Company"]))
        self.assertTrue(validate.type_allowed("Other", ["Person", "Company"]))
        self.assertFalse(validate.type_allowed("Other", ["Person"]))
        self.assertTrue(validate.type_allowed("Company", ["Company"]))
        self.assertFalse(validate.type_allowed("Event", ["Company"]))

    def test_unclassified_record_fits_a_non_person_end_only(self):
        types = {"r1": "Person", "r2": "Other"}
        self.assertEqual(validate.validate_edge(edge(target={"record_id": "r2"}), ONTOLOGY, types), [])
        self.assertReason(validate.validate_edge(edge(), ONTOLOGY, {"r1": "Other"}), "source")

    def test_record_with_several_people_cannot_be_an_end(self):
        reasons = validate.validate_edge(edge(), ONTOLOGY, {}, id_map={"r1": None})
        self.assertReason(reasons, "nhiều node")

    def test_unknown_record_type_is_not_checked(self):
        self.assertEqual(validate.validate_edge(edge(), ONTOLOGY, {"r1": "unknown"}), [])
        self.assertEqual(validate.validate_edge(edge(), ONTOLOGY, {}), [])

    def test_mention_of_wrong_type(self):
        self.assertReason(validate.validate_edge(edge(target=mention("m:1", "Event")), ONTOLOGY), "target")

    def test_mention_type_not_declared(self):
        self.assertReason(validate.validate_edge(edge(target=mention("m:1", "Award")), ONTOLOGY), "Award")

    def test_self_loop_that_only_appears_after_mention_map(self):
        e = edge("subsidiary_of", source=mention("m:1", "Company"), target=mention("m:2", "Company"))
        self.assertEqual(validate.validate_edge(e, ONTOLOGY), [])
        self.assertReason(validate.validate_edge(e, ONTOLOGY, mention_map={"m:2": "m:1"}), "chính mình")

    def test_mention_linked_to_a_node_takes_the_node_type(self):
        reasons = validate.validate_edge(edge(), ONTOLOGY, {"n9": "Event"}, mention_map={"m:1": "n9"})
        self.assertReason(reasons, "target")

    def test_text_edge_needs_evidence_metadata_edge_does_not(self):
        self.assertReason(validate.validate_edge(edge(evidence=""), ONTOLOGY), "evidence")
        self.assertEqual(validate.validate_edge(edge(evidence="", method="metadata", field="attrs.where"), ONTOLOGY), [])

    def test_incomplete_or_invalid_provenance(self):
        self.assertReason(validate.validate_edge(edge(field=""), ONTOLOGY), "field")
        self.assertReason(validate.validate_edge(edge(method="guess"), ONTOLOGY), "method")
        self.assertReason(validate.validate_edge(edge(confidence=1.5), ONTOLOGY), "confidence")

    def test_malformed_endpoint_is_reported_not_raised(self):
        bad = edge(target={"record_id": "r2", "mention_id": "m:1"})
        self.assertReason(validate.validate_edge(bad, ONTOLOGY), "target")
        self.assertReason(validate.validate_edge({"relation_type": "works_for"}, ONTOLOGY), "source")

    def test_mention_map_cycle_is_reported_not_raised(self):
        reasons = validate.validate_edge(edge(), ONTOLOGY, mention_map={"m:1": "m:2", "m:2": "m:1"})
        self.assertReason(reasons, "vòng")

    def test_edge_from_a_mismatched_description_is_rejected(self):
        flags = {"r1": ["name_description_mismatch"]}
        for field in ("description", "attrs.description"):
            self.assertReason(validate.validate_edge(edge(field=field), ONTOLOGY, flags=flags),
                              "name_description_mismatch")

    def test_mismatch_flag_does_not_affect_other_fields_or_records(self):
        flags = {"r1": ["name_description_mismatch"]}
        self.assertEqual(validate.validate_edge(edge(field="canonical_name"), ONTOLOGY, flags=flags), [])
        self.assertEqual(validate.validate_edge(edge(record_id="r2"), ONTOLOGY, flags=flags), [])


class PreliminaryTypes(unittest.TestCase):
    def test_record_type_comes_from_its_path_group(self):
        records = [
            {"id": "a", "attrs": {"path": "B › A › a1 › z"}},
            {"id": "b", "attrs": {}},
        ]
        groups = [{"level1": "A", "level2": "a1", "node_type": "Person"}]
        self.assertEqual(validate.preliminary_types(records, groups), {"a": "Person", "b": "unknown"})


class PreliminaryTypesWithRecordFlags(unittest.TestCase):
    RECORDS = [{"id": "r1", "attrs": {"path": "B › Người nổi tiếng › Doanh nhân"}}]

    def types(self, group_type, flags="", node_type=""):
        groups = [{"level1": "Người nổi tiếng", "level2": "Doanh nhân", "node_type": group_type}]
        rows = [{"record_id": "r1", "flags": flags, "node_type": node_type, "reason": "x"}]
        return validate.preliminary_types(self.RECORDS, groups, rows)

    def test_record_node_type_replaces_group_type(self):
        self.assertEqual(self.types("Person", node_type="Company")["r1"], "Company")

    def test_composite_name_is_a_person(self):
        self.assertEqual(self.types("Company", flags="composite_name")["r1"], "Person")

    def test_record_node_type_wins_over_composite_name(self):
        self.assertEqual(self.types("Person", flags="composite_name", node_type="Event")["r1"], "Event")

    def test_other_flags_keep_group_type(self):
        self.assertEqual(self.types("Person", flags="name_noise")["r1"], "Person")


class NodeEndsAndLearnedModel(unittest.TestCase):
    ENDS = ({"node_id": "r1~p1"}, {"node_id": "r2~p1"})

    def reasons(self, source, target, **kw):
        types = {"r1~p1": "Person", "r2~p1": "Person"}
        return validate.validate_edge(edge("friend_of", source, target, **kw), PEOPLE, types, id_map={"r1~p1": "other"})

    def test_an_edge_between_two_nodes_found_by_a_model_is_valid(self):
        self.assertEqual(self.reasons(*self.ENDS, method="model"), [])

    def test_a_node_end_takes_no_second_kind_of_id(self):
        found = self.reasons({"node_id": "r1~p1", "record_id": "r1"}, self.ENDS[1])
        self.assertTrue(any("đúng một" in r for r in found), found)

    def test_an_empty_node_id_is_rejected(self):
        found = self.reasons({"node_id": ""}, self.ENDS[1])
        self.assertTrue(any("node_id rỗng" in r for r in found), found)

    def test_both_ends_on_one_node_is_a_self_loop(self):
        found = self.reasons(self.ENDS[0], self.ENDS[0])
        self.assertTrue(any("tự nối" in r for r in found), found)


class CommandLine(unittest.TestCase):
    def run_cli(self, edges, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "node_types.yaml").write_text("- name: Person\n", encoding="utf-8")
            (tmp / "mention_types.yaml").write_text("- name: Company\n", encoding="utf-8")
            (tmp / "relation_types.yaml").write_text(
                "- name: works_for\n  source: {types: [Person]}\n  target: {types: [Company]}\n", encoding="utf-8")
            (tmp / "edges.jsonl").write_text("".join(json.dumps(e) + "\n" for e in edges), encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-m", "contract.validate", "--ontology", str(tmp), "--edges", str(tmp / "edges.jsonl"),
                 *extra],
                capture_output=True, text=True, cwd=Path(__file__).resolve().parents[2])

    def test_id_map_flags_reject_description_edges(self):
        row = {"record_id": "r1", "node_id": "r1", "flags": ["name_description_mismatch"]}
        with tempfile.TemporaryDirectory() as tmp:
            id_map = Path(tmp) / "id_map.jsonl"
            id_map.write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = self.run_cli([edge()], "--id-map", str(id_map))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("name_description_mismatch", result.stdout)

    def test_exit_code_reflects_validity(self):
        ok = self.run_cli([edge()])
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("1/1", ok.stdout)
        bad = self.run_cli([edge(), edge("likes")])
        self.assertEqual(bad.returncode, 1, bad.stderr)
        self.assertIn("1/2", bad.stdout)

    def test_record_flags_apply_to_preliminary_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "data.jsonl").write_text(
                json.dumps({"id": "r1", "attrs": {"path": "B › g1 › g2"}}) + "\n", encoding="utf-8")
            (tmp / "groups.csv").write_text("level1,level2,node_type\ng1,g2,Company\n", encoding="utf-8")
            (tmp / "flags.csv").write_text(
                "\ufeffrecord_id,flags,node_type,reason\nr1,,Person,x\n", encoding="utf-8")
            (tmp / "empty.csv").write_text("record_id,flags,node_type,reason\n", encoding="utf-8")
            data = ("--data", str(tmp / "data.jsonl"), "--path-groups", str(tmp / "groups.csv"))
            without = self.run_cli([edge()], *data, "--record-flags", str(tmp / "empty.csv"))
            with_flags = self.run_cli([edge()], *data, "--record-flags", str(tmp / "flags.csv"))
        self.assertEqual(without.returncode, 1, without.stdout + without.stderr)
        self.assertEqual(with_flags.returncode, 0, with_flags.stdout + with_flags.stderr)


if __name__ == "__main__":
    unittest.main()
