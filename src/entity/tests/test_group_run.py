import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.entity.__main__ import main, parser
from src.entity.grouping import run
from src.entity.grouping.inputs import Item
from src.entity.tests.test_group_encoder import tiny_model


def turned(*degrees):
    return np.array([[math.cos(math.radians(d)), math.sin(math.radians(d))] for d in degrees], dtype=np.float32)


def cos(degrees):
    return math.cos(math.radians(degrees))


def item(node, name, record=None, status=""):
    return Item(node, record or f"r-{node}", name, name, (), (("câu", ()),), status)


def assembled(items, vectors, pairs, merge=cos(15), hint=cos(45)):
    sources = {found.node_id: [found.record_id] for found in items}
    return run.assemble(items, sources, vectors, np.array(pairs, dtype=np.int64).reshape(-1, 2), merge, hint)


class Assemble(unittest.TestCase):
    def setUp(self):
        self.items = [item("a", "An Lê", "r1"), item("b", "Lê An"), item("c", "Lê An", "r1"), item("d", "Bình"),
                      item("e", "Lê An", status="name_only")]
        self.persons, self.membership, self.suggestions = assembled(
            self.items, turned(0, 5, 10, 40, 0), [[0, 1], [0, 2], [1, 2], [2, 3]])

    def test_a_person_is_named_after_its_smallest_node_and_commonest_spelling(self):
        self.assertEqual(self.persons[0], {"person_id": "a", "name": "Lê An", "aliases": ["An Lê"],
                                           "node_ids": ["a", "b", "c"], "source_ids": ["r-b", "r1"]})
        self.assertEqual([found["person_id"] for found in self.persons], ["a", "d", "e"])

    def test_every_node_has_one_row_with_its_status_and_score(self):
        self.assertEqual([(row["node_id"], row["person_id"], row["status"]) for row in self.membership],
                         [("a", "a", "grouped"), ("b", "a", "grouped"), ("c", "a", "grouped"), ("d", "d", "single"),
                          ("e", "e", "name_only")])
        self.assertAlmostEqual(self.membership[0]["score"], (cos(5) + cos(10)) / 2, places=5)
        self.assertEqual([row["score"] for row in self.membership[3:]], [None, None])

    def test_persons_close_but_below_the_threshold_are_only_suggested(self):
        (found,) = self.suggestions
        self.assertEqual((found["person_id_a"], found["person_id_b"]), ("a", "d"))
        self.assertAlmostEqual(found["score"], (cos(40) + cos(35) + cos(30)) / 3, places=5)

    def test_ties_between_spellings_take_the_smallest(self):
        persons, _, _ = assembled([item("a", "Hòa"), item("b", "Hoà")], turned(0, 1), [[0, 1]])
        first, second = sorted(["Hòa", "Hoà"])
        self.assertEqual((persons[0]["name"], persons[0]["aliases"]), (first, [second]))

    def test_nothing_to_group(self):
        empty = np.zeros((0, 2), dtype=np.float32)
        self.assertEqual(run.assemble([], {}, empty, np.zeros((0, 2), dtype=np.int64), 0.9, 0.5), ([], [], []))
        persons, membership, suggestions = assembled([item("a", "An")], turned(0), [])
        self.assertEqual((len(persons), membership[0]["status"], suggestions), (1, "single", []))
        alone = [item("a", "An", status="name_only"), item("b", "An", status="name_only")]
        persons, membership, _ = assembled(alone, turned(0, 0), [])
        self.assertEqual((len(persons), {row["status"] for row in membership}), (2, {"name_only"}))


TRAINED = {"pooling": "mean", "seed": 1, "steps": 3}
MARKED = {"merge_threshold": 0.7, "suggest_threshold": 0.6, "neighbours": 50, "same_name_candidates": False,
          "trained": TRAINED}


def reported(root, passed=True, marked=MARKED, trained=TRAINED):
    (root / "model").mkdir(exist_ok=True)
    (root / "model" / "train.json").write_text(json.dumps(trained), "utf-8")
    (root / "report.json").write_text(json.dumps({"gate": {"passed": passed}, "modes": {"marked": marked}}), "utf-8")
    return root / "model", root / "report.json"


class Settings(unittest.TestCase):
    def test_thresholds_come_from_the_report_of_this_model(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(run.settings(*reported(Path(folder))),
                             {"merge": 0.7, "suggest": 0.6, "neighbours": 50, "same_name": False, "pooling": "mean",
                              "trained": TRAINED})

    def test_a_failed_gate_another_model_or_no_threshold_is_refused(self):
        for changed in ({"passed": False}, {"trained": TRAINED | {"seed": 2}},
                        {"marked": MARKED | {"merge_threshold": None}}):
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(run.GroupError):
                run.settings(*reported(Path(folder), **changed))
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(run.GroupError):
            model, report = reported(Path(folder))
            run.settings(model, Path(folder) / "không có.json")


def node(node_id, name, record, title=None, sentence=None, node_type="Person"):
    mentions = [{"field": "canonical_name", "start": 0, "end": len(name), "text": title or name}]
    if sentence:
        start = sentence.index(name)
        mentions.append({"field": "description", "start": start, "end": start + len(name), "text": sentence})
    return {"node_id": node_id, "node_type": node_type, "name": name, "aliases": [],
            "attributes": {"mentions": mentions, "record": {"canonical_name": title or name}}, "source_ids": [record]}


class Command(unittest.TestCase):
    def test_two_runs_write_the_same_bytes_and_every_person_node_has_one_row(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            trained = TRAINED
            model, report = reported(root, marked=MARKED | {"merge_threshold": 0.99, "suggest_threshold": 0.0},
                                     trained=trained)
            tiny_model(model)
            out = root / "out"
            out.mkdir()
            nodes = [node("n1", "An", "r1", sentence="An hát"), node("n2", "An", "r2", sentence="An hát"),
                     node("n3", "Chi", "r3"), node("o1", "Huế", "r4", node_type="Other"),
                     node("n4", "Bình", "r5", sentence="Chi gặp Bình ở Huế")]
            (out / "nodes.jsonl").write_text("".join(json.dumps(n) + "\n" for n in nodes), "utf-8")
            (out / "id_map.jsonl").write_text("", "utf-8")
            command = ["group", "--out", str(out), "--model", str(model), "--report", str(report), "--device", "cpu"]
            written = []
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(command), 0)
                written.append([(out / name).read_bytes() for name in run.FILES])
            self.assertEqual(written[0], written[1])
            rows = lambda name: [json.loads(line) for line in (out / name).read_text("utf-8").splitlines()]
            people = ["n1", "n2", "n3", "n4"]
            self.assertEqual([row["node_id"] for row in rows("membership.jsonl")], people)
            self.assertEqual(sorted(n for found in rows("persons.jsonl") for n in found["node_ids"]), people)
            summary = json.loads((out / "grouping_summary.json").read_text("utf-8"))
            self.assertEqual((summary["nodes"], summary["status"]["name_only"]), (4, 1))
            self.assertEqual(summary["status"]["grouped"], 2)                 # n1, n2 có đầu vào giống hệt
            self.assertEqual(summary["thresholds"], {"merge": 0.99, "suggest": 0.0})


class Elsewhere(unittest.TestCase):
    def test_results_can_go_to_another_directory_without_touching_out(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            model, report = reported(root)
            tiny_model(model)
            out, preview = root / "out", root / "xem-trước"
            out.mkdir()
            nodes = "".join(json.dumps(n) + "\n" for n in (node("n1", "An", "r1", sentence="An hát"),
                                                             node("n2", "Chi", "r2", sentence="Chi hát")))
            (out / "nodes.jsonl").write_text(nodes, "utf-8")
            (out / "id_map.jsonl").write_text("", "utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["group", "--out", str(out), "--to", str(preview), "--model", str(model),
                                       "--report", str(report), "--device", "cpu"]), 0)
            self.assertEqual(sorted(found.name for found in preview.iterdir()), sorted(run.FILES))
            self.assertEqual(sorted(found.name for found in out.iterdir()), ["id_map.jsonl", "nodes.jsonl"])
            self.assertEqual((out / "nodes.jsonl").read_text("utf-8"), nodes)


class Paths(unittest.TestCase):
    def test_measurements_stay_out_of_the_report_folder_the_contract_checks(self):
        measured = parser().parse_args(["group-eval"]).report
        self.assertEqual(parser().parse_args(["group"]).report, measured)
        self.assertNotEqual(Path(measured).parent.name, "reports")      # contract.check đòi mọi reports/*.json theo khuôn


if __name__ == "__main__":
    unittest.main()
