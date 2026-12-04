import json
import tempfile
import unittest
from pathlib import Path

import jsonschema

from contract.check import check_directory
from src.entity import gold
from src.entity.tests import support

ROOT = Path(__file__).resolve().parents[3]


def schema(name):
    return json.loads((ROOT / "contract" / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def votes(count):
    return {f"r{i:03d}": {"nlphust": i % 2 == 0, "gliner": i % 2 == 0, "nli": i % 3 == 0} for i in range(count)}


class Sample(unittest.TestCase):
    def test_same_seed_same_sample_and_parts_do_not_overlap(self):
        first = gold.sample(votes(200), 30, 10, seed=4)
        self.assertEqual(first, gold.sample(dict(reversed(list(votes(200).items()))), 30, 10, seed=4))
        self.assertEqual((len(first["random"]), len(first["disagreement"]), first["population"]), (30, 10, 200))
        self.assertFalse(set(first["random"]) & set(first["disagreement"]))
        for key in first["disagreement"]:
            self.assertGreater(len(set(votes(200)[key].values())), 1)

    def test_needs_all_three_models(self):
        with self.assertRaisesRegex(gold.GoldError, "extract --model all"):
            gold.sample({"a": {"nlphust": True}}, 1, 0)

    def test_a_drawn_sample_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(gold.read_manifest(tmp))
            gold.write_manifest(tmp, gold.sample(votes(10), 3, 1))
            with self.assertRaisesRegex(gold.GoldError, "đã có"):
                gold.write_manifest(tmp, gold.sample(votes(10), 3, 1, seed=2))
            self.assertEqual(len(gold.read_manifest(tmp)["random"]), 3)


class Labels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "entity"

    def rows(self, name):
        path = self.dir / name
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []

    def test_answer_follows_the_label_schema(self):
        gold.save_label(self.dir, "a", "Person", "người thử")
        [row] = self.rows("labels.jsonl")
        jsonschema.validate(row, schema("entity_label"))
        self.assertEqual(gold.answers(self.dir), {"a": "Person"})

    def test_unsure_is_kept_apart_and_can_be_changed(self):
        gold.save_label(self.dir, "a", "Other", "x")
        gold.save_label(self.dir, "a", None, "x")
        self.assertEqual((self.rows("labels.jsonl"), [r["record_id"] for r in self.rows("unsure.jsonl")]), ([], ["a"]))
        self.assertEqual(gold.answers(self.dir), {"a": None})
        gold.save_label(self.dir, "a", "Person", "x")
        self.assertEqual((self.rows("unsure.jsonl"), gold.answers(self.dir)), ([], {"a": "Person"}))

    def test_a_person_must_sign_and_answer_is_checked(self):
        with self.assertRaises(gold.GoldError):
            gold.save_label(self.dir, "a", "Person", "  ")
        with self.assertRaises(gold.GoldError):
            gold.save_label(self.dir, "a", "School", "x")
        self.assertFalse((self.dir / "labels.jsonl").exists())


class Score(unittest.TestCase):
    MANIFEST = {"seed": 1, "population": 5, "random": ["a", "b", "c", "d"], "disagreement": ["e"]}
    VOTES = {key: {"nlphust": said, "gliner": True, "nli": True}
             for key, said in (("a", True), ("b", True), ("c", False), ("d", True), ("e", True))}
    ANSWERS = {"a": "Person", "b": "Other", "c": "Person", "d": None, "e": "Other"}

    def row(self, decision="nlphust", answers=None):
        found = gold.score(self.MANIFEST, self.ANSWERS if answers is None else answers, self.VOTES)
        return next(row for row in found if row["decision"] == decision)

    def test_counts_on_the_random_part_and_hard_part(self):
        row = self.row()
        self.assertEqual([row[k] for k in ("tp", "fp", "fn", "tn", "labeled", "unsure", "missing")],
                         [1, 1, 1, 0, 3, 1, 0])
        self.assertEqual((row["precision"], row["recall"], row["hard_correct"], row["hard_total"]), (0.5, 0.5, 0, 1))

    def test_missing_labels_are_counted(self):
        self.assertEqual(self.row(answers={"a": "Person"})["missing"], 3)

    def test_sentences_say_it_in_words(self):
        told = " ".join(gold.sentences(self.row()))
        self.assertIn("Trong 2 bản ghi cách này bảo là người, 1 đúng", told)
        self.assertIn("Trong 2 bản ghi thật sự là người, cách này tìm được 1", told)
        self.assertIn("chưa có nhãn", " ".join(gold.sentences(self.row(answers={}))))

    def test_lower_bound(self):
        self.assertAlmostEqual(gold.lower_bound(149, 149), 0.98009, places=4)
        self.assertEqual(gold.lower_bound(0, 10), 0.0)


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)

    def ok(self, *command):
        code, text = self.ws.run(*command)
        self.assertEqual(code, 0, text)
        return text

    def test_sampling_needs_model_results(self):
        code, text = self.ws.run("sample-labels")
        self.assertEqual(code, 1)
        self.assertIn("extract --model all", text)

    def test_sample_label_score_report(self):
        self.ok("extract", "--model", "all")
        self.ok("sample-labels", "--random", "4", "--disagreement", "2")
        self.assertIn("còn thiếu 6", self.ok("score"))
        manifest = gold.read_manifest(self.ws.eval)
        for key in manifest["random"] + manifest["disagreement"]:
            gold.save_label(self.ws.eval, key, "Person", "người thử")
        self.ok("build", "--ontology", str(self.ws.ontology))
        self.assertIn("bản ghi thật sự là người", self.ok("score"))
        report = json.loads((self.ws.out / "reports" / "entity.json").read_text(encoding="utf-8"))
        jsonschema.validate(report, schema("report"))
        names = {m["name"] for m in report["metrics"]}
        self.assertLessEqual({"person_precision/nlphust", "person_recall/majority", "nodes_by_type/Person"}, names)
        self.assertEqual(check_directory(self.ws.eval, self.ws.ontology, self.ws.data).errors, [])


if __name__ == "__main__":
    unittest.main()
