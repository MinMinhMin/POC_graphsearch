import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.entity.grouping import cluster, encoder, evaluate
from src.entity.grouping.inputs import Item
from src.entity.tests.test_group_encoder import tiny_model


def turned(*degrees):
    return np.array([[math.cos(math.radians(d)), math.sin(math.radians(d))] for d in degrees], dtype=np.float32)


def item(index, name=None, record=None, sentences=(("câu", ()),), status="", others=()):
    name = name or f"N{index}"
    record = record or f"r{index}"
    return Item(f"{record}~p{index}", record, name, name, tuple(others), tuple(sentences), status)


# (0,1) cùng người cos 5°; (2,3) khác người cos 10°; (4,5) cùng người cos 20°
VECTORS = turned(0, 5, 60, 70, 150, 170)
ITEMS = [item(i) for i in range(6)]
TRUTH = [("a", False), ("a", False), ("b", False), ("c", False), ("d", False), ("d", False)]
PAIRS = np.array([[0, 1], [2, 3], [4, 5]])
HIGH, MIDDLE, LOW = (math.cos(math.radians(d)) for d in (5, 10, 20))


def curve(items=ITEMS, truth=TRUTH):
    sequence = cluster.merges(VECTORS, PAIRS, 0.5)
    return evaluate.curve(items, truth, sequence, evaluate.thresholds(sequence))


class Thresholds(unittest.TestCase):
    def test_the_lowest_threshold_that_reaches_the_goal_is_chosen(self):
        found = curve()
        self.assertAlmostEqual(evaluate.choose(found, 0.95), HIGH, places=5)
        self.assertAlmostEqual(evaluate.choose(found, 0.6), LOW, places=5)

    def test_nothing_is_chosen_when_the_goal_is_never_reached(self):
        self.assertIsNone(evaluate.choose(curve(truth=[(str(i), False) for i in range(6)]), 0.95))

    def test_one_bad_group_blocks_a_threshold(self):
        together = [ITEMS[0], ITEMS[1], item(2, record="x"), item(3, record="x"), ITEMS[4], ITEMS[5]]
        found = curve(together)
        self.assertAlmostEqual(evaluate.choose(found, 0.6, groups=("all",)), LOW, places=5)
        self.assertAlmostEqual(evaluate.choose(found, 0.6), HIGH, places=5)      # cặp cùng dòng sai ở mức thấp hơn

    def test_the_suggestion_threshold_has_the_best_f1_below_the_merge_threshold(self):
        found = curve()
        self.assertAlmostEqual(evaluate.suggest(found, evaluate.choose(found, 0.95)), LOW, places=5)
        self.assertIsNone(evaluate.suggest(found, min(t for t, _ in found)))


class Separation(unittest.TestCase):
    def test_a_threshold_must_also_keep_the_cases_of_gate_3_apart(self):
        sequence = cluster.merges(VECTORS, PAIRS, 0.5)
        found = evaluate.curve(ITEMS, TRUTH, sequence, evaluate.thresholds(sequence))
        row = [item(0, record="x"), item(1, record="x")]
        merged = cluster.merges(turned(60, 70), np.array([[0, 1]]), 0.5)        # gộp từ mức MIDDLE trở xuống
        variant = (row, [("a", False), ("b", False)], merged, [0, 1])
        apart = evaluate.separations(TRUTH, sequence, [t for t, _ in found], variant)
        self.assertEqual((apart[max(apart)]["title_row"], apart[min(apart)]["title_row"]), (0.0, 1.0))
        self.assertAlmostEqual(evaluate.choose(found, 0.6), LOW, places=5)
        self.assertAlmostEqual(evaluate.choose(found, 0.6, apart=apart), HIGH, places=5)

    def test_roles_joined_to_a_person_or_to_each_other_also_block_a_threshold(self):
        sequence = cluster.merges(VECTORS, PAIRS, 0.5)
        for truth, key in (([("a", False), ("a", False), ("b", True), ("c", True), ("d", False), ("d", False)],
                            "role_pair"),
                           ([("a", False), ("a", False), ("b", False), ("b", True), ("d", False), ("d", False)],
                            "role")):
            found = evaluate.curve(ITEMS, truth, sequence, evaluate.thresholds(sequence))
            apart = evaluate.separations(truth, sequence, [t for t, _ in found])
            self.assertEqual(apart[min(apart)][key], 1.0)
            self.assertAlmostEqual(evaluate.choose(found, 0.4, apart=apart), HIGH, places=5)


class Measure(unittest.TestCase):
    def test_numbers_at_one_threshold(self):
        found = evaluate.measure(ITEMS, TRUTH, VECTORS, PAIRS, LOW - 0.001)
        self.assertEqual(found["pairs"]["all"]["true_positive"], 2)
        self.assertEqual(found["clusters"], 3)
        self.assertEqual(found["largest"], {"size": 2, "majority_share": 1.0})
        self.assertIsNone(found["role_merge_rate"])
        self.assertEqual(found["bcubed"][1], 1.0)
        nothing = evaluate.measure(ITEMS, TRUTH, VECTORS, PAIRS, None)
        self.assertEqual((nothing["pairs"]["all"]["predicted"], nothing["clusters"]), (0, 6))

    def test_row_and_role_merges_are_part_of_the_numbers(self):
        row = [item(0, record="x"), item(1, record="x"), item(2, record="y"), item(3, record="y")]
        truth = [("a", True), ("b", True), ("c", False), ("d", False)]
        vectors, pairs = turned(0, 1, 90, 91), np.array([[0, 1], [2, 3]])
        found = evaluate.measure(row, truth, vectors, pairs, 0.9)
        self.assertEqual((found["row_merge_rate"], found["role_pair_merge_rate"]), (1.0, 1.0))
        self.assertIsNone(found["row_join_rate"])
        self.assertIsNone(evaluate.measure(row, truth, vectors, pairs, 0.9, chosen=[0, 2])["row_merge_rate"])

    def test_nodes_that_are_not_compared_are_never_candidates(self):
        items = [ITEMS[0], item(1, status="name_only"), ITEMS[2], ITEMS[3]]
        found = evaluate.candidates(turned(0, 0, 0, 90), items, k=3)
        self.assertNotIn(1, found.reshape(-1).tolist())
        self.assertEqual(found.tolist(), [[0, 2], [0, 3], [2, 3]])

    def test_same_name_pairs_can_be_added(self):
        items = [item(0, "Lê"), item(1, "A"), item(2, "Lê")]
        found = evaluate.candidates(turned(0, 1, 90), items, k=1, same_name=True)
        self.assertIn([0, 2], found.tolist())
        self.assertNotIn([0, 2], evaluate.candidates(turned(0, 1, 90), items, k=1).tolist())


class NameBaseline(unittest.TestCase):
    def test_identical_names_are_grouped_without_a_model(self):
        items = [item(0, "Lê"), item(1, "lê "), item(2, "Lê"), item(3, "An"), item(4, "Lê", status="name_only")]
        truth = [("a", False), ("a", False), ("b", False), ("c", False), ("a", False)]
        found = evaluate.by_name(items, truth)
        self.assertEqual(found["clusters"], 3)
        self.assertEqual((found["pairs"]["all"]["true_positive"], found["pairs"]["all"]["predicted"]), (1, 3))
        self.assertAlmostEqual(found["homonym_merge_rate"], 2 / 3)           # node không đem so thì không bị gộp


class WithoutSentences(unittest.TestCase):
    def test_whole_rows_lose_their_sentences_until_the_share_is_reached(self):
        items = [item(i, record=f"r{i // 2}", others=("x",)) for i in range(40)]
        bare = evaluate.without_sentences(items, 0.5)
        self.assertEqual(bare, evaluate.without_sentences(items, 0.5))
        lost = [not found.sentences for found in bare]
        self.assertTrue(0.5 <= sum(lost) / len(lost) <= 0.55)
        self.assertTrue(all(lost[i] == lost[i + 1] for i in range(0, 40, 2)))

    def test_a_node_left_with_only_its_name_is_no_longer_compared(self):
        (found,) = evaluate.without_sentences([item(0)], 1.0)
        self.assertEqual((found.sentences, found.status), ((), "name_only"))


class Whole(unittest.TestCase):
    def test_thresholds_come_from_validation_and_numbers_from_test(self):
        split = (ITEMS, TRUTH, VECTORS)
        found = evaluate.evaluate(split, split, k=1)
        self.assertEqual(found["same_name_candidates"], False)
        self.assertAlmostEqual(found["merge_threshold"], HIGH, places=5)
        self.assertLess(found["suggest_threshold"], found["merge_threshold"])
        self.assertEqual(found["test"]["at_merge"]["pairs"]["all"]["true_positive"], 1)
        self.assertEqual(found["test"]["ceiling"]["neighbours"], 1.0)
        self.assertEqual(set(found["val"]["ceiling_by_k"]), {1})
        self.assertEqual(found["val"]["at_merge"]["all"]["true_positive"], 1)
        self.assertNotIn("test_title_only", found)

    def test_the_title_only_copy_is_measured_and_holds_the_threshold_up(self):
        split = (ITEMS, TRUTH, VECTORS)
        row = [item(0, record="x"), item(1, record="x")]
        truth = [("a", False), ("b", False)]
        apart = (row, truth, turned(0, 90), [0, 1])
        found = evaluate.evaluate(split, split, k=1, titled=(apart, apart))
        self.assertAlmostEqual(found["merge_threshold"], HIGH, places=5)
        self.assertEqual(found["test_title_only"]["nodes_changed"], 2)
        self.assertEqual(found["test_title_only"]["at_merge"]["row_merge_rate"], 0.0)
        self.assertEqual(found["val"]["apart_at_merge"], {"role": None, "role_pair": None, "title_row": 0.0})
        together = (row, truth, turned(0, 0), [0, 1])                 # đầu vào như nhau thì mức nào cũng gộp
        found = evaluate.evaluate(split, split, k=1, titled=(together, together))
        self.assertIsNone(found["merge_threshold"])
        self.assertAlmostEqual(found["precision_only_threshold"], HIGH, places=5)


class Revised(unittest.TestCase):
    def test_only_the_changed_rows_are_encoded_again(self):
        with tempfile.TemporaryDirectory() as folder:
            tiny_model(folder)
            model = encoder.Encoder("marked", folder, device="cpu")
            items = [item(0, "An", sentences=(("An hát", ((0, 2),)),)), item(1, "Chi")]
            changed = [item(0, "An", sentences=(), others=("Chi",)), items[1]]
            vectors = model.encode(items)
            found = evaluate.revised(model, vectors, changed, [0])
            np.testing.assert_array_equal(found[1], vectors[1])
            np.testing.assert_allclose(found[0], model.encode(changed[:1])[0])
            self.assertFalse(np.allclose(found[0], vectors[0]))


class Run(unittest.TestCase):
    def test_a_tuned_model_alone_is_measured_with_the_title_only_copy(self):
        self.measured("Person", "Person", "p")

    def test_the_run_of_another_kind_reads_that_kinds_nodes_and_records_it(self):
        result = self.measured("Organization", "Organization", "o")
        self.assertEqual(result["kind"], "Organization")

    def measured(self, kind, node_type, short):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tiny_model(root / "model")
            (root / "model" / "train.json").write_text('{"pooling": "mean"}', "utf-8")
            sentence = "An gặp Bình ở Huế"
            said = lambda name: [[sentence, [[sentence.index(name), sentence.index(name) + len(name)]]]]
            rows = [("a", "r1", "An", ["Bình"], said("An"), "p"), ("b", "r1", "Bình", ["An"], said("Bình"), "q"),
                    ("c", "r2", "An", [], [["An hát", [[0, 2]]]], "p")]
            nodes = "".join(json.dumps({"node_id": n, "record_id": r, "name": name, "title": "Chi", "others": others,
                                        "sentences": sentences, "person": person, "role": False}) + "\n"
                            for n, r, name, others, sentences, person in rows)
            (root / "data").mkdir()
            (root / "data" / "nodes.val.jsonl").write_text(nodes, "utf-8")
            (root / "data" / "nodes.test.jsonl").write_text(nodes, "utf-8")
            (root / "out").mkdir()
            (root / "out" / "nodes.jsonl").write_text(json.dumps(
                {"node_id": f"r~{short}1", "node_type": node_type, "name": "An", "source_ids": ["r"],
                 "attributes": {"record": {"canonical_name": "Chi"}, "mentions": []}}) + "\n", "utf-8")
            (root / "out" / "id_map.jsonl").write_text("", "utf-8")
            result = evaluate.run(root / "data", ["marked"], root / "out", root / "report.json", device="cpu",
                                  progress=lambda line: None, trained=root / "model", kind=kind)
            self.assertEqual(result["title_only"]["test"], {"nodes_changed": 2, "rows": 1})
            self.assertIn("row_merge_rate", result["modes"]["marked"]["test_title_only"]["at_merge"])
            return result


class OtherKind(unittest.TestCase):
    def out(self, root, node_type):
        (root / "out").mkdir(exist_ok=True)
        rows = [{"node_id": f"r{n}~o1", "node_type": node_type, "name": "Công ty A", "source_ids": [f"r{n}"],
                 "attributes": {"record": {"canonical_name": "Dòng"}, "mentions": [
                     {"field": "description", "start": 0, "end": 9, "text": "Công ty A hát"}]}} for n in (1, 2)]
        rows.append({"node_id": "p~p1", "node_type": "Person", "name": "An", "source_ids": ["p"],
                     "attributes": {"record": {"canonical_name": "Dòng"}, "mentions": []}})
        (root / "out" / "nodes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
        (root / "out" / "id_map.jsonl").write_text("", "utf-8")
        return root / "out"

    def test_the_share_of_nodes_without_a_sentence_counts_only_the_chosen_kind(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.out(Path(folder), "Organization")
            self.assertEqual(evaluate.missing_share(out, "Organization"), 0.0)       # cả hai tổ chức đều có câu
            self.assertEqual(evaluate.missing_share(out, "Person"), 1.0)

    def test_a_kind_with_no_nodes_in_out_is_explained(self):
        with tempfile.TemporaryDirectory() as folder:
            out = self.out(Path(folder), "Organization")
            with self.assertRaisesRegex(ValueError, "build --types Location"):
                evaluate.missing_share(out, "Location")

    def test_the_command_has_a_kind_and_defaults_by_kind(self):
        from src.entity.__main__ import parser
        found = parser().parse_args(["group-eval", "--kind", "Organization"])
        self.assertEqual((found.kind, found.data, found.report, found.trained), ("Organization", None, None, None))
        self.assertEqual(parser().parse_args(["group-eval"]).kind, "Person")


class ModelFor(unittest.TestCase):
    def test_the_tuned_mode_reads_the_trained_folder_and_its_pooling(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "train.json").write_text('{"pooling": "mark"}', "utf-8")
            self.assertEqual(evaluate.model_for("marked", "base", folder), (Path(folder), "mark"))
            self.assertEqual(evaluate.model_for("span", "base", folder), ("base", "mean"))

    def test_the_tuned_mode_without_a_trained_model_is_an_error(self):
        for trained in (None, "/không/có"):
            with self.assertRaises(encoder.EncoderError):
                evaluate.model_for("marked", "base", trained)


if __name__ == "__main__":
    unittest.main()
