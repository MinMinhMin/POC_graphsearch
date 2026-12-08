"""Test tầng 1.5 (src/graph/rerank.py và phần fusion trong ranker.py) và log chưng cất (distill.py). Không gọi mạng:
HTTP bị giả ở urllib, reranker trong test định tuyến là hàm giả."""
import io
import json
import math
import os
import sys
import tempfile
import types
import unittest
import urllib.error
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from contract.validate import load_ontology
from src.graph import distill, engine, nl, ranker, rerank, resolve, retrieval, semantic

PROD_ONT = Path(__file__).resolve().parents[3] / "ontology"
NAME = "Trần Bình"
PARAPHRASE = "Trần Bình xuất thân từ đâu?"  # tầng 1: nhiều quan hệ hòa điểm (biên 0)
CONFIDENT = "Trần Bình làm việc ở đâu?"
SUPERIOR = "Ai là cấp trên của Trần Bình?"
COWORKER = "Đồng nghiệp của Trần Bình là ai?"


def ontology():
    return semantic.grounded(
        load_ontology(PROD_ONT),
        {"born_in": 100, "lives_in": 50, "located_in": 50, "works_for": 80, "member_of": 50, "owns": 20,
         "spouse_of": 40, "superior_of": 30, "mentor_of": 20, "successor_of": 15, "collaborates_with": 40,
         "same_group_as": 20, "portrays": 15, "performs_work_of": 15, "studied_at": 10},
        {"Person": 1000, "Organization": 500, "Location": 500},
    )


def name_index():
    return resolve.NameIndex({"relationships": [], "nodes": [
        {"node_id": "p1", "name": NAME, "node_type": "Person", "aliases": []}]})


class FakeReranker:
    """score(document) -> điểm; ghi lại mọi (query, documents) nhận được."""

    def __init__(self, score=lambda doc: 0.5):
        self.score, self.seen = score, []

    def __call__(self, query, documents):
        self.seen.append((query, list(documents)))
        return [self.score(d) for d in documents]


def prefers(fragment, high=0.95, low=0.05):
    return FakeReranker(lambda doc: high if fragment in doc else low)


class NoLLM:
    def complete_json(self, system, user):
        raise AssertionError("không được gọi LLM")

    complete_json_meta = complete_json


class ChoiceClient:
    def __init__(self):
        self.prompts = []

    def complete_json_meta(self, system, user, top_logprobs=5):
        self.prompts.append(user)
        return {"choice": "P1"}, None


class FakeResponse(io.BytesIO):
    def __init__(self, payload):
        super().__init__(json.dumps(payload).encode("utf-8"))


def http_error(code):
    return urllib.error.HTTPError("http://x/rerank", code, "err", {}, None)


def env(**values):
    return mock.patch.dict(os.environ, values, clear=True), mock.patch("src.graph.llm.load_env")


class FromEnvTest(unittest.TestCase):
    def build(self, **values):
        environ, load = env(**values)
        with environ, load:
            return rerank.Reranker.from_env(cache_path=None)

    def test_api_with_key(self):
        r = self.build(RERANK_BASE_URL="https://api.siliconflow.cn/v1", RERANK_API_KEY="sk-x",
                       RERANK_MODEL="BAAI/bge-reranker-v2-m3")
        self.assertEqual((r.url, r.api_key, r.model),
                         ("https://api.siliconflow.cn/v1/rerank", "sk-x", "BAAI/bge-reranker-v2-m3"))

    def test_local_tei_without_key_sends_no_authorization(self):
        r = self.build(RERANK_BASE_URL="http://localhost:8080/rerank", RERANK_MODEL="m")
        self.assertEqual((r.url, r.api_key), ("http://localhost:8080/rerank", ""))
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse([{"index": 0, "score": 0.4}])) as call:
            r("q", ["d"])
        self.assertIsNone(call.call_args[0][0].get_header("Authorization"))

    def test_unconfigured_is_none_and_cloud_variables_are_not_used(self):
        self.assertIsNone(self.build(CLOUD_BASE_URL="https://x/v1", CLOUD_API_KEY="k", CLOUD_MODEL="m"))
        self.assertIsNone(self.build(RERANK_MODEL="m"))
        self.assertIsNone(self.build(RERANK_BASE_URL="http://localhost:8080"))

    def test_local_backend_without_library_is_none(self):
        with mock.patch.dict(sys.modules, {"sentence_transformers": None}), redirect_stderr(io.StringIO()) as err:
            self.assertIsNone(self.build(RERANK_BACKEND="local", RERANK_MODEL="BAAI/bge-reranker-v2-m3"))
        self.assertIn("bỏ qua tầng 1.5", err.getvalue())

    def test_local_backend_uses_sentence_transformers_when_installed(self):
        class CrossEncoder:
            def __init__(self, model):
                self.model = model

            def predict(self, pairs):
                return [3.0, -3.0][:len(pairs)]

        fake = types.SimpleNamespace(CrossEncoder=CrossEncoder)
        with mock.patch.dict(sys.modules, {"sentence_transformers": fake}):
            r = self.build(RERANK_BACKEND="local", RERANK_MODEL="some-model")
        high, low = r("q", ["a", "b"])
        self.assertAlmostEqual(high, 1 / (1 + math.exp(-3)))
        self.assertAlmostEqual(low, 1 / (1 + math.exp(3)))

    def test_default_reranker_keeps_one_object_per_configuration(self):
        environ, load = env(RERANK_BASE_URL="http://a", RERANK_MODEL="m")
        with environ, load, mock.patch.dict(rerank._DEFAULT, {}, clear=True):
            self.assertIs(rerank.default_reranker(), rerank.default_reranker())


class HttpTest(unittest.TestCase):
    def client(self, cache_path=None):
        return rerank.Reranker("http://x/v1", "", "m", cache_path=cache_path)

    def test_results_schema_is_reordered_by_index(self):
        payload = {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}]}
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(payload)) as call:
            self.assertEqual(self.client()("q", ["a", "b"]), [0.2, 0.9])
        body = json.loads(call.call_args[0][0].data)
        self.assertEqual((body["query"], body["documents"], body["top_n"]), ("q", ["a", "b"], 2))

    def test_tei_request_and_response_after_422(self):
        replies = [http_error(422), FakeResponse([{"index": 0, "score": 0.7}])]
        with mock.patch("urllib.request.urlopen", side_effect=replies) as call:
            self.assertEqual(self.client()("q", ["a"]), [0.7])
        body = json.loads(call.call_args[0][0].data)
        self.assertEqual((body["texts"], body["raw_scores"]), (["a"], False))
        self.assertNotIn("documents", body)

    def test_logits_are_squashed_and_stay_squashed(self):
        first = [{"index": 0, "score": 4.0}, {"index": 1, "score": -2.0}]
        second = [{"index": 0, "score": 0.5}]  # trong [0, 1] nhưng model đã biết là trả logit
        client = self.client()
        with mock.patch("urllib.request.urlopen", side_effect=[FakeResponse(first), FakeResponse(second)]):
            high, low = client("q", ["a", "b"])
            third, = client("q", ["c"])
        self.assertAlmostEqual(high, 1 / (1 + math.exp(-4)))
        self.assertAlmostEqual(low, 1 / (1 + math.exp(2)))
        self.assertAlmostEqual(third, 1 / (1 + math.exp(-0.5)))

    def test_cache_is_per_pair_and_survives_a_new_instance(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rerank.json"
            replies = [FakeResponse([{"index": 0, "score": 0.1}, {"index": 1, "score": 0.2}]),
                       FakeResponse([{"index": 0, "score": 0.3}])]
            with mock.patch("urllib.request.urlopen", side_effect=replies) as call:
                self.assertEqual(self.client(path)("q", ["a", "b"]), [0.1, 0.2])
                other = self.client(path)
                self.assertEqual(other("q", ["b", "a"]), [0.2, 0.1])
                self.assertEqual(call.call_count, 1)
                self.assertEqual(other("q", ["a", "c"]), [0.1, 0.3])
            self.assertEqual(json.loads(call.call_args[0][0].data)["documents"], ["c"])

    def test_http_error_fails_fast(self):
        for failure in (http_error(500), urllib.error.URLError("down"), TimeoutError()):
            client = self.client()
            with mock.patch("urllib.request.urlopen", side_effect=failure) as call, redirect_stderr(io.StringIO()):
                self.assertIsNone(client("q", ["a"]))
                self.assertIsNone(client("q2", ["a"]))
            self.assertTrue(client.failed)
            self.assertEqual(call.call_count, 1)

    def test_malformed_response_fails_cleanly(self):
        for payload in ({"nothing": 1}, [{"index": 0, "score": 0.1}], [{"index": 5, "score": 0.1}]):
            client = self.client()
            with mock.patch("urllib.request.urlopen", return_value=FakeResponse(payload)), redirect_stderr(io.StringIO()):
                self.assertIsNone(client("q", ["a", "b"]))
            self.assertTrue(client.failed)

    def test_cache_isolates_http_and_local_backends(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rerank.json"
            http_client = rerank.Reranker("http://x/v1", "", "same-model", cache_path=path)
            with mock.patch("urllib.request.urlopen", return_value=FakeResponse([{"index": 0, "score": 0.8}])):
                self.assertAlmostEqual(http_client("q", ["a"])[0], 0.8)
            local_client = rerank.LocalReranker("same-model", lambda q, docs: [2.0 for _ in docs],
                                                logits=True, cache_path=path, backend="local:onnx")
            self.assertAlmostEqual(local_client("q", ["a"])[0], 1 / (1 + math.exp(-2.0)))
            self.assertEqual(local_client.calls, 1)

    def test_retry_after_recovers_after_cooldown(self):
        client = rerank.Reranker("http://x/v1", "", "m", cache_path=None, retry_after=10.0)
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("t")), redirect_stderr(io.StringIO()):
            self.assertIsNone(client("q", ["a"]))
        self.assertTrue(client.failed)
        client._failed_at -= 20.0  # giả lập đã qua cooldown
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse([{"index": 0, "score": 0.75}])):
            self.assertEqual(client("q", ["a"]), [0.75])
        self.assertFalse(client.failed)

    def test_find_onnx_supports_quantized_subdir_and_direct_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            q_onnx = root / "onnx" / "model_quantized.onnx"
            q_onnx.parent.mkdir(parents=True)
            q_onnx.write_bytes(b"stub")
            self.assertEqual(rerank._find_onnx(root), q_onnx)
            self.assertEqual(rerank._find_onnx(q_onnx), q_onnx)


class MaskingTest(unittest.TestCase):
    def mask(self, question, name):
        return ranker.mask_entities(question, ranker.locate_entity(question, [name]), [name])

    def test_keeps_word_order_and_question_words(self):
        self.assertEqual(self.mask(SUPERIOR, NAME), "Ai là cấp trên của [ENTITY]?")
        self.assertEqual(self.mask("tran binh lam o dau", "tran binh"), "[ENTITY] lam o dau")

    def test_every_mention_and_other_proper_nouns(self):
        self.assertEqual(self.mask("Trần Bình và Lê Hoa, ai là cấp trên của Trần Bình?", NAME),
                         "[ENTITY] và [ENTITY], ai là cấp trên của [ENTITY]?")
        self.assertEqual(self.mask("Lệ Quyên (bolero) sinh ở đâu?", "Lệ Quyên (bolero)"), "[ENTITY] sinh ở đâu?")

    def test_short_name_does_not_eat_common_words(self):
        self.assertEqual(self.mask("Gia tham gia sự kiện nào?", "Gia"), "[ENTITY] tham gia sự kiện nào?")

    def test_preserves_domain_acronyms(self):
        self.assertEqual(self.mask("Trần Bình làm CEO của CLB nào?", NAME), "[ENTITY] làm CEO của CLB nào?")

    def test_unlocated_entity_gives_nothing(self):
        self.assertIsNone(self.mask(SUPERIOR, "Người Khác"))


class FusionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = ontology()

    def rank(self, question, **kwargs):
        span = ranker.locate_entity(question, [NAME])
        return ranker.rank_candidates(question, self.ont, start_types={"Person"}, span=span, **kwargs)

    def forced(self, question, reranker, **kwargs):
        return self.rank(question, reranker=reranker, margin_threshold=1.01, **kwargs)

    def test_flat_scores_change_nothing(self):
        for question in (PARAPHRASE, SUPERIOR, COWORKER):
            with self.subTest(question):
                before, after = self.rank(question), self.forced(question, FakeReranker())
                self.assertTrue(after.reranked)
                self.assertEqual([c.chain for c in after.candidates], [c.chain for c in before.candidates])
                self.assertEqual(after.margin, before.margin)

    def test_noisy_reranker_cannot_flip_direction(self):
        wrong = prefers("→ cấp dưới", high=1.0, low=0.0)  # đúng chủ đề, sai chiều
        for question, expected in ((SUPERIOR, "^superior_of"), ("Những thuộc cấp của Trần Bình là ai?", "superior_of")):
            with self.subTest(question):
                reranker = wrong if expected == "^superior_of" else prefers("→ cấp trên", high=1.0, low=0.0)
                result = self.forced(question, reranker)
                self.assertEqual(result.best.chain, (expected,))
                before = {c.chain: c.score for c in self.rank(question).candidates}
                after = {c.chain: c.score for c in result.candidates}
                pair = (("superior_of",), ("^superior_of",))
                self.assertAlmostEqual(after[pair[0]] - after[pair[1]], before[pair[0]] - before[pair[1]])
                self.assertEqual(result.best.features["grammar_dir"], 0.35)
                self.assertIn("rerank", result.best.features)

    def test_reranker_cannot_overrule_graph_evidence(self):
        class WorksOnlyStore:
            def read(self, cypher, params=None):
                return [{"node_id": "p1"}] if "works_for" in cypher else []

        result = self.forced(COWORKER, prefers("người hợp tác", high=1.0, low=0.0),
                             store=WorksOnlyStore(), node_id="p1")
        self.assertEqual(result.best.chain, ("works_for", "^works_for"))

    def test_documents_state_direction_and_result_type(self):
        result = self.rank(SUPERIOR)
        by_chain = dict(zip((c.chain for c in result.candidates),
                            ranker.candidate_documents(result.candidates, self.ont)))
        self.assertIn("[ENTITY] là cấp trên của đáp án", by_chain[("superior_of",)])
        self.assertIn("đáp án là cấp trên của [ENTITY]", by_chain[("^superior_of",)])
        self.assertIn("đáp án là người", by_chain[("^superior_of",)])

    def test_reranker_failure_keeps_tier1(self):
        before, after = self.rank(PARAPHRASE), self.rank(PARAPHRASE, reranker=lambda q, d: None)
        self.assertFalse(after.reranked)
        self.assertEqual((after.margin, after.best.chain), (before.margin, before.best.chain))

    def test_nothing_is_sent_without_an_entity_span(self):
        reranker = FakeReranker()
        ranker.rank_candidates(PARAPHRASE, self.ont, start_types={"Person"}, span=None, reranker=reranker)
        self.assertEqual(reranker.seen, [])

    def test_rerank_keeps_full_candidate_list_sorted_with_tail(self):
        span = ranker.locate_entity(PARAPHRASE, [NAME])
        base = self.rank(PARAPHRASE)
        # Đặt top_k=2 để tail có điểm bằng head: khi head[0] bị trừ điểm âm, ordered vẫn phải sắp giảm dần
        reranked = ranker.rerank_if_needed(PARAPHRASE, self.ont, base, span, lambda q, docs: [0.0, 1.0],
                                           margin_threshold=1.01, top_k=2)
        scores = [c.score for c in reranked.candidates]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertAlmostEqual(reranked.top2_prob, round(reranked.candidates[1].prob, 4))

    def test_direction_pair_with_zero_grammar_dir_stays_tied_for_llm(self):
        # Khi tầng 1 hòa điểm và grammar_dir == 0 ở cả hai chiều, chốt giữ chiều vẫn giữ hai chiều bằng điểm
        # để không cho reranker nhiễu tự quyết sai chiều (nhường hướng E / LLM quyết).
        c_fwd = ranker.CandidatePlan(("superior_of",), "cấp dưới", "schema_1hop", score=0.8, features={"grammar_dir": 0.0})
        c_rev = ranker.CandidatePlan(("^superior_of",), "cấp trên", "schema_1hop", score=0.8, features={"grammar_dir": 0.0})
        c_oth = ranker.CandidatePlan(("collaborates_with",), "người hợp tác", "schema_1hop", score=0.7, features={"grammar_dir": 0.0})
        fused = ranker._fuse([c_fwd, c_rev, c_oth], [0.1, 0.95, 0.1], self.ont)
        by_chain = {c.chain: c.score for c in fused}
        self.assertAlmostEqual(by_chain[("superior_of",)], by_chain[("^superior_of",)])
        self.assertGreater(by_chain[("superior_of",)], by_chain[("collaborates_with",)])

    def test_low_confidence_rerank_scores_are_ignored(self):
        before = self.rank(PARAPHRASE)
        after = self.rank(PARAPHRASE, reranker=FakeReranker(lambda d: 0.09 if "nơi sinh" in d else 0.02))
        self.assertFalse(after.reranked)
        self.assertEqual([c.chain for c in after.candidates], [c.chain for c in before.candidates])

    def test_unaccented_question_skips_reranker_by_default(self):
        reranker = FakeReranker()
        q = "tran binh xuat than tu dau?"
        span = ranker.locate_entity(q, ["tran binh"])
        result = ranker.rank_candidates(q, self.ont, start_types={"Person"}, span=span, reranker=reranker)
        self.assertFalse(result.reranked)
        self.assertEqual(reranker.seen, [])

    def test_logit_fusion_preserves_high_probability_gap(self):
        # 0.986 (logit +4.25) vs 0.892 (logit +2.11): chênh lệch logit đủ lớn để vượt khoảng cách 0.30 ở tầng 1
        c_wrong = ranker.CandidatePlan(("same_group_as", "owns"), "a", "schema_2hop", score=1.50, features={"grammar_dir": 0.0})
        c_gold = ranker.CandidatePlan(("owns",), "b", "schema_1hop", score=1.20, features={"grammar_dir": 0.0})
        fused = ranker._fuse([c_wrong, c_gold], [0.892, 0.986], self.ont)
        self.assertEqual(fused[0].chain, ("owns",))


class RoutingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont, cls.index = ontology(), name_index()

    def parse(self, question, client=None, **kwargs):
        return nl.parse(question, self.index, self.ont, client or NoLLM(), mode="rank", **kwargs)

    def test_high_margin_calls_neither_reranker_nor_llm(self):
        reranker = FakeReranker()
        plan, errors = self.parse(CONFIDENT, reranker=reranker)
        self.assertEqual((plan.parser, plan.chain, errors, reranker.seen), ("ranker", ["works_for"], [], []))

    def test_low_margin_paraphrase_is_rescued_without_llm(self):
        reranker = prefers("→ nơi sinh")
        plan, errors = self.parse(PARAPHRASE, reranker=reranker)
        self.assertEqual((plan.parser, plan.chain, errors), ("ranker_rerank", ["born_in"], []))
        self.assertEqual(len(reranker.seen), 1)
        self.assertEqual(len(reranker.seen[0][1]), 6)

    def test_entity_name_never_reaches_the_reranker(self):
        reranker = prefers("→ nơi sinh")
        self.parse(PARAPHRASE, reranker=reranker)
        query, documents = reranker.seen[0]
        self.assertEqual(query, "[ENTITY] xuất thân từ đâu?")
        for text in (query, *documents):
            self.assertNotIn("tran binh", resolve.fold(text.lower()))

    def test_still_unsure_sends_reranked_candidates_to_direction_e(self):
        client = ChoiceClient()
        reranker = prefers("→ nơi ở", high=0.3, low=0.2)
        plan, errors = self.parse(PARAPHRASE, client=client, reranker=reranker)
        self.assertEqual((plan.parser, plan.chain, len(client.prompts)), ("ranker_e", ["lives_in"], 1))
        self.assertIn("P1: nơi ở", client.prompts[0])

    def test_rerank_margin_threshold_is_separate(self):
        client = ChoiceClient()
        plan, _ = self.parse(PARAPHRASE, client=client, reranker=prefers("→ nơi sinh"), rerank_margin_threshold=1.01)
        self.assertEqual((plan.parser, len(client.prompts)), ("ranker_e", 1))

    def test_negation_is_never_auto_accepted(self):
        client = ChoiceClient()
        reranker = prefers("→ người hợp tác")
        question = "Ai là cấp trên của Trần Bình, không phải người hợp tác?"
        try:
            self.parse(question, client=client, reranker=reranker)
        except nl.OutOfScope:
            pass
        self.assertEqual(len(client.prompts), 1)

    def test_off_by_default_even_when_environment_is_configured(self):
        with mock.patch.dict(os.environ, {"RERANK_BASE_URL": "http://x", "RERANK_MODEL": "m"}), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("không được gọi mạng")):
            with self.assertRaises(nl.ParseError):
                nl.parse(PARAPHRASE, self.index, self.ont, None, mode="rank")


class DistillTest(unittest.TestCase):
    """Qua engine.answer, chỉ giả phần tra node và chạy Cypher."""

    @classmethod
    def setUpClass(cls):
        cls.ont, cls.index = ontology(), name_index()

    def answer(self, environ, rows=({"node_id": "x", "name": "Huế"},), question=PARAPHRASE, reranker=None):
        class Store:
            def read(self, cypher, params=None):
                return []

        def start_node(out, *args, **kwargs):
            out["start"] = {"node_id": "p1", "name": NAME, "node_type": "Person", "aliases": ["Bình râu"]}
            return out["start"]

        def run_plan(out, *args):
            out["result"] = {"rows": list(rows)}

        with mock.patch.dict(os.environ, environ), \
                mock.patch.object(engine.resolve, "StoreIndex", return_value=self.index), \
                mock.patch.object(engine, "_start_node", start_node), mock.patch.object(engine, "_run_plan", run_plan), \
                mock.patch.object(rerank, "default_reranker", return_value=reranker) as default:
            out = engine.answer(question, Store(), self.ont, None, "rank")
        self.assertEqual(out["status"], "answered")
        default.assert_called_once()  # engine bật tầng 1.5 theo RERANK_*
        return out

    def test_writes_masked_record_with_hard_negatives(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "distill" / "traces.jsonl"
            out = self.answer({distill.ENV: str(path)}, reranker=prefers("→ nơi sinh"))
            self.assertNotIn("ranked", out["plan"])
            text = path.read_text(encoding="utf-8")
        row, = [json.loads(line) for line in text.splitlines()]
        self.assertEqual(set(row), {"masked_question", "start_type", "chain", "parser", "used_alternative",
                                    "candidates", "ontology_relations_count"})
        self.assertEqual((row["masked_question"], row["start_type"], row["chain"], row["parser"]),
                         ("[ENTITY] xuất thân từ đâu?", "Person", ["born_in"], "ranker_rerank"))
        self.assertEqual(len(row["candidates"]), 6)
        self.assertTrue(any(c["chain"] != row["chain"] for c in row["candidates"]))
        self.assertEqual(row["ontology_relations_count"], len(self.ont.relations))
        for secret in ("Trần Bình", "Bình râu", "Huế", "p1"):
            self.assertNotIn(secret, text)

    def test_writes_nothing_when_unset_or_without_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "traces.jsonl"
            self.answer({distill.ENV: ""}, question=CONFIDENT)
            self.answer({distill.ENV: str(path)}, rows=(), question=CONFIDENT)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_unwritable_path_does_not_break_the_answer(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()) as err:
            self.answer({distill.ENV: folder}, question=CONFIDENT)  # đường dẫn là thư mục
        self.assertIn("không ghi được", err.getvalue())


class RetrievalReportTest(unittest.TestCase):
    def test_reports_both_tiers_and_categories(self):
        questions = [{"question": PARAPHRASE, "start_names": [NAME], "chain": ["born_in"], "category": "org_variant"},
                     {"question": CONFIDENT, "start_names": [NAME], "chain": ["works_for"], "category": "multihop"}]
        reranker = prefers("→ nơi sinh")
        report = retrieval.evaluate(questions, ontology(), reranker=reranker)
        self.assertEqual(len(reranker.seen), 1)
        self.assertEqual(report["ranker_rerank"]["rerank_rate"], 0.5)
        self.assertEqual(report["ranker_rerank"]["path@1"], 1.0)
        self.assertEqual(report["categories"]["org_variant"]["path@1_rerank"], 1.0)
        for key in ("p50_ms", "p95_ms", "auto_rate", "auto_acc", "path@3", "path@6"):
            self.assertIn(key, report["ranker_rerank"])
        text = retrieval.render(report)
        self.assertIn("tầng 1.5", text)
        self.assertIn("| multihop |", text)

    def test_without_reranker_there_is_no_tier15_section(self):
        report = retrieval.evaluate([{"question": CONFIDENT, "start_names": [NAME], "chain": ["works_for"]}], ontology())
        self.assertNotIn("ranker_rerank", report)
        self.assertNotIn("categories", report)

    def test_evaluate_with_rules_enabled(self):
        questions = [{"question": PARAPHRASE, "start_names": [NAME], "chain": ["born_in"], "category": "org_variant"},
                     {"question": CONFIDENT, "start_names": [NAME], "chain": ["works_for"], "category": "multihop"}]
        report = retrieval.evaluate(questions, ontology(), reranker=prefers("→ nơi sinh"), use_rules=True)
        self.assertEqual(report["ranker_rerank"]["path@1"], 1.0)


if __name__ == "__main__":
    unittest.main()
