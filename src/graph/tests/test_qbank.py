"""Ngân hàng câu ví dụ (src/graph/qbank.py) và tầng kNN của ranker. Không cần database."""
import json
import math
import tempfile
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import nl, qbank, resolve
from src.graph.tests.test_nl import SILVER, FakeClient, silver_graph


def entry(q, *chain):
    return {"q": q, "chain": list(chain), "source": "seed:test"}


class LogprobClient:
    """Hướng E chọn P1 với xác suất p (P2 nhận phần còn lại)."""

    def __init__(self, p):
        self.p = p

    def complete_json_meta(self, system, user, top_logprobs=5):
        return {"choice": "P1", "reason": "x"}, [
            {"token": "choice", "logprob": 0.0, "top": []},
            {"token": '": "', "logprob": 0.0, "top": []},
            {"token": "P1", "logprob": math.log(self.p), "top": [("P1", math.log(self.p)), ("P2", math.log(1 - self.p))]},
        ]


class BankTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(SILVER)

    def test_fold_ignores_accents_and_case(self):
        self.assertEqual(qbank.fold("Nơi LÀM VIỆC của [ENTITY]?"), qbank.fold("noi lam viec cua [ENTITY]"))

    def test_vote_accepts_a_clear_majority_and_reports_neighbours(self):
        bank = qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for"),
                                 entry("[ENTITY] đang làm việc tại công ty nào?", "works_for"),
                                 entry("[ENTITY] làm ở chỗ nào?", "works_for"),
                                 entry("Ai làm việc ở [ENTITY]?", "^works_for")])
        hit = bank.lookup("[ENTITY] đang làm việc ở công ty nào vậy", self.ont, {"Person"}, k=3)
        self.assertEqual(hit["chain"], ["works_for"])
        self.assertTrue(hit["accepted"])
        self.assertEqual(len(hit["neighbours"]), 3)

    def test_only_chains_that_fit_the_start_type_vote(self):
        bank = qbank.Bank(None, [entry("Ai làm việc ở [ENTITY]?", "^works_for")])
        self.assertIsNone(bank.lookup("Ai làm việc ở [ENTITY]?", self.ont, {"Person"}))
        self.assertTrue(bank.lookup("Ai làm việc ở [ENTITY]?", self.ont, {"Company"})["accepted"])

    def test_split_vote_or_distant_examples_are_not_accepted(self):
        bank = qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for"), entry("[ENTITY] sở hữu gì?", "owns")])
        self.assertFalse(bank.lookup("[ENTITY] làm việc hay sở hữu gì?", self.ont, {"Person"})["accepted"])
        far = bank.lookup("thời tiết hôm nay ra sao [ENTITY]", self.ont, {"Person"})
        self.assertFalse(far and far["accepted"])

    def test_remember_appends_once_to_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qbank.jsonl"
            bank = qbank.Bank.load(path)
            self.assertTrue(bank.remember("[ENTITY] công tác ở đâu?", ["works_for"]))
            self.assertFalse(bank.remember("[entity] cong tac o dau", ["works_for"]))  # trùng sau khi bỏ dấu
            self.assertFalse(bank.remember("câu không có thực thể", ["works_for"]))
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(l)["source"] for l in lines], ["llm"])
            self.assertEqual(len(qbank.Bank.load(path)), 1)

    def test_exact_match_is_not_vetoed_by_frame_neighbours(self):
        """Mẫu khớp chính xác (sim=1,0) không bị 2–3 láng giềng khung câu ~0,65 phủ quyết, nhưng câu khác nghĩa vẫn bị chặn."""
        bank = qbank.Bank(None, [
            entry("Ai là người đứng đầu [ENTITY]?", "^works_for"),
            entry("Ai là người sở hữu [ENTITY]?", "^owns"),
            entry("Ai là người phát triển [ENTITY]?", "^develops"),
            entry("Ai là người tổ chức [ENTITY]?", "^organizes"),
        ])
        exact = bank.lookup("Ai là người sở hữu [ENTITY]?", self.ont, {"Company"})
        self.assertTrue(exact["accepted"])
        self.assertEqual(exact["match"], "exact")
        self.assertEqual(exact["chain"], ["^owns"])
        # Câu mới khác động từ không được nhận nhầm
        unseen = bank.lookup("Ai là người đầu tư [ENTITY]?", self.ont, {"Company"})
        self.assertFalse(unseen and unseen["accepted"])

    def test_fits_cache_respects_different_ontologies(self):
        """Cache _valid phân biệt theo tập quan hệ của ontology (vd ontology thu gọn từ semantic.grounded)."""
        from src.graph import semantic
        bank = qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for")])
        full_hit = bank.lookup("[ENTITY] làm việc ở đâu?", self.ont, {"Person"})
        self.assertTrue(full_hit and full_hit["accepted"])
        pruned = semantic.grounded(self.ont, {"owns": 5})  # không còn works_for
        self.assertIsNone(bank.lookup("[ENTITY] làm việc ở đâu?", pruned, {"Person"}))

    def test_observe_promotes_on_two_distinct_entities_and_blocks_conflicts(self):
        """Học tiếp có kiểm soát: 1 thực thể chỉ vào hàng chờ, 2 thực thể khác nhau đồng thuận mới thăng hạng, mâu thuẫn thì khóa."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qbank.jsonl"
            bank = qbank.Bank.load(path)
            self.assertEqual(bank.observe("[ENTITY] công tác ở đâu?", ["works_for"], entity_id="person_1"), "pending")
            self.assertEqual(len(bank), 0)
            # Lặp lại trên CÙNG thực thể không đủ để thăng hạng
            self.assertEqual(bank.observe("[ENTITY] công tác ở đâu?", ["works_for"], entity_id="person_1"), "pending")
            self.assertEqual(len(bank), 0)
            # File pending không lưu raw entity_id
            pending_text = bank.pending_path.read_text(encoding="utf-8")
            self.assertNotIn("person_1", pending_text)
            # Thực thể THỨ HAI đồng thuận -> thăng hạng vào qbank.jsonl
            self.assertEqual(bank.observe("[ENTITY] công tác ở đâu?", ["works_for"], entity_id="person_2"), "promoted")
            self.assertEqual(len(bank), 1)
            self.assertEqual(len(bank.pending), 0)
            # Mẫu mâu thuẫn chuỗi giữa 2 lần LLM -> bị đánh dấu conflict, không học tự động
            self.assertEqual(bank.observe("[ENTITY] gắn bó với ai?", ["works_for"], entity_id="person_1"), "pending")
            self.assertEqual(bank.observe("[ENTITY] gắn bó với ai?", ["owns"], entity_id="person_2"), "conflict")
            self.assertEqual(bank.observe("[ENTITY] gắn bó với ai?", ["works_for"], entity_id="person_3"), "conflict")
            self.assertEqual(len(bank), 1)


class RankerKnnTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def tearDown(self):
        qbank.set_default(qbank.Bank(None, frozen=True))

    def parse(self, question, client=None):
        return nl.parse(question, self.index, self.ont, client, mode="rank", margin_threshold=0.99)

    def test_unsure_ranker_uses_nearest_examples_without_llm(self):
        qbank.set_default(qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for"),
                                            entry("[ENTITY] đang làm việc ở đâu?", "works_for")]))
        plan, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu?")
        self.assertEqual((plan.parser, plan.chain, plan.route["stage"]), ("ranker_knn", ["works_for"], "knn"))
        self.assertIn("[ENTITY] làm việc ở đâu?", plan.explanation)

    def test_only_confident_llm_choices_are_marked_for_learning(self):
        """Ranker chỉ đánh dấu route["learn"]; engine ghi vào ngân hàng khi truy vấn có kết quả."""
        plan, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu?", LogprobClient(0.9))
        self.assertEqual(plan.parser, "ranker_e")
        self.assertEqual(plan.route["learn"], {"q": "[ENTITY] làm việc ở đâu?", "chain": plan.chain})
        unsure, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu?", LogprobClient(0.6))  # biên 0,2 < LEARN_MIN_MARGIN
        self.assertNotIn("learn", unsure.route)
        no_logprobs, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu?", FakeClient({"choice": "P1", "reason": "x"}))
        self.assertNotIn("learn", no_logprobs.route)

    def test_a_learned_question_is_answered_from_the_bank_next_time(self):
        bank = qbank.Bank(None)
        qbank.set_default(bank)
        plan, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu?", LogprobClient(0.9))
        bank.remember(plan.route["learn"]["q"], plan.route["learn"]["chain"])
        again, _ = self.parse("Phạm Nhật Vượng làm việc ở đâu vậy?", FakeClient())  # FakeClient rỗng: gọi LLM là lỗi
        self.assertEqual((again.route["stage"], again.chain), ("knn", plan.chain))

    def test_switch_turns_the_tier_off(self):
        from src.graph import rule_switch
        qbank.set_default(qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for")]))
        with rule_switch.disabled_rules("rk_qbank"):
            with self.assertRaises(nl.ParseError):
                self.parse("Phạm Nhật Vượng làm việc ở đâu?")


class RobustnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = load_ontology(SILVER)

    def test_a_half_written_line_does_not_break_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qbank.jsonl"
            path.write_text(json.dumps(entry("[ENTITY] làm việc ở đâu?", "works_for"), ensure_ascii=False) + "\n"
                            + '{"q": "[ENTITY] sở hữu', encoding="utf-8")
            bank = qbank.Bank.load(path)
            self.assertEqual(len(bank), 1)
            self.assertTrue(bank.lookup("[ENTITY] làm việc ở đâu?", self.ont, {"Person"})["accepted"])

    def test_a_conflicted_learned_example_stops_voting(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = qbank.Bank.load(Path(tmp) / "qbank.jsonl")
            bank.remember("[ENTITY] gắn bó với đâu?", ["works_for"])
            self.assertEqual(bank.lookup("[ENTITY] gắn bó với đâu?", self.ont, {"Person"})["chain"], ["works_for"])
            self.assertEqual(bank.observe("[ENTITY] gắn bó với đâu?", ["owns"], entity_id="p2"), "conflict")
            self.assertIsNone(bank.lookup("[ENTITY] gắn bó với đâu?", self.ont, {"Person"}))
            # xung đột được lưu: nạp lại vẫn chặn
            self.assertIsNone(qbank.Bank.load(Path(tmp) / "qbank.jsonl").lookup("[ENTITY] gắn bó với đâu?", self.ont, {"Person"}))

    def test_seed_examples_are_never_blocked(self):
        bank = qbank.Bank(None, [entry("[ENTITY] làm việc ở đâu?", "works_for")])
        self.assertEqual(bank.observe("[ENTITY] làm việc ở đâu?", ["owns"], entity_id="p1"), "exists")
        self.assertTrue(bank.lookup("[ENTITY] làm việc ở đâu?", self.ont, {"Person"})["accepted"])

if __name__ == "__main__":
    unittest.main()
