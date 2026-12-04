import json
import tempfile
import unittest
from unittest import mock

from src.entity import explore, models
from src.entity.tests import support
from src.entity.tests.support import FakeBackend


class LoadRaw(unittest.TestCase):
    ROWS = [support.record("a", "Một"), support.record("b", "Hai")]

    def test_jsonl_array_and_single_object(self):
        lines = [json.dumps(r, ensure_ascii=False) + "\n" for r in self.ROWS]
        self.assertEqual(explore.load_raw(lines), self.ROWS)
        self.assertEqual(explore.load_raw(json.dumps(self.ROWS, indent=2).splitlines(True)), self.ROWS)
        self.assertEqual(explore.load_raw(["﻿" + lines[0]]), self.ROWS[:1])

    def test_problems_name_the_line(self):
        good = '{"id": "a", "canonical_name": "x"}\n'
        cases = {"dòng 3: thiếu id": [good, "\n", '{"canonical_name": "y"}\n'],
                 "dòng 2: JSON không hợp lệ": [good, "{hỏng\n"],
                 "dòng 2: id lặp lại": [good, good],
                 "dòng 1: aliases phải là danh sách chuỗi": ['{"id": "a", "canonical_name": "x", "aliases": "y"}\n'],
                 "phần tử 1: không phải object": ["[1]"],
                 "không có bản ghi nào": ["  \n"]}
        for message, lines in cases.items():
            with self.subTest(message), self.assertRaisesRegex(explore.RawDataError, message):
                explore.load_raw(lines)

    def test_select_is_repeatable_and_filters(self):
        records = [support.record(f"s{i:02d}", f"Ca Sĩ {i}") for i in range(30)] + [
            support.record("t1", "Trường Ví Dụ", path="B › Học › Trường", aliases=["Mái trường Cũ"])]
        first = explore.select(records, size=5, seed=7)
        self.assertEqual(first, explore.select(list(reversed(records)), size=5, seed=7))
        self.assertEqual([r["id"] for r in explore.select(records, level1="Học")], ["t1"])
        self.assertEqual([r["id"] for r in explore.select(records, query="mái TRƯỜNG")], ["t1"])


class Subset(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        self.paths = explore.Paths(self.ws.data, self.ws.out, self.ws.eval, self.ws.ontology, self.ws.path_groups,
                                   self.ws.record_flags)
        self.records = list(support.RECORDS)
        self.flags = {key: frozenset([value]) for key, value in support.FLAGS.items()}

    def run_models(self, names=("nlphust", "gliner", "nli")):
        return explore.run_subset(self.records, names, self.paths)

    def test_models_run_one_after_another_without_touching_the_real_outputs(self):
        results, stats, problems = self.run_models()
        self.assertEqual((sorted(results), problems, FakeBackend.loads),
                         (["gliner", "nli", "nlphust"], [], ["nlphust", "gliner", "nli"]))
        self.assertEqual(stats["gliner"]["vram_after_mb"], 12)
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.assertFalse((self.ws.out / "entity" / "person" / "gliner.jsonl").exists())
        self.assertTrue((self.ws.out / "entity" / "person" / "gliner.cache.jsonl").exists())

    def test_one_failing_model_does_not_stop_the_others(self):
        def load(name, *args):
            if name == "gliner":
                raise models.ModelError("VRAM trống 100 MB")
            return FakeBackend(name)
        with mock.patch.object(models, "load", load):
            results, _, problems = self.run_models()
        self.assertEqual(sorted(results), ["nli", "nlphust"])
        self.assertTrue(any("GLiNER" in p and "VRAM trống" in p for p in problems), problems)

    def test_rows_say_who_is_a_person_in_plain_words(self):
        results, _, _ = self.run_models()
        rows = {row["id"]: row for row in explore.rows(self.records, self.flags, results, "majority")}
        self.assertEqual((rows["d4"]["Kết luận"], rows["d4"]["NlpHUST"], rows["d4"]["GLiNER"], rows["d4"]["Bất đồng"]),
                         ("Người", "✓", "✗", True))
        self.assertEqual((rows["c3"]["Kết luận"], rows["c3"]["Đoạn nhận ra"]), ("Khác", ""))
        self.assertIn("Cụ Lan", rows["d4"]["Đoạn nhận ra"])
        self.assertEqual(explore.decisions(results)[0], "nlphust")
        self.assertEqual(explore.decisions({"nli": results["nli"]}), ["nli"])
        self.assertEqual(explore.agreement(self.records, self.flags, results), {0: 1, 1: 1, 2: 1, 3: 3})

    def planned(self, decision):
        results, _, _ = self.run_models()
        return explore.planned(self.records, self.flags, results, decision)

    def test_planned_nodes_are_what_build_would_write(self):
        nodes, id_map = self.planned("majority")
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        code, text = self.ws.run("build", "--decision", "majority")
        self.assertEqual(code, 0, text)
        self.assertEqual((nodes, id_map), (self.ws.rows("out/nodes.jsonl"), self.ws.rows("out/id_map.jsonl")))

    def test_examples_by_kind_and_name(self):
        nodes, _ = self.planned("majority")
        found, total = explore.examples(nodes, explore.PEOPLE_ONLY, size=2, seed=3)
        self.assertEqual((len(found), total, {n["node_type"] for n in found}), (2, 4, {"Person"}))
        self.assertEqual(explore.examples(nodes, explore.PEOPLE_ONLY, size=2, seed=3)[0], found)
        self.assertEqual([n["node_id"] for n in explore.examples(nodes, explore.DISAGREED)[0]], ["c3", "d4"])
        self.assertEqual([n["name"] for n in explore.examples(nodes, explore.OTHERS_ONLY, "ban CÔNG")[0]],
                         ["Phơi đồ ngoài ban công"])

    def test_example_rows_and_differences(self):
        nodes, _ = self.planned("majority")
        [row] = explore.node_rows([next(n for n in nodes if n["node_id"] == "e5")], {r["id"]: r for r in self.records})
        self.assertEqual((row["Tên"], row["Kết luận"], row["NlpHUST"], row["Tên khác"], row["id"]),
                         ("Trần Thị Bích (Vingroup)", "Người", "✓", "Bích Trần · T. Bích", "e5"))
        stricter, _ = self.planned("all")
        self.assertEqual(explore.differences(stricter, nodes), (0, 1))          # d4 từ người thành khác
        self.assertEqual(explore.differences(nodes, stricter), (1, 0))

    def test_highlight_marks_segments_and_escapes_the_rest(self):
        self.assertEqual(explore.highlight("<b>An</b>", [[3, 5, 0.9]]), "&lt;b&gt;<mark>An</mark>&lt;/b&gt;")

    def test_paths_from_environment(self):
        defaults = explore.Paths.from_env({})
        self.assertEqual(defaults.data.parts[-2:], ("data", "branch_B.jsonl"))
        self.assertEqual(str(explore.Paths.from_env({"ENTITY_OUT": "/x/out"}).out), "/x/out")


if __name__ == "__main__":
    unittest.main()
