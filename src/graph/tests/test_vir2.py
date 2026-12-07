"""Test bộ chọn ví dụ ViR² có mở rộng đồ thị (src/graph/vir2.py) và tích hợp vào nl.py / pick.py.

Không cần Neo4j hay mạng: dùng ontology thật của realb, mockb và graph nhỏ trong bộ nhớ.
"""
import json
import re
import tempfile
import unicodedata
import unittest
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import nl, pick, query, resolve, vir2
from src.graph.tests.test_nl import FakeClient
from src.graph.tests.test_social import family, person

ROOT = Path(__file__).resolve().parents[3]
REALB = ROOT / "eval" / "graph" / "realb"
MOCKB = ROOT / "eval" / "graph" / "mockb"


class ExampleBankTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.realb = load_ontology(REALB)
        cls.mockb = load_ontology(MOCKB)

    def test_bank_ids_and_placeholders_are_valid(self):
        ids = [ex.id for ex in vir2.DEFAULT_BANK]
        self.assertEqual(len(ids), len(set(ids)), "trùng id ví dụ trong DEFAULT_BANK")
        for ex in vir2.DEFAULT_BANK:
            self.assertIn(ex.intent, ("relation", "overview", "attribute", "out_of_scope"))
            self.assertTrue(ex.semantic_group_id.startswith("bank_"))
            if ex.entity:
                self.assertIn(vir2.ENTITY_TOKEN, ex.masked_question, ex.id)

    def test_every_realb_example_passes_ontology_checks_and_renders_for_llm_and_pick(self):
        usable = vir2.filter_bank_for_ontology(vir2.DEFAULT_BANK, self.realb)
        self.assertGreaterEqual(len(usable), 35)
        pick_render = pick.example_renderer(self.realb)
        for ex in usable:
            with self.subTest(ex.id):
                if ex.intent == "relation":
                    self.assertTrue(ex.chain)
                    self.assertIsNone(nl.check_chain(list(ex.chain), self.realb, {ex.entity_type} if ex.entity_type else None))
                    node_filters = [{"step": s - 1, "attribute": "gender", "value": g} for s, g in ex.genders]
                    self.assertIsNone(query.check_node_filters(list(ex.chain), node_filters))
                llm_line = nl.render_llm_example(ex)
                self.assertIn(" -> ", llm_line)
                json.loads(llm_line.split(" -> ", 1)[1])
                pick_line = pick_render(ex)
                self.assertIn(" -> ", pick_line)
                payload = json.loads(pick_line.split(" -> ", 1)[1])
                self.assertNotIn("^", json.dumps(payload["steps"]))  # pick chỉ dùng mã bước S1, S2...

    def test_every_mockb_example_passes_ontology_checks_and_renders_for_llm_and_pick(self):
        usable = vir2.filter_bank_for_ontology(vir2.DEFAULT_BANK, self.mockb)
        self.assertGreaterEqual(len(usable), 12)
        pick_render = pick.example_renderer(self.mockb)
        for ex in usable:
            with self.subTest(ex.id):
                if ex.intent == "relation":
                    self.assertIsNone(nl.check_chain(list(ex.chain), self.mockb, {ex.entity_type} if ex.entity_type else None))
                    if ex.filters:
                        step = query.default_filter_step(list(ex.chain), ex.filters[0]["attribute"], self.mockb)
                        self.assertIsNotNone(step)
                        flt = [{**ex.filters[0], "step": step}]
                        self.assertIsNone(query.check_filters(list(ex.chain), flt, self.mockb))
                self.assertTrue(nl.render_llm_example(ex))
                self.assertTrue(pick_render(ex))

    def test_no_data_leakage_with_benchmarks(self):
        bank_groups = {ex.semantic_group_id for ex in vir2.DEFAULT_BANK}
        bank_questions = {vir2._fold(ex.question) for ex in vir2.DEFAULT_BANK}
        for path in (ROOT / "eval/graph/bench/realb/questions.yaml",
                     ROOT / "eval/graph/bench/realb/fresh_questions.yaml",
                     ROOT / "eval/graph/bench/mockb/questions.yaml"):
            if not path.exists():
                continue
            questions = yaml.safe_load(path.read_text(encoding="utf-8")) or []
            bench_groups = {q["group"] for q in questions}
            self.assertTrue(bank_groups.isdisjoint(bench_groups), f"trùng semantic_group_id với {path.name}")
            for q in questions:
                self.assertNotIn(vir2._fold(q["question"]), bank_questions, q["id"])


class SyntacticFeaturesTest(unittest.TestCase):
    def test_entity_position_distinguishes_forward_and_reverse_verbs(self):
        q_fwd = vir2.extract_features(vir2.mask_entity("Nguyễn Trãi chỉ huy ai?", (0, 11)))
        q_rev = vir2.extract_features(vir2.mask_entity("Ai chỉ huy Nguyễn Trãi?", (11, 22)))
        e_fwd = vir2.extract_features(vir2.mask_entity("B chỉ huy những ai?", (0, 1)))
        e_rev = vir2.extract_features(vir2.mask_entity("Ai chỉ huy B?", (11, 12)))

        self.assertEqual(q_fwd.entity_position, "before")
        self.assertEqual(q_rev.entity_position, "after")
        self.assertGreater(vir2.syntactic_similarity(q_fwd, e_fwd), vir2.syntactic_similarity(q_fwd, e_rev))
        self.assertGreater(vir2.syntactic_similarity(q_rev, e_rev), vir2.syntactic_similarity(q_rev, e_fwd))

    def test_passive_and_copula_before_role_are_detected(self):
        passive = vir2.extract_features(vir2.mask_entity("Nguyễn Trãi được ai kế nhiệm?", (0, 11)))
        self.assertTrue(passive.has_passive)
        copula = vir2.extract_features(vir2.mask_entity("Lê Tư Tề là con trai của ai?", (0, 8)))
        self.assertTrue(copula.has_copula_before_rel)
        self.assertTrue(copula.has_gender_m)

    def test_two_hop_and_unaccented_cues(self):
        grand = vir2.extract_features(vir2.mask_entity("Ông nội của Lê Tư Tề là ai?", (12, 20)))
        self.assertEqual(grand.estimated_hops, 2)
        self.assertTrue(grand.has_gender_m)
        self.assertTrue(grand.accented)

        unacc = vir2.extract_features(vir2.mask_entity("thay day cua le loi la ai", (13, 19)))
        self.assertFalse(unacc.accented)
        self.assertIn("mentor_of", unacc.candidate_relations)

    def test_negation_and_former_preserved(self):
        neg = vir2.extract_features(vir2.mask_entity("Ai không phải là con của Lê Lợi?", (25, 31)))
        self.assertTrue(neg.has_negation)
        former = vir2.extract_features(vir2.mask_entity("Ai là cựu chủ tịch của Vingroup?", (23, 31)))
        self.assertTrue(former.has_former)


class ViR2SelectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.realb = load_ontology(REALB)
        cls.mockb = load_ontology(MOCKB)
        cls.selector = vir2.DEFAULT_SELECTOR

    def test_fixed_mode_returns_no_dynamic_examples(self):
        cfg = vir2.ViR2Config(mode="fixed")
        self.assertEqual(self.selector.select("Nguyễn Trãi chỉ huy ai?", self.realb, (0, 11), config=cfg), [])

    def test_semantic_mode_recovers_synonyms_without_exact_word_overlap(self):
        cfg = vir2.ViR2Config(mode="semantic", k=3)
        # "sư phụ" không có trong câu chữ ví dụ "Ai dạy B?" / "thay day cua B" nhưng chung khái niệm mentor_up
        chosen = self.selector.select("Sư phụ của Lê Lợi là ai?", self.realb, (11, 17), config=cfg)
        self.assertTrue(any("mentor_of" in ex.relations for ex in chosen), [ex.id for ex in chosen])
        # "song thân" -> parent_of
        chosen_par = self.selector.select("Song thân của Lê Lợi là ai?", self.realb, (14, 20), config=cfg)
        self.assertTrue(any("parent_of" in ex.relations for ex in chosen_par), [ex.id for ex in chosen_par])

    def test_vir2_ranks_matching_direction_first_and_graph_vir2_adds_contrastive_reverse(self):
        cfg = vir2.ViR2Config(mode="graph_vir2", k=4)
        fwd = self.selector.select("Nguyễn Trãi chỉ huy ai?", self.realb, (0, 11), {"Person"}, config=cfg)
        self.assertEqual(fwd[0].chain, ("superior_of",))
        self.assertTrue(any(ex.chain == ("^superior_of",) for ex in fwd), [ex.chain for ex in fwd])

        rev = self.selector.select("Ai chỉ huy Nguyễn Trãi?", self.realb, (11, 22), {"Person"}, config=cfg)
        self.assertEqual(rev[0].chain, ("^superior_of",))
        self.assertTrue(any(ex.chain == ("superior_of",) for ex in rev), [ex.chain for ex in rev])

    def test_graph_vir2_matches_gender_and_neutral_parents_separately(self):
        cfg = vir2.ViR2Config(mode="graph_vir2", k=4)
        neutral = self.selector.select("Cha mẹ của Lê Lợi là ai?", self.realb, (11, 17), {"Person"}, config=cfg)
        self.assertEqual(neutral[0].chain, ("^parent_of",))
        self.assertEqual(neutral[0].genders, ())

        mother = self.selector.select("Mẹ của Lê Lợi là ai?", self.realb, (7, 13), {"Person"}, config=cfg)
        self.assertEqual(mother[0].chain, ("^parent_of",))
        self.assertEqual(mother[0].genders, ((1, "nữ"),))

    def test_graph_vir2_pulls_confusable_contrast_and_respects_ontology(self):
        cfg = vir2.ViR2Config(mode="graph_vir2", k=4)
        wife = self.selector.select("Vợ của Lê Lợi là ai?", self.realb, (7, 13), {"Person"}, config=cfg)
        self.assertEqual(wife[0].chain, ("spouse_of",))
        self.assertTrue(any(ex.chain == ("partner_of",) for ex in wife), [ex.id for ex in wife])
        # Không bao giờ kéo ví dụ của mockb vào realb
        for ex in wife:
            for r in ex.relations:
                self.assertIn(r, self.realb.relations)

    def test_graph_vir2_retrieves_out_of_scope_example_when_relation_absent_from_ontology(self):
        cfg = vir2.ViR2Config(mode="graph_vir2", k=4)
        # realb không có studied_at: câu "học ở trường nào" phải kéo ví dụ out_of_scope về studied_at
        chosen = self.selector.select("Lê Lợi học ở trường nào?", self.realb, (0, 6), {"Person"}, config=cfg)
        self.assertTrue(any(ex.intent == "out_of_scope" for ex in chosen), [ex.id for ex in chosen])

    def test_graph_vir2_supports_mockb_filters_and_multihop(self):
        cfg = vir2.ViR2Config(mode="graph_vir2", k=4)
        chair = self.selector.select(
            "Ai là chủ tịch của Vingroup?", self.mockb, (19, 27), {"Company"}, has_edge_filter_cue=True, config=cfg)
        self.assertEqual(chair[0].chain, ("^works_for",))
        self.assertTrue(chair[0].filters)

        three = self.selector.select(
            "Các đồng đội của Quang Hải còn thi đấu cho đội nào khác?", self.mockb, (17, 26), {"Person"}, config=cfg)
        self.assertTrue(any(ex.hop_count == 3 for ex in three), [ex.id for ex in three])

    def test_beam_diversity_avoids_selecting_duplicate_chains(self):
        cfg = vir2.ViR2Config(mode="vir2", k=4, diversity_weight=0.35)
        chosen = self.selector.select("Nguyễn Trãi chỉ huy ai?", self.realb, (0, 11), config=cfg)
        signatures = [(ex.intent, ex.chain, ex.genders) for ex in chosen]
        self.assertGreater(len(set(signatures)), 1)

    def test_custom_embed_fn_plugin_works(self):
        def toy_embed(texts):
            return [[1.0 if "hoc tro" in vir2._fold(t) else 0.0, 1.0 if "chi huy" in vir2._fold(t) else 0.0] for t in texts]

        sel = vir2.ViR2Selector(embed_fn=toy_embed)
        chosen = sel.select("hoc tro cua Le Loi", self.realb, (12, 18), config=vir2.ViR2Config(mode="semantic", k=2))
        self.assertTrue(any("mentor_of" in ex.relations for ex in chosen))

    def test_invalid_selector_mode_raises(self):
        with self.assertRaises(ValueError):
            vir2.ViR2Config(mode="bogus")


class IntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.realb = load_ontology(REALB)

    def test_entity_hint_avoids_relation_words_and_question_tails(self):
        graph = family()
        graph["nodes"] += [person("lesi", "Lê Sĩ", "nam"), person("sila", "Sĩ Là", "nam")]
        index = resolve.NameIndex(graph)

        # "Đồng" là tên một người nhưng nằm trong cụm quan hệ "Đồng đội": entity_hint phải trả "Xrê"
        hit1 = nl.entity_hint("Đồng đội của Xrê là ai?", index, self.realb)
        self.assertIsNotNone(hit1)
        self.assertEqual(hit1[2], "Xrê")

        # "Sĩ Là" chồng lên đuôi câu hỏi "la nhung ai": cả entity_hint lẫn rule_parse phải chọn "le si"
        hit2 = nl.entity_hint("ho hang cua le si la nhung ai", index, self.realb)
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2[2], "le si")
        plan = nl.rule_parse("ho hang cua le si la nhung ai", index, self.realb)
        self.assertEqual((plan.entity, plan.chain), ("le si", ["relative_of"]))

    def test_llm_and_pick_respect_selector_switch(self):
        index = resolve.NameIndex(family())

        client_fixed = FakeClient({"intent": "relation", "entity": "Nguyễn Trãi", "entity_type": "Person",
                                   "chain": ["superior_of"], "explanation": "x"})
        nl.llm_parse("Nguyễn Trãi chỉ huy ai?", client_fixed, self.realb, index, selector="fixed")
        self.assertNotIn("Ví dụ gần với câu này", client_fixed.calls[0])

        client_vir2 = FakeClient({"intent": "relation", "entity": "Nguyễn Trãi", "entity_type": "Person",
                                  "chain": ["superior_of"], "explanation": "x"})
        nl.llm_parse("Nguyễn Trãi chỉ huy ai?", client_vir2, self.realb, index, selector="graph_vir2")
        self.assertIn("Ví dụ gần với câu này", client_vir2.calls[0])
        self.assertIn("superior_of", client_vir2.calls[0])

        sid = next(v["id"] for v in pick.vocabulary(self.realb) if v["step"] == "superior_of")
        client_pick = FakeClient({"intent": "relation", "entity": "Nguyễn Trãi", "entity_type": "Person",
                                  "reading": "cấp dưới", "steps": [sid], "answer_type": "Person", "explanation": "x"})
        plan = pick.pick_parse("Nguyễn Trãi chỉ huy ai?", client_pick, self.realb, index, selector="graph_vir2")
        self.assertEqual(plan.chain, ["superior_of"])
        self.assertIn("Ví dụ gần với câu này", client_pick.calls[0])
        self.assertIn(f'"{sid}"', client_pick.calls[0])



class UpgradedSelectorTest(unittest.TestCase):
    """Kho ví dụ mở rộng, đặc trưng từ loại, phủ định, embedding giả lập và không rò rỉ bộ benchmark."""

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(Path(__file__).resolve().parents[3] / "ontology")

    def test_bank_covers_every_relation_of_the_ontology(self):
        covered = {r for ex in vir2.DEFAULT_BANK for r in ex.relations}
        self.assertEqual(sorted(set(self.ontology.relations) - covered), [])

    def test_no_bank_question_appears_in_any_benchmark(self):
        def key(text, names):
            low = resolve.fold(unicodedata.normalize("NFC", text).lower())
            for name in sorted(names, key=len, reverse=True):
                low = low.replace(resolve.fold(name.lower()), "§")
            return " ".join(re.findall(r"[\w§]+", low))

        bench = Path(__file__).resolve().parents[3] / "eval" / "graph" / "bench"
        seen, files = set(), 0
        for path in bench.rglob("*.yaml"):
            rows = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(rows, list):
                continue
            files += 1
            # câu `excluded` không bao giờ được chấm (nlbench bỏ qua), nên trùng với chúng không phải rò rỉ
            seen |= {key(q["question"], q.get("start_names") or []) for q in rows
                     if isinstance(q, dict) and "question" in q and not q.get("excluded")}
        bank = {key(ex.question, [ex.entity] if ex.entity else []): ex.id for ex in vir2.DEFAULT_BANK
                if ex.id.startswith(("mt_", "id_", "ng_", "nm_", "oos_"))}
        self.assertGreater(files, 5)
        # "<vai> của B là ai" là khung câu chung của tiếng Việt; chỉ cấm trùng nguyên câu sau khi che tên
        self.assertEqual({k: v for k, v in bank.items() if k in seen}, {})

    def test_negated_examples_only_lead_for_negated_questions(self):
        def top(question):
            return vir2.DEFAULT_SELECTOR.score_candidates(question, self.ontology, config=vir2.ViR2Config(mode="semantic"))[0]

        self.assertEqual(top("Bạn đời chưa cưới của Lê Lợi là ai?")["example"].id, "ng_unmarried")
        self.assertFalse(top("Ai hợp tác với Lê Lợi?")["features"].has_negation)

    def test_pos_sequence_distinguishes_word_order(self):
        a = vir2.extract_features("[ENTITY] chỉ huy những ai")
        b = vir2.extract_features("Ai chỉ huy [ENTITY]")
        self.assertEqual(a.pos_seq[0], "ENT")
        self.assertEqual(b.pos_seq[-1], "ENT")
        self.assertGreater(vir2.syntactic_similarity(a, vir2.extract_features("[ENTITY] dạy những ai")),
                           vir2.syntactic_similarity(a, b))

    def test_embedding_is_used_for_the_bank_once_and_failure_falls_back(self):
        calls = []

        def fake(texts):
            calls.append(len(texts))
            return [[1.0, 0.0] for _ in texts]

        selector = vir2.ViR2Selector(embed_fn=fake)
        for question in ("Vợ của [ENTITY] là ai", "Ai dạy [ENTITY]"):
            self.assertTrue(selector.select(question, self.ontology))
        self.assertEqual([c for c in calls if c > 1], [calls[0]])   # kho ví dụ chỉ nhúng một lần
        self.assertTrue(vir2.ViR2Selector(embed_fn=lambda texts: None).select("Vợ của X là ai", self.ontology))

    def test_bad_example_file_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "e.yaml"
            path.write_text("- {id: x, question: 'B là ai?', chain: [uncle_of], explanation: y}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "quan hệ lạ"):
                vir2.load_bank(path)


if __name__ == "__main__":
    unittest.main()
