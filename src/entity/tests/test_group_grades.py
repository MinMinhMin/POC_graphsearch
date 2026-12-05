"""Nhãn người chấm cho các cặp đã gom (thiết kế gom node người, mục 13.4)."""
import json
import tempfile
import unittest
from pathlib import Path

from src.entity.grouping import grades
from src.entity.grouping.inputs import Item


def item(node):
    return Item(node, f"r-{node}", node, node, (), (), "")


class Saved(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "eval" / "group_pairs.jsonl"

    def rows(self):
        return [json.loads(line) for line in self.path.read_text("utf-8").splitlines()]

    def test_one_row_per_pair_whatever_the_order_and_the_last_answer_wins(self):
        self.assertEqual(grades.read(self.path), {})
        grades.save(self.path, "b", "a", "same", "người chấm")
        grades.save(self.path, "c", "d", "unsure", "người chấm")
        grades.save(self.path, "a", "b", "different", " người khác ")
        self.assertEqual(self.rows(), [
            {"node_id_a": "a", "node_id_b": "b", "label": "different", "labeler": "người khác"},
            {"node_id_a": "c", "node_id_b": "d", "label": "unsure", "labeler": "người chấm"}])
        self.assertEqual(grades.read(self.path)[grades.key("b", "a")]["label"], "different")

    def test_a_grade_needs_a_known_label_and_a_name(self):
        for label, labeler in (("có", "x"), ("same", "  ")):
            with self.assertRaises(grades.GradeError):
                grades.save(self.path, "a", "b", label, labeler)
        self.assertFalse(self.path.exists())


class Tally(unittest.TestCase):
    def test_share_of_right_pairs_by_kind_leaving_out_the_unsure(self):
        pairs = [("cùng dòng", item("a"), item("b")), ("cùng dòng", item("c"), item("d")),
                 ("khác tên", item("e"), item("f")), ("khác tên", item("g"), item("h"))]
        known = {grades.key(a, b): {"label": label} for a, b, label in
                 (("b", "a", "same"), ("c", "d", "different"), ("e", "f", "unsure"), ("x", "y", "different"))}
        found = grades.tally(pairs, known)
        self.assertEqual(list(found), ["cùng dòng", "khác tên", grades.ALL])
        self.assertEqual(found["cùng dòng"], {"pairs": 2, "graded": 2, "same": 1, "different": 1, "unsure": 0,
                                              "precision": 0.5})
        self.assertEqual((found["khác tên"]["graded"], found["khác tên"]["precision"]), (1, None))
        self.assertEqual((found[grades.ALL]["pairs"], found[grades.ALL]["graded"], found[grades.ALL]["precision"]),
                         (4, 3, 0.5))


if __name__ == "__main__":
    unittest.main()
