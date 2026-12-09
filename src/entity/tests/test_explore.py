import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import build, explore, extract, files, kinds, models
from src.entity.tests import support
from src.entity.tests.support import FakeBackend


class Folders(unittest.TestCase):
    def test_a_folder_brings_its_own_ontology_and_a_hand_set_one_stays_with_the_configured_folder(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            (root / "out" / "multi" / "ontology").mkdir(parents=True)
            configured = explore.Paths.from_env({"ENTITY_OUT": str(root / "out"), "ENTITY_ONTOLOGY": str(root / "hand")})
            self.assertEqual(explore.switched(configured, root / "out", {"ENTITY_ONTOLOGY": "x"}).ontology,
                             root / "hand")
            moved = explore.switched(configured, root / "out" / "multi", {"ENTITY_ONTOLOGY": "x"})
            self.assertEqual((moved.out, moved.ontology), (root / "out" / "multi", root / "out" / "multi" / "ontology"))
            self.assertEqual(explore.switched(moved, root / "out", {}).ontology, explore.ROOT / "ontology")

    def test_folders_with_nodes_are_listed_from_either_side(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            for folder in (root / "out", root / "out" / "multi", root / "out" / "models" / "nlphust"):
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "nodes.jsonl").write_text("", "utf-8")
            for configured in (root / "out", root / "out" / "multi"):
                found = explore.Paths.from_env({"ENTITY_OUT": str(configured)})
                self.assertEqual(explore.output_folders(found), [root / "out", root / "out" / "multi"])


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

    def test_highlight_marks_spans_and_escapes_the_rest(self):
        self.assertEqual(explore.highlight("<b>An</b>", [(3, 5)]), "&lt;b&gt;<mark>An</mark>&lt;/b&gt;")

    def test_paths_from_environment(self):
        self.assertEqual(explore.Paths.from_env({}).data.parts[-2:], ("data", "branch_B.jsonl"))
        self.assertEqual(str(explore.Paths.from_env({"ENTITY_OUT": "/x/out"}).out), "/x/out")


class Subset(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        self.paths = explore.Paths(self.ws.data, self.ws.out, self.ws.eval, self.ws.ontology, self.ws.path_groups,
                                   self.ws.record_flags)
        self.records = list(support.RECORDS)
        self.by_id = {r["id"]: r for r in self.records}

    def run_model(self, name="nlphust"):
        found, problem = explore.run_model(self.records, name, self.paths)
        self.assertEqual(problem, "")
        return found

    def test_one_model_runs_and_the_real_outputs_are_untouched(self):
        found = self.run_model()
        self.assertEqual((FakeBackend.loads, found["summary"]["person_nodes"], found["stats"]["nlphust"]["vram_after_mb"]),
                         (["nlphust"], 8, 12))
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.assertFalse((self.ws.out / "models").exists())
        self.assertTrue((self.ws.out / "entity" / "person" / "nlphust.cache.jsonl").exists())

    def test_the_combined_row_costs_both_models_run_one_after_the_other(self):
        for name, seconds, vram, ram in (("nlphust", 10.5, 1400, 1700), ("gliner", 30, 3400, 3600)):
            files.write_files({extract.person_directory(self.paths.out) / f"{name}.stats.json": json.dumps(
                {"seconds": seconds, "vram_peak_mb": vram, "ram_peak_mb": ram, "vram_after_mb": 12})})
        [row] = explore.model_table(self.paths.out, {build.COMBINED: []})
        self.assertEqual((row["Thời gian chạy (s)"], row["VRAM đỉnh (MB)"], row["RAM đỉnh (MB)"],
                          row["VRAM sau khi thoát (MB)"]), (40.5, 3400, 3600, 12))

    def test_combined_runs_both_models_and_says_who_saw_each_person(self):
        found = self.run_model("combined")
        self.assertEqual(FakeBackend.loads, ["nlphust", "gliner"])
        rows = {row["node_id"]: row for row in explore.person_rows(found["nodes"])}
        self.assertEqual((rows["d4~p1"]["Model thấy"], rows["a1~p2"]["Model thấy"]), ("cả hai", "NlpHUST"))
        self.assertEqual(sorted(found["stats"]), ["gliner", "nlphust"])

    def test_a_failing_model_is_reported(self):
        def broken(*args, **kwargs):
            raise models.ModelError("VRAM trống 100 MB")
        with mock.patch.object(models, "load", broken):
            found, problem = explore.run_model(self.records, "gliner", self.paths)
        self.assertIsNone(found)
        self.assertIn("VRAM trống", problem)

    def test_person_rows_say_the_name_and_where_it_was_found(self):
        rows = {row["node_id"]: row for row in explore.person_rows(self.run_model()["nodes"])}
        self.assertEqual((rows["a1~p1"]["Tên người"], rows["a1~p1"]["Tìm thấy ở"]),
                         ("Nguyễn Văn An", "tên bản ghi, mô tả"))
        self.assertEqual((rows["a1~p2"]["Tìm thấy ở"], rows["a1~p2"]["Câu"]), ("mô tả", "Ông là bạn của Lê Lợi."))
        self.assertEqual([row["Bản ghi"] for row in explore.other_rows(self.run_model()["nodes"])],
                         ["Trường THPT Ví Dụ", "Phơi đồ ngoài ban công"])

    def test_more_kinds_are_built_from_the_same_model_run(self):
        found, problem = explore.run_model(self.records, "nlphust", self.paths,
                                           types=(kinds.PERSON, kinds.ORGANIZATION, kinds.LOCATION))
        self.assertEqual(problem, "")
        self.assertEqual(found["summary"]["nodes_by_type"], {"Person": 8, "Organization": 1, "Location": 0, "Other": 1})
        self.assertEqual(FakeBackend.loads, ["nlphust"])
        rows = explore.kind_rows(found["nodes"], kinds.ORGANIZATION)
        self.assertEqual([(row["Tên tổ chức"], row["Tìm thấy ở"], row["Bản ghi"]) for row in rows],
                         [("Trường THPT Ví Dụ", "tên bản ghi", "Trường THPT Ví Dụ")])
        self.assertEqual(explore.kind_rows(found["nodes"], kinds.LOCATION), [])
        self.assertEqual(explore.kind_rows(found["nodes"], kinds.PERSON), explore.person_rows(found["nodes"]))
        self.assertEqual([row["Bản ghi"] for row in explore.other_rows(found["nodes"])], ["Phơi đồ ngoài ban công"])

    def test_a_model_that_only_knows_people_refuses_other_kinds_before_running(self):
        for name in ("gliner", "combined"):
            with self.subTest(name):
                found, problem = explore.run_model(self.records, name, self.paths,
                                                   types=(kinds.PERSON, kinds.LOCATION))
                self.assertIsNone(found)
                self.assertIn("chỉ tách được người", problem)
                self.assertIn("địa điểm", problem)
        self.assertEqual(FakeBackend.loads, [])

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            explore.run_model(self.records, "nlphust", self.paths, types=("Event",))

    def test_record_view_highlights_each_segment(self):
        nodes = self.run_model()["nodes"]
        view = explore.record_view(self.by_id["a1"], frozenset(), nodes)
        self.assertEqual([title for title, _ in view], ["tên bản ghi", "mô tả", "mô tả"])
        self.assertIn("<mark>Lê Lợi</mark>", view[2][1])

    def test_comparison_rows(self):
        a, b = self.run_model("nlphust")["nodes"], self.run_model("gliner")["nodes"]
        table = explore.comparison(a, b, self.by_id)
        self.assertEqual({kind: len(rows) for kind, rows in table.items()},
                         {"different": 2, "wording": 1, "same": 3, "none": 1})
        row = next(r for r in table["different"] if r["record_id"] == "a1")
        self.assertEqual((row["Cả hai thấy"], row["Chỉ NlpHUST thấy"], row["Chỉ GLiNER thấy"]),
                         ("Nguyễn Văn An", "Lê Lợi", ""))

    def test_examples_and_changes_before_writing(self):
        a, b = self.run_model("nlphust")["nodes"], self.run_model("gliner")["nodes"]
        found, total = explore.examples(a, explore.PEOPLE_ONLY, "hari", size=5)
        self.assertEqual((total, [n["name"] for n in found]), (1, ["Hari Won"]))
        self.assertEqual(explore.changes(a, a), (0, 0))
        self.assertEqual(explore.changes(b, a), (1, 3))         # thêm "Bà Cụ Lan"; bớt hai "Lê Lợi" và "Cụ Lan"
        self.assertEqual(explore.node_rows(a[:1])[0]["Kết luận"], "Người")


if __name__ == "__main__":
    unittest.main()
