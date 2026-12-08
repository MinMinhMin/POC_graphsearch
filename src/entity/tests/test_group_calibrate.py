"""File cặp để chấm mù, việc gọi người chấm (giả), và lệnh chọn ngưỡng bằng cặp data thật."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import files, kinds
from src.entity.__main__ import main
from src.entity.grouping import cluster, grade, inputs, realpairs, run, sample
from src.entity.tests import support


def item(node, name, record):
    return inputs.Item(node, record, name, f"dòng {record}", ("Khác Tên",), (("Câu về Mai Linh.", ((7, 15),)),), "")


CONTEXT = {"a": ("B › Nhóm", "mô tả a"), "b": ("", "")}


class PairFile(unittest.TestCase):
    def made(self):
        a, b, c, d = item("a", "Mai Linh", "r1"), item("b", "Mai Linh", "r2"), item("c", "VCCorp", "r3"), \
            item("d", "VCCorp", "r4")
        controls = [("same", c, d)]
        return grade.pair_file([("find", a, b)], CONTEXT, "Organization", controls, seed=3)

    def test_the_grader_sees_only_the_two_sides_and_never_the_origin_or_the_truth(self):
        found = self.made()
        self.assertEqual([sorted(entry) for entry in found["items"]], [["A", "B", "id"]] * 2)
        side = next(e["A"] for e in found["items"] if e["A"]["tên"] == "Mai Linh")
        self.assertEqual(sorted(side), sorted(["tên", "tên dòng", "nhóm", "cùng dòng", "mô tả của dòng", "câu có tên"]))
        self.assertEqual(side["câu có tên"], ["Câu về [M] Mai Linh [/M]."])
        shown = json.dumps(found["items"], ensure_ascii=False)
        for secret in ("find", "control", "node_a"):
            self.assertNotIn(secret, shown)

    def test_places_are_asked_about_as_places_not_as_organizations(self):
        pair = ("find", item("a", "Việt Nam", "r1"), item("b", "Việt Nam", "r2"))
        found = grade.pair_file([pair], CONTEXT, "Location")
        self.assertEqual(found["kind"], "Location")
        self.assertIn("cùng một địa điểm", found["prompt"])
        self.assertNotIn("tổ chức không", found["prompt"])
        # hai ý phải có: tên một nơi duy nhất thì khác dòng vẫn là một; tên nhiều nơi cùng mang thì cần ngữ cảnh
        self.assertIn("dù hai dòng kể hai chuyện không liên quan", found["prompt"])
        self.assertIn("cần ngữ cảnh cho thấy cùng một nơi", found["prompt"])

    def test_the_key_keeps_the_nodes_the_origin_and_the_truth_of_controls(self):
        found = self.made()
        keys = {row["origin"]: row for row in found["key"]}
        self.assertEqual((keys["find"]["node_a"], keys["find"]["node_b"]), ("a", "b"))
        self.assertEqual(keys["control"]["truth"], "same")
        self.assertEqual(sorted(row["id"] for row in found["key"]), [1, 2])

    def test_labelled_rows_come_back_from_a_graded_file_and_ungraded_pairs_are_left_out(self):
        found = self.made()
        keyed = {row["origin"]: row["id"] for row in found["key"]}
        found["codex"] = [{"id": keyed["find"], "label": "same", "wrong_kind": False, "reason": ""}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.json"
            path.write_text(json.dumps(found), "utf-8")
            self.assertEqual(grade.labelled([path]), [("find", "a", "b", "same")])

    def test_earlier_files_count_as_pairs_taken_from_a_grouping(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.json"
            path.write_text(json.dumps({"key": [{"id": 1, "origin": "machine", "node_a": "a", "node_b": "b"}],
                                        "codex": [{"id": 1, "label": "different"}]}), "utf-8")
            self.assertEqual(grade.labelled([path]), [("merged", "a", "b", "different")])


class Grading(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pairs.json"
        items = [{"id": n, "A": {"tên": f"a{n}"}, "B": {"tên": f"b{n}"}} for n in range(1, 8)]
        self.path.write_text(json.dumps({"prompt": "chấm đi", "items": items, "key": [], "codex": []}), "utf-8")
        self.prompts = []

    def answer(self, prompt, drop=()):
        self.prompts.append(prompt)
        asked = [entry["id"] for entry in json.loads(prompt.split("\n\n", 1)[1])]
        return [{"id": n, "label": "same", "wrong_kind": False, "reason": "r"} for n in asked if n not in drop] + [
            {"id": 99, "label": "same"}, {"id": asked[0], "label": "có lẽ"}]

    def answered(self):
        return [row["id"] for row in json.loads(self.path.read_text("utf-8"))["codex"]]

    def test_pairs_are_asked_in_batches_and_only_valid_answers_are_kept(self):
        left = grade.grade(self.path, self.answer, batch=3, workers=2, progress=lambda line: None)
        self.assertEqual((left, self.answered(), len(self.prompts)), (0, [1, 2, 3, 4, 5, 6, 7], 3))
        self.assertTrue(all(prompt.startswith("chấm đi\n\n") for prompt in self.prompts))

    def test_a_second_run_asks_only_what_is_still_missing(self):
        left = grade.grade(self.path, lambda prompt: self.answer(prompt, drop=(2, 5)), batch=3, workers=1,
                           progress=lambda line: None)
        self.assertEqual((left, self.answered()), (2, [1, 3, 4, 6, 7]))
        self.prompts.clear()
        self.assertEqual(grade.grade(self.path, self.answer, batch=3, workers=1, progress=lambda line: None), 0)
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual(self.answered(), [1, 2, 3, 4, 5, 6, 7])

    def test_a_failing_batch_is_reported_and_the_others_are_kept(self):
        said = []

        def flaky(prompt):
            if '"a4"' in prompt:
                raise RuntimeError("hết lượt")
            return self.answer(prompt)
        left = grade.grade(self.path, flaky, batch=3, workers=1, progress=said.append)
        self.assertEqual((left, self.answered()), (3, [1, 2, 3, 7]))
        self.assertIn("hết lượt", " ".join(said))


class Skipping(unittest.TestCase):
    def test_pairs_already_graded_are_not_drawn_from_a_grouping_again(self):
        items = [item(f"n{i}", "Mai Linh", f"r{i}") for i in range(3)]
        membership = [{"node_id": found.node_id, "organization_id": "n0", "score": 1.0} for found in items]
        wanted = (("cùng tên, khác dòng", 3),)
        everything = sample.pairs(items, membership, wanted=wanted)
        self.assertEqual(len(everything), 3)
        skip = {frozenset(("n0", "n1")), frozenset(("n2", "n0"))}
        left = sample.pairs(items, membership, wanted=wanted, skip=skip)
        self.assertEqual([(a.node_id, b.node_id) for _, a, b in left], [("n1", "n2")])


class DrawingFromMerges(unittest.TestCase):
    """group-pairs --train --merged: cặp để dạy lấy từ chính những chỗ một cách gom đang gộp."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        code, said = self.ws.run("build", "--types", "Person", "Organization")
        self.assertEqual(code, 0, said)
        nodes = files.read_rows(self.ws.out / "nodes.jsonl")
        [school] = [node for node in nodes if node["node_type"] == "Organization"]
        rows = {part: [r for r in (f"row-{n}" for n in range(200)) if realpairs.part_of(r) == part]
                for part in realpairs.PARTS}
        self.clean = [f"c{i}~o1" for i in range(3)]
        places = dict(zip(self.clean, rows["calibration"])) | {"gate~o1": rows["test"][0],
                                                              "used~o1": rows["calibration"][3]}
        for node_id, record in places.items():
            name = f"Trường {node_id}"
            told = school["attributes"] | {"record": {inputs.NAME_FIELD: f"Dòng {node_id}"}, "mentions": [
                {"field": "description", "text": f"{name} ở đây.", "start": 0, "end": len(name), "score": 0.9}]}
            nodes.append(school | {"node_id": node_id, "name": name, "source_ids": [record], "attributes": told})
        files.write_files({self.ws.out / "nodes.jsonl": files.jsonl(nodes)})
        self.preview = self.ws.root / "preview"
        self.preview.mkdir()
        organization = [node["node_id"] for node in nodes if node["node_type"] == "Organization"]
        files.write_files({self.preview / kinds.group_files("Organization")[1]: files.jsonl(
            [{"node_id": node_id, "organization_id": "two" if node_id == "c2~o1" else "one", "score": 1.0}
             for node_id in organization])})
        self.used = self.ws.root / "used.json"
        self.used.write_text(json.dumps({"key": [{"id": 1, "origin": "find", "node_a": "used~o1",
                                                  "node_b": school["node_id"]}], "codex": []}), "utf-8")

    def test_only_merged_pairs_of_clean_nodes_outside_the_gate_part_are_drawn(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["group-pairs", "--out", str(self.ws.out), "--data", str(self.ws.data),
                         "--to", str(self.ws.root / "pairs"), "--train", "--merged", str(self.preview),
                         "--name", "hard", "--control-count", "0", "--avoid", str(self.used)])
        self.assertEqual(code, 0, said.getvalue())
        keys = json.loads((self.ws.root / "pairs" / "hard.json").read_text("utf-8"))["key"]
        self.assertEqual({row["origin"] for row in keys}, {"train"})
        self.assertEqual([sorted((row["node_a"], row["node_b"])) for row in keys], [["c0~o1", "c1~o1"]])


@unittest.skipUnless(importlib.util.find_spec("torch"), "cần torch (src/entity/requirements-model.txt)")
class Calibrate(unittest.TestCase):
    def setUp(self):
        from src.entity.tests.test_group_encoder import tiny_model
        from src.entity.tests.test_group_run import MARKED, TRAINED
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        code, said = self.ws.run("build", "--types", "Person", "Organization")
        self.assertEqual(code, 0, said)
        self.model = kinds.model_dir(self.ws.out, "Organization")
        tiny_model(self.model)
        (self.model / "train.json").write_text(json.dumps(TRAINED), "utf-8")
        self.report = kinds.eval_report(self.ws.out, "Organization")
        self.report.parent.mkdir(parents=True, exist_ok=True)
        self.report.write_text(json.dumps({"gate": {"passed": False},
                                           "modes": {"marked": MARKED | {"merge_threshold": 0.3}}}), "utf-8")
        # thêm node tổ chức để có cặp chấm: ba lần nhắc cùng tên ở ba dòng
        nodes = files.read_rows(self.ws.out / "nodes.jsonl")
        [school] = [node for node in nodes if node["node_type"] == "Organization"]
        self.ids = [f"z{i}~o1" for i in range(3)]
        told = school["attributes"] | {"mentions": [{"field": "description", "text": f"{school['name']} ở đây.",
                                                    "start": 0, "end": len(school["name"]), "score": 0.9}]}
        nodes += [school | {"node_id": node_id, "source_ids": [node_id[:2]], "attributes": told}   # có câu nên được đem so
                  for node_id in self.ids]
        files.write_files({self.ws.out / "nodes.jsonl": files.jsonl(nodes)})

    def pairs(self, name, rows):
        path = self.ws.root / name
        path.write_text(json.dumps({"key": [{"id": n, "origin": origin, "node_a": a, "node_b": b}
                                            for n, (origin, a, b, _) in enumerate(rows, 1)],
                                    "codex": [{"id": n, "label": row[3]} for n, row in enumerate(rows, 1)]}), "utf-8")
        return str(path)

    def calibrate(self, *extra):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["group-calibrate", "--type", "Organization", "--out", str(self.ws.out), "--device", "cpu",
                         *extra])
        self.assertEqual(code, 0, said.getvalue())
        return json.loads(self.report.read_text("utf-8"))

    def test_a_threshold_and_a_passed_gate_make_the_model_usable_for_grouping(self):
        a, b, c = self.ids
        calibration = self.pairs("c.json", [("find", a, b, "same"), ("find", a, c, "same")])
        gate = self.pairs("g.json", [("merged", b, c, "same"), ("find", a, c, "same")])
        report = self.calibrate("--pairs", calibration, "--gate", gate)
        self.assertTrue(report["gate"]["passed"])
        self.assertEqual(report["wiki_gate"], {"passed": False})
        self.assertEqual(report["modes"]["marked"]["wiki_merge_threshold"], 0.3)
        threshold = report["modes"]["marked"]["merge_threshold"]
        self.assertEqual(report["real"]["threshold"], threshold)
        self.assertEqual(run.settings(self.model, self.report)["merge"], threshold)
        again = self.calibrate("--pairs", calibration, "--gate", gate)          # chạy lại giữ số Wikipedia gốc
        self.assertEqual((again["modes"]["marked"]["wiki_merge_threshold"], again["wiki_gate"]), (0.3, {"passed": False}))

    def test_without_a_gate_sample_the_model_stays_unusable(self):
        a, b, _ = self.ids
        report = self.calibrate("--pairs", self.pairs("c.json", [("find", a, b, "same")]))
        self.assertFalse(report["gate"]["passed"])
        with self.assertRaises(run.GroupError):
            run.settings(self.model, self.report)

    def taught(self, rows, measured=()):
        """Ghi như thể mô hình đã được dạy thêm bằng các cặp này, khi bộ đo gồm measured."""
        path = self.model / "train.json"
        trained = json.loads(path.read_text("utf-8")) | {
            "pair_files": [self.pairs("t.json", rows)],
            "measured_files": [self.pairs(f"m{n}.json", [row]) for n, row in enumerate(measured)]}
        path.write_text(json.dumps(trained), "utf-8")
        report = json.loads(self.report.read_text("utf-8"))
        report["modes"]["marked"]["trained"] = trained
        self.report.write_text(json.dumps(report), "utf-8")

    def test_measuring_on_data_the_model_was_taught_is_refused(self):
        a, b, c = self.ids                                     # ba lần nhắc cùng tên, cùng câu
        self.taught([("train", a, b, "same")])
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["group-calibrate", "--type", "Organization", "--out", str(self.ws.out), "--device", "cpu",
                         "--pairs", self.pairs("c.json", [("find", a, c, "same")])])
        self.assertEqual(code, 1, said.getvalue())
        self.assertIn("lẫn", said.getvalue())

    def test_clean_measuring_pairs_are_recorded_as_sharing_nothing_with_training(self):
        a, b, _ = self.ids
        self.taught([])
        report = self.calibrate("--pairs", self.pairs("c.json", [("find", a, b, "same")]))
        self.assertEqual(report["real"]["leakage"], {"training_nodes": 0, "shared_with_measuring": 0})

    def test_pairs_left_out_of_training_because_they_were_measured_do_not_count_as_taught(self):
        a, b, c = self.ids
        self.taught([("train", a, b, "same")], measured=[("find", a, c, "same")])
        report = self.calibrate("--pairs", self.pairs("c.json", [("find", a, c, "same")]))
        self.assertEqual(report["real"]["leakage"], {"training_nodes": 0, "shared_with_measuring": 0})

    def test_a_margin_asks_more_of_the_calibration_pairs_than_of_the_gate(self):
        a, b, c = self.ids
        nine_of_ten = [("find", a, b, "same")] * 9 + [("find", a, c, "different")]
        report = self.calibrate("--pairs", self.pairs("c.json", nine_of_ten), "--margin", "0.06")
        self.assertIsNone(report["real"]["threshold"])                 # 90% không quá 85% + 6 điểm
        everything_right = self.pairs("r.json", [("find", a, b, "same")])
        report = self.calibrate("--pairs", everything_right, "--gate", self.pairs("g.json", nine_of_ten),
                                "--margin", "0.06")
        self.assertTrue(report["gate"]["passed"])                      # cổng vẫn chấm đúng mức 85%
        self.assertEqual((report["real"]["goal"], report["real"]["margin"]), (0.85, 0.06))

    def apart(self):
        """Thêm một lần nhắc cùng tên nhưng câu khác hẳn, để vector của nó lệch khỏi ba lần kia."""
        nodes = files.read_rows(self.ws.out / "nodes.jsonl")
        [like] = [node for node in nodes if node["node_id"] == self.ids[0]]
        text = f"Năm 1990 đội bóng của {like['name']} thắng một giải đấu lớn ở miền xa."
        start = text.index(like["name"])
        mention = {"field": "description", "text": text, "start": start, "end": start + len(like["name"]), "score": 0.9}
        nodes.append(like | {"node_id": "z9~o1", "source_ids": ["z9"],
                             "attributes": like["attributes"] | {"mentions": [mention]}})
        files.write_files({self.ws.out / "nodes.jsonl": files.jsonl(nodes)})
        return "z9~o1"

    def test_a_decided_threshold_is_not_replaced_by_the_one_calibration_would_choose(self):
        a, b, _ = self.ids
        report = self.calibrate("--pairs", self.pairs("c.json", [("find", a, b, "same")]), "--threshold", "0.9")
        self.assertEqual(report["modes"]["marked"]["merge_threshold"], 0.9)
        self.assertEqual((report["real"]["threshold"], report["real"]["fixed_threshold"]), (0.9, True))

    def test_precision_only_passes_a_gate_that_finds_less_than_merging_equal_names(self):
        a, b, _ = self.ids
        d = self.apart()
        calibration = self.pairs("c.json", [("find", a, b, "same")])
        gate = self.pairs("g.json", [("find", a, b, "same"), ("find", a, d, "same")])
        both = self.calibrate("--pairs", calibration, "--gate", gate, "--threshold", "0.9999")
        found = both["real"]["gate"]["measured"]
        self.assertEqual((found["found"], found["found_by_name"]), (1, 2))
        self.assertFalse(both["gate"]["passed"])
        precise = self.calibrate("--pairs", calibration, "--gate", gate, "--threshold", "0.9999", "--precision-only")
        self.assertTrue(precise["gate"]["passed"])
        self.assertEqual((precise["gate"]["found_condition"], precise["real"]["found_condition"]), (False, False))
        self.assertEqual(run.settings(self.model, self.report)["merge"], 0.9999)

    def test_precision_only_also_decides_how_the_threshold_is_chosen(self):
        a, b, _ = self.ids
        calibration = self.pairs("c.json", [("find", a, b, "same")])
        with mock.patch.object(realpairs, "choose", wraps=realpairs.choose) as chose:
            self.calibrate("--pairs", calibration, "--precision-only")
            self.calibrate("--pairs", calibration)
        self.assertEqual([call.args[2] for call in chose.call_args_list], [False, True])

    def test_a_higher_lowest_threshold_groups_and_measures_nothing_below_it(self):
        a, b, _ = self.ids                      # gom tới mức thấp tốn rất nhiều RAM khi một loại có quá đông node
        pairs = self.pairs("c.json", [("find", a, b, "same")])
        with mock.patch.object(cluster, "merges", wraps=cluster.merges) as merged:
            report = self.calibrate("--pairs", pairs, "--lowest", "0.8")
        self.assertEqual(merged.call_args.args[2], 0.8)
        self.assertEqual(min(level for level, _ in report["real"]["calibration"]["curve"]), 0.8)

    def test_a_decided_threshold_below_the_measured_range_is_refused(self):
        a, b, _ = self.ids
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["group-calibrate", "--type", "Organization", "--out", str(self.ws.out), "--device", "cpu",
                         "--pairs", self.pairs("c.json", [("find", a, b, "same")]), "--threshold", "0.3"])
        self.assertEqual(code, 1, said.getvalue())
        self.assertIn("0.5", said.getvalue())

    def test_no_threshold_reaching_the_bar_leaves_no_threshold(self):
        a, b, _ = self.ids
        report = self.calibrate("--pairs", self.pairs("c.json", [("find", a, b, "different")]))
        self.assertIsNone(report["modes"]["marked"]["merge_threshold"])
        self.assertFalse(report["gate"]["passed"])


if __name__ == "__main__":
    unittest.main()
