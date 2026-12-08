"""Bộ hiểu câu theo khung (frame.py): trích bằng LLM giả, gắn và điền cạnh trên bộ silver trong bộ nhớ. Không gọi LLM thật."""
import json
import os
import tempfile
import unittest
from unittest import mock

from contract.validate import load_ontology
from src.graph import edgefilter, frame, nl, resolve
from src.graph.tests.test_nl import SILVER, silver_graph


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete_json(self, system, user):
        self.calls.append(user)
        return self.answers.pop(0)


def extraction(entity, *hops, intent="relation", kind=None, answer_kind=None, attribute=None, negated=False, former=False):
    return {"intent": intent, "entity": entity, "entity_kind": kind, "answer_kind": answer_kind, "attribute": attribute,
            "negated": negated, "former": former,
            "hops": [{"phrase": h[0], "subject": h[1], "role": h[2] if len(h) > 2 else None,
                      "gender": h[3] if len(h) > 3 else None} for h in hops]}


class FrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.graph = silver_graph()
        cls.index = resolve.NameIndex(cls.graph)
        cls.evidence = staticmethod(frame.graph_evidence(cls.graph, cls.ontology))

    def parse(self, question, answer):
        return frame.frame_parse(question, FakeClient(answer), self.ontology, self.index, self.evidence)

    def test_direction_comes_from_who_is_the_subject(self):
        plan = self.parse("Phạm Nhật Vượng làm việc ở đâu?", extraction("Phạm Nhật Vượng", ("làm việc ở", "known")))
        self.assertEqual(plan.chain, ["works_for"])
        plan = self.parse("Những ai giữ chức vụ tại Vingroup?", extraction("Vingroup", ("giữ chức vụ tại", "answer")))
        self.assertEqual(plan.chain, ["^works_for"])
        plan = self.parse("Ai từng thi đấu cho Hoàng Anh Gia Lai?",
                          extraction("Hoàng Anh Gia Lai", ("thi đấu cho", "answer")))
        self.assertEqual(plan.chain, ["^plays_for"])

    def test_several_hops_are_filled_in_order(self):
        plan = self.parse("Những ai làm việc ở các công ty con của Vingroup?",
                          extraction("Vingroup", ("công ty con", "answer"), ("làm việc ở", "answer")))
        self.assertEqual(plan.chain, ["^subsidiary_of", "^works_for"])

    def test_graph_edges_settle_words_that_fit_two_relations(self):
        # "thuộc hệ thống" hợp cả part_of và subsidiary_of theo chữ; cạnh thật trong graph quyết định
        plan = self.parse("Những trường nào thuộc hệ thống của công ty con của Vingroup?",
                          extraction("Vingroup", ("công ty con", "answer"), ("thuộc hệ thống", "answer"),
                                     answer_kind="trường"))
        self.assertEqual(plan.chain, ["^subsidiary_of", "^part_of"])

    def test_lexicon_phrase_of_two_steps(self):
        plan = self.parse("Phạm Thanh Thúy có những đồng nghiệp nào cùng làm tại một công ty?",
                          extraction("Phạm Thanh Thúy", ("đồng nghiệp", "answer")))
        self.assertEqual(plan.chain, ["works_for", "^works_for"])

    def test_role_on_the_edge_becomes_a_filter(self):
        values = {v["key"] for v in edgefilter.values_of(self.graph) if v["relation"] == "works_for"}
        role = next(iter(sorted(values)))
        question = f"Ai là {role} của Vingroup?"
        plan = self.parse(question, extraction("Vingroup", ("của", "answer", role)))
        self.assertEqual(plan.chain, ["^works_for"])
        self.assertEqual([(f["step"], edgefilter.key(f["value"])) for f in plan.filters], [(0, role)])

    def test_words_not_in_the_question_are_refused(self):
        with self.assertRaisesRegex(frame.FrameError, "không có trong câu hỏi"):
            self.parse("Ai làm việc ở Vingroup?", extraction("FPT", ("làm việc ở", "answer")))
        with self.assertRaisesRegex(frame.FrameError, "không có trong câu hỏi"):
            self.parse("Ai làm việc ở Vingroup?", extraction("Vingroup", ("sở hữu", "answer")))

    def test_negated_former_and_out_of_scope_are_not_answered(self):
        with self.assertRaises(nl.OutOfScope):
            self.parse("Ai không làm việc ở Vingroup?", extraction("Vingroup", ("làm việc ở", "answer"), negated=True))
        with self.assertRaises(nl.OutOfScope):
            self.parse("Thời tiết hôm nay thế nào?", {"intent": "out_of_scope"})

    def test_overview_and_attribute(self):
        plan = self.parse("Vingroup là gì?", extraction("Vingroup", intent="overview"))
        self.assertEqual((plan.intent, plan.chain), ("overview", []))
        plan = self.parse("Phạm Nhật Vượng sinh năm nào?",
                          extraction("Phạm Nhật Vượng", intent="attribute", attribute="sinh năm"))
        self.assertEqual((plan.intent, plan.attribute), ("attribute", "birth"))

    def test_parse_mode_and_log(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "frames.jsonl")
            with mock.patch.dict(os.environ, {frame.LOG_ENV: path}):
                plan, errors = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ontology,
                                        FakeClient(extraction("Phạm Nhật Vượng", ("làm việc ở", "known"))), "frame")
            self.assertEqual((plan.parser, plan.chain, errors), ("frame", ["works_for"], []))
            with open(path, encoding="utf-8") as lines:
                row = json.loads(lines.readline())
            self.assertEqual(row["frame"]["hops"][0]["phrase"], "làm việc ở")


if __name__ == "__main__":
    unittest.main()
