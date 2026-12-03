"""Test sinh truy vấn multi-hop và kịch bản. Không cần database."""
import unittest
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import build, query

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures"


def fixture_graph():
    state = build.empty_state()
    for directory in (FIXTURES, FIXTURES / "update"):
        batch, _ = build.read_batch(directory)
        state = build.apply_batch(state, batch)
    ontology = load_ontology(FIXTURES)
    return build.build_graph(state, ontology)[0], ontology


class QueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph, cls.ontology = fixture_graph()

    def test_forward_cypher(self):
        cypher = query.chain_to_cypher(["works_for"], {"person": "A"}, self.ontology)
        self.assertIn("(s:Entity:`Person`)-[:`works_for`]->(t:Entity)", cypher)
        self.assertIn("$person", cypher)

    def test_reverse_step_uses_left_arrow(self):
        cypher = query.chain_to_cypher(["works_for", "^subsidiary_of", "develops"], {"person": "A"}, self.ontology)
        self.assertIn("-[:`works_for`]->(:Entity)<-[:`subsidiary_of`]-(:Entity)-[:`develops`]->(t:Entity)", cypher)

    def test_symmetric_relation_has_no_arrow(self):
        cypher = query.chain_to_cypher(["spouse_of"], {"person": "A"}, self.ontology)
        self.assertIn("-[:`spouse_of`]-(t:Entity)", cypher)
        self.assertNotIn("->", cypher.splitlines()[0])

    def test_params_must_have_exactly_one_key(self):
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["works_for"], {}, self.ontology)

    def test_unsafe_relation_name_is_not_injected(self):
        ontology = load_ontology(FIXTURES)
        ontology.relations["x`) DETACH DELETE (n"] = ontology.relations["works_for"]
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["x`) DETACH DELETE (n"], {"p": "A"}, ontology)

    def test_oracle_answers(self):
        cases = [
            (("works_for",), {"person": "Phạm Nhật Vượng"}, ["Vingroup"]),
            (("spouse_of",), {"person": "Phạm Nhật Vượng"}, ["Phạm Thu Hương"]),
            (("spouse_of",), {"person": "Phạm Thu Hương"}, ["Phạm Nhật Vượng"]),
            (("works_for", "^works_for"), {"person": "Phạm Nhật Vượng"}, ["Phạm Thu Hương"]),
            (("works_for", "^subsidiary_of", "develops", "hosts"), {"person": "Phạm Nhật Vượng"},
             ["hội chợ", "nhạc nước"]),
        ]
        for chain, params, expected in cases:
            self.assertEqual(query.traverse(self.graph, list(chain), params, self.ontology), expected, chain)

    def test_alias_finds_start_node(self):
        got = query.traverse(self.graph, ["works_for"], {"person": "Phạm Nhật Vượng (Vingroup)"}, self.ontology)
        self.assertEqual(got, ["Vingroup"])

    def test_same_relation_is_not_reused_within_one_path(self):
        # Cùng ngữ nghĩa với Cypher: đi xuôi rồi đi ngược cùng một cạnh không quay về chính mình.
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"person": "Nguyễn Văn Mẫu"}, self.ontology)
        self.assertNotIn("Nguyễn Văn Mẫu", got)

    def test_every_supported_scenario_matches_expected_on_oracle(self):
        scenarios = yaml.safe_load((ROOT / "queries" / "scenarios.yaml").read_text(encoding="utf-8"))
        supported = [s for s in scenarios if s["status"] == "supported"]
        self.assertGreaterEqual(len(supported), 5)
        for s in supported:
            got = query.traverse(self.graph, s["relation_chain"], s["params"], self.ontology)
            self.assertEqual(got, sorted(s["expected"]), s["id"])

    def test_stored_query_equals_generated_query(self):
        scenarios = yaml.safe_load((ROOT / "queries" / "scenarios.yaml").read_text(encoding="utf-8"))
        for s in (s for s in scenarios if s["status"] == "supported"):
            self.assertEqual(s["query"], query.chain_to_cypher(s["relation_chain"], s["params"], self.ontology), s["id"])


if __name__ == "__main__":
    unittest.main()
