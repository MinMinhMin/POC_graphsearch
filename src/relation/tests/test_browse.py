"""Đọc kết quả tìm quan hệ để xem trên giao diện."""
import json
import tempfile
import unittest
from pathlib import Path

from src.entity import kinds
from src.relation import browse, pipeline
from src.relation.tests import support


class Browse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        data, cls.out = support.village().write(Path(cls.tmp.name))
        pipeline.run(data, cls.out, support.ROOT / "ontology", support.Scorer(), support.Jev(),
                     now=lambda: "2026-12-06T08:00:00+00:00")
        cls.result = browse.load(cls.out)

    def test_without_a_run_there_is_nothing_to_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(browse.load(tmp))

    def test_edges_read_from_source_to_target_with_the_grouped_names(self):
        said = [browse.statement(self.result, row) for row in browse.edges(self.result)]
        self.assertEqual(sorted(said), sorted(["Bình — là bạn của — An", "Ngọc Hoan — là cha hoặc mẹ của — Trịnh Tông",
                                               "Nga — là thầy của — Minh"]))

    def test_edges_are_filtered_by_kind_and_by_either_name_surest_first(self):
        self.assertEqual([r["type"]["probability"] for r in browse.edges(self.result)], [0.99, 0.97, 0.5])
        self.assertEqual([r["name_a"] for r in browse.edges(self.result, kind="mentor_of")], ["Minh"])
        self.assertEqual([r["name_a"] for r in browse.edges(self.result, query="trịnh  tông")], ["Ngọc Hoan"])
        self.assertEqual(browse.edges(self.result, kind="mentor_of", query="Tông"), [])

    def test_dropped_pairs_show_the_score_of_the_step_that_dropped_them(self):
        found = {status: [(r["name_a"], browse.dropped_score(r)) for r in browse.stopped(self.result, status)]
                 for status in ("local_low", "gate_low", "type_low")}
        self.assertEqual(found, {"local_low": [("Cúc", 0.2)], "gate_low": [("Giang", 0.5)],
                                 "type_low": [("Khoa", 0.6)]})

    def test_dropped_pairs_can_be_filtered_by_profile(self):
        self.assertEqual([r["name_a"] for r in browse.stopped(self.result, "local_low", profile="Person-Person")], ["Cúc"])
        self.assertEqual(browse.stopped(self.result, "local_low", profile="Person-Organization"), [])

    def test_a_score_just_under_a_threshold_is_never_shown_as_reaching_it(self):
        self.assertEqual([browse.shown_score(v) for v in (0.499996, 0.79999, 0.29, 0.5, 1.0)],
                         [0.499, 0.799, 0.29, 0.5, 1.0])

    def test_a_new_grouping_makes_the_result_out_of_date(self):
        rows = [dict(row) for row in support.village().membership]
        self.assertFalse(browse.stale(self.result, rows))
        rows[0]["person_id"] = "khac"
        self.assertTrue(browse.stale(self.result, rows))


class MixedKinds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        data, cls.out = support.workplace().write(Path(cls.tmp.name))
        pipeline.run(data, cls.out, support.ROOT / "ontology", support.Scorer(), support.Jev(),
                     now=lambda: "2026-12-06T08:00:00+00:00", kinds=(kinds.PERSON, kinds.ORGANIZATION, kinds.LOCATION))
        cls.result = browse.load(cls.out)

    def test_names_come_from_the_grouping_of_every_kind_and_edges_read_from_source_to_target(self):
        said = sorted(browse.statement(self.result, row) for row in browse.edges(self.result))
        self.assertEqual(said, ["Hùng — làm việc cho — Mai Linh", "Lâm Hà — đặt tại hoặc nằm trong — Lâm Đồng",
                                "Trường Tân Hà — đặt tại hoặc nằm trong — Lâm Hà"])

    def test_edges_are_filtered_by_profile(self):
        self.assertEqual([r["name_a"] for r in browse.edges(self.result, profile="Person-Organization")], ["Hùng"])
        self.assertEqual(len(browse.edges(self.result, kind="located_in")), 2)
        self.assertEqual(browse.edges(self.result, kind="located_in", profile="Person-Organization"), [])

    def test_the_grouping_files_to_compare_with_are_those_of_the_kinds_the_run_used(self):
        files = browse.membership_files(self.out, self.result)
        self.assertEqual([path.name for path in files],
                         ["membership.jsonl", "membership.organization.jsonl", "membership.location.jsonl"])
        rows = [json.loads(line) for path in files for line in path.read_text("utf-8").splitlines()]
        self.assertFalse(browse.stale(self.result, rows))
        rows[-1] = {**rows[-1], "location_id": "khac"}
        self.assertTrue(browse.stale(self.result, rows))


class OlderResult(unittest.TestCase):
    """Kết quả chạy trước khi có nhiều loại (person_a, source_person, people_with_relation) vẫn xem được."""

    def test_an_older_run_reads_as_a_person_person_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, out = support.village().write(Path(tmp))
            pipeline.run(data, out, support.ROOT / "ontology", support.Scorer(), support.Jev(),
                         now=lambda: "2026-12-06T08:00:00+00:00")
            current = browse.load(out)
            base = pipeline.folder(out)
            older = {"end_a": "person_a", "end_b": "person_b", "source_end": "source_person",
                     "target_end": "target_person"}
            rows = [{older.get(key, key): value for key, value in row.items() if key not in ("kind_a", "kind_b", "profile")}
                    for row in current.rows]
            (base / "pairs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
            summary = {key: value for key, value in current.summary.items() if key not in ("kinds", "by_profile")}
            summary["people_with_relation"] = summary.pop("entities_with_relation")
            (base / "summary.json").write_text(json.dumps(summary), "utf-8")
            result = browse.load(out)
        self.assertEqual(sorted(browse.statement(result, row) for row in browse.edges(result)),
                         sorted(browse.statement(current, row) for row in browse.edges(current)))
        self.assertEqual((result.summary["kinds"], result.summary["entities_with_relation"], result.summary["by_profile"]),
                         (["Person"], 6, {}))
        self.assertEqual({row["profile"] for row in result.rows}, {"Person-Person"})


if __name__ == "__main__":
    unittest.main()
