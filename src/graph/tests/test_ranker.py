"""Test Hướng B (src/graph/ranker.py: sinh ứng viên đường đi, xếp hạng đa đặc trưng, định tuyến theo biên sang hướng E)
và cấu hình EMBED_BASE_URL / EMBED_MODEL tách riêng trong embed.py (cho bge-m3 qua Ollama hoặc API ngoài).
"""
import math
import os
import unittest
from pathlib import Path
from unittest import mock

from contract.validate import load_ontology
from src.graph import embed, nl, pick, ranker, resolve, semantic
from src.graph.tests.test_nl import FakeClient, silver_graph

ROOT = Path(__file__).resolve().parents[3]
SILVER = ROOT / "eval" / "graph" / "silver"
PROD_ONT = ROOT / "ontology"


class EmbedConfigTest(unittest.TestCase):
    def test_ollama_local_bge_m3_without_api_key(self):
        env = {
            "CLOUD_BASE_URL": "https://api.openai.com/v1",
            "CLOUD_API_KEY": "sk-test",
            "CLOUD_MODEL": "gpt-4o-mini",
            "EMBED_BASE_URL": "http://localhost:11434/v1",
            "EMBED_MODEL": "bge-m3",
        }
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("src.graph.llm.load_env"):
            emb = embed.Embedder.from_env(cache_path=None)
            self.assertIsNotNone(emb)
            self.assertEqual(emb.url, "http://localhost:11434/v1/embeddings")
            self.assertEqual(emb.model, "bge-m3")
            self.assertEqual(emb.api_key, "")

    def test_cloud_fallback_still_works(self):
        env = {
            "CLOUD_BASE_URL": "https://api.openai.com/v1",
            "CLOUD_API_KEY": "sk-test",
            "CLOUD_EMBED_MODEL": "text-embedding-3-small",
        }
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("src.graph.llm.load_env"):
            emb = embed.Embedder.from_env(cache_path=None)
            self.assertIsNotNone(emb)
            self.assertEqual(emb.url, "https://api.openai.com/v1/embeddings")
            self.assertEqual(emb.model, "text-embedding-3-small")
            self.assertEqual(emb.api_key, "sk-test")


class RankerScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = load_ontology(PROD_ONT)
        cls.ont = semantic.grounded(
            raw,
            {"born_in": 100, "lives_in": 50, "located_in": 50, "works_for": 80, "member_of": 50, "owns": 20,
             "spouse_of": 40, "superior_of": 30, "mentor_of": 20, "successor_of": 15,
             "collaborates_with": 40, "same_group_as": 20, "portrays": 15, "performs_work_of": 15},
            {"Person": 1000, "Organization": 500, "Location": 500},
        )

    def test_infer_answer_types_distinguishes_org_loc_person(self):
        self.assertIn("Location", ranker.infer_answer_types("Trụ sở của Tập đoàn X tọa lạc ở địa phương nào?", (11, 21)))
        self.assertIn("Organization", ranker.infer_answer_types("Ông X làm việc ở đâu?", (4, 5)))
        self.assertIn("Organization", ranker.infer_answer_types("Đơn vị mà X đang công tác là tổ chức nào?", (10, 11)))
        self.assertIn("Person", ranker.infer_answer_types("Ai là cấp trên của X?", (19, 20)))

    def test_direction_pair_distinguishes_forward_and_reverse(self):
        q_fwd = "Những thuộc cấp của Trần Bình là ai?"
        r_fwd = ranker.rank_candidates(q_fwd, self.ont, start_types={"Person"}, span=(20, 29))
        self.assertEqual(r_fwd.best.chain, ("superior_of",))

        q_rev = "Ai là cấp trên của Trần Bình?"
        r_rev = ranker.rank_candidates(q_rev, self.ont, start_types={"Person"}, span=(19, 28))
        self.assertEqual(r_rev.best.chain, ("^superior_of",))

    def test_graph_evidence_disambiguates_coworker_readings(self):
        q = "Đồng nghiệp của Trần Bình là ai?"
        span = (16, 25)

        class CollabOnlyStore:
            def read(self, cypher, params=None):
                if "collaborates_with" in cypher:
                    return [{"node_id": "p1"}]
                return []

        class WorksOnlyStore:
            def read(self, cypher, params=None):
                if "works_for" in cypher:
                    return [{"node_id": "p1"}]
                return []

        r_collab = ranker.rank_candidates(q, self.ont, start_types={"Person"}, span=span,
                                          store=CollabOnlyStore(), node_id="p1")
        self.assertEqual(r_collab.best.chain, ("collaborates_with",))
        self.assertTrue(r_collab.best.has_edge)

        r_works = ranker.rank_candidates(q, self.ont, start_types={"Person"}, span=span,
                                         store=WorksOnlyStore(), node_id="p1")
        self.assertEqual(r_works.best.chain, ("works_for", "^works_for"))
        self.assertTrue(r_works.best.has_edge)

    def test_negated_relation_excluded_from_candidates(self):
        q = "Ai không hợp tác với Trần Bình?"
        cands, _, _ = ranker.generate_candidates(q, self.ont, start_types={"Person"}, span=(21, 30))
        self.assertTrue(all("collaborates_with" not in c.chain for c in cands))


class RankerRoutingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def test_high_margin_auto_accepts_without_llm_call(self):
        class NeverCallClient:
            def __init__(self):
                self.calls = 0

            def complete_json(self, system, user):
                self.calls += 1
                raise AssertionError("không được gọi LLM khi biên đủ cao")

        client = NeverCallClient()
        plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client, mode="rank")
        self.assertEqual(client.calls, 0)
        self.assertEqual(plan.parser, "ranker")
        self.assertEqual(plan.chain, ["works_for"])
        self.assertEqual(errors, [])

    def test_low_margin_routes_to_direction_e_choose_plan(self):
        class ChoiceClient:
            def __init__(self):
                self.calls = []

            def complete_json_meta(self, system, user, top_logprobs=5):
                self.calls.append(user)
                return {"choice": "P1", "reason": "chọn P1"}, [
                    {"token": "choice", "logprob": 0.0, "top": []},
                    {"token": '": "', "logprob": 0.0, "top": []},
                    {"token": "P1", "logprob": math.log(0.75), "top": [("P1", math.log(0.75)), ("P2", math.log(0.25))]},
                ]

        client = ChoiceClient()
        # Đặt margin_threshold=0.99 để ép câu đi qua nhánh hướng E (choose_plan)
        plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client,
                                mode="rank", margin_threshold=0.99)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(plan.parser, "ranker_e")
        self.assertEqual(plan.chain, ["works_for"])
        self.assertTrue(any("chuyển hướng E" in e for e in errors))

    def test_direction_e_none_falls_back_to_full_llm(self):
        client = FakeClient(
            {"choice": "NONE", "reason": "không khớp"},
            {"choice": "NONE", "reason": "menu đầy đủ cũng không khớp"},
            {"intent": "relation", "entity": "Phạm Nhật Vượng", "chain": ["owns"], "explanation": "sở hữu"},
        )
        plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client,
                                mode="rank", margin_threshold=0.99)
        self.assertEqual(len(client.calls), 3)
        self.assertEqual(plan.parser, "llm")
        self.assertEqual(plan.chain, ["owns"])
        self.assertTrue(any("NONE" in e for e in errors))

    def test_direction_e_none_retries_with_every_typed_step(self):
        """Top-K thiếu đáp án: LLM được chọn lại trên mọi bước hợp kiểu của ontology trước khi lùi về LLM đầy đủ."""
        client = FakeClient({"choice": "NONE", "reason": "không khớp"}, {"choice": "P1", "reason": "x"})
        plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client,
                                mode="rank", margin_threshold=0.99)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(plan.parser, "ranker_e")
        menu = client.calls[1]
        for step in pick.vocabulary(self.ont):
            if "Person" in step["src"]:
                self.assertIn(step["label"], menu)

    def test_menu_spells_out_subject_and_object(self):
        verb = nl.RELATION_LABELS["works_for"][0]
        forward = pick.describe_candidate({"chain": ["works_for"], "entity": "X"}, self.ont)
        backward = pick.describe_candidate({"chain": ["^works_for"], "entity": "X"}, self.ont)
        self.assertIn(f'"X" {verb} [đáp án]', forward)
        self.assertIn(f'[đáp án] {verb} "X"', backward)
        self.assertNotIn('thực thể "X"', forward)  # tên đã nằm trong câu chuẩn

    def test_direction_e_out_of_scope_skips_full_menu(self):
        """LLM báo OUT_OF_SCOPE ở lượt top-K thì bỏ qua full_menu (2 lượt gọi thay vì 3)."""
        client = FakeClient(
            {"restate": "thời tiết [đáp án]", "choice": "OUT_OF_SCOPE", "reason": "ngoài phạm vi"},
            {"intent": "out_of_scope", "entity": "", "chain": [], "explanation": "ngoài phạm vi"},
        )
        with self.assertRaises(nl.OutOfScope):
            nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client,
                     mode="rank", margin_threshold=0.99)
        self.assertEqual(len(client.calls), 2)

    def test_choice_probs_ignores_choice_in_restate_and_handles_two_digit_ids(self):
        """_choice_probs không bị chữ 'choice' trong restate đánh lừa và đọc đúng mã 2 chữ số P12 khi tách token."""
        valid = [f"P{i}" for i in range(1, 15)] + ["NONE", "OUT_OF_SCOPE"]
        tokens = [
            {"token": '{"restate": "', "logprob": 0.0, "top": []},
            {"token": "best choice", "logprob": 0.0, "top": []},
            {"token": '", "', "logprob": 0.0, "top": []},
            {"token": "choice", "logprob": 0.0, "top": []},
            {"token": '": "', "logprob": 0.0, "top": []},
            {"token": "P", "logprob": 0.0, "top": []},
            {"token": "1", "logprob": 0.0, "top": []},
            {"token": "2", "logprob": -0.1, "top": [("2", -0.1), ("3", -2.5)]},
        ]
        probs = pick._choice_probs(tokens, valid)
        self.assertIsNotNone(probs)
        self.assertIn("P12", probs)
        self.assertIn("P13", probs)
        self.assertGreater(probs["P12"], 0.9)
        self.assertNotIn("P1", probs)


class RankKeepsRuleMeaningTest(unittest.TestCase):
    """rank không được làm rơi phần luật đã đọc được: bộ lọc, thuộc tính, ý định, số bước."""

    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def rank(self, question):
        return nl.parse(question, self.index, self.ont, None, mode="rank")[0]

    def test_filtered_path_has_one_candidate_and_no_unfiltered_fallback(self):
        question = "Ai là tổng giám đốc Vinschool?"
        plan = self.rank(question)
        self.assertEqual([f["value"] for f in plan.filters], ["tổng giám đốc"])
        self.assertEqual(plan.alternatives, [])  # không lùi về "mọi người làm ở đó"
        self.assertEqual([c.chain for c in plan.ranked].count(("^works_for",)), 1)
        self.assertGreater(plan.ranked[0].prob - plan.ranked[1].prob, 0.45)

    def test_shown_attribute_survives_ranking(self):
        self.assertEqual(self.rank("Tuổi của tổng giám đốc Vinschool?").attribute, "age")

    def test_unsure_attribute_question_is_not_turned_into_a_relation(self):
        rule_plan = nl.Plan("Vinschool", [], "rules", intent="attribute", attribute="birth_year",
                            risks=["gõ không dấu với âm tiết nhiều nghĩa: nam"])
        with mock.patch.object(nl, "rule_parse", return_value=rule_plan):
            plan = self.rank("vinschool sinh nam nao")
        self.assertEqual((plan.intent, plan.attribute, plan.chain), ("attribute", "birth_year", []))
        self.assertTrue(plan.notes)

    def test_same_relation_other_direction_keeps_the_node_filter(self):
        gender = [{"step": 0, "attribute": "gender", "value": "nam"}]
        rule_plan = nl.Plan("X", ["^parent_of"], "rules", node_filters=gender)
        ont = load_ontology(PROD_ONT)
        candidates, _, _ = ranker.generate_candidates("Cha của X là ai?", ont, {"Person"}, (8, 9), rule_plan)
        by_chain = {}
        for c in candidates:
            by_chain.setdefault(c.chain, []).append(list(c.node_filters))
        self.assertEqual(by_chain[("^parent_of",)], [gender])
        self.assertEqual(by_chain[("parent_of",)], [gender])

    def test_ranker_may_not_drop_a_step_the_rules_read(self):
        entity = "Vinschool"
        rule_plan = nl.Plan(entity, ["subsidiary_of", "^works_for"], "rules", candidates=self.index.find(entity))
        shorter = ranker.RankResult((ranker.CandidatePlan(("subsidiary_of",), "x", "schema_1hop", prob=0.9),), 0.9, 0.9, 0.0,
                                    None, frozenset())
        with mock.patch.object(nl, "rule_parse", return_value=rule_plan), \
                mock.patch.object(ranker, "rank_candidates", return_value=shorter):
            plan = self.rank("Ai làm ở nơi mà Vinschool trực thuộc?")
        self.assertEqual((plan.parser, plan.chain), ("rules", ["subsidiary_of", "^works_for"]))

    def test_low_margin_offline_abstains_instead_of_guessing_top1(self):
        with self.assertRaises(nl.ParseError):
            self.rank("Vinschool nằm ở tỉnh nào?")

    def test_org_direction_signal_ranks_subsidiary_of_above_reverse_part_of(self):
        question = "Vinschool thuộc tập đoàn nào?"
        rp = nl.rule_parse(question, self.index, self.ont)
        ranked = ranker.rank_candidates(question, self.ont, {"Company"}, (0, 9), rp)
        self.assertEqual(ranked.best.chain, ("subsidiary_of",))
        self.assertGreater(ranked.best.features["grammar_dir"], 0.0)
        rev = next(c for c in ranked.candidates if c.chain == ("^subsidiary_of",))
        self.assertLess(rev.features["grammar_dir"], 0.0)

    def test_rule_notes_preserved_in_rank_mode(self):
        entity = "Vinschool"
        rule_plan = nl.Plan(entity, ["^works_for"], "rules", candidates=self.index.find(entity),
                            notes=['không có tên nào khớp đúng; tìm theo từng từ "Vinschool"'])
        with mock.patch.object(nl, "rule_parse", return_value=rule_plan):
            plan = self.rank("Ai làm việc tại Vinschool?")
        self.assertIn('không có tên nào khớp đúng; tìm theo từng từ "Vinschool"', plan.notes)

    def test_describe_candidate_shows_filters_gender_and_intent(self):
        from src.graph import pick
        role_cand = {"chain": ["^works_for"], "label": "người làm việc ở đó",
                     "filters": [{"step": 0, "attribute": "role", "value": "tổng giám đốc"}]}
        self.assertIn('chức vụ: "tổng giám đốc"', pick.describe_candidate(role_cand, self.ont))
        gender_cand = {"chain": ["sibling_of"], "label": "anh chị em ruột",
                       "node_filters": [{"step": 0, "attribute": "gender", "value": "nam"}]}
        self.assertIn("giới tính: nam", pick.describe_candidate(gender_cand, self.ont))
        overview_cand = {"chain": [], "intent": "overview"}
        self.assertIn("tổng quan", pick.describe_candidate(overview_cand, self.ont))

    def test_finalize_rescues_gender_and_strips_unfiltered_alts(self):
        ont = load_ontology(PROD_ONT)
        idx = resolve.NameIndex({"nodes": [
            {"node_id": "p1", "name": "Trần Bình", "node_type": "Person", "aliases": [], "attributes": {"gender": "nam"}},
        ], "relationships": []})
        plan = nl.Plan("Trần Bình", ["sibling_of"], "ranker_e",
                       alternatives=[["sibling_of"], ["relative_of"]])
        final = ranker._finalize_plan("Anh trai của Trần Bình là ai?", plan, idx, ont, span=(13, 22))
        self.assertEqual(final.node_filters, [{"step": 0, "attribute": "gender", "value": "nam"}])
        self.assertEqual(final.alternatives, [])


class IntentRankingAndRetrievalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = load_ontology(PROD_ONT)
        cls.ont = semantic.grounded(
            raw,
            {"located_in": 50, "works_for": 80, "born_in": 40, "lives_in": 40, "member_of": 30, "owns": 20},
            {"Person": 100, "Organization": 100, "Location": 100},
        )
        cls.index = resolve.NameIndex({"nodes": [
            {"node_id": "o1", "name": "Trường ĐH Bách khoa Hà Nội", "node_type": "Organization", "aliases": []},
            {"node_id": "o2", "name": "Trường Trung học phổ thông Trần Hưng Đạo", "node_type": "Organization", "aliases": []},
            {"node_id": "o3", "name": "Vingroup", "node_type": "Organization", "aliases": []},
            {"node_id": "p1", "name": "Phạm Nhật Vượng", "node_type": "Person", "aliases": []},
        ], "relationships": []})

    def test_location_and_address_questions_are_not_guessed_without_llm(self):
        # Không còn luật riêng hạ điểm overview / contact: located_in, overview và contact sát điểm nhau, không LLM thì từ
        # chối chứ không đoán.
        for question in ("Trường ĐH Bách khoa Hà Nội ở đâu?", "Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì?"):
            with self.subTest(question), self.assertRaisesRegex(nl.ParseError, "không đủ chắc"):
                nl.parse(question, self.index, self.ont, None, mode="rank")

    def test_true_overview_and_attribute_questions_stay_intent(self):
        p_ov, _ = nl.parse("Vingroup là ai?", self.index, self.ont, None, mode="rank")
        self.assertEqual((p_ov.intent, p_ov.chain), ("overview", []))

        p_phone, _ = nl.parse("Số điện thoại của Vingroup là gì?", self.index, self.ont, None, mode="rank")
        self.assertEqual((p_phone.intent, p_phone.attribute, p_phone.chain), ("attribute", "contact", []))

        p_birth, _ = nl.parse("Phạm Nhật Vượng sinh năm nào?", self.index, self.ont, None, mode="rank")
        self.assertEqual((p_birth.intent, p_birth.attribute, p_birth.chain), ("attribute", "birth", []))

    def test_retrieval_does_not_leak_start_types_and_scores_plan_and_intents(self):
        from src.graph import retrieval
        q_rel = {"question": "Trần Bình làm việc ở đâu?", "start_names": ["Trần Bình"], "chain": ["works_for"]}
        # Không truyền nodes_path và không có head noun -> không được suy start_types từ q["chain"]
        self.assertIsNone(retrieval._start_types_for(q_rel, q_rel["question"], (0, 9), None))

        # Chấm đủ plan@1 (câu có node_filters khi không bật use_rules -> path@1=1 nhưng plan@1=0)
        q_gender = {"question": "Vợ của Phạm Nhật Vượng là ai?", "start_names": ["Phạm Nhật Vượng"],
                    "chain": ["spouse_of"], "node_filters": [{"step": 0, "attribute": "gender", "value": "nữ"}]}
        q_ov = {"question": "Vingroup là ai?", "start_names": ["Vingroup"], "kind": "overview", "chain": []}
        q_attr = {"question": "Phạm Nhật Vượng sinh năm nào?", "start_names": ["Phạm Nhật Vượng"],
                  "kind": "attribute", "attribute": "birth_year", "chain": []}
        ont = load_ontology(PROD_ONT)
        rep_no_rules = retrieval.evaluate([q_gender, q_ov, q_attr], ont, modes=("fixed",), use_rules=False)
        self.assertEqual(rep_no_rules["ranker"]["path@1"], 1.0)
        self.assertEqual(rep_no_rules["ranker"]["plan@1"], 0.0)
        self.assertEqual(rep_no_rules["intents"]["n"], 2)
        self.assertEqual(rep_no_rules["intents"]["intent@1"], 1.0)

        rep_with_rules = retrieval.evaluate([q_gender, q_ov, q_attr], ont, modes=("fixed",), use_rules=True)
        self.assertEqual(rep_with_rules["ranker"]["plan@1"], 1.0)
        self.assertEqual(rep_with_rules["intents"]["intent@1"], 1.0)


class AccentedEntityAndDirectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = load_ontology(PROD_ONT)
        cls.ont = semantic.grounded(
            raw,
            {"works_for": 80, "owns": 20, "superior_of": 30, "portrays": 20, "performs_work_of": 20,
             "same_group_as": 20, "mentor_of": 20},
            {"Person": 100, "Organization": 100},
        )
        cls.index = resolve.NameIndex({"nodes": [
            {"node_id": "p_tl", "name": "Tùng Lâm", "node_type": "Person", "aliases": []},
            {"node_id": "o_fpt", "name": "FPT", "node_type": "Organization", "aliases": []},
            {"node_id": "o_vh", "name": "Công ty Cổ phần Vĩnh Hoàn", "node_type": "Organization", "aliases": []},
            {"node_id": "p_long", "name": "Hà Phạm Thăng Long", "node_type": "Person", "aliases": []},
            {"node_id": "p_khue", "name": "Khuê", "node_type": "Person", "aliases": []},
            {"node_id": "p_hoan", "name": "Vũ Hoán", "node_type": "Person", "aliases": []},
        ], "relationships": []})

    def test_accented_lowercase_phrase_not_folded_into_person_name(self):
        # "từng làm" có dấu và viết thường: không được bỏ dấu thành "Tùng Lâm" đè lên "FPT"
        for q in ("Ai từng làm ở FPT?", "Ai từng làm việc ở FPT?", "Từng làm ở FPT gồm những ai?", "ai tung lam o fpt"):
            rp = nl.rule_parse(q, self.index, self.ont)
            self.assertEqual((rp.entity.upper(), rp.chain), ("FPT", ["^works_for"]), msg=q)
            plan, _ = nl.parse(q, self.index, self.ont, None, mode="rank")
            self.assertEqual((plan.entity.upper(), plan.chain), ("FPT", ["^works_for"]), msg=q)

    def test_vietnamese_direction_and_role_disambiguation(self):
        cases = [
            ("Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì?", ["portrays"]),
            ("Diễn viên nào đã đóng vai Khuê?", ["^portrays"]),
            ("Ai là người sở hữu tổ chức Công ty Cổ phần Vĩnh Hoàn?", ["^owns"]),
            ("Vũ Hoán phục vụ dưới ai?", ["^superior_of"]),
            ("Ai phục vụ dưới Vũ Hoán?", ["superior_of"]),
        ]
        for q, expected in cases:
            plan, _ = nl.parse(q, self.index, self.ont, None, mode="rank")
            self.assertEqual(plan.chain, expected, msg=q)

    def test_direction_e_system_prompt_has_contrastive_direction_examples(self):
        from src.graph import pick
        self.assertIn("người đóng vai đó", pick.CHOICE_SYSTEM)
        self.assertIn("phục vụ dưới", pick.CHOICE_SYSTEM)
        self.assertIn("chủ sở hữu", pick.CHOICE_SYSTEM)


if __name__ == "__main__":
    unittest.main()
