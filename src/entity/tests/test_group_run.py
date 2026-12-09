import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.entity import kinds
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


def reported(root, passed=True, marked=MARKED, trained=TRAINED, weakest=None):
    (root / "model").mkdir(exist_ok=True)
    (root / "model" / "train.json").write_text(json.dumps(trained), "utf-8")
    gate = {"passed": passed} | ({"weakest": weakest} if weakest else {})
    (root / "report.json").write_text(json.dumps({"gate": gate, "modes": {"marked": marked}}), "utf-8")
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


class AcceptedFailure(unittest.TestCase):
    """Người dùng có thể chấp nhận một mô hình chưa qua cổng; chỉ chấp nhận cổng, không bỏ kiểm gì khác."""

    def test_the_gate_failure_is_accepted_only_when_asked_and_is_recorded(self):
        weakest = ["different_name", 0.919]
        with tempfile.TemporaryDirectory() as folder:
            model, report = reported(Path(folder), passed=False, weakest=weakest)
            with self.assertRaises(run.GroupError):
                run.settings(model, report)
            found = run.settings(model, report, accept_failed_gate=True)
            self.assertEqual((found["merge"], found["pooling"]), (0.7, "mean"))
            self.assertEqual(found["gate"], {"passed": False, "accepted_by_user": True, "weakest": weakest})

    def test_a_passed_gate_records_nothing_extra(self):
        with tempfile.TemporaryDirectory() as folder:
            found = run.settings(*reported(Path(folder)), accept_failed_gate=True)
            self.assertNotIn("gate", found)

    def test_another_model_or_no_threshold_is_still_refused(self):
        for changed in ({"trained": TRAINED | {"seed": 2}}, {"marked": MARKED | {"merge_threshold": None}}):
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(run.GroupError):
                run.settings(*reported(Path(folder), passed=False, **changed), accept_failed_gate=True)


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


class OtherKinds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        schools = [dict(node(f"s{i}", name, f"r{i}", sentence=f"{name} dạy"), node_id=f"r{i}~o1", node_type="Organization")
                   for i, name in enumerate(("Lê Quý Đôn", "Lê Quý Đôn", "Chu Văn An"), 1)]
        people = [node("n1", "An", "r9", sentence="An hát")]
        (self.out / "nodes.jsonl").write_text("".join(json.dumps(n) + "\n" for n in schools + people), "utf-8")
        (self.out / "id_map.jsonl").write_text("", "utf-8")

    def command(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(["group", "--type", "Organization", "--out", str(self.out), "--device", "cpu", *extra])

    def prepared(self):
        model, report = kinds.model_dir(self.out, "Organization"), kinds.eval_report(self.out, "Organization")
        model.mkdir(parents=True)
        tiny_model(model)
        (model / "train.json").write_text(json.dumps(TRAINED), "utf-8")
        marked = MARKED | {"merge_threshold": 0.99, "suggest_threshold": 0.0}
        report.write_text(json.dumps({"gate": {"passed": True}, "modes": {"marked": marked}}), "utf-8")

    def test_the_organizations_are_written_with_their_own_names_and_keys(self):
        self.prepared()
        written = []
        for _ in range(2):
            self.assertEqual(self.command(), 0)                       # mô hình và báo cáo lấy theo --out và loại
            written.append([(self.out / name).read_bytes() for name in kinds.group_files("Organization")])
        self.assertEqual(written[0], written[1])
        rows = lambda name: [json.loads(line) for line in (self.out / name).read_text("utf-8").splitlines()]
        members = rows("membership.organization.jsonl")
        self.assertEqual([row["node_id"] for row in members], ["r1~o1", "r2~o1", "r3~o1"])
        self.assertEqual({row["organization_id"] for row in members}, {"r1~o1", "r3~o1"})
        self.assertEqual(sorted(n for found in rows("organizations.jsonl") for n in found["node_ids"]),
                         ["r1~o1", "r2~o1", "r3~o1"])
        summary = json.loads((self.out / "grouping_summary.organization.json").read_text("utf-8"))
        self.assertEqual((summary["kind"], summary["nodes"], summary["persons"]), ("Organization", 3, 2))
        self.assertFalse((self.out / "persons.jsonl").exists())

    def test_a_kind_with_no_nodes_says_how_to_build_them_and_writes_nothing(self):
        self.prepared()
        preview = self.root / "xem"
        with contextlib.redirect_stderr(io.StringIO()) as error, contextlib.redirect_stdout(io.StringIO()):
            code = main(["group", "--type", "Location", "--out", str(self.out), "--to", str(preview), "--device", "cpu",
                         "--model", str(kinds.model_dir(self.out, "Organization")),
                         "--report", str(kinds.eval_report(self.out, "Organization"))])
        self.assertEqual(code, 1)
        self.assertIn("build --types", error.getvalue())
        self.assertFalse(preview.exists())

    def test_a_model_that_did_not_pass_the_gate_writes_nothing(self):
        self.prepared()
        report = kinds.eval_report(self.out, "Organization")
        report.write_text(json.dumps({"gate": {"passed": False}, "modes": {"marked": MARKED}}), "utf-8")
        self.assertEqual(self.command(), 1)
        self.assertFalse((self.out / "organizations.jsonl").exists())

    def test_the_user_can_accept_a_failed_gate_and_the_summary_says_so(self):
        self.prepared()
        report = kinds.eval_report(self.out, "Organization")
        marked = MARKED | {"merge_threshold": 0.99, "suggest_threshold": 0.0}
        report.write_text(json.dumps({"gate": {"passed": False, "weakest": ["different_name", 0.919]},
                                      "modes": {"marked": marked}}), "utf-8")
        self.assertEqual(self.command("--accept-failed-gate"), 0)
        summary = json.loads((self.out / "grouping_summary.organization.json").read_text("utf-8"))
        self.assertEqual(summary["gate"], {"passed": False, "accepted_by_user": True,
                                           "weakest": ["different_name", 0.919]})
        self.assertEqual(json.loads(report.read_text("utf-8"))["gate"]["passed"], False)    # báo cáo đo không bị sửa

    def test_without_merging_every_node_stays_alone_and_no_model_is_needed(self):
        self.assertEqual(self.command("--no-merge"), 0)                  # chưa có mô hình hay báo cáo đo nào
        rows = lambda name: [json.loads(line) for line in (self.out / name).read_text("utf-8").splitlines()]
        members = rows("membership.organization.jsonl")
        self.assertEqual([(row["node_id"], row["organization_id"], row["status"], row["score"]) for row in members],
                         [(f"r{i}~o1", f"r{i}~o1", "single", None) for i in (1, 2, 3)])
        self.assertEqual([found["node_ids"] for found in rows("organizations.jsonl")],
                         [["r1~o1"], ["r2~o1"], ["r3~o1"]])
        self.assertEqual(rows("suggestions.organization.jsonl"), [])
        summary = json.loads((self.out / "grouping_summary.organization.json").read_text("utf-8"))
        self.assertEqual((summary["kind"], summary["merged"], summary["nodes"], summary["persons"],
                          summary["persons_with_two_nodes"]), ("Organization", False, 3, 3, 0))
        self.assertEqual(summary["thresholds"], {"merge": None, "suggest": None})
        self.assertNotIn("gate", summary)

    def test_without_merging_a_node_that_is_never_compared_keeps_its_status(self):
        title = dict(node("t", "Trường X", "r7"), node_id="r7~o1", node_type="Organization")      # chỉ có tên dòng
        with (self.out / "nodes.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(title) + "\n")
        self.assertEqual(self.command("--no-merge"), 0)
        members = [json.loads(line) for line in (self.out / "membership.organization.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual({row["node_id"]: row["status"] for row in members}["r7~o1"], "name_only")

    def test_not_merging_cannot_be_combined_with_a_model_or_an_accepted_gate(self):
        self.assertFalse(parser().parse_args(["group"]).no_merge)
        for extra in (("--model", "m"), ("--report", "r"), ("--accept-failed-gate",)):
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["group", "--type", "Organization", "--out", str(self.out), "--no-merge", *extra]), 1)
            self.assertIn("--no-merge", error.getvalue())
            self.assertFalse((self.out / "organizations.jsonl").exists())

    def test_assemble_keys_rows_by_the_given_id_key(self):
        items = [item("a", "An"), item("b", "An")]
        sources = {"a": ["r-a"], "b": ["r-b"]}
        pairs = np.array([[0, 1]], dtype=np.int64)
        groups, members, near = run.assemble(items, sources, turned(0, 1), pairs, cos(15), cos(45), "location_id")
        self.assertEqual((groups[0]["location_id"], members[0]["location_id"]), ("a", "a"))
        self.assertNotIn("person_id", groups[0])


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
        for kind in kinds.ORDER:
            measured = kinds.eval_report("out", kind)
            self.assertNotEqual(measured.parent.name, "reports")      # contract.check đòi mọi reports/*.json theo khuôn
        self.assertEqual(parser().parse_args(["group"]).type, "Person")


if __name__ == "__main__":
    unittest.main()
