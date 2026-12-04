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


class Sample(unittest.TestCase):
    IDS = [f"r{i:03d}" for i in range(200)]

    def test_same_seed_same_sample_and_parts_do_not_overlap(self):
        differing = self.IDS[::3]
        first = gold.sample(self.IDS, differing, 30, 10, seed=4)
        self.assertEqual(first, gold.sample(self.IDS[::-1], differing[::-1], 30, 10, seed=4))
        self.assertEqual((len(first["random"]), len(first["disagreement"]), first["population"]), (30, 10, 200))
        self.assertFalse(set(first["random"]) & set(first["disagreement"]))
        self.assertLessEqual(set(first["disagreement"]), set(differing))

    def test_a_drawn_sample_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            gold.write_manifest(tmp, gold.sample(self.IDS, [], 3, 1))
            with self.assertRaisesRegex(gold.GoldError, "đã có"):
                gold.write_manifest(tmp, gold.sample(self.IDS, [], 3, 1, seed=2))


class Answers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "entity"

    def rows(self, name):
        path = self.dir / name
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []

    def test_names_are_saved_with_a_record_label(self):
        gold.save_answer(self.dir, "a", gold.parse_names(" Trấn Thành \n\nHari Won\nTrấn Thành"), "người thử")
        gold.save_answer(self.dir, "b", [], "người thử")
        self.assertEqual(gold.answers(self.dir), {"a": ["Trấn Thành", "Hari Won"], "b": []})
        labels = {row["record_id"]: row for row in self.rows("labels.jsonl")}
        for row in labels.values():
            jsonschema.validate(row, schema("entity_label"))
        self.assertEqual((labels["a"]["expected_node_type"], labels["b"]["expected_node_type"]), ("Person", "Other"))

    def test_unsure_replaces_an_answer_and_back(self):
        gold.save_answer(self.dir, "a", ["Lê An"], "x")
        gold.save_answer(self.dir, "a", None, "x")
        self.assertEqual((gold.answers(self.dir), self.rows("person_names.jsonl"), self.rows("labels.jsonl")),
                         ({"a": None}, [], []))
        gold.save_answer(self.dir, "a", [], "x")
        self.assertEqual((gold.answers(self.dir), self.rows("unsure.jsonl")), ({"a": []}, []))

    def test_a_person_must_sign(self):
        with self.assertRaisesRegex(gold.GoldError, "người gán"):
            gold.save_answer(self.dir, "a", [], " ")
        self.assertFalse((self.dir / "person_names.jsonl").exists())


class Score(unittest.TestCase):
    MANIFEST = {"seed": 1, "population": 9, "random": ["r1", "r2", "r3"], "disagreement": ["r4"]}
    ANSWERS = {"r1": ["Trần Thị Mai", "Lê An"], "r2": [], "r3": None, "r4": ["Hari Won"]}
    OUTPUT = {"r1": ["Bà Trần Thị Mai", "Ai Khác"], "r2": ["Trường X"], "r3": ["Ai Đó"], "r4": ["Hari Won"]}

    def row(self, answers=None):
        [row] = gold.score(self.MANIFEST, self.ANSWERS if answers is None else answers, {"nlphust": self.OUTPUT})
        return row

    def test_names_are_counted_one_to_one(self):
        row = self.row()
        self.assertEqual([row[k] for k in ("found", "matched", "expected", "labeled", "unsure", "missing")],
                         [3, 1, 2, 2, 1, 0])
        self.assertEqual((row["precision"], row["recall"], row["hard_exact"], row["hard_total"]), (0.3333, 0.5, 1, 1))

    def test_sentences(self):
        told = " ".join(gold.sentences(self.row()))
        self.assertIn("Trong 3 tên model tách ra, 1 đúng", told)
        self.assertIn("Trong 2 người bạn ghi, model tìm được 1", told)
        self.assertIn("chưa có nhãn", " ".join(gold.sentences(self.row(answers={}))))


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

    def test_sampling_needs_both_outputs(self):
        self.ok("build")
        code, text = self.ws.run("sample-labels")
        self.assertEqual(code, 1)
        self.assertIn("build --model gliner", text)

    def test_sample_label_score_report(self):
        self.ok("build", "--model", "gliner", "--no-publish")
        self.ok("build")
        self.ok("sample-labels", "--random", "4", "--disagreement", "2")
        self.assertIn("còn thiếu", self.ok("score"))
        manifest = gold.read_manifest(self.ws.eval)
        for key in manifest["random"] + manifest["disagreement"]:
            gold.save_answer(self.ws.eval, key, ["Trấn Thành"], "người thử")
        self.assertIn("người bạn ghi", self.ok("score"))
        report = json.loads((self.ws.out / "reports" / "entity.json").read_text(encoding="utf-8"))
        jsonschema.validate(report, schema("report"))
        names = {m["name"] for m in report["metrics"]}
        self.assertLessEqual({"person_precision/nlphust", "person_recall/gliner", "nodes_by_type/Person"}, names)
        self.assertNotIn("person_recall/combined", names)
        self.ok("build", "--model", "combined", "--no-publish")
        self.assertIn("[combined]", self.ok("score"))
        self.assertEqual(check_directory(self.ws.eval, self.ws.ontology, self.ws.data).errors, [])


if __name__ == "__main__":
    unittest.main()
