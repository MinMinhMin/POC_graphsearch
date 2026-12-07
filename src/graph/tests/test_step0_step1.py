"""Test Bước 0 (tập dev_free, kiểm định McNemar, đo thiên lệch đáp án rỗng) và Bước 1 (hướng E: bước ghép C1..,
alt_steps/alt_chains, logprobs không lệch trên choose_plan, và kiểm chứng cạnh trên đồ thị).
"""
import io
import json
import math
import unittest
import urllib.error
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import engine, latency, llm, nl, nlbench, pick, resolve, semantic, vir2
from src.graph.tests.test_nl import FakeClient, silver_graph

ROOT = Path(__file__).resolve().parents[3]
SILVER = ROOT / "eval" / "graph" / "silver"
MOCKB = ROOT / "eval" / "graph" / "mockb"
PROD_ONT = ROOT / "ontology"
DEV_FREE = ROOT / "eval" / "graph" / "bench" / "dev_free" / "questions.yaml"
MULTITYPE = ROOT / "eval" / "graph" / "bench" / "multitype" / "questions.yaml"


class Step0StatsAndDatasetTest(unittest.TestCase):
    def test_mcnemar_exact_values(self):
        a = [{"id": f"Q{i}", "passed": True} for i in range(10)]
        b = [{"id": f"Q{i}", "passed": True} for i in range(10)]
        same = nlbench.mcnemar(a, b)
        self.assertEqual((same["a_only"], same["b_only"], same["p_value"], same["significant"]), (0, 0, 1.0, False))

        # 10 câu A thắng, 0 câu B thắng -> p = 2 / 2^10 = 0.00195 -> 0.002 (có ý nghĩa)
        b_fail = [{"id": f"Q{i}", "passed": False} for i in range(10)]
        sig = nlbench.mcnemar(a, b_fail)
        self.assertEqual((sig["a_only"], sig["b_only"], sig["significant"]), (10, 0, True))
        self.assertAlmostEqual(sig["p_value"], round(2 / 1024, 4))

        # 4 câu hơn (87 vs 83 trong báo cáo) -> p = 2 / 16 = 0.125 (chưa đủ khác biệt)
        a4 = [{"id": f"Q{i}", "passed": True} for i in range(10)]
        b4 = [{"id": f"Q{i}", "passed": i >= 4} for i in range(10)]
        insig = nlbench.mcnemar(a4, b4)
        self.assertEqual((insig["a_only"], insig["b_only"], insig["p_value"], insig["significant"]), (4, 0, 0.125, False))

    def test_wilson_ci_and_empty_bias_reporting(self):
        lo, hi = nlbench.wilson_ci(87, 104)
        self.assertTrue(0.74 < lo < 0.77 and 0.89 < hi < 0.91)
        self.assertIsNone(nlbench.wilson_ci(0, 0))

        results = [
            {"id": "E1", "group": "G1", "split": "dev", "kind": "empty", "variant": "dau", "hops": 1,
             "direction": "forward", "question": "q1", "status": "answered", "got": ["Sai"], "passed": False,
             "labels": ["extra_results"], "primary": "extra_results", "detail": {"extra_results": {"names": ["Sai"]}},
             "total_ms": 5.0, "llm_ms": 0.0, "llm_cached": False, "llm_used": False, "used_alternative": True},
            {"id": "E2", "group": "G2", "split": "dev", "kind": "empty", "variant": "dau", "hops": 1,
             "direction": "forward", "question": "q2", "status": "answered", "got": [], "passed": True,
             "labels": [], "primary": None, "detail": {}, "total_ms": 4.0, "llm_ms": 0.0,
             "llm_cached": False, "llm_used": False, "used_alternative": False},
        ]
        summary = nlbench.summarize(results, "pick")
        self.assertEqual(summary["empty_false_answers"], {"n": 2, "false_answers": 1, "rate": 0.5})
        self.assertEqual(summary["alt_used"], 1)
        self.assertIsNotNone(summary["ci95"])

        report = {
            "modes": {"rules": {"summary": summary, "results": results}, "pick": {"summary": summary, "results": results}},
            "skipped": [], "llm_calls": 0,
            "questions": {"n": 2, "groups": 2, "kinds": {"empty": 2}, "splits": {"dev": 2}},
        }
        md = nlbench.render_markdown(report)
        self.assertIn("So sánh cặp (kiểm định McNemar)", md)
        self.assertIn("Độ thiên lệch trả lời trên câu đáp án rỗng", md)

    def test_dev_free_dataset_clean_and_disjoint_from_multitype(self):
        self.assertTrue(DEV_FREE.exists())
        dev_qs = yaml.safe_load(DEV_FREE.read_text(encoding="utf-8"))
        mt_qs = yaml.safe_load(MULTITYPE.read_text(encoding="utf-8"))

        self.assertGreaterEqual(len(dev_qs), 80)
        self.assertEqual(len({q["id"] for q in dev_qs}), len(dev_qs))
        self.assertEqual({q["split"] for q in dev_qs}, {"dev"})
        self.assertGreaterEqual(
            {q["category"] for q in dev_qs},
            {"empty", "direction_pair", "coworker", "org_variant", "multihop", "ambiguous", "out_of_scope"},
        )
        # Không trùng bất kỳ node xuất phát nào với tập giữ kín multitype/
        dev_starts = {i for q in dev_qs for i in q.get("start") or []}
        mt_starts = {i for q in mt_qs for i in q.get("start") or []}
        self.assertFalse(dev_starts & mt_starts, f"trùng node với multitype: {dev_starts & mt_starts}")

        # Không trùng khung câu đã che tên với kho ví dụ few-shot
        bank_frames = {resolve.fold(ex.masked_question.lower().strip()) for ex in vir2.DEFAULT_BANK}
        for q in dev_qs:
            if q["variant"] == "khong_dau":
                self.assertEqual(q["question"], resolve.fold(q["question"]), q["id"])
            if q["kind"] == "empty":
                self.assertEqual(q["expected"], [], q["id"])
                self.assertTrue(q["chain"], q["id"])
            elif q["kind"] == "answer":
                self.assertTrue(q["expected"], q["id"])
            masked = q["question"]
            for name in q.get("start_names") or []:
                masked = masked.replace(name, "[ENTITY]")
            self.assertNotIn(resolve.fold(masked.lower().strip()), bank_frames, q["id"])


class Step1CompoundAndLogprobsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.silver_ont = load_ontology(SILVER)
        cls.prod_ont = load_ontology(PROD_ONT)
        cls.index = resolve.NameIndex(silver_graph())

    def test_compound_vocabulary_and_decoder_expansion(self):
        compounds = pick.compound_vocabulary(self.prod_ont)
        by_steps = {tuple(c["steps"]): c for c in compounds}
        self.assertIn(("works_for", "^works_for"), by_steps)
        self.assertIn(("born_in", "^born_in"), by_steps)
        cid = by_steps[("works_for", "^works_for")]["id"]

        grounded_ont = semantic.grounded(
            self.prod_ont,
            {"works_for": 10, "collaborates_with": 5, "born_in": 5, "owns": 3},
            {"Person": 10, "Organization": 5, "Location": 5},
        )
        prompt = pick.vocabulary_prompt(grounded_ont)
        self.assertIn("Bước ghép sẵn", prompt)
        self.assertIn("đồng nghiệp (cùng nơi làm việc)", prompt)
        self.assertNotIn("^", prompt)
        self.assertNotIn("Company", prompt)  # ontology đã neo vào data/ không còn Company

        decode = pick.decoder(self.prod_ont)
        chain, err = decode({"steps": [cid], "entity_type": "Person", "answer_type": "Person"})
        self.assertIsNone(err)
        self.assertEqual(chain, ["works_for", "^works_for"])

        # Giải mã alt_steps
        collab_id = next(v["id"] for v in pick.vocabulary(self.prod_ont) if v["step"] == "collaborates_with")
        alts = decode.alternatives({"alt_steps": [[collab_id], [cid]]})
        self.assertEqual(alts, [["collaborates_with"], ["works_for", "^works_for"]])

    def test_pick_parse_populates_validated_alternatives(self):
        # Trên silver: works_for -> ^works_for là C1; owns là một bước hợp kiểu khác từ Person
        c1 = pick.compound_vocabulary(self.silver_ont)[0]["id"]
        owns_id = next(v["id"] for v in pick.vocabulary(self.silver_ont) if v["step"] == "owns")
        bad_start = next(v["id"] for v in pick.vocabulary(self.silver_ont) if v["step"] == "^works_for")
        client = FakeClient({
            "intent": "relation", "entity": "Phạm Nhật Vượng", "entity_type": "Person",
            "reading": "đồng nghiệp", "steps": [c1],
            "alt_steps": [[owns_id], [bad_start], [c1]],  # bad_start sai kiểu bị bỏ, c1 trùng bị bỏ
            "answer_type": "Person", "explanation": "test",
        })
        plan = pick.pick_parse("Đồng nghiệp của Phạm Nhật Vượng?", client, self.silver_ont, self.index)
        self.assertEqual(plan.chain, ["works_for", "^works_for"])
        self.assertEqual(plan.alternatives, [["owns"]])

    def test_check_negated_drops_negated_alternatives(self):
        plan = nl.Plan("Phạm Nhật Vượng", ["works_for", "^works_for"], "pick",
                       alternatives=[["collaborates_with"], ["owns"]])
        out = nl.check_negated("Ai làm cùng công ty với Phạm Nhật Vượng nhưng không hợp tác?", plan, self.prod_ont)
        self.assertEqual(out.alternatives, [["owns"]])

    def test_choose_plan_single_and_split_token_logprobs(self):
        self.assertIn('"choice" ĐỨNG ĐẦU TIÊN', pick.CHOICE_SYSTEM)
        candidates = [
            {"chain": ["works_for", "^works_for"], "label": "đồng nghiệp (cùng nơi làm việc)", "has_edge": True},
            {"chain": ["collaborates_with"], "label": "người hợp tác", "has_edge": False},
        ]

        class SingleTokenClient:
            def complete_json_meta(self, system, user, top_logprobs=5):
                return {"choice": "P1", "reason": "cùng nơi làm"}, [
                    {"token": '{"', "logprob": 0.0, "top": []},
                    {"token": "choice", "logprob": 0.0, "top": []},
                    {"token": '":"', "logprob": 0.0, "top": []},
                    {"token": "P1", "logprob": math.log(0.8), "top": [("P1", math.log(0.8)), ("P2", math.log(0.2))]},
                ]

        res = pick.choose_plan("Đồng nghiệp của X?", candidates, SingleTokenClient(), self.prod_ont)
        self.assertTrue(res["used_logprobs"])
        self.assertEqual(res["choice_id"], "P1")
        self.assertEqual(res["chosen"]["chain"], ["works_for", "^works_for"])
        self.assertAlmostEqual(res["ranked"][0][1], 0.8, places=3)
        self.assertAlmostEqual(res["ranked"][1][1], 0.2, places=3)
        self.assertAlmostEqual(res["margin"], 0.6, places=3)

        class SplitTokenClient:
            def complete_json_meta(self, system, user, top_logprobs=5):
                return {"choice": "P2", "reason": "hợp tác"}, [
                    {"token": "choice", "logprob": 0.0, "top": []},
                    {"token": '": "', "logprob": 0.0, "top": []},
                    {"token": "P", "logprob": 0.0, "top": []},
                    {"token": "2", "logprob": math.log(0.6), "top": [("2", math.log(0.6)), ("1", math.log(0.4))]},
                ]

        res2 = pick.choose_plan("Đồng nghiệp của X?", candidates, SplitTokenClient(), self.prod_ont)
        self.assertTrue(res2["used_logprobs"])
        self.assertEqual(res2["choice_id"], "P2")
        self.assertAlmostEqual(res2["ranked"][0][1], 0.6, places=3)
        self.assertAlmostEqual(res2["margin"], 0.2, places=3)

        # Fallback khi endpoint không có logprobs
        fallback = pick.choose_plan("Đồng nghiệp của X?", candidates, FakeClient({"choice": "P2", "reason": "ok"}))
        self.assertFalse(fallback["used_logprobs"])
        self.assertEqual(fallback["choice_id"], "P2")
        self.assertEqual(fallback["ranked"][0][0]["chain"], ["collaborates_with"])

    def test_chat_client_logprobs_extract_and_http400_fallback(self):
        client = llm.ChatClient("https://example.test/v1", "k", "m")
        seen_bodies = []

        def fake_post_ok(body):
            seen_bodies.append(dict(body))
            return {"choices": [{"message": {"content": '{"choice": "P1"}'},
                                 "logprobs": {"content": [{"token": "P1", "logprob": -0.1,
                                                           "top_logprobs": [{"token": "P1", "logprob": -0.1}]}]}}]}

        client._post = fake_post_ok
        data, lps = client.complete_json_meta("sys", "usr", top_logprobs=3)
        self.assertEqual(data, {"choice": "P1"})
        self.assertTrue(seen_bodies[0]["logprobs"])
        self.assertEqual(seen_bodies[0]["top_logprobs"], 3)
        self.assertEqual(lps[0]["token"], "P1")

        # Giả lập endpoint không hỗ trợ logprobs (HTTP 400 ở lần đầu)
        calls = []

        def fake_post_400(body):
            calls.append(dict(body))
            if body.get("logprobs"):
                raise urllib.error.HTTPError(client.url, 400, "Bad Request", {}, io.BytesIO(b"no logprobs"))
            return {"choices": [{"message": {"content": '{"choice": "P2"}'}}]}

        client._post = fake_post_400
        data2, lps2 = client.complete_json_meta("sys", "usr")
        self.assertEqual(data2, {"choice": "P2"})
        self.assertIsNone(lps2)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("logprobs", calls[1])

        # TimedClient và CachedClient đều chuyển tiếp complete_json_meta
        timer = latency.Timer()
        cached = nlbench.CachedClient(latency.TimedClient(client, timer))
        d1, _ = cached.complete_json_meta("sys", "usr")
        d2, _ = cached.complete_json_meta("sys", "usr")
        self.assertEqual(d1, d2)
        self.assertEqual((cached.calls, cached.hits), (1, 1))


class Step1GraphEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(PROD_ONT)

    def test_start_node_orders_edge_bearing_candidates_first_without_changing_choose_policy(self):
        class FakeStore:
            def read(self, cypher, params=None):
                if "RETURN DISTINCT s.node_id AS node_id" in cypher:
                    return [{"node_id": "p2"}]
                return []

        class FakeIndex:
            def lookup(self, keys):
                return {}

        cands = [
            {"node_id": "p1", "name": "Trần Bình", "node_type": "Person", "degree": 0},
            {"node_id": "p2", "name": "Trần Bình", "node_type": "Person", "degree": 3},
        ]
        plan = nl.Plan("Trần Bình", ["born_in"], "rules", candidates=cands)
        out = {"candidates": [], "homonyms": [], "notes": [], "status": "error", "error": None}
        start = engine._start_node(out, plan, FakeStore(), FakeIndex(), self.ont, None, "Trần Bình sinh ở đâu?")
        self.assertIsNone(start)
        self.assertEqual(out["status"], "choose")
        self.assertEqual([c["node_id"] for c in out["candidates"]], ["p2", "p1"])
        self.assertEqual([c["has_edge"] for c in out["candidates"]], [True, False])
        self.assertTrue(any("ứng viên có cạnh phù hợp" in n for n in out["notes"]))

    def test_verify_candidates_and_run_plan_mark_used_alternative(self):
        class FakeStore:
            def read(self, cypher, params=None):
                # Giả lập works_for->^works_for trả rỗng, collaborates_with trả 1 kết quả
                if "collaborates_with" in cypher and "count(" not in cypher:
                    return [{"node_id": "p9", "name": "Bạn Diễn", "node_type": "Person",
                             "support": 1, "confidence": 0.9, "paths": []}]
                if "count(" in cypher:
                    return [{"n_all": 1, "n_conf": 1, "n_kept": 1, "n_unknown": 0}]
                return []

        store = FakeStore()
        ranked = [{"chain": ["works_for", "^works_for"]}, {"chain": ["collaborates_with"]}]
        chosen, result, tried = engine.verify_candidates(store, "p1", ranked, self.ont, min_confidence=0)
        self.assertEqual(chosen["chain"], ["collaborates_with"])
        self.assertEqual([r["node_id"] for r in result["rows"]], ["p9"])
        self.assertEqual(len(tried), 2)

        # Kiểm tra _run_plan đánh dấu used_alternative và primary_chain
        plan = nl.Plan("A", ["works_for", "^works_for"], "pick", alternatives=[["collaborates_with"]])
        out = {"plan": plan.as_dict(), "start": {"node_id": "p1", "name": "A", "node_type": "Person"},
               "notes": [], "result": None}
        engine._run_plan(out, plan, store, self.ont, "p1", limit=10, paths=5, min_confidence=0)
        self.assertTrue(out["plan"]["used_alternative"])
        self.assertEqual(out["plan"]["primary_chain"], ["works_for", "^works_for"])
        self.assertEqual(out["plan"]["chain"], ["collaborates_with"])


if __name__ == "__main__":
    unittest.main()
