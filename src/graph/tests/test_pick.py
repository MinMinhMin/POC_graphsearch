"""Test bộ phân tích pick (src/graph/pick.py). Không cần mạng hay database: LLM giả, chỉ mục tên dựng từ silver."""
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import nl, pick, query, resolve
from src.graph.tests.test_nl import FakeClient, silver_graph

ROOT = Path(__file__).resolve().parents[3]
SILVER = ROOT / "eval" / "graph" / "silver"
MOCKB = ROOT / "eval" / "graph" / "mockb"


def step_id(ontology, step):
    return next(v["id"] for v in pick.vocabulary(ontology) if v["step"] == step)


class VocabularyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(MOCKB)

    def test_every_relation_has_both_directions_except_symmetric(self):
        steps = {v["step"] for v in pick.vocabulary(self.ontology)}
        for name, rel in self.ontology.relations.items():
            self.assertIn(name, steps)
            self.assertEqual("^" + name in steps, not rel.get("symmetric"), name)

    def test_ids_are_unique_and_stable(self):
        first = [(v["id"], v["step"]) for v in pick.vocabulary(self.ontology)]
        again = [(v["id"], v["step"]) for v in pick.vocabulary(load_ontology(MOCKB))]
        self.assertEqual(first, again)
        self.assertEqual(len({i for i, _ in first}), len(first))

    def test_labels_name_the_result_so_direction_is_in_the_label(self):
        by_step = {v["step"]: v for v in pick.vocabulary(self.ontology)}
        self.assertEqual(by_step["subsidiary_of"]["label"], "công ty mẹ")
        self.assertEqual(by_step["^subsidiary_of"]["label"], "công ty con")
        self.assertEqual(by_step["works_for"]["dst"], ["Company", "Organization", "School"])
        self.assertEqual(by_step["^works_for"]["src"], ["Company", "Organization", "School"])

    def test_prompt_lists_all_steps_and_has_no_technical_arrow_syntax(self):
        text = pick.vocabulary_prompt(self.ontology)
        for v in pick.vocabulary(self.ontology):
            self.assertIn(f"{v['id']} | {v['label']} |", text)
        self.assertNotIn("^", text)  # LLM không được thấy ký hiệu chiều
        self.assertNotIn("works_for", text)

    def group(self, node_type):
        """Các dòng bước dưới tiêu đề 'Đang ở <loại>:' của prompt."""
        lines = pick.vocabulary_prompt(self.ontology).splitlines()
        start = lines.index(f"Đang ở {node_type}:") + 1
        out = []
        for line in lines[start:]:
            if not line.startswith("  S"):
                break
            out.append(line.strip().split(" | ")[0])
        return out

    def test_steps_are_grouped_by_the_node_type_they_start_from(self):
        ids = lambda *steps: {step_id(self.ontology, s) for s in steps}
        self.assertEqual(set(self.group("Event")), ids("^participates_in", "^organizes", "^hosts"))
        self.assertNotIn(step_id(self.ontology, "organizes"), self.group("Event"))  # organizes đi từ Company hoặc Organization
        self.assertIn(step_id(self.ontology, "organizes"), self.group("Company"))
        self.assertIn(step_id(self.ontology, "organizes"), self.group("Organization"))
        self.assertNotIn(step_id(self.ontology, "organizes"), self.group("Person"))
        # bước đi từ nhiều loại node có mặt ở mọi nhóm của các loại đó
        for node_type in ("Company", "Organization", "School"):
            self.assertIn(step_id(self.ontology, "^works_for"), self.group(node_type))

    def test_every_step_appears_under_each_of_its_source_types(self):
        for v in pick.vocabulary(self.ontology):
            for node_type in v["src"]:
                self.assertIn(v["id"], self.group(node_type), (v["id"], node_type))

    def test_group_lines_show_the_result_type_after_an_arrow(self):
        text = pick.vocabulary_prompt(self.ontology)
        self.assertIn(f"  {step_id(self.ontology, '^participates_in')} | người tham gia sự kiện đó | → Person", text)

    def test_examples_use_real_ids(self):
        text = pick.vocabulary_prompt(self.ontology)
        self.assertIn(f'"steps": ["{step_id(self.ontology, "studied_at")}", "{step_id(self.ontology, "^studied_at")}"]', text)

    def test_unknown_relation_falls_back_to_relation_labels(self):
        self.assertEqual(pick._labels("works_for", None), pick.STEP_NOUNS["works_for"])
        self.assertEqual(pick._labels("made_up_relation", None)[0], "made up relation")


class DecodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(MOCKB)
        cls.decode = staticmethod(pick.decoder(cls.ontology))

    def test_ids_become_chain(self):
        ids = [step_id(self.ontology, "studied_at"), step_id(self.ontology, "^studied_at")]
        self.assertEqual(self.decode({"steps": ids}), (["studied_at", "^studied_at"], None))

    def test_ids_are_case_insensitive_and_a_bare_string_is_one_step(self):
        sid = step_id(self.ontology, "^works_for")
        self.assertEqual(self.decode({"steps": sid.lower()}), (["^works_for"], None))

    def test_chain_syntax_is_tolerated(self):
        self.assertEqual(self.decode({"steps": ["works_for", "^subsidiary_of"]})[0], ["works_for", "^subsidiary_of"])

    def test_unknown_step_is_an_error(self):
        chain, error = self.decode({"steps": ["S999"]})
        self.assertEqual(chain, [])
        self.assertIn("không có trong danh sách", error)

    def test_answer_type_must_match_end_of_chain(self):
        sid = step_id(self.ontology, "works_for")  # kết thúc ở Company, Organization hoặc School
        self.assertIsNone(self.decode({"steps": [sid], "answer_type": "Company"})[1])
        error = self.decode({"steps": [sid], "answer_type": "Person"})[1]
        self.assertIn("đang hỏi Person", error)

    def test_answer_type_is_ignored_when_missing_unknown_or_not_a_string(self):
        sid = step_id(self.ontology, "works_for")
        for value in (None, "", "Banana", ["Person"], 3):
            self.assertIsNone(self.decode({"steps": [sid], "answer_type": value})[1], value)

    def test_first_step_must_start_from_the_entity_type_and_error_lists_the_valid_steps(self):
        wrong = step_id(self.ontology, "organizes")  # đi từ Company hoặc Organization
        chain, error = self.decode({"steps": [wrong], "entity_type": "Event"})
        self.assertEqual(chain, ["organizes"])
        self.assertIn("bước 1", error)
        self.assertIn("đang ở Event", error)
        for step in ("^participates_in", "^organizes", "^hosts"):  # các bước thật sự đi được từ Event
            self.assertIn(step_id(self.ontology, step), error)
        self.assertNotIn(wrong + " (", error.split("các bước đi tiếp được từ đó:")[1])

    def test_a_step_that_fits_the_entity_type_passes(self):
        sid = step_id(self.ontology, "^participates_in")
        self.assertEqual(self.decode({"steps": [sid], "entity_type": "Event", "answer_type": "Person"}), (["^participates_in"], None))

    def test_later_step_must_start_from_what_the_previous_step_returned(self):
        # S: works_for ra Company/Organization/School; plays_for đi từ Person, nên không nối được
        chain, error = self.decode({"steps": [step_id(self.ontology, "works_for"), step_id(self.ontology, "plays_for")],
                                    "entity_type": "Person"})
        self.assertIn("bước 2", error)
        self.assertIn("Company/Organization/School", error)

    def test_unknown_or_missing_entity_type_skips_the_check(self):
        steps = [step_id(self.ontology, "organizes")]
        for value in (None, "", "Banana", ["Event"], 3):
            self.assertIsNone(self.decode({"steps": steps, "entity_type": value})[1], value)

    def test_empty_steps(self):
        self.assertEqual(self.decode({"steps": []}), ([], None))
        self.assertEqual(self.decode({}), ([], None))


class PickParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(SILVER)
        cls.index = resolve.NameIndex(silver_graph())

    def sid(self, step):
        return step_id(self.ontology, step)

    def parse(self, client, question="Những người làm việc cho Vingroup?"):
        return pick.pick_parse(question, client, self.ontology, self.index)

    def test_plan_from_ids(self):
        client = FakeClient({"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "reading": "x",
                             "steps": [self.sid("^works_for")], "answer_type": "Person", "explanation": "x"})
        plan = self.parse(client)
        self.assertEqual((plan.entity, plan.chain, plan.parser), ("Vingroup", ["^works_for"], "pick"))

    def test_prompt_sent_to_llm_has_vocabulary_and_question(self):
        client = FakeClient({"intent": "overview", "entity": "Vingroup", "steps": []})
        self.parse(client, "Vingroup là gì?")
        self.assertIn("Danh sách bước", client.calls[0])
        self.assertTrue(client.calls[0].rstrip().endswith("Câu hỏi: Vingroup là gì?"))

    def test_wrong_direction_is_caught_by_answer_type_and_retried_once(self):
        client = FakeClient(
            {"intent": "relation", "entity": "Vingroup", "steps": [self.sid("works_for")], "answer_type": "Person"},
            {"intent": "relation", "entity": "Vingroup", "steps": [self.sid("^works_for")], "answer_type": "Person"})
        plan = self.parse(client)
        self.assertEqual(plan.chain, ["^works_for"])
        self.assertEqual(len(client.calls), 2)
        self.assertIn("đang hỏi Person", client.calls[1])  # lần hai báo đúng lỗi cho LLM

    def test_wrong_first_step_is_retried_with_the_valid_steps_listed(self):
        client = FakeClient(
            {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "steps": [self.sid("works_for")]},
            {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "steps": [self.sid("^works_for")],
             "answer_type": "Person"})
        plan = self.parse(client)
        self.assertEqual(plan.chain, ["^works_for"])
        self.assertIn("các bước đi tiếp được từ đó", client.calls[1])
        self.assertIn(self.sid("^works_for"), client.calls[1])

    def test_two_wrong_answers_raise_parse_error(self):
        bad = {"intent": "relation", "entity": "Vingroup", "steps": ["S999"]}
        with self.assertRaises(nl.ParseError):
            self.parse(FakeClient(bad, bad))

    def test_out_of_scope(self):
        client = FakeClient({"intent": "out_of_scope", "entity": "", "steps": [], "explanation": "thời tiết"})
        with self.assertRaises(nl.OutOfScope):
            self.parse(client, "Hôm nay trời mưa không?")

    def test_attribute_and_overview_keep_empty_chain(self):
        plan = self.parse(FakeClient({"intent": "attribute", "entity": "Phạm Nhật Vượng", "steps": [],
                                      "attribute": "birth"}), "Phạm Nhật Vượng sinh năm nào?")
        self.assertEqual((plan.intent, plan.chain, plan.attribute), ("attribute", [], "birth"))

    def test_entity_must_exist_in_graph(self):
        bad = {"intent": "relation", "entity": "Không Có Ai", "steps": [self.sid("works_for")]}
        with self.assertRaises(nl.ParseError):
            self.parse(FakeClient(bad, bad))

    def test_first_step_must_fit_entity_type(self):
        # Vingroup là công ty: bước works_for cần node loại Person
        bad = {"intent": "relation", "entity": "Vingroup", "steps": [self.sid("works_for")]}
        with self.assertRaises(nl.ParseError):
            self.parse(FakeClient(bad, bad))

    def test_chain_is_runnable_by_query_layer(self):
        client = FakeClient({"intent": "relation", "entity": "Vingroup",
                             "steps": [self.sid("^subsidiary_of"), self.sid("^works_for")], "answer_type": "Person"})
        plan = self.parse(client)
        self.assertEqual(plan.chain, ["^subsidiary_of", "^works_for"])
        query.position_types(plan.chain, self.ontology)

    def test_nl_parse_routes_pick_mode(self):
        client = FakeClient({"intent": "relation", "entity": "Vingroup", "steps": [self.sid("^works_for")]})
        plan, errors = nl.parse("Ai làm việc cho Vingroup?", self.index, self.ontology, client, mode="pick")
        self.assertEqual((plan.parser, plan.chain, errors), ("pick", ["^works_for"], []))

    def test_nl_parse_pick_without_client_is_parse_error(self):
        with self.assertRaises(nl.ParseError):
            nl.parse("Ai làm việc cho Vingroup?", self.index, self.ontology, None, mode="pick")

    def test_default_llm_parse_unchanged(self):
        client = FakeClient({"entity": "Vingroup", "chain": ["^works_for"], "intent": "relation"})
        plan = nl.llm_parse("Ai làm việc cho Vingroup?", client, self.ontology, self.index)
        self.assertEqual((plan.parser, plan.chain), ("llm", ["^works_for"]))


if __name__ == "__main__":
    unittest.main()
