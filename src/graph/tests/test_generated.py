"""Test bộ sinh câu hỏi từ đường đi (eval/graph/bench/make_generated.py) bằng LLM giả: không mạng, không database.

LLM giả viết cách nói cố định, trả lời kiểm nghĩa và thẩm định bằng quy tắc đơn giản, nên các test
kiểm đường ống (lấy mẫu, đáp án, kiểm khuôn và nghĩa của cách nói, ghép lồng nhau, chia tập, định dạng file), không kiểm chất lượng
câu do LLM thật viết. Chất lượng đó phải do người duyệt.
"""
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from src.graph import nlbench

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "eval" / "graph" / "bench"

GOOD_AFTERS = ["gắn với", "liên quan tới", "dính líu tới", "có dính dáng tới", "kết nối với"]
GOOD_NOUNS = ["bên hợp tác", "đối tác", "người bảo trợ", "bên liên quan", "cơ quan chủ quản"]
BAD_AFTERS = ["làm gì?", "x", "gắn với của", "một hai ba bốn năm sáu", "là {X}", 3]
BAD_NOUNS = ["đối tác của", "nơi mà", "a, b", "ba (3)", None]
MARKERS = sorted(GOOD_AFTERS + GOOD_NOUNS, key=len, reverse=True)


def load_module():
    sys.path.insert(0, str(BENCH))
    try:
        spec = importlib.util.spec_from_file_location("make_generated", BENCH / "make_generated.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(BENCH))
    return module


class FakeLLM:
    """Đóng vai LLM cho ba loại prompt của make_generated.

    former: trả GOOD_AFTERS và GOOD_NOUNS cộng vài cách nói sai khuôn. paraphrase: build_forms hỏi câu cách nói thật rồi tới câu
    đối chứng (đảo chủ thể và đối tượng) cho mỗi cặp; trả lời đúng cả hai, trừ khi reverse (đảo đáp án) hoặc always_yes (luôn
    "cùng nghĩa"). judge: mọi câu hợp lý, trừ câu của mỗi lần gọi thứ tư.
    """

    def __init__(self, gen, reverse=False, always_yes=False):
        self.gen, self.reverse, self.always_yes = gen, reverse, always_yes
        self.judge_calls = self.paraphrase_calls = 0
        self.calls = {"former": 0, "paraphrase": 0, "judge": 0}

    def complete_json(self, system, user):
        if system == self.gen.FORMER:
            self.calls["former"] += 1
            return {"afters": GOOD_AFTERS + BAD_AFTERS, "nouns": GOOD_NOUNS + BAD_NOUNS}
        if system == self.gen.PARAPHRASE:
            self.calls["paraphrase"] += 1
            self.paraphrase_calls += 1
            assert user.startswith("Câu 1: ") and "\nCâu 2: " in user, user
            is_control = self.paraphrase_calls % 2 == 0
            if self.always_yes:
                return {"same": True}
            return {"same": is_control if self.reverse else not is_control}
        assert system == self.gen.JUDGE, system
        self.calls["judge"] += 1
        self.judge_calls += 1
        return {"sensible": [self.judge_calls % 4 != 0] * len(user.splitlines())}


class DropFake(FakeLLM):
    """Cách nói của một quan hệ luôn bị đánh giá sai nghĩa; quan hệ khác đúng."""

    def __init__(self, gen, relation):
        super().__init__(gen)
        self.label = gen.RELATION_LABELS[relation][0]

    def complete_json(self, system, user):
        if system == self.gen.PARAPHRASE and f" {self.label} " in user.split("\nCâu 2: ")[0]:
            return {"same": False}
        return super().complete_json(system, user)


class FormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_module()
        cls.graph = cls.gen.make_bench.load_graph(cls.gen.GRAPH_DIR)
        cls.ontology = cls.gen.load_ontology(cls.gen.GRAPH_DIR)

    def build(self, fake):
        """(forms, dropped)"""
        return self.gen.build_forms(fake, self.gen.Cache(Path(tempfile.mkdtemp()) / "c.json"), self.graph, self.ontology,
                                    log=lambda *_: None)

    def test_shape_accepts_short_phrases(self):
        for text in GOOD_AFTERS + GOOD_NOUNS + ["làm việc tại", "thi đấu cho", "nơi làm việc", "công ty mẹ"]:
            self.assertTrue(self.gen.form_shape_ok(text, "noun"), text)
        for text in GOOD_AFTERS + ["làm việc tại", "thi đấu cho", "học tại"]:
            self.assertTrue(self.gen.form_shape_ok(text, "after"), text)

    def test_shape_rejects_punctuation_length_connectives_and_non_strings(self):
        for text in BAD_AFTERS + BAD_NOUNS:
            for kind in ("noun", "after"):
                self.assertFalse(self.gen.form_shape_ok(text, kind), (kind, text))

    def test_after_may_not_carry_a_type_noun_but_a_relation_noun_may(self):
        # "người làm việc tại X" lồng vào "sự kiện sự kiện ..." nếu động từ đã kèm danh từ chỉ loại
        for text in ("tham dự sự kiện", "làm cho công ty", "theo học trường"):
            self.assertFalse(self.gen.form_shape_ok(text, "after"), text)
        for text in ("công ty mẹ", "trường đã học", "sự kiện đã tham gia"):
            self.assertTrue(self.gen.form_shape_ok(text, "noun"), text)

    def test_every_non_symmetric_used_relation_gets_the_good_forms_only(self):
        fake = FakeLLM(self.gen)
        forms, dropped = self.build(fake)
        used = {r["relation_type"] for r in self.graph["relationships"]} - {"spouse_of"}
        self.assertEqual(set(forms), used)
        self.assertEqual(dropped, {})
        for name, entry in forms.items():
            self.assertEqual(entry["afters"], GOOD_AFTERS, name)
            self.assertEqual(entry["nouns"], GOOD_NOUNS, name)
        self.assertEqual(fake.calls["former"], len(used))
        # mỗi cách nói đạt khuôn được hỏi hai lần (thật và đối chứng) trên EDGE_CHECKS cặp
        self.assertEqual(fake.calls["paraphrase"],
                         len(used) * (len(GOOD_AFTERS) + len(GOOD_NOUNS)) * self.gen.EDGE_CHECKS * 2)

    def test_relation_whose_forms_all_fail_the_meaning_check_is_dropped_with_a_reason(self):
        forms, dropped = self.build(FakeLLM(self.gen, reverse=True))
        used = {r["relation_type"] for r in self.graph["relationships"]} - {"spouse_of"}
        self.assertEqual(forms, {})
        self.assertEqual(set(dropped), used)
        for reason in dropped.values():
            self.assertIn("sau khi kiểm", reason)

    def test_control_catches_a_judge_that_answers_yes_to_everything(self):
        forms, dropped = self.build(FakeLLM(self.gen, always_yes=True))
        self.assertEqual(forms, {})
        self.assertTrue(dropped)

    def test_only_the_relation_that_fails_is_dropped(self):
        forms, dropped = self.build(DropFake(self.gen, "part_of"))
        self.assertIn("part_of", dropped)
        self.assertNotIn("part_of", forms)
        self.assertIn("works_for", forms)

    def test_a_dropped_relation_never_appears_in_any_generated_chain(self):
        for relation in ("works_for", "participates_in"):
            cache = self.gen.Cache(Path(tempfile.mkdtemp()) / "c.json")
            _, _, groups, stats, _ = self.gen.generate(DropFake(self.gen, relation), cache, scale=0.2, log=lambda *_: None)
            self.assertEqual(stats["relations_dropped"], [relation])
            self.assertTrue(groups)
            for g in groups:
                self.assertNotIn(relation, [step.lstrip("^") for step in g["chain"]], g["chain"])

    def test_generate_stops_when_no_relation_has_forms(self):
        cache = self.gen.Cache(Path(tempfile.mkdtemp()) / "c.json")
        with self.assertRaises(SystemExit) as stop:
            self.gen.generate(FakeLLM(self.gen, reverse=True), cache, scale=0.2, log=lambda *_: None)
        self.assertIn("không quan hệ nào", str(stop.exception))

    def test_after_and_noun_checks_each_pair_the_true_sentence_with_its_swapped_control(self):
        import random
        seen = []

        class Spy:
            def complete_json(spy, system, user):
                if system == self.gen.FORMER:
                    return {"afters": ["gắn với", "liên quan tới", "kết nối với"], "nouns": ["đối tác", "bên liên quan", "người bảo trợ"]}
                seen.append(user.split("\nCâu 2: ")[1])
                return {"same": len(seen) % 2 == 1}

        only_works_for = {"nodes": self.graph["nodes"],
                          "relationships": [r for r in self.graph["relationships"] if r["relation_type"] == "works_for"]}
        forms, dropped = self.gen.build_forms(Spy(), self.gen.Cache(Path(tempfile.mkdtemp()) / "c.json"), only_works_for,
                                              self.ontology, log=lambda *_: None)
        self.assertIn("works_for", forms)
        pairs = self.gen.pair_examples(only_works_for, self.ontology, "works_for", random.Random(self.gen.SEED + 1))
        n = self.gen.EDGE_CHECKS
        self.assertEqual(len(seen), 2 * n * 6)  # 3 cách nói after + 3 cách nói noun, mỗi cái n cặp, mỗi cặp 2 câu
        for i, (a, b) in enumerate(pairs):
            self.assertEqual(seen[2 * i: 2 * i + 2], [f"{a} gắn với {b}", f"{b} gắn với {a}"])
            offset = 2 * n * 3 + 2 * i  # sau toàn bộ câu hỏi của after
            self.assertEqual(seen[offset: offset + 2], [f"{b} là đối tác của {a}", f"{a} là đối tác của {b}"])

    def pairs(self, name, seed=1):
        import random
        return self.gen.pair_examples(self.graph, self.ontology, name, random.Random(seed))

    def test_pairs_come_from_real_edges_with_separate_names(self):
        nodes = {n["node_id"]: n["name"] for n in self.graph["nodes"]}
        real = {(nodes[r["source_id"]], nodes[r["target_id"]]) for r in self.graph["relationships"]
                if r["relation_type"] == "works_for"}
        found = self.pairs("works_for")
        self.assertEqual(len(found), self.gen.EDGE_CHECKS)
        for a, b in found:
            self.assertIn((a, b), real)  # (nguồn, đích) đúng chiều của quan hệ
            self.assertNotIn(a.lower(), b.lower())
            self.assertNotIn(b.lower(), a.lower())

    def test_relation_with_nested_names_falls_back_to_placeholder_names(self):
        # part_of: đích luôn là "Vinschool", nằm trong tên mọi trường: không có cặp rời nhau trong graph
        found = self.pairs("part_of")
        self.assertEqual(len(found), self.gen.EDGE_CHECKS)
        self.assertFalse(any("Vinschool" in n for pair in found for n in pair), found)

    def test_placeholder_pair_differs_even_when_source_and_target_share_a_type(self):
        for i in range(5):
            a, b = self.gen.placeholder_pair(self.ontology, "subsidiary_of", i)  # công ty -> công ty
            self.assertNotEqual(a, b)

    def test_pairs_are_deterministic_per_seed(self):
        self.assertEqual(self.pairs("works_for", 3), self.pairs("works_for", 3))

    def test_former_prompt_names_subject_and_object_roles(self):
        text = self.gen.former_prompt(self.ontology, "subsidiary_of")
        self.assertIn("A (", text)
        self.assertIn("công ty con", text)
        a, b = self.gen.placeholder_pair(self.ontology, "subsidiary_of")
        self.assertIn(f'"{a} ____ {b}"', text)         # chỗ trống của afters: A là chủ thể
        self.assertIn(f'"{b} là ____ của {a}"', text)  # chỗ trống của nouns: gọi tên B, đối tượng


class ComposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_module()
        cls.ontology = cls.gen.load_ontology(cls.gen.GRAPH_DIR)

    forms = {"works_for": {"afters": ["làm việc tại", "công tác tại"], "nouns": ["nơi làm việc", "nơi công tác"]},
             "studied_at": {"afters": ["học tại", "theo học tại"], "nouns": ["trường đã học", "trường theo học"]},
             "plays_for": {"afters": ["thi đấu cho"], "nouns": ["đội thi đấu"]},
             "subsidiary_of": {"afters": ["trực thuộc"], "nouns": ["công ty mẹ"]}}

    def compose(self, chain, name, offset=0):
        return self.gen.compose(chain, name, self.forms, self.ontology, offset)

    def test_reverse_step_puts_entity_after_the_verb(self):
        self.assertEqual(self.compose(["^works_for"], "Vingroup"), "những người làm việc tại Vingroup")

    def test_forward_step_uses_the_relation_noun_of_the_entity(self):
        self.assertEqual(self.compose(["works_for"], "Phạm Văn A"), "nơi làm việc của Phạm Văn A")
        self.assertEqual(self.compose(["plays_for"], "Phạm Văn A"), "đội thi đấu của Phạm Văn A")

    def test_direction_is_in_the_grammar_not_in_the_wording(self):
        # cùng quan hệ, hai chiều: entity là đối tượng (sau động từ) hay chủ thể (sau "của")
        reverse = self.compose(["^subsidiary_of"], "Vingroup")
        forward = self.compose(["subsidiary_of"], "Vinhomes")
        self.assertEqual(reverse, "công ty trực thuộc Vingroup")  # công ty con của Vingroup
        self.assertEqual(forward, "công ty mẹ của Vinhomes")

    def test_entity_is_always_last_so_nesting_never_stacks_verbs_after_it(self):
        text = self.compose(["studied_at", "^studied_at", "works_for"], "Bùi Hiền")
        # bước i dùng cách nói thứ (offset + i) mod số cách nói
        self.assertEqual(text, "nơi làm việc của những người theo học tại trường đã học của Bùi Hiền")
        self.assertTrue(text.endswith("Bùi Hiền"))

    def test_three_steps_cannot_collapse_every_step_is_in_the_phrase(self):
        for offset in range(6):
            text = self.compose(["studied_at", "^studied_at", "works_for"], "Bùi Hiền", offset)
            self.assertEqual(text.count("Bùi Hiền"), 1)
            self.assertRegex(text, "học")
            self.assertRegex(text, "làm việc|công tác")
            self.assertRegex(text, "trường")

    def test_result_nouns_by_type_set(self):
        self.assertEqual(self.gen.result_nouns(["Person"]), ["những người"])
        self.assertEqual(self.gen.result_nouns(["Company", "Organization", "School"]), ["nơi", "đơn vị"])
        self.assertEqual(self.gen.result_nouns(["Company", "Organization"]), ["công ty hoặc tổ chức", "đơn vị"])
        self.assertEqual(self.gen.result_nouns(["Event", "Person"]), ["sự kiện hoặc những người"])

    def test_three_variants_use_different_wording_and_frames(self):
        variants = self.gen.question_texts(["^works_for"], "Bùi Hiền", self.forms, self.ontology, "k")
        self.assertEqual([s for s, _ in variants], ["dau", "dien_dat", "khong_dau"])
        texts = [t for _, t in variants]
        self.assertTrue(texts[0].startswith("Cho biết ") and texts[0].endswith("."))
        self.assertTrue(texts[1].startswith("Hãy liệt kê "))
        self.assertEqual(texts[2], texts[2].lower())
        self.assertEqual(texts[2], self.gen.resolve.fold(texts[2]))
        self.assertIn("bui hien", texts[2])

    def test_variant_choice_is_deterministic_per_key_and_varies_across_keys(self):
        one = lambda key: self.gen.question_texts(["^works_for"], "A B", self.forms, self.ontology, key)
        self.assertEqual(one("x"), one("x"))
        self.assertGreater(len({one(f"k{i}")[0][1] for i in range(10)}), 1)

    def test_one_form_still_composes(self):
        self.assertEqual(self.gen.compose(["^plays_for"], "A B", {"plays_for": self.forms["plays_for"]}, self.ontology, 5),
                         "những người thi đấu cho A B")


class GeneratedBenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_module()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cache = cls.gen.Cache(Path(cls.tmp.name) / "cache.json")
        cls.fake = FakeLLM(cls.gen)
        cls.graph, cls.nodes, cls.groups, cls.stats, cls.reviews = cls.gen.generate(
            cls.fake, cls.cache, scale=0.2, log=lambda *_: None)
        cls.questions = cls.gen.to_questions(cls.groups, cls.nodes, cls.reviews)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_answers_are_exactly_what_the_independent_walk_finds(self):
        for q in self.questions:
            with self.subTest(q["id"]):
                want = self.gen.make_bench.expected_nodes(self.graph, q["start"][0], q["chain"])
                self.assertEqual(q["expected"], want)
                self.assertEqual(q["kind"] == "empty", not want)
                self.assertLessEqual(len(want), self.gen.MAX_ANSWERS)

    def test_start_name_is_in_every_variant_and_start_is_unambiguous(self):
        from src.graph import resolve
        index = resolve.NameIndex(self.graph)
        for q in self.questions:
            name = q["start_names"][0]
            self.assertIn(resolve.fold(name).lower(), resolve.fold(q["question"]).lower(), q["id"])
            self.assertEqual(len(resolve.candidates_all(index, name)), 1, name)

    def test_chain_is_valid_for_the_ontology_and_hops_match(self):
        from src.graph import query
        ontology = self.gen.load_ontology(self.gen.GRAPH_DIR)
        for q in self.questions:
            query.position_types(q["chain"], ontology)
            self.assertEqual(q["hops"], len(q["chain"]))

    def test_only_relations_that_have_forms_and_no_symmetric_ones(self):
        for q in self.questions:
            for step in q["chain"]:
                self.assertNotIn("spouse_of", step)
                self.assertNotRegex(step, r"owns|develops|organizes|hosts")  # không có cạnh trong mockb: không có cách nói

    def test_every_step_shows_up_in_the_question(self):
        # mỗi bước thêm đúng một cách nói của FakeLLM (động từ hoặc danh từ quan hệ) vào cụm lồng nhau: số lần xuất hiện = số bước
        marker = re.compile("|".join(re.escape(w) for w in MARKERS))
        for q in self.questions:
            if q["variant"] != "khong_dau":
                self.assertEqual(len(marker.findall(q["question"])), q["hops"], q["question"])

    def test_variants_and_split_are_per_group(self):
        by_group = {}
        for q in self.questions:
            by_group.setdefault(q["group"], []).append(q)
        for group, items in by_group.items():
            self.assertEqual([q["variant"] for q in items], ["dau", "dien_dat", "khong_dau"], group)
            self.assertEqual({q["split"] for q in items}, {items[0]["split"]}, group)
            self.assertEqual(len({q["question"] for q in items}), 3)
        self.assertEqual({q["split"] for q in self.questions}, {"dev", "test"})

    def test_judge_rejections_are_counted_and_dropped(self):
        self.assertGreater(self.stats["not_sensible"], 0)
        self.assertGreater(len(self.groups), 0)

    def test_generation_is_reproducible_from_cache_without_a_client(self):
        _, nodes, groups, _, reviews = self.gen.generate(None, self.cache, scale=0.2, log=lambda *_: None)
        self.assertEqual(self.gen.render(self.gen.to_questions(groups, nodes, reviews)), self.gen.render(self.questions))

    def test_cache_miss_without_client_stops(self):
        with self.assertRaises(SystemExit):
            self.gen.Cache(Path(self.tmp.name) / "empty.json").complete_json(None, "a", "b")

    def test_all_marked_llm_generated_until_a_person_reviews(self):
        self.assertEqual({q["review"] for q in self.questions}, {"llm-generated"})

    def test_note_keeps_the_path_for_the_reviewer(self):
        for q in self.questions:
            self.assertTrue(q["note"].startswith("Sinh từ đường đi:"))
            self.assertNotRegex(q["note"], r"works_for|plays_for|\^")

    def test_written_file_is_readable_by_nlbench(self):
        path = Path(self.tmp.name) / "questions.yaml"
        path.write_text(self.gen.render(self.questions), encoding="utf-8")
        loaded = nlbench.load_questions(path)
        self.assertEqual(len(loaded), len(self.questions))
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8")), self.questions)
        for q in loaded:
            self.assertTrue({"id", "group", "split", "kind", "variant", "question", "hops", "direction", "start",
                             "expected", "expected_names", "chain", "dataset"} <= set(q))


class JudgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = load_module()

    class Client:
        def __init__(self, answer):
            self.answer = answer

        def complete_json(self, system, user):
            return self.answer

    def flags(self, answer, n=2):
        cache = self.gen.Cache(Path(tempfile.mkdtemp()) / "c.json")
        return self.gen.sensible_flags(self.Client(answer), cache, ["a"] * n)

    def test_good_answer(self):
        self.assertEqual(self.flags({"sensible": [True, False]}), [True, False])

    def test_malformed_answers_reject_everything(self):
        for answer in ({}, {"sensible": [True]}, {"sensible": "true"}, {"sensible": [True, True, True]}):
            self.assertEqual(self.flags(answer), [False, False], answer)

    def test_only_a_real_true_counts(self):
        self.assertEqual(self.flags({"sensible": ["true", 1]}), [False, False])


if __name__ == "__main__":
    unittest.main()
