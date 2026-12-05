"""Đọc kết quả tìm quan hệ để xem trên giao diện."""
import tempfile
import unittest
from pathlib import Path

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

    def test_a_score_just_under_a_threshold_is_never_shown_as_reaching_it(self):
        self.assertEqual([browse.shown_score(v) for v in (0.499996, 0.79999, 0.29, 0.5, 1.0)],
                         [0.499, 0.799, 0.29, 0.5, 1.0])

    def test_a_new_grouping_makes_the_result_out_of_date(self):
        rows = [dict(row) for row in support.village().membership]
        self.assertFalse(browse.stale(self.result, rows))
        rows[0]["person_id"] = "khac"
        self.assertTrue(browse.stale(self.result, rows))


if __name__ == "__main__":
    unittest.main()
