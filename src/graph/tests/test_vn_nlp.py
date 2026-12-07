"""An toàn chính tả, phủ định, gộp danh-động, thực thể thứ hai và cổng tin cậy của auto. Chạy offline: graph nhỏ dựng tay với
những tên node "bẫy" giống data thật ("Thành", "Viên", "Duyên", "Năm", "Phúc", "Truyền", "Làm", "Từng Làm")."""
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import nl, resolve, vn_nlp

ROOT = Path(__file__).resolve().parents[3]
NOISE = ["Thành", "Viên", "Duyên", "Năm", "Phúc", "Truyền", "Làm", "Từng Làm", "Chung"]


def node(node_id, name, node_type="Person", sex=None, aliases=()):
    return {"node_id": node_id, "name": name, "aliases": list(aliases), "node_type": node_type,
            "attributes": {"gender": sex} if sex else {}}


def edge(relation, source, target):
    return {"relation_type": relation, "source_id": source, "target_id": target, "attributes": {},
            "provenance": [{"confidence": 0.9}]}


def graph():
    nodes = [node("a", "Lê Lợi", sex="nam"), node("b", "Nguyễn Trãi", sex="nam"), node("c", "Trần Thị Ngọc", sex="nữ"),
             node("k", "KraziNoyze"), node("s", "Chúa Sãi"), node("phuong", "Phương Ý", sex="nữ"),
             node("place", "phường Ỷ La", "Location"), node("nha_person", "Phong Nhã"),
             node("nha_place", "Phong Nha", "Location"), node("org", "Hội Tao Đàn", "Organization"),
             node("province", "Thanh Hóa", "Location")]
    nodes += [node(f"noise{i}", name) for i, name in enumerate(NOISE)]
    relationships = [edge("superior_of", "a", "b"), edge("spouse_of", "a", "c"), edge("mentor_of", "b", "a"),
                     edge("born_in", "a", "province"), edge("member_of", "b", "org"),
                     edge("performs_work_of", "nha_person", "b"), edge("sibling_of", "phuong", "c")]
    return {"nodes": nodes, "relationships": relationships}


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def matches(pattern, text):
    return [m.group() for m in vn_nlp.finditer(pattern, vn_nlp.norm(text))]


class OrthographyTest(unittest.TestCase):
    def test_accented_text_never_folds_into_another_word(self):
        for pattern, text in (("thầy", "ai thay thế ông ấy"), ("bà", "ba của tôi"), ("ba", "bà của tôi"),
                              ("bạn", "ban tổ chức"), ("vợ", "nhà vô địch"), ("còn", "con của ông")):
            with self.subTest(pattern=pattern, text=text):
                self.assertEqual(matches(pattern, text), [])

    def test_unaccented_text_reads_ambiguous_syllables_from_context(self):
        self.assertEqual(matches("thầy", "thay day cua x"), ["thay"])
        self.assertEqual(matches("thầy", "thay cua x la ai"), ["thay"])
        self.assertEqual(matches("thầy", "ai thay x"), [])
        self.assertEqual(matches("thay thế", "ai thay the x"), ["thay the"])
        self.assertEqual(matches("vợ", "nha vo dich"), [])
        self.assertEqual(matches("vợ", "vo cua x"), ["vo"])
        self.assertEqual(matches("bạn", "ban to chuc"), [])
        self.assertEqual(matches("bà xã", "ba xa cua x"), ["ba xa"])
        self.assertEqual(matches("chồng", "ai chong lai x"), [])

    def test_birth_year_is_not_the_male_gender(self):
        self.assertEqual(matches("nam", "x sinh nam nao"), [])
        self.assertEqual(matches("năm", "x sinh nam nao"), ["nam"])
        self.assertEqual(matches("nam", "ban nam cua x"), ["nam"])

    def test_unresolved_syllable_is_reported_not_guessed(self):
        found = vn_nlp.ambiguous_tokens("ba cua x la ai")
        self.assertEqual([(a["token"], a["reading"]) for a in found], [("ba", None)])
        self.assertEqual(vn_nlp.ambiguous_tokens("Bà của X là ai"), [])

    def test_capitalised_names_do_not_decide_whether_the_question_is_accented(self):
        self.assertTrue(vn_nlp.is_unaccented("con trai cua Ngô Kinh la ai"))
        self.assertFalse(vn_nlp.is_unaccented("con trai của Ngo Kinh là ai"))


class AnalysisTest(unittest.TestCase):
    def test_segmentation_keeps_compounds_offline(self):
        self.assertEqual(vn_nlp.segment("Học trò được ai dìu dắt"), ["Học_trò", "được", "ai", "dìu_dắt"])
        self.assertEqual(vn_nlp.segment("ba xa cua B la ai"), ["ba_xa", "cua", "B", "la_ai"])
        self.assertEqual(vn_nlp.segment("vợ chồng", backend="không có thư viện này"), ["vợ_chồng"])

    def test_negation_is_not_the_question_particle(self):
        self.assertEqual(vn_nlp.analyze("bạn đời chưa cưới của X").negations, ("chưa",))
        self.assertEqual(vn_nlp.analyze("X có con gái không?").negations, ())

    def test_numbers_qualifiers_passive_and_nominalisation(self):
        a = vn_nlp.analyze("Lệ Quyên (bolero) sinh năm 1981 được ai dạy")
        self.assertEqual((a.numbers, a.qualifiers, a.passive), (("1981",), ("bolero",), True))
        self.assertTrue(vn_nlp.analyze("ai nằm dưới sự chỉ huy của X").nominalized)


class RuleSafetyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(ROOT / "ontology")
        cls.index = resolve.NameIndex(graph())

    def parse(self, question):
        return nl.rule_parse(question, self.index, self.ontology)

    def test_common_words_that_are_node_names_are_not_a_second_entity(self):
        for question in ("Ai là người đã truyền dạy cho Chúa Sãi?", "KraziNoyze đã từng làm việc với những ai?",
                         "kewtiie lam viec voi ai".replace("kewtiie", "KraziNoyze"),
                         "Thành viên cùng nhóm với KraziNoyze gồm những ai?", "Vợ của Lê Lợi năm nay tên gì, thành thật nhé"):
            with self.subTest(question=question):
                try:
                    self.parse(question)
                except nl.ParseError as error:
                    self.assertNotIn("hai thực thể", str(error))

    def test_a_real_second_entity_is_still_refused(self):
        for question in ("So sánh Lê Lợi và Nguyễn Trãi", "Lê Lợi và Chúa Sãi có quen nhau không?",
                         "vo cua le loi va nguyen trai la ai"):
            with self.subTest(question=question), self.assertRaisesRegex(nl.ParseError, "hai thực thể"):
                self.parse(question)

    def test_accented_replace_is_never_read_as_teacher(self):
        for question in ("ai thay Lê Lợi", "Lê Lợi thay ai"):
            with self.subTest(question=question), self.assertRaises(nl.ParseError):
                self.parse(question)  # luật không có cụm "thay": từ chối, không đoán thành thầy

    def test_unmarried_partner_is_not_combined_with_marriage(self):
        self.assertEqual(self.parse("Bạn đời chưa cưới của Lê Lợi là ai?").chain, ["partner_of"])
        with self.assertRaisesRegex(nl.ParseError, "phủ định"):
            self.parse("Lê Lợi chưa cưới ai?")
        self.assertEqual(self.parse("Lê Lợi có vợ không?").chain, ["spouse_of"])

    def test_noun_and_verb_of_one_relation_make_one_step(self):
        self.assertEqual(self.parse("Học trò từng được Nguyễn Trãi dìu dắt là ai?").chain, ["mentor_of"])
        self.assertEqual(self.parse("Người thầy đã dạy Lê Lợi là ai?").chain, ["^mentor_of"])
        self.assertEqual(self.parse("Học trò của học trò Nguyễn Trãi là ai?").chain, ["mentor_of", "mentor_of"])

    def test_nominalised_action_keeps_the_entity_as_agent(self):
        plan = self.parse("Những ai nằm dưới sự chỉ huy của Lê Lợi?")
        self.assertEqual(plan.chain, ["superior_of"])
        self.assertTrue(plan.risks)

    def test_multi_type_relations(self):
        for question, chain in (("Lê Lợi sinh ra ở đâu?", ["born_in"]), ("Những ai sinh ra tại Thanh Hóa?", ["^born_in"]),
                                ("Nguyễn Trãi là thành viên của tổ chức nào?", ["member_of"]),
                                ("Thành viên của Hội Tao Đàn gồm những ai?", ["^member_of"])):
            with self.subTest(question=question):
                self.assertEqual(self.parse(question).chain, chain)

    def test_birth_place_stays_an_attribute_without_born_in(self):
        plan = nl.rule_parse("Lê Lợi sinh ra ở đâu?", self.index, load_ontology(ROOT / "eval" / "graph" / "realb"))
        self.assertEqual((plan.intent, plan.attribute), ("attribute", "birth_place"))

    def test_accented_span_folding_onto_a_place_does_not_win(self):
        self.assertEqual(self.parse("Chị gái của Phương Ý là ai?").entity, "Phương Ý")

    def test_unaccented_name_falls_back_to_the_type_the_relation_needs(self):
        plan = self.parse("phong nha the hien tac pham cua ai")
        self.assertEqual([c["node_id"] for c in plan.candidates], ["nha_person"])
        self.assertTrue(any("đúng loại" in n for n in plan.notes))


class AutoGateTest(unittest.TestCase):
    PICK = {"intent": "overview", "entity": "Lê Lợi", "steps": [], "explanation": "x"}

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(ROOT / "ontology")
        cls.index = resolve.NameIndex(graph())

    def auto(self, question, *answers, **options):
        client = FakeClient(*answers)
        plan, errors = nl.parse(question, self.index, self.ontology, client, "auto", **options)
        return plan, errors, client

    def test_clear_accented_question_stays_on_rules(self):
        plan, errors, client = self.auto("Vợ của Lê Lợi là ai?")
        self.assertEqual((plan.parser, plan.chain, plan.risks, client.calls), ("rules", ["spouse_of"], [], []))

    def test_uncertain_questions_go_to_pick_with_graph_vir2_when_chosen(self):
        for question in ("vo cua le loi la ai", "Bạn đời chưa cưới của Lê Lợi là ai?",
                         "Những ai nằm dưới sự chỉ huy của Lê Lợi?", "Vợ của Lê Lợi bán hàng là ai?"):
            with self.subTest(question=question):
                plan, errors, client = self.auto(question, dict(self.PICK), auto_llm="pick")
                self.assertEqual((plan.parser, len(client.calls)), ("pick", 1))
                self.assertIn("luật chưa chắc", errors[0])
                self.assertIn("Danh sách bước", client.calls[0][1])
                self.assertIn("Ví dụ gần với câu này", client.calls[0][1])

    def test_rules_abstention_goes_to_the_llm_by_default(self):
        plan, errors, client = self.auto("ai thay Lê Lợi", {"intent": "overview", "entity": "Lê Lợi", "chain": []})
        self.assertEqual(plan.parser, "llm")
        self.assertIn("Ví dụ gần với câu này", client.calls[0][1])

    def test_llm_cannot_answer_the_relation_the_question_negates(self):
        def answer(chain):
            return {"intent": "relation", "entity": "Lê Lợi", "chain": chain, "explanation": "x"}

        with self.assertRaisesRegex(nl.OutOfScope, "phủ định"):
            self.auto("Lê Lợi chưa cưới ai?", answer(["spouse_of"]))
        with self.assertRaisesRegex(nl.OutOfScope, "phủ định"):
            self.auto("Bạn đời chưa cưới của Lê Lợi là ai?", answer(["spouse_of"]))
        plan, _, _ = self.auto("Bạn đời chưa cưới của Lê Lợi là ai?", answer(["partner_of"]))
        self.assertEqual(plan.chain, ["partner_of"])
        # "không" ở cuối câu là từ hỏi, không phải phủ định
        plan, _ = nl.parse("Lê Lợi có vợ không?", self.index, self.ontology, FakeClient(answer(["spouse_of"])), "llm")
        self.assertEqual(plan.chain, ["spouse_of"])

    def test_compounds_ending_in_a_negation_word_are_not_negation(self):
        for question, verb in (("Tiếp viên hàng không cưới ai?", "cưới"), ("tiep vien hang khong cuoi ai", "cuoi"),
                               ("Người nước ngoài làm việc ở đâu?", "làm")):
            with self.subTest(question=question):
                self.assertIsNone(vn_nlp.negated_before(question, question.index(verb)))
        self.assertIsNotNone(vn_nlp.negated_before("Lê Lợi không cưới ai?", len("Lê Lợi không ")))

    def test_a_name_ending_in_a_negation_word_is_not_negation(self):
        question = "Tôn Ngộ Không cưới ai?"
        verb = question.index("cưới")
        self.assertIsNone(vn_nlp.negated_before(question, verb, entity_span=(0, len("Tôn Ngộ Không"))))

    def test_hometown_is_the_born_in_relation(self):
        ontology = self.ontology
        for question, chain in (("Quê của Lê Lợi ở đâu?", ["born_in"]), ("Quê hương của Lê Lợi là đâu?", ["born_in"]),
                                ("Ai cùng quê với Lê Lợi?", ["born_in", "^born_in"]),
                                ("Những người đồng hương với Lê Lợi", ["born_in", "^born_in"])):
            with self.subTest(question=question):
                self.assertEqual(nl.rule_parse(question, self.index, ontology).chain, chain)

    def test_default_backend(self):
        self.assertEqual((nl.DEFAULT_AUTO_LLM, nl.DEFAULT_SELECTOR, nl.DEFAULT_SUBSCHEMA), ("llm", "graph_vir2", "hints"))

    def test_llm_failure_keeps_the_rules_plan_with_a_warning(self):
        plan, errors, _ = self.auto("vo cua le loi la ai", OSError("mất mạng"))
        self.assertEqual(plan.parser, "rules")
        self.assertTrue(any("chưa chắc" in n for n in plan.notes))

    def test_out_of_scope_from_llm_wins_over_an_unsafe_rules_plan(self):
        with self.assertRaises(nl.OutOfScope):
            self.auto("vo cua le loi la ai", {"intent": "out_of_scope", "entity": "", "chain": [], "explanation": "x"})

    def test_backend_is_configurable_and_checked(self):
        plan, _, client = self.auto("vo cua le loi la ai", dict(self.PICK), auto_llm="pick")
        self.assertEqual(plan.parser, "pick")
        with self.assertRaises(ValueError):
            self.auto("vo cua le loi la ai", auto_llm="cypher")


if __name__ == "__main__":
    unittest.main()
