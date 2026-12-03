import json
import tempfile
import unittest

import yaml

from contract.check import check_directory
from src.entity.tests import support


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = support.Workspace(self.tmp.name)

    def built(self, *extra):
        code, text = self.ws.build(*extra)
        self.assertEqual(code, 0, text)
        return text

    def test_output_passes_contract_check(self):
        self.built()
        result = check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags)
        self.assertEqual(result.errors, [])
        self.assertIn("id_map.jsonl", result.checked)

    def test_every_node_tentative_without_certification(self):
        self.built()
        nodes = self.ws.rows("out/nodes.jsonl")
        self.assertEqual({n["attributes"]["type_status"] for n in nodes}, {"tentative"})

    def test_types_levels_names_and_aliases(self):
        self.built()
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        found = {k: (n["node_type"], n["attributes"]["type_level"]) for k, n in nodes.items()}
        self.assertEqual(found, {"a1": ("Person", "E2"), "b2": ("School", "E2"), "c3": ("Person", "C"),
                                 "d4": ("Activity", "E4"), "e5": ("Person", "E1"), "f6": ("Person", "E2")})
        self.assertEqual(nodes["f6"]["name"], "Trần Văn Cường")
        self.assertEqual(nodes["f6"]["aliases"], ["C. Trần", "Cường Trần", "Trần Văn Cường (giữ)"])
        self.assertEqual(nodes["a1"]["attributes"]["type_signals"], ["dang:Person", "group:Person", "name:Person"])

    def test_id_map_is_identity_and_carries_flags(self):
        self.built()
        rows = self.ws.by("out/id_map.jsonl", "record_id")
        self.assertEqual(list(rows), sorted(rows))
        self.assertEqual({(r["method"], r["confidence"], r["reason"]) for r in rows.values()}, {("identity", 1.0, "")})
        self.assertEqual(rows["f6"]["flags"], ["name_noise"])
        self.assertEqual(rows["c3"]["flags"], ["type_conflict"])

    def test_conflict_record_is_flagged_and_listed(self):
        self.built()
        review = self.ws.rows("out/entity/review.jsonl")
        self.assertEqual([(r["kind"], r["record_id"], r["node_type"]) for r in review],
                         [("type_conflict", "c3", "Person")])
        self.assertIn("name:Organization", review[0]["signals"])

    def test_records_and_strata(self):
        self.built()
        records = self.ws.by("out/entity/records.jsonl", "record_id")
        self.assertEqual(records["b2"], {"record_id": "b2", "node_type": "School", "type_level": "E2"})
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        self.assertEqual(strata["total_records"], 6)
        self.assertEqual(strata["confirmed_records"], 0)
        self.assertEqual(strata["strata"]["Person/E2"], {"records": 2, "confirmed": False})

    def test_two_runs_are_byte_identical(self):
        self.built()
        first = {n: (self.ws.out / n).read_bytes() for n in ("nodes.jsonl", "id_map.jsonl")}
        self.ws.write_records(tuple(reversed(support.RECORDS)))
        self.built()
        self.assertEqual({n: (self.ws.out / n).read_bytes() for n in first}, first)

    def test_unfilled_or_missing_group_fails(self):
        for groups in ({**support.GROUPS, support.HOME: "unknown"},
                       {k: v for k, v in support.GROUPS.items() if k != support.HOME}):
            with self.subTest(groups=len(groups)):
                self.ws.write_groups(groups)
                code, text = self.ws.build()
                self.assertEqual(code, 1)
                self.assertIn(support.HOME[0], text)
                self.assertIn(support.HOME[1], text)
                self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_undeclared_type_fails(self):
        self.ws.write_groups({**support.GROUPS, support.HOME: "Award"})
        code, text = self.ws.build()
        self.assertEqual(code, 1)
        self.assertIn("Award", text)

    def test_update_ontology(self):
        self.built("--update-ontology")
        text = (self.ws.ontology / "node_types.yaml").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# chú thích đầu file\n"))
        items = {item["name"]: item for item in yaml.safe_load(text)}
        self.assertEqual(sum(item["record_count"] for item in items.values()), 6)
        self.assertEqual(items["School"]["example_record_ids"], ["b2"])
        self.assertEqual(items["School"]["path_groups"], [" › ".join(support.SCHOOL)])
        self.assertEqual(items["School"]["attributes"], ["type_level", "type_signals", "type_status"])
        self.assertIn("field", items["Person"]["attributes"])
        self.assertEqual(items["Work"]["attributes"], [])

    def test_duplicate_record_id_fails(self):
        self.ws.write_records(support.RECORDS + support.RECORDS[:1])
        code, text = self.ws.build()
        self.assertEqual(code, 1)
        self.assertIn("a1", text)
        self.assertFalse((self.ws.out / "id_map.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
