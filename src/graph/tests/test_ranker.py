"""Test Hướng B (src/graph/ranker.py: sinh ứng viên đường đi, xếp hạng đa đặc trưng, định tuyến theo biên sang hướng E)
và cấu hình EMBED_BASE_URL / EMBED_MODEL tách riêng trong embed.py (cho bge-m3 qua Ollama hoặc API ngoài).
"""
import math
import os
import unittest
from pathlib import Path
from unittest import mock

from contract.validate import load_ontology
from src.graph import embed, nl, ranker, resolve, semantic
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
            {"intent": "relation", "entity": "Phạm Nhật Vượng", "chain": ["owns"], "explanation": "sở hữu"},
        )
        plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ont, client,
                                mode="rank", margin_threshold=0.99)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(plan.parser, "llm")
        self.assertEqual(plan.chain, ["owns"])
        self.assertTrue(any("NONE" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
