import math
import unittest

import numpy as np

from src.entity.grouping import cluster


def turned(*degrees):
    return np.array([[math.cos(math.radians(d)), math.sin(math.radians(d))] for d in degrees], dtype=np.float32)


def pairs(*found):
    return np.array(found, dtype=np.int64).reshape(-1, 2)


class Agglomerate(unittest.TestCase):
    def test_a_chain_does_not_pull_the_far_node_in(self):
        labels = cluster.agglomerate(turned(0, 30, 60), pairs((0, 1), (1, 2)), 0.8)
        self.assertEqual(len(set(labels.tolist())), 2)

    def test_groups_without_a_candidate_pair_stay_apart(self):
        labels = cluster.agglomerate(turned(0, 0, 0, 0), pairs((0, 1), (2, 3)), 0.8)
        self.assertEqual(labels.tolist(), [0, 0, 2, 2])

    def test_the_average_counts_pairs_that_were_not_candidates(self):
        # B-C gộp trước; A nối với B đạt ngưỡng nhưng trung bình với cả B và C thì không
        labels = cluster.agglomerate(turned(-30, 0, 25), pairs((0, 1), (1, 2)), 0.8)
        self.assertEqual(labels.tolist(), [0, 1, 1])

    def test_ties_go_to_the_smaller_index_whatever_the_pair_order(self):
        vectors = np.array([[0.6, 0.8], [1.0, 0.0], [0.6, -0.8]], dtype=np.float32)
        for order in (pairs((0, 1), (1, 2)), pairs((2, 1), (1, 0))):
            self.assertEqual(cluster.agglomerate(vectors, order, 0.5).tolist(), [0, 0, 2])

    def test_nothing_to_merge(self):
        for vectors in (np.zeros((0, 2), dtype=np.float32), turned(0), turned(0, 0)):
            labels = cluster.agglomerate(vectors, pairs(), 0.5)
            self.assertEqual(labels.tolist(), list(range(len(vectors))))
            self.assertEqual(cluster.member_scores(vectors, labels), [None] * len(vectors))
            self.assertEqual(cluster.suggestions(vectors, pairs(), labels, 0.1, 0.5), [])

    def test_member_scores_average_the_other_members(self):
        scores = cluster.member_scores(turned(0, 30, 60), np.array([0, 0, 0]))
        self.assertAlmostEqual(scores[0], (math.cos(math.radians(30)) + 0.5) / 2, places=5)
        self.assertAlmostEqual(scores[1], math.cos(math.radians(30)), places=5)


class Sequence(unittest.TestCase):
    def test_stopping_the_recorded_merges_matches_a_run_with_that_threshold(self):
        rng = np.random.default_rng(3)
        vectors = rng.normal(size=(60, 3)).astype(np.float32)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        found = cluster.candidate_pairs(vectors, [str(i % 20) for i in range(60)], k=4)
        sequence = cluster.merges(vectors, found, 0.2)
        self.assertTrue(sequence)
        for threshold in (0.99, 0.9, 0.7, 0.45, 0.2):
            self.assertEqual(cluster.labels_at(60, sequence, threshold).tolist(),
                             cluster.agglomerate(vectors, found, threshold).tolist(), threshold)


class Suggestions(unittest.TestCase):
    def test_clusters_just_below_the_threshold_are_suggested(self):
        vectors, found = turned(0, 30, 60), pairs((0, 1), (1, 2))
        labels = cluster.agglomerate(vectors, found, 0.8)
        suggested = cluster.suggestions(vectors, found, labels, 0.6, 0.8)
        self.assertEqual([(a, b) for a, b, _ in suggested], [(0, 2)])
        self.assertAlmostEqual(suggested[0][2], (math.cos(math.radians(30)) + 0.5) / 2, places=5)
        self.assertEqual(cluster.suggestions(vectors, found, labels, 0.7, 0.8), [])


class Candidates(unittest.TestCase):
    def test_neighbours_exclude_self_and_break_ties_by_index(self):
        self.assertEqual(cluster.neighbours(turned(0, 0, 0), 1).tolist(), [[1], [0], [0]])
        self.assertEqual(cluster.neighbours(turned(0, 10, 90), 5, block=2).tolist(), [[1, 2], [0, 2], [1, 0]])

    def test_the_block_shrinks_so_a_big_kind_fits_the_gpu(self):
        self.assertEqual(cluster.block_for(100), cluster.BLOCK)
        self.assertEqual(cluster.block_for(10 ** 9), 1)
        for count in (49866, 67794, 250000):                # sắp xếp cả khối điểm: số ô mỗi khối có trần
            self.assertLessEqual(cluster.block_for(count) * count, max(cluster.CELLS, count))
        self.assertLess(cluster.block_for(67794), cluster.block_for(49866))

    def test_neighbours_take_the_block_from_the_node_count_unless_told(self):
        from unittest import mock
        with mock.patch.object(cluster, "block_for", return_value=2) as chosen:
            found = cluster.neighbours(turned(0, 10, 90), 5)
        chosen.assert_called_once_with(3)
        self.assertEqual(found.tolist(), [[1, 2], [0, 2], [1, 0]])          # kết quả không đổi theo cỡ khối

    def test_same_record_pairs_are_added_beyond_the_neighbours(self):
        found = cluster.candidate_pairs(turned(0, 0, 90, 90), ["x", "y", "x", "y"], k=1)
        self.assertEqual(found.tolist(), [[0, 1], [0, 2], [1, 3], [2, 3]])

    def test_one_node_has_no_candidates(self):
        self.assertEqual(cluster.candidate_pairs(turned(0), ["x"]).shape, (0, 2))
        self.assertEqual(cluster.candidate_pairs(np.zeros((0, 2), dtype=np.float32), []).shape, (0, 2))


if __name__ == "__main__":
    unittest.main()
