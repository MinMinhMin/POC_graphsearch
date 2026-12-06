"""Test quan hệ người–người của data thật: suy giới tính từ mô tả, từ vựng kèm giới tính (social.py), lọc giới tính và ngưỡng
độ tin cậy ở tầng truy vấn. Không cần database: graph nhỏ dựng tay, chỉ mục tên trong bộ nhớ, ontology của eval/graph/realb."""
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import engine, gender, nl, nlbench, profile, query, resolve, social

ROOT = Path(__file__).resolve().parents[3]
REALB = ROOT / "eval" / "graph" / "realb"


def person(node_id, name, sex=None, aliases=()):
    return {"node_id": node_id, "name": name, "aliases": list(aliases), "node_type": "Person",
            "attributes": {"gender": sex} if sex else {}}


def edge(relation, source, target, confidence=0.9):
    return {"relation_type": relation, "source_id": source, "target_id": target, "attributes": {},
            "provenance": [{"confidence": confidence}]}


def family(with_gender=True):
    sex = (lambda s: s) if with_gender else (lambda s: None)
    nodes = [person("king", "Lê Lợi", sex("nam")), person("wife", "Trần Thị Ngọc", sex("nữ")),
             person("son", "Lê Tư Tề", sex("nam")), person("daughter", "Lê Ngọc Hân", sex("nữ")),
             person("unknown", "Lê Bí Ẩn"), person("weak", "Lê Thấp", sex("nam")),
             person("boss", "Nguyễn Trãi", sex("nam")), person("deputy", "Trần Nguyên Hãn", sex("nam")),
             person("dong", "Đồng"), person("xre", "Xrê"), person("nhung", "Nhung")]
    relationships = [edge("parent_of", "king", "son", 0.9), edge("parent_of", "king", "daughter", 0.8),
                     edge("parent_of", "king", "unknown", 0.9), edge("parent_of", "king", "weak", 0.3),
                     edge("spouse_of", "king", "wife", 0.95), edge("superior_of", "boss", "deputy", 0.7),
                     edge("same_group_as", "xre", "dong", 0.9)]
    return {"nodes": nodes, "relationships": relationships}


class GenderInferenceTest(unittest.TestCase):
    def test_strong_cue_in_first_sentence(self):
        self.assertEqual(gender.infer([("Lý Chiêu Hoàng", "Lý Chiêu Hoàng (1218 – 1278) là vị hoàng đế thứ tám của nhà Lý; "
                                                          "bà là con gái của Lý Huệ Tông.")])[0], "nữ")
        self.assertEqual(gender.infer([("Phạm X", "Phạm X là con trai của Phạm Y.")])[0], "nam")

    def test_pronoun_cue(self):
        self.assertEqual(gender.infer([("Lê Văn Hưu", "Lê Văn Hưu là nhà sử học. Ông là người đầu tiên biên soạn Đại Việt sử ký.")])[0],
                         "nam")

    def test_no_evidence_means_unknown_not_a_guess(self):
        self.assertEqual(gender.infer([("Nguyễn Văn A", "Nguyễn Văn A là một nhà báo.")]), (None, []))
        self.assertEqual(gender.infer([("Nguyễn Văn A", None)]), (None, []))

    def test_a_title_alone_is_weak_but_decides_when_nothing_contradicts_it(self):
        # "là hoàng đế" chỉ 1 điểm (có nữ hoàng đế như Lý Chiêu Hoàng): quyết định khi không có gì ngược lại, 29/4.284 node thật
        self.assertEqual(gender.infer([("Lê Thánh Tông", "Lê Thánh Tông là vị hoàng đế thứ năm của nhà Hậu Lê.")])[0], "nam")
        self.assertEqual(gender.infer([("Lý X", "Lý X là hoàng đế của nhà Lý. Bà lên ngôi năm 7 tuổi.")])[0], None)

    def test_evidence_is_quoted_text_from_the_description(self):
        description = "Trần Thị B là một nữ ca sĩ Việt Nam."
        sex, why = gender.infer([("Trần Thị B", description)])
        self.assertEqual(sex, "nữ")
        self.assertTrue(why and all(isinstance(w, str) for w in why))

    def test_birth_year_from_description(self):
        self.assertEqual(profile.birth_year("Phạm Tuyên", "Phạm Tuyên (1938–2008) là nhạc sĩ."), 1938)
        self.assertEqual(profile.birth_year("Bằng Kiều", "Bằng Kiều (sinh ngày 2 tháng 4 năm 1981) là ca sĩ."), 1981)
        self.assertIsNone(profile.birth_year("Phạm Tuyên", "Phạm Tuyên là nhạc sĩ."))
        # giới hạn chung với mockb: không ghi năm sinh trước 1800 (124/26.714 node thật), vì cùng luật cho cả hai dataset
        self.assertIsNone(profile.birth_year("Lê Văn Hưu", "Lê Văn Hưu (1230–1322) là nhà sử học."))


class SocialLexiconTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(REALB)

    def test_orient_forward_and_inverse(self):
        hops = (("parent_of", "target", "nam"),)   # "con trai của X": từ X đi xuôi parent_of, node đích là nam
        self.assertEqual(social.orient(hops, False), (["parent_of"], ["nam"]))
        # "X là con trai của ai": X là con, tìm cha mẹ; giới tính của X là điều đã biết nên bỏ
        self.assertEqual(social.orient(hops, True), (["^parent_of"], [None]))

    def test_orient_two_hops_keeps_the_middle_generation(self):
        hops = (("parent_of", "source", "nữ"), ("parent_of", "source", "nam"))   # ông ngoại
        self.assertEqual(social.orient(hops, False), (["^parent_of", "^parent_of"], ["nữ", "nam"]))
        self.assertEqual(social.orient(hops, True), (["parent_of", "parent_of"], ["nữ", None]))

    def test_symmetric_relation_has_no_reverse_marker(self):
        hops = (("confronts", "source", None),)
        self.assertEqual(social.orient(hops, False, {"confronts"})[0], ["confronts"])

    def test_lexicon_only_has_terms_whose_relations_exist(self):
        silver = load_ontology(ROOT / "eval" / "graph" / "silver")
        relations = {rel for term in social.lexicon(silver) for rel, _, _ in term.hops}
        self.assertEqual(relations, {"spouse_of"})   # silver chỉ có spouse_of trong số quan hệ người–người
        self.assertGreater(len({rel for term in social.lexicon(self.ontology) for rel, _, _ in term.hops}), 10)


class SocialRuleParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(REALB)
        cls.index = resolve.NameIndex(family())
        cls.plain = resolve.NameIndex(family(with_gender=False))

    def parse(self, question, index=None):
        return nl.rule_parse(question, index or self.index, self.ontology)

    def gender_of(self, plan):
        return [(f["step"], f["value"]) for f in plan.node_filters]

    def test_son_and_daughter_filter_by_gender(self):
        son = self.parse("Con trai của Lê Lợi là ai?")
        self.assertEqual((son.chain, self.gender_of(son)), (["parent_of"], [(0, "nam")]))
        daughter = self.parse("Lê Lợi có những người con gái nào?")
        self.assertEqual((daughter.chain, self.gender_of(daughter)), (["parent_of"], [(0, "nữ")]))
        children = self.parse("Các con của Lê Lợi")
        self.assertEqual((children.chain, children.node_filters), (["parent_of"], []))

    def test_father_and_mother_go_the_other_way(self):
        father = self.parse("Cha của Lê Tư Tề là ai?")
        self.assertEqual((father.chain, self.gender_of(father)), (["^parent_of"], [(0, "nam")]))
        mother = self.parse("Ai là mẹ của Lê Tư Tề?")
        self.assertEqual((mother.chain, self.gender_of(mother)), (["^parent_of"], [(0, "nữ")]))

    def test_entity_before_noun_with_la_means_the_entity_is_that_role(self):
        parents = self.parse("Lê Tư Tề là con trai của ai?")
        self.assertEqual((parents.chain, parents.node_filters), (["^parent_of"], []))
        children = self.parse("Lê Lợi là cha của những ai?")
        self.assertEqual((children.chain, children.node_filters), (["parent_of"], []))

    def test_grandparents_filter_both_generations(self):
        plan = self.parse("Bà ngoại của Lê Tư Tề là ai?")
        self.assertEqual((plan.chain, self.gender_of(plan)), (["^parent_of", "^parent_of"], [(0, "nữ"), (1, "nữ")]))
        plan = self.parse("Ông nội của Lê Tư Tề")
        self.assertEqual(self.gender_of(plan), [(0, "nam"), (1, "nam")])

    def test_spouse_either_has_no_filter_and_wife_husband_have_one(self):
        self.assertEqual(self.parse("Vợ hoặc chồng của Lê Lợi").node_filters, [])
        self.assertEqual(self.gender_of(self.parse("Vợ của Lê Lợi")), [(0, "nữ")])
        self.assertEqual(self.gender_of(self.parse("Chồng của Trần Thị Ngọc")), [(0, "nam")])

    def test_siblings_carry_the_known_limit_in_a_note(self):
        plan = self.parse("Anh trai của Lê Tư Tề là ai?")
        self.assertEqual((plan.chain, self.gender_of(plan)), (["sibling_of"], [(0, "nam")]))
        self.assertTrue(any("không ghi anh hay em" in n for n in plan.notes))

    def test_plural_brothers_and_sisters_are_not_an_age_question(self):
        sisters = self.parse("Chị em gái của Lê Tư Tề")
        self.assertEqual((sisters.chain, self.gender_of(sisters), sisters.notes), (["sibling_of"], [(0, "nữ")], []))
        self.assertEqual(self.gender_of(self.parse("Anh em trai của Lê Tư Tề")), [(0, "nam")])

    def test_bare_kin_word_before_cua_is_refused_not_read_as_who_is(self):
        with self.assertRaises(nl.ParseError) as caught:
            self.parse("Ông của Lê Lợi là ai?")
        self.assertIn("ông nội", str(caught.exception))
        self.assertEqual(self.parse("Ông Lê Lợi là ai?").intent, "overview")   # "Ông" là kính ngữ, không có "của"

    def test_vague_kin_is_refused_with_a_reason_not_read_as_a_second_entity(self):
        for question in ("Người thân của Lê Lợi là ai?", "Lê Lợi có những người thân nào?"):
            with self.assertRaises(nl.ParseError) as caught:
                self.parse(question)
            self.assertIn("nhiều quan hệ họ hàng", str(caught.exception))
            self.assertNotIn("hai thực thể", str(caught.exception))

    def test_verbs_follow_position_and_passive(self):
        self.assertEqual(self.parse("Nguyễn Trãi chỉ huy những ai?").chain, ["superior_of"])
        self.assertEqual(self.parse("Ai chỉ huy Trần Nguyên Hãn?").chain, ["^superior_of"])
        self.assertEqual(self.parse("Nguyễn Trãi kế nhiệm ai?").chain, ["successor_of"])
        self.assertEqual(self.parse("Nguyễn Trãi được ai kế nhiệm?").chain, ["^successor_of"])
        self.assertEqual(self.parse("Ai kế nhiệm Nguyễn Trãi?").chain, ["^successor_of"])

    def test_duoi_quyen_describes_the_entity_before_it(self):
        self.assertEqual(self.parse("Trần Nguyên Hãn dưới quyền ai?").chain, ["^superior_of"])
        self.assertEqual(self.parse("Ai dưới quyền Nguyễn Trãi?").chain, ["superior_of"])

    def test_two_hops_combine_filters_at_the_right_step(self):
        plan = self.parse("Cha mẹ của vợ của Lê Lợi là ai?")
        self.assertEqual(plan.chain, ["spouse_of", "^parent_of"])
        self.assertEqual(self.gender_of(plan), [(0, "nữ")])

    def test_graph_without_gender_drops_the_filter_and_says_so(self):
        plan = self.parse("Con trai của Lê Lợi là ai?", self.plain)
        self.assertEqual((plan.chain, plan.node_filters), (["parent_of"], []))
        self.assertTrue(any("chưa ghi giới tính" in n for n in plan.notes))

    def test_relation_phrase_is_not_taken_as_the_entity(self):
        # "Đồng" là tên một người trong data thật, nhưng nằm trọn trong cụm "Đồng đội": thực thể là "Xrê"
        plan = self.parse("Đồng đội của Xrê là ai?")
        self.assertEqual((plan.entity, plan.chain), ("Xrê", ["same_group_as"]))

    def test_question_words_are_not_a_second_entity(self):
        # "Nhung" là tên một người; "nhung" trong câu không dấu là chữ "những"
        plan = self.parse("anh chi em cua le loi la nhung ai")
        self.assertEqual((plan.entity, plan.chain), ("le loi", ["sibling_of"]))
        plan = self.parse("nhung ai cung nhom voi xre")
        self.assertEqual((plan.entity, plan.chain), ("xre", ["same_group_as"]))

    def test_attribute_phrase_is_not_a_second_entity(self):
        plan = nl.rule_parse("Lê Lợi sinh năm nào", resolve.NameIndex({
            "nodes": [person("king", "Lê Lợi", "nam"), person("n", "Năm")], "relationships": []}), self.ontology)
        self.assertEqual((plan.intent, plan.attribute), ("attribute", "birth"))

    def test_questions_the_graph_cannot_answer_are_refused(self):
        with self.assertRaises(nl.ParseError):
            self.parse("Lê Lợi làm việc ở đâu?")   # realb không có works_for


class LlmGenderFieldTest(unittest.TestCase):
    def test_default_step_is_the_last_and_spellings_are_normalised(self):
        filters, error = nl.node_filters_field({"gender": [{"value": "female"}]}, ["parent_of"])
        self.assertEqual((filters, error), ([{"step": 0, "attribute": "gender", "value": "nữ"}], None))
        filters, _ = nl.node_filters_field({"gender": {"step": 2, "value": "nam"}}, ["^parent_of", "^parent_of"])
        self.assertEqual(filters, [{"step": 1, "attribute": "gender", "value": "nam"}])

    def test_bad_values_are_errors_the_llm_can_fix(self):
        self.assertIsNotNone(nl.node_filters_field({"gender": [{"value": "khác"}]}, ["parent_of"])[1])
        self.assertIsNotNone(nl.node_filters_field({"gender": [{"step": 3, "value": "nam"}]}, ["parent_of"])[1])
        self.assertIsNotNone(nl.node_filters_field({"gender": [{"value": "nam"}]}, [])[1])
        self.assertEqual(nl.node_filters_field({"gender": None}, ["parent_of"]), ([], None))


class AccentMatchingTest(unittest.TestCase):
    """Câu có dấu so có dấu, câu gõ không dấu vẫn khớp (nl._accent_pattern)."""

    @classmethod
    def setUpClass(cls):
        from contract.validate import load_ontology
        cls.ontology = load_ontology(REALB)
        cls.index = resolve.NameIndex(family())

    def parse(self, question):
        return nl.rule_parse(question, self.index, self.ontology)

    def test_accented_word_matches_only_itself_and_plain_typing(self):
        wife = nl._accent_pattern("vợ")
        self.assertTrue(wife.search("vợ của x") and wife.search("vo cua x"))
        self.assertIsNone(wife.search("vô địch"))
        self.assertIsNone(nl._accent_pattern("ba").search("bà"))     # "ba" (cha) không phải "bà"
        self.assertTrue(nl._accent_pattern("bà").search("ba"))       # gõ không dấu thì vẫn mơ hồ như cũ
        self.assertIsNone(nl._accent_pattern("lấy").search("lây"))

    def test_grandmother_word_is_not_father(self):
        with self.assertRaises(nl.ParseError) as caught:
            self.parse("Bà của Lê Tư Tề là ai?")
        self.assertIn("Bà của", str(caught.exception))
        dad = self.parse("Ba của Lê Tư Tề là ai?")
        self.assertEqual((dad.chain, [f["value"] for f in dad.node_filters]), (["^parent_of"], ["nam"]))

    def test_lay_is_marriage_only_with_a_person(self):
        self.assertEqual(self.parse("Lê Lợi lấy ai?").chain, ["spouse_of"])
        self.assertEqual(self.parse("Ai lấy Trần Thị Ngọc?").chain, ["spouse_of"])
        try:
            plan = self.parse("Lê Lợi lấy cảm hứng từ ai?")
        except nl.ParseError:
            plan = None
        self.assertTrue(plan is None or plan.chain != ["spouse_of"])

    def test_gender_word_after_noun_is_accent_aware(self):
        self.assertEqual([f["value"] for f in self.parse("Bạn nữ của Lê Lợi là ai?").node_filters], ["nữ"])


class MockbChampionTest(unittest.TestCase):
    """"vô địch" là thành tích (participates_in, role), không phải "vợ": R007, R045 của bộ roles, cả câu gõ không dấu."""

    def test_champion_questions_of_the_roles_bench(self):
        import yaml
        from contract.validate import load_ontology
        from src.graph import build
        mockb = ROOT / "eval/graph/mockb"
        batch, _ = build.read_batch(mockb)
        ontology = load_ontology(mockb)
        graph = build.build_graph(build.apply_batch(build.empty_state(), batch), ontology)[0]
        index = resolve.NameIndex(graph)
        questions = yaml.safe_load((ROOT / "eval/graph/bench/mockb/roles/questions.yaml").read_text(encoding="utf-8"))
        checked = 0
        for q in questions:
            if q["group"] in ("R007", "R045"):
                with self.subTest(q["id"]):
                    plan = nl.rule_parse(q["question"], index, ontology)
                    self.assertEqual(plan.chain, q["chain"])
                    self.assertEqual([plain_filter(f) for f in plan.filters], [plain_filter(f) for f in q["filters"]])
                    checked += 1
        self.assertEqual(checked, 6)


def plain_filter(f):
    return f["step"], f["attribute"], resolve.fold(f["value"]).lower()


class CanonicalChainTest(unittest.TestCase):
    def test_caret_is_dropped_only_on_symmetric_relations(self):
        from contract.validate import load_ontology
        ontology = load_ontology(REALB)
        self.assertEqual(nl.canonical_chain(["^spouse_of", "^parent_of", "^sibling_of"], ontology),
                         ["spouse_of", "^parent_of", "sibling_of"])
        self.assertEqual(nl.canonical_chain(["spouse_of", "parent_of"], ontology), ["spouse_of", "parent_of"])

    def test_llm_plan_with_a_caret_on_a_symmetric_relation_is_canonical(self):
        from contract.validate import load_ontology
        ontology = load_ontology(REALB)

        class Client:
            def complete_json(self, system, user):
                return {"intent": "relation", "entity": "Lê Lợi", "entity_type": "Person", "chain": ["^spouse_of"],
                        "gender": [{"step": 1, "value": "nam"}]}

        index = resolve.NameIndex(family())
        plan = nl.llm_parse("Chồng của Lê Lợi là ai?", Client(), ontology, index)
        self.assertEqual((plan.chain, plan.node_filters), (["spouse_of"], [{"step": 0, "attribute": "gender", "value": "nam"}]))


class NodeFilterQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(REALB)
        cls.graph = family()

    def traverse(self, chain, node_filters=None, min_confidence=0):
        rows = query.traverse(self.graph, chain, {"node_id": "king"}, self.ontology, node_filters=node_filters,
                              min_confidence=min_confidence)
        return {r["node_id"] for r in rows}

    def test_gender_filter_never_guesses(self):
        male = [{"step": 0, "attribute": "gender", "value": "nam"}]
        self.assertEqual(self.traverse(["parent_of"], male), {"son", "weak"})   # "unknown" chưa rõ giới tính nên không có mặt
        self.assertEqual(self.traverse(["parent_of"], [{"step": 0, "attribute": "gender", "value": "nữ"}]), {"daughter"})
        self.assertEqual(self.traverse(["parent_of"]), {"son", "daughter", "unknown", "weak"})

    def test_confidence_threshold_hides_weak_edges(self):
        self.assertEqual(self.traverse(["parent_of"], min_confidence=0.5), {"son", "daughter", "unknown"})
        male = [{"step": 0, "attribute": "gender", "value": "nam"}]
        self.assertEqual(self.traverse(["parent_of"], male, 0.5), {"son"})

    def test_filters_are_validated(self):
        self.assertIsNotNone(query.check_node_filters(["parent_of"], [{"step": 1, "attribute": "gender", "value": "nam"}]))
        self.assertIsNotNone(query.check_node_filters(["parent_of"], [{"step": 0, "attribute": "age", "value": "nam"}]))
        self.assertIsNotNone(query.check_node_filters(["parent_of"], [{"step": 0, "attribute": "gender", "value": "x"}]))
        both = [{"step": 0, "attribute": "gender", "value": "nam"}, {"step": 0, "attribute": "gender", "value": "nữ"}]
        self.assertIsNotNone(query.check_node_filters(["parent_of"], both))
        self.assertIsNone(query.check_node_filters(["parent_of"], []))

    def test_cypher_keeps_the_value_in_parameters(self):
        node_filters = [{"step": 0, "attribute": "gender", "value": "nữ"}]
        cypher = query.chain_to_cypher(["parent_of"], {"node_id": "king"}, self.ontology, node_filters=node_filters,
                                       min_confidence=0.5)
        self.assertIn("nodes(p)[1].gender = $gender_0", cypher)
        self.assertIn("$min_confidence", cypher)
        self.assertNotIn("nữ", cypher)
        self.assertEqual(query.node_filter_params(node_filters), {"gender_0": "nữ"})
        self.assertEqual(query.confidence_params(0), {})

    def test_count_query_separates_threshold_from_unknown_gender(self):
        cypher = query.chain_to_count_cypher(["parent_of"], {"node_id": "king"}, self.ontology,
                                             node_filters=[{"step": 0, "attribute": "gender", "value": "nam"}],
                                             min_confidence=0.5)
        for column in ("n_all", "n_conf", "n_kept", "n_unknown"):
            self.assertIn(column, cypher)
        self.assertIn("nodes(p)[1].gender IS NULL", cypher)
        # so sánh với thuộc tính vắng cho null: không có coalesce thì "chưa rõ giới tính" không bao giờ được đếm
        self.assertIn("coalesce(nodes(p)[1].gender = $gender_0, false) AS node_ok", cypher)


class EngineNotesTest(unittest.TestCase):
    def test_hidden_results_are_explained(self):
        out = {"notes": []}
        result = {"hidden": {"n_all": 6, "n_conf": 5, "n_kept": 2, "n_unknown": 3}, "min_confidence": 0.5,
                  "node_filters": [{"step": 0, "attribute": "gender", "value": "nam"}]}
        engine._hidden_notes(out, result)
        self.assertEqual(len(out["notes"]), 2)
        self.assertIn("1 kết quả bị ẩn", out["notes"][0])
        self.assertIn("3 kết quả khác chưa rõ giới tính", out["notes"][1])

    def test_nothing_hidden_adds_no_note(self):
        out = {"notes": []}
        engine._hidden_notes(out, {"hidden": {"n_all": 2, "n_conf": 2, "n_kept": 2, "n_unknown": 0}, "min_confidence": 0.5,
                                   "node_filters": []})
        engine._hidden_notes(out, {"hidden": None})
        self.assertEqual(out["notes"], [])


class BenchGoldTest(unittest.TestCase):
    def question(self, **extra):
        return {"kind": "answer", "start": ["s"], "chain": ["parent_of"], "expected": [], "expected_names": [], **extra}

    def out(self, node_filters):
        return {"status": "answered", "start": {"node_id": "s"}, "result": {"rows": []},
                "plan": {"chain": ["parent_of"], "filters": [], "node_filters": node_filters}}

    def test_missing_or_extra_gender_filter_is_wrong_filter(self):
        male = [{"step": 0, "attribute": "gender", "value": "nam"}]
        self.assertTrue(nlbench.classify(self.question(node_filters=male), self.out(male))["passed"])
        self.assertIn("wrong_filter", nlbench.classify(self.question(node_filters=male), self.out([]))["labels"])
        self.assertIn("wrong_filter", nlbench.classify(self.question(), self.out(male))["labels"])
        female = [{"step": 0, "attribute": "gender", "value": "nữ"}]
        self.assertIn("wrong_filter", nlbench.classify(self.question(node_filters=male), self.out(female))["labels"])


if __name__ == "__main__":
    unittest.main()
