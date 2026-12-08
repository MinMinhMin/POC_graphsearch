"""Plan.route và Plan.spans: tầng nào của chế độ rank đã chốt kế hoạch, và đoạn chữ bộ luật nhận ra (cho giao diện tô)."""
import math
import unittest

from contract.validate import load_ontology
from src.graph import nl, resolve
from src.graph.tests.test_nl import SILVER, FakeClient, silver_graph
from src.ui import data


class RouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def parse(self, question, client=None, **options):
        return nl.parse(question, self.index, self.ontology, client, mode="rank", **options)[0]

    def marked(self, plan):
        return [(s["kind"], s["text"]) for s in plan.spans]

    def test_rule_reading_carries_the_words_the_rules_saw(self):
        plan = self.parse("Phạm Nhật Vượng làm việc ở đâu?")
        self.assertEqual((plan.route["stage"], plan.route["rule_used"]), ("ranker", True))
        self.assertGreaterEqual(plan.route["margin"], plan.route["threshold"])
        self.assertEqual(self.marked(plan), [("entity", "Phạm Nhật Vượng"), ("relation", "làm việc")])

    def test_attribute_words_are_marked(self):
        plan = self.parse("Phạm Nhật Vượng sinh năm nào?")
        self.assertEqual(self.marked(plan), [("entity", "Phạm Nhật Vượng"), ("attribute", "sinh năm")])

    def test_llm_choice_that_differs_from_the_rules_has_no_marked_words(self):
        client = FakeClient({"choice": "NONE", "reason": "không khớp"}, {"choice": "NONE", "reason": "không khớp"},
                            {"intent": "relation", "entity": "Phạm Nhật Vượng", "chain": ["owns"], "explanation": "x"})
        plan = self.parse("Phạm Nhật Vượng làm việc ở đâu?", client, margin_threshold=0.99)
        self.assertEqual((plan.route["stage"], plan.route["why"], plan.route["rule_used"]), ("llm", "none_chosen", False))
        self.assertEqual(plan.spans, [])

    def test_llm_choice_that_agrees_with_the_rules_keeps_marked_words(self):
        class ChoiceClient:
            def complete_json_meta(self, system, user, top_logprobs=5):
                return {"choice": "P1"}, [{"token": "P1", "logprob": math.log(0.9), "top": [("P1", math.log(0.9))]}]

        plan = self.parse("Phạm Nhật Vượng làm việc ở đâu?", ChoiceClient(), margin_threshold=0.99)
        self.assertEqual((plan.route["stage"], plan.route["rule_used"]), ("ranker_e", True))
        self.assertTrue(plan.spans)

    def test_rules_mode_route_comes_from_the_parser(self):
        plan = nl.parse("Phạm Nhật Vượng làm việc ở đâu?", self.index, self.ontology, mode="rules")[0]
        self.assertEqual(plan.as_dict()["route"], {"stage": "rules", "rule_used": True})


class RouteStepsTest(unittest.TestCase):
    def states(self, route, mode="rank", use_llm=True):
        return [s["state"] for s in data.route_steps(route, mode, use_llm)["steps"]]

    def test_exactly_the_deciding_step_is_marked_won(self):
        auto = {"stage": "ranker", "margin": 0.9, "threshold": 0.45, "rule_used": True, "rule_read": True}
        self.assertEqual(self.states(auto), ["passed", "won", "idle", "idle", "idle"])
        self.assertEqual(self.states(auto, use_llm=False), ["passed", "won", "idle", "off", "off"])
        chosen = {"stage": "ranker_e", "margin": 0.1, "threshold": 0.45, "options": 5, "why": "low_margin"}
        self.assertEqual(self.states(chosen), ["passed", "passed", "idle", "won", "idle"])
        self.assertIn("1 trong 5", data.route_steps(chosen, "rank", True)["title"])
        self.assertEqual(self.states({"stage": "llm", "why": "none_chosen"}), ["passed", "passed", "idle", "passed", "won"])
        self.assertEqual(self.states({"stage": "llm", "why": "no_entity"}), ["passed", "idle", "idle", "idle", "won"])
        self.assertEqual(self.states({"stage": "rules", "why": "guard", "rule_used": True}),
                         ["won", "passed", "idle", "idle", "idle"])

    def test_nearest_example_step(self):
        knn = {"stage": "knn", "margin": 0.2, "threshold": 0.45, "knn": {"sim": 0.8, "share": 1.0, "accepted": True},
               "neighbours": [{"q": "Ai là thầy của [ENTITY]?", "chain": ["^mentor_of"], "sim": 0.8}]}
        shown = data.route_steps(knn, "rank", True)
        self.assertEqual([s["state"] for s in shown["steps"]], ["passed", "passed", "won", "idle", "idle"])
        self.assertIn("Ai là thầy của [ENTITY]?", shown["steps"][2]["note"])
        rejected = {"stage": "ranker_e", "options": 4, "knn": {"sim": 0.4, "share": 0.6, "accepted": False}}
        self.assertEqual(self.states(rejected), ["passed", "passed", "passed", "won", "idle"])

    def test_llm_only_mode_has_one_step(self):
        self.assertEqual(self.states({"stage": "llm"}, mode="llm"), ["won"])

    def test_marked_question_keeps_the_whole_text_and_skips_stale_spans(self):
        question = "Ai làm việc tại Vingroup?"
        spans = [{"start": 16, "end": 24, "kind": "entity", "text": "Vingroup"},
                 {"start": 3, "end": 11, "kind": "relation", "text": "làm việc"},
                 {"start": 0, "end": 2, "kind": "relation", "text": "không khớp"}]
        parts = data.marked_question(question, spans)
        self.assertEqual("".join(text for text, _ in parts), question)
        self.assertEqual([p for p in parts if p[1]], [["làm việc", "relation"], ["Vingroup", "entity"]])


if __name__ == "__main__":
    unittest.main()
