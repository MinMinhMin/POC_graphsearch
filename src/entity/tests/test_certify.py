import csv
import json
import tempfile
import unittest

import yaml

from contract.check import check_directory
from src.entity import certify
from src.entity.tests import support


class Bounds(unittest.TestCase):
    def test_minimum_sample_sizes(self):
        lb = certify.lower_bound
        self.assertTrue(lb(149, 149) >= 0.98 > lb(148, 148))
        self.assertTrue(lb(235, 236) >= 0.98 > lb(234, 235))
        self.assertTrue(lb(311, 313) >= 0.98 > lb(310, 313))
        self.assertEqual(lb(0, 10), 0.0)

    def test_passes(self):
        self.assertTrue(certify.passes(99, 100, 100))      # gán toàn bộ: xét tỉ lệ
        self.assertFalse(certify.passes(97, 100, 100))
        self.assertFalse(certify.passes(148, 148, 1000))   # mẫu nhỏ: không đạt
        self.assertFalse(certify.passes(0, 0, 0))


class Sampling(unittest.TestCase):
    IDS = [f"r{i:03}" for i in range(500)]

    def test_same_seed_same_sample(self):
        first = certify.draw_sample(self.IDS, 50, 7, set())
        self.assertEqual(first, certify.draw_sample(list(reversed(self.IDS)), 50, 7, set()))
        self.assertNotEqual(first, certify.draw_sample(self.IDS, 50, 8, set()))
        self.assertEqual(len(set(first)), 50)

    def test_excluded_ids_never_drawn(self):
        excluded = set(self.IDS[:400])
        drawn = certify.draw_sample(self.IDS, 500, 1, excluded)
        self.assertEqual(drawn, self.IDS[400:])


class MergeCertification(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        records = (
            support.record("a1", "Bé Mơ", description="Hát nhạc trẻ."),
            support.record("b2", "Bé Mơ", description="Hát nhạc trẻ."),
            support.record("c3", "Bé Na", description="(sinh năm 1950)"),
            support.record("d4", "Bé Na", description="(sinh năm 1960)", g500k_hold={"source_entity_id": "c3"}),
        )
        self.ws = support.Workspace(tmp.name, records=records, flags={})
        self.ok(self.ws.build())

    def ok(self, result):
        code, text = result
        self.assertEqual(code, 0, text)
        return text

    def cmd(self, command, *extra):
        return self.ws.run(command, "--eval", str(self.ws.eval), *extra)

    def sheet(self):
        self.ok(self.cmd("sample", "--merge", "M2"))
        return next((self.ws.out / "entity" / "sheets").glob("merge-M2-*.csv"))

    def fill(self, path, same, labeler="An"):
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            row["same"], row["labeler"] = same, labeler
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return rows

    def test_population_is_unblocked_candidate_pairs(self):
        rows = self.fill(self.sheet(), "")
        self.assertEqual([(r["record_id_a"], r["record_id_b"]) for r in rows], [("a1", "b2")])
        self.assertEqual(self.cmd("sample", "--merge", "M1")[0], 1)       # cặp M1 duy nhất bị chặn

    def test_only_true_or_false(self):
        path = self.sheet()
        self.fill(path, "có")
        code, text = self.cmd("import-labels", "--sheet", str(path), "--pairs")
        self.assertEqual(code, 1)
        self.assertIn("dòng 2", text)
        self.assertFalse((self.ws.eval / "merge_labels.jsonl").exists())

    def test_certify_a_rule_and_merge(self):
        (self.ws.eval).mkdir(parents=True, exist_ok=True)
        (self.ws.eval / "labels.jsonl").write_text(json.dumps(
            {"record_id": "a1", "expected_node_type": "Person", "same_entity_as": [], "labeler": "An"}) + "\n",
            encoding="utf-8")
        path = self.sheet()
        self.assertIn("còn thiếu 1", self.ok(self.cmd("score")))
        self.fill(path, "TRUE")
        self.ok(self.cmd("import-labels", "--sheet", str(path), "--pairs"))
        self.assertEqual(self.ws.rows("eval/entity/merge_labels.jsonl"),
                         [{"record_id_a": "a1", "record_id_b": "b2", "same": True, "labeler": "An"}])
        self.assertEqual(self.ws.rows("eval/entity/labels.jsonl")[0]["same_entity_as"], ["b2"])
        self.ok(self.cmd("score"))
        self.assertTrue(certify.load_certified(self.ws.certified)["merge/M2"]["passed"])
        self.ok(self.ws.build())
        self.assertEqual(self.ws.by("out/id_map.jsonl", "record_id")["b2"]["node_id"], "a1")
        report = json.loads((self.ws.out / "reports" / "entity.json").read_text(encoding="utf-8"))
        self.assertEqual({m["name"]: m["value"] for m in report["metrics"]}["merge_accuracy/M2"], 1.0)

    def test_false_pairs_fail_the_rule(self):
        path = self.sheet()
        self.fill(path, "false")
        self.ok(self.cmd("import-labels", "--sheet", str(path), "--pairs"))
        self.ok(self.cmd("score"))
        self.assertFalse(certify.load_certified(self.ws.certified)["merge/M2"]["passed"])


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = support.Workspace(self.tmp.name)
        self.ok(self.ws.build())

    def ok(self, result):
        code, text = result
        self.assertEqual(code, 0, text)
        return text

    def cmd(self, command, *extra):
        return self.ws.run(command, "--eval", str(self.ws.eval), *extra)

    def sheet(self, stratum, *extra):
        self.ok(self.cmd("sample", "--stratum", stratum, *extra))
        found = sorted((self.ws.out / "entity" / "sheets").glob("*.csv"), key=lambda p: p.stat().st_mtime_ns)
        return found[-1]

    def fill(self, path, labels, labeler="người gán", bom=False):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            if row["record_id"] in labels:
                row["expected_node_type"] = labels[row["record_id"]]
                row["labeler"] = labeler
        with open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
            writer = csv.DictWriter(f, rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
            f.write(",,,,,,\n")

    def test_sheet_does_not_reveal_the_machine_type(self):
        path = self.sheet("Person/E2")
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        self.assertEqual(reader.fieldnames, ["record_id", "name", "path", "description", "expected_node_type",
                                             "same_entity_as", "labeler"])
        self.assertEqual([r["record_id"] for r in rows], ["a1", "f6"])
        self.assertEqual({r["expected_node_type"] for r in rows}, {""})

    def test_sample_cannot_be_drawn_twice(self):
        self.sheet("Person/E2")
        code, text = self.cmd("sample", "--stratum", "Person/E2")
        self.assertEqual(code, 1, text)

    def test_small_stratum_is_taken_whole_even_after_dev_labels(self):
        dev = self.sheet("Person/E2", "--dev")
        self.fill(dev, {"a1": "Person", "f6": "Person"})
        self.ok(self.cmd("import-labels", "--sheet", str(dev), "--dev"))
        manifest = self.ok(self.cmd("sample", "--stratum", "Person/E2"))
        self.assertIn("2 bản ghi", manifest)

    def test_import_accepts_bom_spaces_and_blank_lines(self):
        path = self.sheet("Person/E2")
        self.fill(path, {"a1": "  Person ", "f6": "Person"}, labeler=" An ", bom=True)
        self.ok(self.cmd("import-labels", "--sheet", str(path)))
        rows = self.ws.rows("eval/entity/labels.jsonl")
        self.assertEqual(rows[0], {"record_id": "a1", "expected_node_type": "Person", "same_entity_as": [],
                                   "labeler": "An"})
        self.assertEqual(check_directory(self.ws.eval, self.ws.ontology).errors, [])

    def test_import_rejects_wrong_type_with_line_number_and_writes_nothing(self):
        path = self.sheet("Person/E2")
        self.fill(path, {"a1": "Person", "f6": "person"})
        code, text = self.cmd("import-labels", "--sheet", str(path))
        self.assertEqual(code, 1)
        self.assertIn("dòng 3", text)
        self.assertFalse((self.ws.eval / "labels.jsonl").exists())

    def test_import_requires_labeler_and_replaces_earlier_rows(self):
        path = self.sheet("Person/E2")
        self.fill(path, {"a1": "Person"}, labeler="")
        self.assertEqual(self.cmd("import-labels", "--sheet", str(path))[0], 1)
        self.fill(path, {"a1": "Person"})
        self.ok(self.cmd("import-labels", "--sheet", str(path)))
        self.fill(path, {"a1": "School"})
        self.ok(self.cmd("import-labels", "--sheet", str(path)))
        self.assertEqual([r["expected_node_type"] for r in self.ws.rows("eval/entity/labels.jsonl")], ["School"])

    def certify_person_e2(self):
        path = self.sheet("Person/E2")
        self.fill(path, {"a1": "Person", "f6": "Person"})
        self.ok(self.cmd("import-labels", "--sheet", str(path)))
        return self.ok(self.cmd("score"))

    def statuses(self):
        return {n["node_id"]: n["attributes"]["type_status"] for n in self.ws.rows("out/nodes.jsonl")}

    def test_score_certifies_and_build_confirms(self):
        self.certify_person_e2()
        entry = yaml.safe_load(self.ws.certified.read_text(encoding="utf-8"))[0]
        self.assertEqual((entry["stratum"], entry["population"], entry["sample_size"], entry["errors"], entry["passed"]),
                         ("Person/E2", 2, 2, 0, True))
        self.ok(self.ws.build())
        self.assertEqual({k for k, v in self.statuses().items() if v == "confirmed"}, {"a1", "f6"})

    def test_changing_the_rules_removes_certification(self):
        self.certify_person_e2()
        self.ws.write_groups({**support.GROUPS, support.HOME: "Artifact"})
        self.ok(self.ws.build())
        self.assertEqual(set(self.statuses().values()), {"tentative"})

    def test_conflict_level_is_never_confirmed(self):
        self.certify_person_e2()
        entries = yaml.safe_load(self.ws.certified.read_text(encoding="utf-8"))
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        entries.append({**entries[0], "stratum": "Person/C", "rule_version": strata["rule_versions"]["C"]})
        self.ws.certified.write_text(yaml.safe_dump(entries), encoding="utf-8")
        self.ok(self.ws.build())
        self.assertEqual(self.statuses()["c3"], "tentative")

    def test_score_waits_for_every_label(self):
        path = self.sheet("Person/E2")
        self.fill(path, {"a1": "Person"})
        self.ok(self.cmd("import-labels", "--sheet", str(path)))
        text = self.ok(self.cmd("score"))
        self.assertIn("còn thiếu 1", text)
        self.assertEqual(certify.load_certified(self.ws.certified), {})

    def test_labels_outside_the_sample_do_not_count(self):
        self.certify_person_e2()
        labels = self.ws.rows("eval/entity/labels.jsonl")
        labels.append({"record_id": "d4", "expected_node_type": "Person", "same_entity_as": [], "labeler": "An"})
        (self.ws.eval / "labels.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in labels), encoding="utf-8")
        self.ok(self.cmd("score"))
        self.assertEqual(list(certify.load_certified(self.ws.certified)), ["Person/E2"])

    def test_score_rejects_contradicting_or_unknown_labels(self):
        self.certify_person_e2()
        good = (self.ws.eval / "labels.jsonl").read_text(encoding="utf-8")
        for extra in ({"record_id": "a1", "expected_node_type": "School", "same_entity_as": [], "labeler": "B"},
                      {"record_id": "zz", "expected_node_type": "Person", "same_entity_as": [], "labeler": "B"}):
            with self.subTest(extra=extra["record_id"]):
                (self.ws.eval / "labels.jsonl").write_text(good + json.dumps(extra) + "\n", encoding="utf-8")
                code, text = self.cmd("score")
                self.assertEqual(code, 1, text)
                self.assertIn(extra["record_id"], text)

    def test_score_refuses_a_stale_build(self):
        self.sheet("Person/E2")
        self.ws.write_groups({**support.GROUPS, support.HOME: "Artifact"})
        code, text = self.cmd("score")
        self.assertEqual(code, 1)
        self.assertIn("build", text)

    def test_report_passes_contract_check(self):
        self.certify_person_e2()
        self.assertEqual(check_directory(self.ws.out, self.ws.ontology).errors, [])
        report = json.loads((self.ws.out / "reports" / "entity.json").read_text(encoding="utf-8"))
        metrics = {m["name"]: m for m in report["metrics"]}
        self.assertEqual(metrics["records_mapped"]["value"], 6)
        self.assertEqual(metrics["nodes_by_type/Person"]["value"], 4)
        self.assertEqual(metrics["node_type_accuracy/Person/E2"]["value"], 1.0)
        self.assertIsNone(metrics["mention_link_accuracy"]["value"])
        self.assertEqual(metrics["flagged_records"]["value"], 3)
        self.assertIn("School", metrics["limitations"]["value"])


if __name__ == "__main__":
    unittest.main()
