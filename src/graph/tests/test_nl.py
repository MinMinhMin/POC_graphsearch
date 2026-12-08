"""Test phân tích câu hỏi (nl) và client LLM. Không cần database: chỉ mục tên dựng từ bộ silver trong bộ nhớ."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from contract.validate import load_ontology
from src.graph import build, llm, nl, resolve

ROOT = Path(__file__).resolve().parents[3]
SILVER = ROOT / "eval" / "graph" / "silver"


def silver_graph():
    batch, _ = build.read_batch(SILVER)
    state = build.apply_batch(build.empty_state(), batch)
    graph, _, _ = build.build_graph(state, load_ontology(SILVER))
    return graph


class FakeClient:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append(user)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


# "thuộc" là subsidiary_of hay part_of: luật không tự chọn theo từ trong câu nữa, cách đọc đúng nằm ở phương án khác.
OFFERED_AS_ALTERNATIVE = {"G-V03"}


class RuleParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def parse(self, question):
        return nl.rule_parse(question, self.index, self.ontology)

    def test_every_supported_silver_scenario(self):
        scenarios = yaml.safe_load((SILVER / "scenarios.yaml").read_text(encoding="utf-8"))
        for s in (s for s in scenarios if s["status"] == "supported"):
            with self.subTest(s["id"]):
                plan = self.parse(s["question"])
                if s["id"] in OFFERED_AS_ALTERNATIVE:
                    self.assertIn(s["relation_chain"], [a["chain"] if isinstance(a, dict) else a for a in plan.alternatives])
                else:
                    self.assertEqual(plan.chain, s["relation_chain"])
                (key, value), = s["params"].items()
                ids = {c["node_id"] for c in plan.candidates}
                if key == "node_id":
                    self.assertIn(value, ids)
                else:
                    self.assertIn(value, {c["name"] for c in plan.candidates})

    def test_direction_follows_position_of_entity(self):
        self.assertEqual(self.parse("Huỳnh Tấn Tài thi đấu cho câu lạc bộ nào?").chain, ["plays_for"])
        self.assertEqual(self.parse("Ai thi đấu cho Hoàng Anh Gia Lai?").chain, ["^plays_for"])

    def test_alternatives_joined_by_or_are_one_step(self):
        plan = self.parse("Lê Thị Thu Thủy đang làm việc hoặc giữ chức vụ tại công ty nào?")
        self.assertEqual(plan.chain, ["works_for"])

    def test_two_different_relations_joined_by_or_are_rejected(self):
        with self.assertRaisesRegex(nl.ParseError, "gộp hai quan hệ"):
            self.parse("Lệ Quyên nào làm việc hoặc học ở các tổ chức trong bộ này?")

    def test_question_without_marks(self):
        plan = self.parse("nguyen viet quang lam viec o dau")
        self.assertEqual(plan.chain, ["works_for"])
        self.assertEqual([c["name"] for c in plan.candidates], ["Nguyễn Việt Quang"])

    def test_partial_name_falls_back_to_word_search(self):
        plan = self.parse("Ai thi đấu cho Viettel?")
        self.assertEqual(plan.chain, ["^plays_for"])
        self.assertEqual([c["name"] for c in plan.candidates], ["Thể Công – Viettel"])
        self.assertTrue(plan.notes)

    def test_ambiguous_verb_keeps_other_reading(self):
        plan = self.parse("Những ai thuộc Vinschool?")
        self.assertEqual(plan.chain, ["^subsidiary_of"])
        self.assertEqual(plan.alternatives, [["^part_of"]])
        # Không còn luật riêng đẩy part_of lên khi câu có "trường/hệ thống": cách đọc đó vẫn được đưa ra làm phương án khác
        plan = self.parse("Những trường nào thuộc hệ thống Vinschool?")
        self.assertEqual((plan.chain, plan.alternatives), (["^subsidiary_of"], [["^part_of"]]))

    def test_no_relation_words_means_neighbourhood(self):
        self.assertEqual(self.parse("Phạm Nhật Vượng là ai?").chain, [])

    def test_attribute_question(self):
        plan = self.parse("Phạm Nhật Vượng sinh năm nào?")
        self.assertEqual((plan.intent, plan.attribute, plan.chain), ("attribute", "birth", []))
        plan = self.parse("doanh thu cua vingroup la bao nhieu")  # không dấu
        self.assertEqual((plan.intent, plan.attribute), ("attribute", "revenue"))

    def test_overview_question(self):
        self.assertEqual(self.parse("Phạm Nhật Vượng là ai?").intent, "overview")
        self.assertEqual(self.parse("Vingroup").intent, "overview")

    def test_entity_without_a_recognised_intent_is_not_guessed(self):
        with self.assertRaisesRegex(nl.ParseError, "không nhận ra"):
            self.parse("Vingroup hiện nay thế nào?")

    def test_no_entity(self):
        with self.assertRaisesRegex(nl.ParseError, "không tìm thấy thực thể"):
            self.parse("Hôm nay trời đẹp không?")

    def test_relative_clause_applies_the_verb_before_the_noun(self):
        """"công ty mà X làm việc": động từ sau tên áp trước, rồi tới "cùng tập đoàn với" đứng đầu câu."""
        plan = self.parse("Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc?")
        self.assertEqual(plan.chain, ["works_for", "subsidiary_of", "^subsidiary_of"])
        self.assertEqual(self.parse("Những công ty nào cùng tập đoàn với Vinhomes?").chain,
                         ["subsidiary_of", "^subsidiary_of"])

    def test_role_noun_is_a_step_before_an_organisation_and_a_title_before_a_person(self):
        self.assertEqual(self.parse("Các cầu thủ Công an Hà Nội đã học ở trường nào?").chain,
                         ["^plays_for", "studied_at"])
        self.assertEqual(self.parse("Cầu thủ Huỳnh Tấn Tài thi đấu cho câu lạc bộ nào?").chain, ["plays_for"])
        self.assertEqual(self.parse("Những cầu thủ nào từng thi đấu cho Hoàng Anh Gia Lai?").chain, ["^plays_for"])

    def test_dropping_a_role_noun_is_never_offered_as_another_reading(self):
        """Cách đọc đúng cho kết quả rỗng không được rơi về cách đọc bỏ chức danh (ai làm việc ở tổ chức)."""
        plan = self.parse("Cầu thủ Công an Hà Nội làm việc ở đâu?")
        self.assertEqual(plan.chain, ["^plays_for", "works_for"])
        self.assertEqual(plan.alternatives, [])

    def test_hoc_inside_dai_hoc_is_not_the_verb(self):
        self.assertEqual(self.parse("Huỳnh Tấn Tài tốt nghiệp trường đại học nào?").chain, ["studied_at"])
        self.assertEqual(self.parse("Những ai từng học tại Học viện Âm nhạc Quốc gia Việt Nam?").chain, ["^studied_at"])

    def test_new_phrases(self):
        for question, chain in [
            ("Huỳnh Tấn Tài đã chơi cùng những ai?", ["plays_for", "^plays_for"]),
            ("Những ai làm việc cùng nơi với Phạm Thanh Thúy?", ["works_for", "^works_for"]),
            ("Cựu sinh viên Học viện Âm nhạc Quốc gia Việt Nam gồm những ai?", ["^studied_at"]),
            ("Nhân sự của Vingroup gồm những ai?", ["^works_for"]),
            ("Đội hình của Hoàng Anh Gia Lai có những ai?", ["^plays_for"]),
            ("Đồng môn của Nhạc sĩ Đặng An Nguyên gồm những ai?", ["studied_at", "^studied_at"]),
        ]:
            with self.subTest(question):
                self.assertEqual(self.parse(question).chain, chain)

    def test_overview_phrases(self):
        for question in ("Cho tôi biết về Vingroup", "Hãy nói về Vingroup", "Tìm hiểu về Vingroup"):
            with self.subTest(question):
                self.assertEqual(self.parse(question).intent, "overview")

    def test_la_chu_tich_is_not_the_owner_verb(self):
        with self.assertRaises(nl.ParseError):
            self.parse("Ai là chủ tịch của Vingroup?")
        self.assertEqual(self.parse("Ai là chủ sở hữu Vingroup?").chain, ["^owns"])

    def test_second_entity_is_refused_instead_of_ignored(self):
        with self.assertRaisesRegex(nl.ParseError, "hai thực thể"):
            self.parse("Ai làm việc ở Vingroup và Công an Hà Nội?")
        with self.assertRaisesRegex(nl.ParseError, "hai thực thể"):
            self.parse("Phạm Nhật Vượng và Huỳnh Tấn Tài có quen nhau không?")

    def test_entity_span_does_not_swallow_the_question_after_a_dash(self):
        """"Thể Công – Viettel đã học ở trường nào" từng trùng khóa "thể công" và nuốt cả câu."""
        hit = nl.find_entity_span("Những cầu thủ Thể Công – Viettel đã học ở trường nào?", self.index)
        self.assertTrue(hit[2].endswith("Thể Công – Viettel"), hit[2])  # chức danh "cầu thủ" được tách ở rule_parse

    def test_unused_hint_word_is_reported(self):
        plan = self.parse("Huỳnh Tấn Tài thi đấu chung đội với những ai?")
        self.assertEqual(plan.unused, ["chung"])
        self.assertEqual(self.parse("Huỳnh Tấn Tài có những đồng đội nào?").unused, [])

    def test_check_chain(self):
        self.assertIsNone(nl.check_chain(["works_for", "^works_for"], self.ontology, {"Person"}))
        self.assertIn("cần node loại", nl.check_chain(["works_for"], self.ontology, {"Company"}))
        self.assertIn("chưa khai báo", nl.check_chain(["likes"], self.ontology))


MOCKB = ROOT / "eval" / "graph" / "mockb"


class MockbRuleParseTest(unittest.TestCase):
    """Luật phải hiểu mọi câu có đáp án / rỗng / chỉ nêu thực thể của tập dev và test của bộ mockb (không cần database).

    Tập fresh không nằm ở đây: nó đo, không phải ràng buộc (xem eval/graph/bench/README.md).
    """

    @classmethod
    def setUpClass(cls):
        batch, _ = build.read_batch(MOCKB)
        state = build.apply_batch(build.empty_state(), batch)
        graph, _, _ = build.build_graph(state, load_ontology(MOCKB))
        cls.index, cls.ontology = resolve.NameIndex(graph), load_ontology(MOCKB)
        cls.questions = yaml.safe_load((ROOT / "eval/graph/bench/mockb/questions.yaml").read_text(encoding="utf-8"))

    def test_rules_understand_dev_and_test(self):
        checked = 0
        for q in self.questions:
            if q["split"] == "fresh" or q["kind"] not in ("answer", "empty", "overview"):
                continue
            with self.subTest(q["id"]):
                plan = nl.rule_parse(q["question"], self.index, self.ontology)
                self.assertEqual(plan.chain, q["chain"])
                self.assertIn(q["start"][0], {c["node_id"] for c in plan.candidates})
                checked += 1
        self.assertGreater(checked, 50)

    def test_rules_refuse_dev_and_test_out_of_scope(self):
        for q in self.questions:
            if q["split"] != "fresh" and q["kind"] == "out_of_scope":
                with self.subTest(q["id"]):
                    with self.assertRaises(nl.ParseError):
                        nl.rule_parse(q["question"], self.index, self.ontology)


class LlmParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def test_valid_plan(self):
        client = FakeClient({"entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"],
                             "explanation": "x"})
        plan, errors = nl.parse("Ai làm ở Vingroup?", self.index, self.ontology, client, mode="llm")
        self.assertEqual((plan.parser, plan.entity, plan.chain, plan.entity_types),
                         ("llm", "Vingroup", ["^works_for"], ["Company"]))
        self.assertEqual(errors, [])
        self.assertIn("works_for: Person -> Company|Organization|School", client.calls[0])

    def test_invalid_chain_is_retried_once_with_the_error(self):
        client = FakeClient({"entity": "Vingroup", "chain": ["works_for"]},
                            {"entity": "Vingroup", "chain": ["^works_for"]})
        plan, _ = nl.parse("Ai làm ở Vingroup?", self.index, self.ontology, client, mode="llm")
        self.assertEqual(plan.chain, ["^works_for"])
        self.assertIn("sai", client.calls[1])

    def test_auto_tries_rules_first_and_does_not_call_llm(self):
        client = FakeClient()  # gọi LLM sẽ lỗi vì hết câu trả lời
        plan, errors = nl.parse("Ai thi đấu cho Hoàng Anh Gia Lai?", self.index, self.ontology, client)
        self.assertEqual((plan.parser, plan.chain, errors, client.calls), ("rules", ["^plays_for"], [], []))

    def test_auto_asks_llm_when_rules_do_not_understand(self):
        client = FakeClient({"intent": "overview", "entity": "Vingroup", "chain": [], "explanation": "x"})
        plan, errors = nl.parse("Vingroup hiện nay thế nào?", self.index, self.ontology, client)
        self.assertEqual((plan.parser, plan.intent, plan.chain), ("llm", "overview", []))
        self.assertIn("luật:", errors[0])

    def test_auto_asks_llm_when_rules_leave_a_relation_word_unused(self):
        question = "Huỳnh Tấn Tài thi đấu chung đội với những ai?"
        client = FakeClient({"intent": "relation", "entity": "Huỳnh Tấn Tài", "chain": ["plays_for", "^plays_for"]})
        plan, errors = nl.parse(question, self.index, self.ontology, client)
        self.assertEqual((plan.parser, plan.chain), ("llm", ["plays_for", "^plays_for"]))
        self.assertIn('chưa dùng từ "chung"', errors[0])

    def test_unused_word_with_failing_llm_keeps_the_rules_plan_with_a_warning(self):
        question = "Huỳnh Tấn Tài thi đấu chung đội với những ai?"
        for failure in (llm.LLMError("timeout"),
                        {"intent": "out_of_scope", "entity": "", "chain": [], "explanation": "x"}):
            with self.subTest(str(failure)):
                plan, errors = nl.parse(question, self.index, self.ontology, FakeClient(failure))
                self.assertEqual((plan.parser, plan.chain, errors), ("rules", ["plays_for"], []))
                self.assertTrue(any("chưa dùng từ" in n for n in plan.notes))

    def test_unused_word_without_client_keeps_rules_plan(self):
        plan, errors = nl.parse("Huỳnh Tấn Tài thi đấu chung đội với những ai?", self.index, self.ontology, None)
        self.assertEqual((plan.parser, plan.chain, errors), ("rules", ["plays_for"], []))

    def test_auto_reports_both_failures(self):
        client = FakeClient(llm.LLMError("timeout"))
        with self.assertRaisesRegex(nl.ParseError, "luật:.*LLM:.*timeout"):
            nl.parse("Vingroup hiện nay thế nào?", self.index, self.ontology, client)

    def test_auto_without_client_keeps_rules_error(self):
        with self.assertRaisesRegex(nl.ParseError, "không tìm thấy thực thể"):
            nl.parse("Hôm nay trời đẹp không?", self.index, self.ontology, None)

    def test_llm_out_of_scope_stops_without_fallback(self):
        client = FakeClient({"intent": "out_of_scope", "entity": "", "chain": [], "explanation": "thời tiết"})
        with self.assertRaises(nl.OutOfScope):
            nl.parse("Hôm nay trời đẹp không?", self.index, self.ontology, client, mode="llm")
        client = FakeClient({"intent": "out_of_scope", "entity": "", "chain": [], "explanation": "thời tiết"})
        with self.assertRaises(nl.OutOfScope):  # auto: luật không hiểu, LLM nói ngoài phạm vi
            nl.parse("Vingroup hiện nay thế nào?", self.index, self.ontology, client)

    def test_llm_relation_with_empty_chain_is_retried(self):
        client = FakeClient({"intent": "relation", "entity": "Phạm Nhật Vượng", "chain": []},
                            {"intent": "relation", "entity": "Phạm Nhật Vượng", "chain": ["works_for"]})
        plan, _ = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ontology, client, mode="llm")
        self.assertEqual(plan.chain, ["works_for"])
        self.assertIn("chain không rỗng", client.calls[1])

    def test_llm_attribute_plan(self):
        client = FakeClient({"intent": "attribute", "entity": "Phạm Nhật Vượng", "chain": [], "attribute": "birth"})
        plan, _ = nl.parse("Phạm Nhật Vượng sinh năm nào?", self.index, self.ontology, client, mode="llm")
        self.assertEqual((plan.intent, plan.attribute, plan.chain), ("attribute", "birth", []))

    def test_llm_mode_without_client(self):
        with self.assertRaises(nl.ParseError):
            nl.parse("Ai?", self.index, self.ontology, None, mode="llm")

    def test_llm_cannot_add_relations(self):
        client = FakeClient({"entity": "Vingroup", "chain": ["DELETE"]}, {"entity": "Vingroup", "chain": ["x`"]})
        with self.assertRaisesRegex(nl.ParseError, "không hợp lệ"):
            nl.parse("?", self.index, self.ontology, client, mode="llm")


class LlmClientTest(unittest.TestCase):
    def test_parse_json_variants(self):
        self.assertEqual(llm.parse_json('{"a": 1}'), {"a": 1})
        self.assertEqual(llm.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(llm.parse_json('Kết quả: {"a": 1} xong'), {"a": 1})
        with self.assertRaises(llm.LLMError):
            llm.parse_json("không có json")

    def test_url_gets_chat_completions_suffix(self):
        self.assertEqual(llm.ChatClient("https://h/v1/", "k", "m").url, "https://h/v1/chat/completions")
        self.assertEqual(llm.ChatClient("https://h/v1/chat/completions", "k", "m").url,
                         "https://h/v1/chat/completions")

    def test_env_file_does_not_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("CLOUD_MODEL=from-file\n# chú thích\nCLOUD_API_KEY='k'\nEMPTY=\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"CLOUD_MODEL": "preset"}, clear=False):
                os.environ.pop("CLOUD_API_KEY", None)
                llm.load_env(path)
                self.assertEqual(os.environ["CLOUD_MODEL"], "preset")
                self.assertEqual(os.environ["CLOUD_API_KEY"], "k")
                self.assertNotIn("EMPTY", os.environ)


if __name__ == "__main__":
    unittest.main()


class AgeQuestionTest(unittest.TestCase):
    """"Tuổi của X", "X bao nhiêu tuổi": tuổi không lưu trong graph, tính từ năm sinh (engine._age)."""

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def test_rules_read_every_phrasing_of_age_as_the_age_attribute(self):
        for question in ("Phạm Nhật Vượng bao nhiêu tuổi?", "Tuổi của Phạm Nhật Vượng là bao nhiêu", "Phạm Nhật Vượng mấy tuổi",
                         "Phạm Nhật Vượng tuổi bao nhiêu?"):
            with self.subTest(question):
                plan = nl.rule_parse(question, self.index, self.ontology)
                self.assertEqual((plan.intent, plan.attribute), ("attribute", "age"))

    def test_birth_year_questions_still_ask_for_the_birth_year(self):
        for question in ("Phạm Nhật Vượng sinh năm nào?", "Năm sinh của Phạm Nhật Vượng"):
            with self.subTest(question):
                self.assertEqual(nl.rule_parse(question, self.index, self.ontology).attribute, "birth")

    def test_an_llm_naming_the_attribute_age_finds_the_birth_year_columns(self):
        self.assertIn("birth_year", nl.attribute_names("age"))
        self.assertEqual(nl.attribute_label("age"), "tuổi")
