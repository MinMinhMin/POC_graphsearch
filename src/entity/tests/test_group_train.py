import contextlib
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.entity.__main__ import main, parser
from src.entity.grouping import encoder, evaluate, inputs, realpairs, train
from src.entity.grouping.inputs import Item
from src.entity.tests.test_group_encoder import tiny_model


def item(name, record, sentences=(), others=(), title=None):
    marked = []
    for sentence in sentences:
        spans = tuple((i, i + len(name)) for i in range(len(sentence)) if sentence.startswith(name, i))
        marked.append((sentence, spans))
    return Item(f"{record}~p1", record, name, title or name, tuple(others), tuple(marked), "")


def pointed(found):
    """Chữ mà mọi vị trí đánh dấu đang trỏ tới."""
    return {sentence[a:b] for sentence, spans in found.sentences for a, b in spans}


class Variants(unittest.TestCase):
    def setUp(self):
        self.person = item("Nguyễn Thị Hòa", "r", ["Cô Nguyễn Thị Hòa gặp Nguyễn Thị Hòa Bình.", "Nguyễn Thị Hòa hát."],
                           others=("Bình",), title="Hát")

    def check(self, found, name):
        self.assertEqual(found.name, name)
        self.assertEqual(pointed(found), {name})
        self.assertEqual((found.record_id, found.title, found.others), ("r", "Hát", ("Bình",)))

    def test_the_given_name_replaces_the_name_at_every_marked_position(self):
        found = train.shorten(self.person)
        self.check(found, "Hòa")
        self.assertEqual(found.sentences[0][0], "Cô Hòa gặp Hòa Bình.")
        self.assertEqual(train.shorten(item("Hòa", "r")).name, "Hòa")

    def test_the_tone_mark_moves_only_at_the_end_of_a_syllable(self):
        self.check(train.move_tone(self.person), "Nguyễn Thị Hoà")
        self.check(train.move_tone(train.move_tone(self.person)), "Nguyễn Thị Hòa")
        for name in ("Hoàng Quý", "Lê Lợi", "Toàn"):
            self.assertEqual(train.move_tone(item(name, "r")).name, name)
        self.assertEqual(train.move_tone(item("Thúy Quỳnh", "r")).name, "Thuý Quỳnh")

    def test_honorifics_are_added_or_removed(self):
        added = train.honorific(self.person, random.Random(0))
        self.assertTrue(added.name.endswith(" Nguyễn Thị Hòa"))
        self.assertEqual(pointed(added), {added.name})
        removed = train.honorific(item("Giáo sư Lê A", "r", ["Giáo sư Lê A dạy."]), random.Random(0))
        self.assertEqual((removed.name, pointed(removed)), ("Lê A", {"Lê A"}))

    def test_hyphens_and_dots(self):
        self.assertEqual(train.punctuate(item("J. K. Rowling", "r")).name, "J K Rowling")
        self.assertEqual(train.punctuate(item("Lê-nin", "r")).name, "Lê nin")
        self.check(train.punctuate(self.person), "Nguyễn Thị-Hòa")

    def test_a_role_keeps_its_sentences_and_nothing_becomes_name_only(self):
        always = dict.fromkeys(train.RATES, 0.0) | {"drop": 1.0}
        self.assertEqual(train.augment(self.person, False, random.Random(1), always).sentences, ())
        self.assertEqual(train.augment(self.person, True, random.Random(1), always), self.person)
        alone = item("An", "r", ["An hát."])
        self.assertEqual(train.augment(alone, False, random.Random(1), always), alone)


class Rows(unittest.TestCase):
    def setUp(self):
        shown = "Lý Hải cưới Minh Hà."
        self.members = [(item("Lý Hải", "r", [shown]), False), (item("Minh Hà", "r", [shown]), False),
                        (item("Vũ Bê", "s", ["Vũ Bê hát."]), False)]

    def test_a_whole_row_becomes_a_title_only_row_at_once(self):
        rates = dict.fromkeys(train.RATES, 0.0) | {"title": 1.0, "drop": 0.0}
        found = train.varied(self.members, random.Random(1), rates)
        self.assertEqual([(x.title, x.sentences) for x in found[:2]], [("Lý Hải cưới Minh Hà", ())] * 2)
        self.assertEqual(found[2], self.members[2][0])
        self.assertEqual(train.varied(self.members, random.Random(1), dict.fromkeys(train.RATES, 0.0)),
                         [member for member, _ in self.members])

    def test_the_other_nodes_are_varied_one_by_one(self):
        rates = dict.fromkeys(train.RATES, 0.0) | {"title": 1.0, "punctuate": 1.0}
        found = train.varied(self.members, random.Random(1), rates)
        self.assertEqual([x.name for x in found], ["Lý Hải", "Minh Hà", "Vũ-Bê"])          # đổi cả đoạn thì giữ tên
        self.assertEqual(train.varied(self.members, random.Random(1), rates | {"title": 0.0})[0].name, "Lý-Hải")


def corpus():
    """(item, người, là vai): người P có homonym, người tên gần, người cùng dòng và một lần nhắc vai."""
    return [
        (item("Lê An", "a"), "p", False), (item("Lê An", "b"), "p", False),
        (item("Lê An", "c"), "homonym", False), (item("Lê An", "d"), "homonym", False),
        (item("Trần An", "e"), "near", False),
        (item("Chi", "a"), "neighbour", False),
        (item("Lê An", "f"), "p", True),
        *[(item(f"X{n} Y{n}", f"x{n}"), f"other{n}", False) for n in range(6)],
        (item("Vũ Bê", "g"), "q", False), (item("Vũ Bê", "h"), "q", False),
    ]


class Batches(unittest.TestCase):
    def test_a_batch_holds_a_pair_of_one_person_with_its_hard_negatives(self):
        found = train.batches(corpus(), seed=3, size=16)
        with_p = next(batch for batch in found if {0, 1} <= set(batch))
        self.assertTrue({2, 3} & set(with_p))             # trùng tên, khác người
        self.assertIn(4, with_p)                          # tên gần
        self.assertIn(5, with_p)                          # cùng dòng
        self.assertIn(6, with_p)                          # vai của chính người đó
        self.assertTrue(all(len(set(batch)) == len(batch) <= 16 for batch in found))
        self.assertTrue(any({13, 14} <= set(batch) for batch in found))

    def test_every_batch_holds_roles_of_different_people(self):
        nodes = corpus() + [(item(f"V{n}", f"v{n}"), f"vai:v{n}", True) for n in range(10)]
        found = train.batches(nodes, seed=3, size=16)
        for batch in found:
            self.assertGreaterEqual(len({nodes[i][1] for i in batch if nodes[i][2]}), train.ROLES)
            self.assertLessEqual(len(batch), 16)

    def test_every_batch_holds_second_names_from_one_row(self):
        nodes = corpus()
        for n in range(8):
            both = f"Bút {n} (Nhuận {n}) viết."
            nodes += [(item(f"Bút {n}", f"al{n}", [both]), f"alias{n}", False),
                      (item(f"Nhuận {n}", f"al{n}", [both]), f"alias{n}", False)]
        apart = [(item("Trà Mi", "no", ["Trà Mi hát."]), "none", False),
                 (item("Mi", "no", ["Mi cười."]), "none", False)]                       # không chung câu nào
        nodes += apart
        for batch in train.batches(nodes, seed=3, size=32):
            records = {}
            for index in batch:
                records.setdefault((nodes[index][0].record_id, nodes[index][1]), set()).add(nodes[index][0].name)
            self.assertGreaterEqual(sum(len(names) == 2 for (record, _), names in records.items() if record != "no"),
                                    train.ALIASES)
            self.assertLessEqual(len(batch), 32)

    def test_near_names_can_be_chosen_by_the_leading_words_for_organizations(self):
        nodes = [(item("Trường THPT An", "a"), "p", False), (item("Trường THPT An", "b"), "p", False),
                 (item("Trường THPT Bình", "c"), "leading", False), (item("Công đoàn An", "d"), "last", False)]
        self.assertEqual([sorted(found) for found in train.batches(nodes, seed=3, size=16)], [[0, 1, 3]])
        self.assertEqual([sorted(found) for found in train.batches(nodes, seed=3, size=16, near="leading")],
                         [[0, 1, 2]])

    def test_each_role_is_encoded_twice(self):
        nodes = corpus()
        self.assertEqual(train.views(nodes, [0, 6, 1]), [0, 6, 1, 6])

    def test_the_seed_decides_the_batches(self):
        self.assertEqual(train.batches(corpus(), 3, 8), train.batches(corpus(), 3, 8))
        self.assertNotEqual([train.batches(corpus(), s, 8) for s in range(4)], [train.batches(corpus(), 3, 8)] * 4)


class Loss(unittest.TestCase):
    def value(self, vectors, truth, views=None):
        import torch
        return float(train.loss(torch.tensor(vectors, dtype=torch.float32), truth, temperature=1.0, views=views))

    def test_positives_against_the_rest(self):
        found = self.value([[1, 0], [1, 0], [0, 1]], [("a", False), ("a", False), ("b", False)])
        self.assertAlmostEqual(found, -math.log(math.e / (math.e + 1)), places=5)

    def test_two_roles_are_not_a_pair_but_a_role_pushes_its_person_away(self):
        base = [[1, 0], [1, 0]], [("a", False), ("a", False)]
        with_role = self.value([[1, 0], [1, 0], [1, 0]], base[1] + [("a", True)])
        self.assertAlmostEqual(with_role, -math.log(0.5), places=5)
        roles = self.value([[1, 0], [1, 0], [1, 0], [1, 0]], base[1] + [("a", True), ("a", True)])
        self.assertAlmostEqual(roles, -math.log(1 / 3), places=5)

    def test_two_views_of_a_node_are_a_pair_so_roles_of_other_people_are_pushed_away(self):
        truth = [("a", True), ("a", True), ("b", True), ("b", True)]
        self.assertAlmostEqual(self.value([[1, 0]] * 4, truth, views=[0, 0, 1, 1]), -math.log(1 / 3), places=5)

    def test_a_batch_with_only_roles_seen_once_has_no_loss(self):
        self.assertEqual(self.value([[1, 0], [0, 1]], [("a", True), ("b", True)]), 0.0)


class Rates(unittest.TestCase):
    def test_person_keeps_every_variant_and_other_kinds_drop_the_person_only_ones(self):
        self.assertEqual(train.rates_for("Person"), train.RATES)
        for kind in ("Organization", "Location"):
            found = train.rates_for(kind)
            self.assertEqual((found["shorten"], found["honorific"]), (0.0, 0.0))
            self.assertEqual({k: v for k, v in found.items() if k not in ("shorten", "honorific")},
                             {k: v for k, v in train.RATES.items() if k not in ("shorten", "honorific")})
        self.assertEqual(train.RATES["shorten"], 0.1)                          # bảng gốc không bị đổi

    def test_the_rates_used_are_recorded_and_applied(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tiny_model(root / "base")
            nodes = [(item(name, record, [f"{name} hát ."]), person, False) for name, record, person in
                     (("An", "a", "p"), ("An", "b", "p"), ("Chi", "c", "q"), ("Chi", "d", "q"))]
            rates = train.rates_for("Organization")
            summary = train.train(nodes, root / "base", root / "model", pooling="mark", epochs=1, batch=4, lr=1e-3,
                                  device="cpu", progress=lambda line: None, about={"kind": "Organization"},
                                  rates=rates)
            self.assertEqual(summary["rates"], rates)
            self.assertEqual(summary["kind"], "Organization")


class Training(unittest.TestCase):
    def test_a_short_run_saves_a_model_that_can_be_loaded_and_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tiny_model(root / "base")
            nodes = [(item(name, record, [f"{name} hát ."]), person, False) for name, record, person in
                     (("An", "a", "p"), ("An", "b", "p"), ("Chi", "c", "q"), ("Chi", "d", "q"))]
            nodes.append((item("Vũ", "e", ["Vũ hát ."]), "vai:vũ", True))
            summary = train.train(nodes, root / "base", root / "model", pooling="mark", epochs=2, batch=4, lr=1e-3,
                                  device="cpu", progress=lambda line: None, about={"dump": "thử"})
            self.assertEqual(summary["steps"], len(train.batches(nodes, 1, 4)) + len(train.batches(nodes, 2, 4)))
            recorded = json.loads((root / "model" / "train.json").read_text("utf-8"))
            self.assertEqual((recorded["pooling"], recorded["seed"], recorded["dump"]), ("mark", 1, "thử"))
            self.assertEqual(recorded["base"], f"{encoder.REPO}@{encoder.REVISION}")
            self.assertTrue((root / "model" / "model.safetensors").exists())
            self.assertEqual((recorded["skipped"], recorded["checkpointing"]), (0, True))
            self.assertEqual(recorded["role_views"], summary["steps"])           # một vai, mỗi lô thêm một bản
            loaded = encoder.Encoder("marked", root / "model", device="cpu", pooling=recorded["pooling"])
            base = encoder.Encoder("marked", root / "base", device="cpu", pooling=recorded["pooling"])
            people = [nodes[0][0], nodes[2][0]]
            self.assertFalse(np.allclose(loaded.encode(people), base.encode(people)))
            np.testing.assert_array_equal(loaded.encode(people), loaded.encode(people))
            self.check_what_learned(base, loaded)

    def check_what_learned(self, base, loaded):
        """Các lớp và hai hàng của [M], [/M] được dạy; phần còn lại của bảng embedding từ giữ nguyên."""
        import torch
        before, after = dict(base.net.named_parameters()), dict(loaded.net.named_parameters())
        layer, table = "encoder.layer.0.attention.self.query.weight", "embeddings.word_embeddings.weight"
        marks = loaded.tokenizer.convert_tokens_to_ids([inputs.OPEN, inputs.CLOSE])
        rest = [i for i in range(len(before[table])) if i not in marks]
        self.assertFalse(torch.equal(before[layer], after[layer]))
        self.assertFalse(torch.equal(before[table][marks], after[table][marks]))
        self.assertTrue(torch.equal(before[table][rest], after[table][rest]))


class Gate(unittest.TestCase):
    def result(self, recall, precision=0.97, role=0.01, threshold=0.5, roles=0.01, titles=0.01):
        row = {"precision": precision, "recall": recall}
        return {"merge_threshold": threshold, "test_title_only": {"at_merge": {"row_merge_rate": titles}},
                "test": {"at_merge": {"pairs": {group: dict(row) for group in evaluate.metrics.GROUPS},
                                      "role_merge_rate": role, "role_pair_merge_rate": roles}}}

    def test_the_tuned_model_passes_only_with_precision_gain_and_roles_kept_apart(self):
        modes = {"mean": self.result(0.0), "span": self.result(0.02), "marked": self.result(0.20)}
        found = evaluate.gate(modes)
        self.assertEqual((found["passed"], found["baseline_recall"]), (True, 0.02))
        self.assertAlmostEqual(found["gain"], 0.18)
        for changed in (self.result(0.11), self.result(0.20, precision=0.94), self.result(0.20, role=0.06),
                        self.result(0.20, roles=0.06), self.result(0.20, titles=0.06),
                        self.result(0.20, threshold=None)):
            self.assertFalse(evaluate.gate(modes | {"marked": changed})["passed"])

    def test_the_weakest_group_is_named(self):
        modes = {"span": self.result(0.0), "marked": self.result(0.3)}
        modes["marked"]["test"]["at_merge"]["pairs"]["same_record"]["precision"] = 0.5
        self.assertEqual(evaluate.gate(modes)["weakest"], ["same_record", 0.5])


class CommandLine(unittest.TestCase):
    def test_training_has_a_command_and_the_evaluation_can_read_its_model(self):
        found = parser().parse_args(["group-train", "--pooling", "mark", "--limit", "9"])
        self.assertEqual((found.run, found.pooling, found.limit, found.out), (train.main, "mark", 9, None))
        self.assertEqual((found.epochs, found.batch, found.dump), (train.EPOCHS, train.BATCH, None))
        found = parser().parse_args(["group-eval", "--modes", "span", "marked", "--trained", "x"])
        self.assertEqual((found.modes, found.trained), (["span", "marked"], "x"))

    def test_the_kind_chooses_the_default_places(self):
        found = parser().parse_args(["group-train", "--kind", "Location"])
        self.assertEqual((found.kind, found.data, found.out), ("Location", None, None))
        self.assertEqual(train.places(found), (Path("data/wiki-location"), Path("out/entity/grouping-location/model")))
        person = parser().parse_args(["group-train"])
        self.assertEqual(train.places(person), (Path("data/wiki"), Path("out/entity/grouping-model")))
        found = parser().parse_args(["group-eval", "--kind", "Organization"])
        self.assertEqual(found.kind, "Organization")


def records(part, count):
    """Mã dòng thuộc đúng một phần của bộ đo."""
    return [name for name in (f"row-{n}" for n in range(200)) if realpairs.part_of(name) == part][:count]


class RealPairs(unittest.TestCase):
    def setUp(self):
        first, second, third = records("calibration", 3)
        self.items = [item("An", first, ["An hát ."]), item("An", second, ["An ca ."]), item("Chi", third, ["Chi ."])]
        self.a, self.b, self.c = (found.node_id for found in self.items)

    def test_only_sure_answers_about_known_nodes_are_taught(self):
        rows = [("train", self.a, self.b, "same"), ("train", self.a, self.c, "different"),
                ("train", self.b, self.c, "unsure"), ("control", self.a, self.b, "different"),
                ("train", self.a, "không-có", "same")]
        found = train.labelled_pairs(rows, self.items)
        self.assertEqual([(x.node_id, y.node_id, same) for x, y, same in found],
                         [(self.a, self.b, True), (self.a, self.c, False)])

    def test_a_pair_sharing_data_with_the_measuring_set_is_never_taught(self):
        other = item("An", records("calibration", 4)[3], ["An đo ."])           # cùng tên với node a, b
        rows = [("train", self.a, self.c, "different"), ("train", self.c, self.c, "same")]
        found = train.labelled_pairs(rows, [*self.items, other], measured={other.node_id})
        self.assertEqual([(x.node_id, y.node_id) for x, y, _ in found], [(self.c, self.c)])

    def test_teaching_pairs_needs_the_list_of_measuring_files(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["group-train", "--kind", "Organization", "--pairs", "x.json"])
        self.assertEqual(code, 1)
        self.assertIn("--measured", said.getvalue())

    def test_a_pair_from_the_gate_part_is_refused(self):
        held = item("Dũng", records("test", 1)[0], ["Dũng ."])
        with self.assertRaisesRegex(ValueError, "chấm cổng"):
            train.labelled_pairs([("train", self.a, held.node_id, "same")], [*self.items, held])

    def test_the_pair_loss_falls_when_same_pairs_are_close_and_different_ones_far(self):
        import torch
        left = torch.tensor([[1.0, 0.0], [1.0, 0.0]])
        near, far = torch.tensor([1.0, 0.0]), torch.tensor([0.0, 1.0])
        good = train.pair_loss(left, torch.stack([near, far]), [True, False])
        bad = train.pair_loss(left, torch.stack([far, near]), [True, False])
        self.assertLess(good.item(), 0.1)
        self.assertGreater(bad.item(), 1.0)

    def test_labelled_pairs_add_their_own_batches_and_are_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tiny_model(root / "base")
            nodes = [(item(name, record, [f"{name} hát ."]), person, False) for name, record, person in
                     (("An", "a", "p"), ("An", "b", "p"), ("Chi", "c", "q"), ("Chi", "d", "q"))]
            pairs = [(self.items[0], self.items[1], True), (self.items[0], self.items[2], False)] * 3
            summary = train.train(nodes, root / "base", root / "model", pooling="mark", epochs=2, batch=4, lr=1e-3,
                                  device="cpu", progress=lambda line: None, pairs=pairs, pair_repeat=2)
            wiki = len(train.batches(nodes, 1, 4)) + len(train.batches(nodes, 2, 4))
            self.assertEqual(summary["steps"], wiki + 2 * 2 * 3)           # 6 cặp, mỗi lô 2 cặp, 2 lần mỗi lượt
            self.assertEqual((summary["real_pairs"], summary["real_same"], summary["pair_repeat"]), (6, 3, 2))

    def test_labelled_pairs_alone_can_continue_a_trained_model(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tiny_model(root / "base")
            pairs = [(self.items[0], self.items[1], True), (self.items[0], self.items[2], False)]
            summary = train.train([], root / "base", root / "model", pooling="mark", epochs=1, batch=4, lr=1e-3,
                                  device="cpu", progress=lambda line: None, pairs=pairs)
            self.assertEqual((summary["steps"], summary["nodes"]), (1, 0))

    def test_the_command_takes_labelled_pair_files_and_a_starting_model(self):
        found = parser().parse_args(["group-train", "--kind", "Organization", "--pairs", "x.json", "y.json",
                                     "--real", "out/x", "--pair-repeat", "3", "--base", "m", "--only-pairs",
                                     "--measured", "m.json"])
        self.assertEqual((found.pairs, found.real, found.pair_repeat, found.base, found.only_pairs, found.measured),
                         (["x.json", "y.json"], "out/x", 3, "m", True, ["m.json"]))
        found = parser().parse_args(["group-train"])
        self.assertEqual((found.pairs, found.pair_repeat, found.base, found.only_pairs), ([], 1, None, False))
        found = parser().parse_args(["group-pairs", "--to", "x", "--train", "--model", "m", "--trained-on", "t.json"])
        self.assertEqual((found.train, found.model, found.trained_on), (True, "m", ["t.json"]))


if __name__ == "__main__":
    unittest.main()
