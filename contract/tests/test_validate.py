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


if __name__ == "__main__":
    unittest.main()
