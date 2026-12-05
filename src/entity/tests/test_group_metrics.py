import unittest

import numpy as np

from src.entity.grouping import metrics
from src.entity.grouping.inputs import Item


def item(index, record, name, described=True):
    sentences = (("câu", ()),) if described else ()
    return Item(f"{record}~p{index}", record, name, name, (), sentences, "")


ITEMS = [item(0, "r1", "A"), item(1, "r2", "A"), item(2, "r2", "B", described=False), item(3, "r3", "A"),
         item(4, "r4", "A")]
TRUTH = [("p1", False), ("p1", False), ("p1", False), ("p2", False), ("p1", True)]
LABELS = np.array([0, 0, 2, 0, 0])


class Pairs(unittest.TestCase):
    def test_a_role_is_never_a_person_and_roles_of_two_people_are_apart(self):
        self.assertIs(metrics.same(("p", False), ("p", False)), True)
        self.assertIs(metrics.same(("p", False), ("p", True)), False)
        self.assertIs(metrics.same(("p", False), ("q", False)), False)
        self.assertIs(metrics.same(("p", True), ("q", True)), False)
        self.assertIsNone(metrics.same(("p", True), ("p", True)))

    def test_pair_groups(self):
        self.assertEqual(metrics.pair_groups(ITEMS[1], ITEMS[2]), {"same_record", "missing_sentence"})
        self.assertEqual(metrics.pair_groups(ITEMS[0], ITEMS[1]), {"same_name_other_record"})
        self.assertEqual(metrics.pair_groups(ITEMS[0], ITEMS[2]), {"different_name", "missing_sentence"})

    def test_report_by_group(self):
        report = metrics.pair_report(ITEMS, TRUTH, LABELS)
        self.assertEqual(report["all"], {"true_positive": 1, "predicted": 6, "actual": 3,
                                         "precision": 1 / 6, "recall": 1 / 3})
        self.assertEqual((report["same_record"]["predicted"], report["same_record"]["precision"],
                          report["same_record"]["recall"]), (0, None, 0.0))
        self.assertEqual((report["same_name_other_record"]["predicted"], report["same_name_other_record"]["recall"]),
                         (6, 1.0))
        self.assertEqual(report["different_name"]["actual"], 1)
        self.assertEqual(report["missing_sentence"]["actual"], 2)

    def test_two_roles_of_one_person_are_left_out_and_of_two_people_are_wrong(self):
        items = [item(0, "r1", "A"), item(1, "r2", "A")]
        report = metrics.pair_report(items, [("p", True), ("p", True)], np.array([0, 0]))
        self.assertEqual((report["all"]["predicted"], report["all"]["actual"], report["all"]["precision"]), (0, 0, None))
        report = metrics.pair_report(items, [("p", True), ("q", True)], np.array([0, 0]))
        self.assertEqual((report["all"]["predicted"], report["all"]["precision"]), (1, 0.0))


class Others(unittest.TestCase):
    def test_bcubed_over_nodes_that_are_not_roles(self):
        precision, recall = metrics.bcubed(TRUTH, LABELS)
        self.assertAlmostEqual(precision, 2 / 3)
        self.assertAlmostEqual(recall, 2 / 3)

    def test_share_of_namesakes_that_are_merged(self):
        self.assertEqual(metrics.homonym_merge_rate(ITEMS, TRUTH, LABELS), 1.0)          # (0,3) và (1,3), vai không tính
        self.assertEqual(metrics.homonym_merge_rate(ITEMS, TRUTH, np.array([0, 1, 2, 1, 0])), 0.5)
        self.assertIsNone(metrics.homonym_merge_rate(ITEMS[:3], TRUTH[:3], LABELS[:3]))

    def test_candidate_ceiling_and_role_merges(self):
        self.assertAlmostEqual(metrics.candidate_ceiling(TRUTH, np.array([[0, 1], [0, 3], [1, 2]])), 2 / 3)
        self.assertAlmostEqual(metrics.role_merge_rate(TRUTH, LABELS), 2 / 3)

    def test_share_of_roles_of_two_people_that_are_merged(self):
        truth = [("p", True), ("p", True), ("q", True), ("r", True), ("s", False)]     # 5 cặp vai khác người
        self.assertAlmostEqual(metrics.role_pair_merge_rate(truth, np.array([0, 0, 0, 1, 0])), 2 / 5)
        self.assertIsNone(metrics.role_pair_merge_rate(truth[:2], np.array([0, 0])))

    def test_share_of_row_neighbours_that_are_merged(self):
        items = [item(0, "r1", "A"), item(1, "r1", "B"), item(2, "r1", "C"), item(3, "r2", "D"), item(4, "r2", "E")]
        truth = [("a", False), ("b", False), ("a", False), ("d", True), ("e", True)]
        labels = np.array([0, 0, 0, 1, 2])                          # khác người cùng dòng: (0,1) (1,2) (3,4)
        self.assertAlmostEqual(metrics.row_merge_rate(items, truth, labels), 2 / 3)
        self.assertEqual(metrics.row_merge_rate(items, truth, labels, chosen=[0, 1, 3]), 1.0)
        self.assertIsNone(metrics.row_merge_rate(items, truth, labels, chosen=[0, 2]))

    def test_share_of_second_names_on_one_row_that_are_joined(self):
        items = [item(0, "r1", "A"), item(1, "r1", "B"), item(2, "r1", "C"), item(3, "r2", "A")]
        truth = [("a", False), ("a", False), ("c", False), ("a", False)]              # cùng người, cùng dòng: (0,1)
        self.assertEqual(metrics.row_join_rate(items, truth, np.array([0, 0, 1, 2])), 1.0)
        self.assertEqual(metrics.row_join_rate(items, truth, np.array([0, 1, 1, 0])), 0.0)
        self.assertIsNone(metrics.row_join_rate(items, truth, np.array([0, 0, 1, 2]), chosen=[0, 2, 3]))

    def test_nothing_to_measure_gives_none(self):
        truth = [("p", False), ("q", False)]
        self.assertIsNone(metrics.candidate_ceiling(truth, np.zeros((0, 2), dtype=np.int64)))
        self.assertIsNone(metrics.role_merge_rate(truth, np.array([0, 1])))


if __name__ == "__main__":
    unittest.main()
