import json
import tempfile
import unittest

from src.entity import build, cache, explore, llm, models
from src.entity.tests import support, test_llm, test_models


class LoadRaw(unittest.TestCase):
    ROWS = [support.record("a", "Một"), support.record("b", "Hai")]

    def test_jsonl_array_and_single_object(self):
        lines = [json.dumps(r, ensure_ascii=False) + "\n" for r in self.ROWS]
        self.assertEqual(explore.load_raw(lines), self.ROWS)
        self.assertEqual(explore.load_raw(json.dumps(self.ROWS, indent=2).splitlines(True)), self.ROWS)
        self.assertEqual(explore.load_raw(json.dumps(self.ROWS[0], indent=2).splitlines(True)), self.ROWS[:1])
        self.assertEqual(explore.load_raw(["﻿" + lines[0]]), self.ROWS[:1])

    def test_record_as_given(self):
        self.assertEqual(explore.load_raw(['{"id": "a", "canonical_name": "x"}']), [{"id": "a", "canonical_name": "x"}])

    def test_problems_name_the_line(self):
        good = '{"id": "a", "canonical_name": "x"}\n'
        cases = {
            "dòng 3: thiếu id": [good, "\n", '{"canonical_name": "y"}\n'],
            "dòng 1: thiếu canonical_name": ['{"id": "a"}\n'],
            "dòng 2: JSON không hợp lệ": [good, "{hỏng\n"],
            "dòng 2: id lặp lại": [good, good],
            "dòng 1: aliases phải là danh sách chuỗi": ['{"id": "a", "canonical_name": "x", "aliases": "y"}\n'],
            "dòng 1: attrs phải là object": ['{"id": "a", "canonical_name": "x", "attrs": []}\n'],
            "phần tử 2: thiếu id": ['[{"id": "a", "canonical_name": "x"}, {"canonical_name": "y"}]'],
            "phần tử 1: không phải object": ["[1]"],
            "không có bản ghi nào": ["  \n"],
        }
        for message, lines in cases.items():
            with self.subTest(message), self.assertRaisesRegex(explore.RawDataError, message):
                explore.load_raw(lines)


class Choose(unittest.TestCase):
    RECORDS = [support.record(f"s{i:02d}", f"Ca Sĩ {i}") for i in range(30)] + [
        support.record("t1", "Trường Ví Dụ", support.SCHOOL, aliases=["Mái trường Cũ"])]

    def ids(self, **options):
        return [r["id"] for r in explore.select(self.RECORDS, **options)]

    def test_same_seed_same_subset(self):
        first = self.ids(level1=support.SINGER[0], size=5, seed=7)
        self.assertEqual(len(first), 5)
        self.assertEqual(first, sorted(first))
        again = explore.select(list(reversed(self.RECORDS)), level1=support.SINGER[0], size=5, seed=7)
        self.assertEqual([r["id"] for r in again], first)
        self.assertNotEqual(self.ids(level1=support.SINGER[0], size=5, seed=8), first)

    def test_filters(self):
        self.assertEqual(self.ids(level2=support.SCHOOL[1]), ["t1"])
        self.assertEqual(self.ids(query="mái TRƯỜNG"), ["t1"])
        self.assertEqual(self.ids(level1=support.SCHOOL[0], query="ca sĩ"), [])
        self.assertEqual(len(self.ids(size=100)), 31)

    def test_search(self):
        self.assertEqual(explore.search(self.RECORDS, "mái trường"), ["t1"])
        self.assertEqual(explore.search(self.RECORDS, "ca sĩ 1", limit=3), ["s01", "s10", "s11"])
        self.assertEqual(explore.search(self.RECORDS, "  "), [])


class Extract(unittest.TestCase):
    RECORDS = (
        *support.RECORDS,
        support.record("m1", "NSND Bé Mơ", description="Hát nhạc trẻ."),
        support.record("m2", "Bé Mơ", description="Hát nhạc trẻ."),
    )

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = support.Workspace(tmp.name, records=self.RECORDS)
        self.paths = explore.Paths(self.ws.data, self.ws.out, self.ws.eval, self.ws.ontology,
                                   self.ws.path_groups, self.ws.record_flags, self.ws.certified)
        self.records = explore.load_raw(self.ws.data.read_text(encoding="utf-8").splitlines(True))

    def rows(self, result, stage):
        return {row["record_id"]: row for row in explore.stage_rows(result, stage)}

    def full(self):
        def answer(rows):
            return [{"i": r["i"], "verdict": "different", "reason": "khác"} if "a" in r else
                    {"i": r["i"], "type": "Organization", "certain": True, "reason": "ban nhạc"} for r in rows]
        runner = models.Runner(test_models.FakePredictor(), cache.JsonlCache(None))
        adjudicator = llm.Adjudicator(test_llm.SETTINGS, cache.JsonlCache(None), test_llm.Transport(answer))
        keys = {"llm_key": "k", "llm_merge_key": "k2"}
        return explore.extract(self.records, self.paths, runner, adjudicator, keys)

    def test_name_stage(self):
        row = self.rows(self.full(), "name")["f6"]
        self.assertEqual((row["raw_name"], row["name"], row["changed"]),
                         ("Trần Văn Cường (giữ)", "Trần Văn Cường", True))

    def test_stages_show_type_and_level_before_and_after(self):
        result = self.full()
        cheap = self.rows(result, "cheap")
        self.assertEqual((cheap["d4"]["node_type"], cheap["d4"]["level"]), ("Activity", "E4"))
        model = self.rows(result, "model")
        self.assertNotIn("a1", model)                                    # đã E2, không đưa cho model
        self.assertEqual((model["d4"]["before"], model["d4"]["after"], model["d4"]["changed"]),
                         ("Activity/E4", "Activity/E3", True))
        asked = self.rows(result, "llm")
        self.assertEqual(list(asked), ["c3"])
        self.assertEqual((asked["c3"]["before"], asked["c3"]["after"]), ("Person/C", "Organization/L"))
        self.assertIn("ban nhạc", asked["c3"]["llm"])

    def test_merge_stage(self):
        rows = explore.stage_rows(self.full(), "merge")
        found = {(r["rule"], r["record_a"], r["record_b"]): r for r in rows}
        pair = found["M2", "m1", "m2"]
        self.assertEqual((pair["name_a"], pair["name_b"], pair["merged"]), ("NSND Bé Mơ", "Bé Mơ", False))
        self.assertIn("chưa được chứng nhận", pair["note"])

    def test_trace_of_a_node(self):
        [entry] = explore.trace(self.full(), "c3")
        self.assertEqual(entry["record"]["canonical_name"], "Ban nhạc Ví Dụ")
        self.assertEqual([(s["stage"], s["result"]) for s in entry["stages"]],
                         [("cheap", "Person/C"), ("model", "Person/C"), ("llm", "Organization/L")])
        self.assertEqual((entry["id_map"]["method"], entry["llm"]["reason"]), ("identity", "ban nhạc"))

    def test_skipped_stages_are_empty(self):
        result = explore.extract(self.records, self.paths)
        self.assertEqual((explore.stage_rows(result, "model"), explore.stage_rows(result, "llm")), ([], []))
        with self.assertRaises(ValueError):
            explore.stage_rows(result, "lạ")

    def test_extract_matches_build_and_writes_nothing(self):
        result = explore.extract(self.records, self.paths)
        self.assertFalse(self.ws.out.exists())
        code, text = self.ws.build()
        self.assertEqual(code, 0, text)
        self.assertEqual(result.output.nodes, self.ws.rows("out/nodes.jsonl"))
        self.assertEqual(result.output.id_map, self.ws.rows("out/id_map.jsonl"))

    def test_check_subset(self):
        subset = [r for r in self.records if r["id"] in ("a1", "e5", "f6")]
        result = explore.extract(subset, self.paths)
        self.assertEqual(explore.check_subset(result, subset, self.paths.ontology, self.paths.record_flags), [])
        result.output.id_map.pop()
        self.assertTrue(explore.check_subset(result, subset, self.paths.ontology, self.paths.record_flags))

    def test_check_subset_accepts_pasted_records_with_only_the_required_fields(self):
        pasted = explore.load_raw(['{"id": "p1", "canonical_name": "Lê An", "attrs": {"path": "B › %s › %s"}}'
                                   % support.SINGER])
        result = explore.extract(pasted, self.paths)
        self.assertEqual(explore.check_subset(result, pasted, self.paths.ontology, self.paths.record_flags), [])

    def test_unknown_group_is_explained(self):
        with self.assertRaisesRegex(build.BuildError, "chưa có loại"):
            explore.extract([support.record("z", "X", ("Lạ", "Lạ"))], self.paths)


class PathsFromEnvironment(unittest.TestCase):
    def test_defaults_and_overrides(self):
        defaults = explore.Paths.from_env({})
        self.assertEqual(defaults.data.parts[-2:], ("data", "branch_B.jsonl"))
        self.assertTrue(defaults.data.is_absolute())
        self.assertEqual(defaults.certified, build.CERTIFIED)
        changed = explore.Paths.from_env({"ENTITY_DATA": "/x/d.jsonl", "ENTITY_OUT": "/x/out"})
        self.assertEqual((str(changed.data), str(changed.out)), ("/x/d.jsonl", "/x/out"))
        self.assertEqual(changed.ontology, defaults.ontology)


if __name__ == "__main__":
    unittest.main()
