"""Test sinh truy vấn multi-hop và kịch bản. Không cần database."""
import copy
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


def homonym_graph():
    """Hai người khác nhau cùng tên, cùng làm ở một công ty với người xuất phát."""
    node = lambda node_id, node_type, name: {"node_id": node_id, "node_type": node_type, "name": name,
                                             "aliases": [], "attributes": {}, "source_ids": [], "external": False}
    rel = lambda source, target: {"relation_type": "works_for", "source_id": source, "target_id": target,
                                  "attributes": {}, "provenance": []}
    return {"nodes": [node("p-start", "Person", "Người Xuất Phát"), node("p-a", "Person", "Nguyễn Văn Hùng"),
                      node("p-b", "Person", "Nguyễn Văn Hùng"), node("c-1", "Company", "Công ty Một")],
            "relationships": [rel("p-start", "c-1"), rel("p-a", "c-1"), rel("p-b", "c-1")]}


def parallel_edge_graph():
    """Một người có hai cạnh works_for tới cùng công ty (khác start_date): hai quan hệ riêng theo contract."""
    node = lambda node_id, node_type, name: {"node_id": node_id, "node_type": node_type, "name": name,
                                             "aliases": [], "attributes": {}, "source_ids": [], "external": False}
    rel = lambda relation, source, target, start=None: {"relation_type": relation, "source_id": source,
                                                         "target_id": target, "attributes": {"start_date": start},
                                                         "provenance": []}
    return {"nodes": [node("g", "Company", "Tập đoàn"), node("a", "Company", "Công ty A"),
                      node("b", "Company", "Công ty B"), node("x", "Person", "Người X"), node("y", "Person", "Người Y")],
            "relationships": [rel("subsidiary_of", "a", "g"), rel("subsidiary_of", "b", "g"),
                              rel("works_for", "x", "a"), rel("works_for", "x", "a", "2017"),  # song song
                              rel("works_for", "y", "a"), rel("works_for", "y", "b")]}


def names(rows):
    return [r["name"] for r in rows]


class CypherTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(FIXTURES)

    def test_forward_cypher(self):
        cypher = query.chain_to_cypher(["works_for"], {"person": "A"}, self.ontology)
        self.assertIn("(s:`Person`)-[:`works_for`]->(t:`Company`)", cypher)
        self.assertIn("(s.name = $person OR $person IN s.aliases)", cypher)

    def test_every_position_gets_type_label(self):
        cypher = query.chain_to_cypher(["works_for", "^subsidiary_of", "develops"], {"person": "A"}, self.ontology)
        self.assertIn("(s:`Person`)-[:`works_for`]->(:`Company`)<-[:`subsidiary_of`]-(:`Company`)"
                      "-[:`develops`]->(t:`Project`)", cypher)

    def test_several_types_become_label_expression(self):
        ontology = copy.deepcopy(self.ontology)
        ontology.relations["works_for"]["target"]["types"] = ["Company", "Organization"]
        cypher = query.chain_to_cypher(["works_for"], {"person": "A"}, ontology)
        self.assertIn("(t:`Company`|`Organization`)", cypher)

    def test_next_step_narrows_the_types(self):
        ontology = copy.deepcopy(self.ontology)
        ontology.relations["works_for"]["target"]["types"] = ["Company", "Organization"]
        cypher = query.chain_to_cypher(["works_for", "develops"], {"person": "A"}, ontology)
        self.assertIn("-[:`works_for`]->(:`Company`)-[:`develops`]->", cypher)

    def test_ill_typed_chain_is_rejected(self):
        # works_for dẫn tới Company, hosts phải xuất phát từ Project.
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["works_for", "hosts"], {"person": "A"}, self.ontology)

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["studied_at"], {"person": "A"}, self.ontology)

    def test_symmetric_relation_has_no_arrow(self):
        cypher = query.chain_to_cypher(["spouse_of"], {"person": "A"}, self.ontology)
        self.assertIn("-[:`spouse_of`]-(t:`Person`)", cypher)
        self.assertNotIn("->", cypher.splitlines()[0])

    def test_node_id_param_matches_node_id(self):
        cypher = query.chain_to_cypher(["works_for"], {"node_id": "x"}, self.ontology)
        self.assertIn("WHERE s.node_id = $node_id AND t <> s", cypher)

    def test_returns_node_id_and_name(self):
        cypher = query.chain_to_cypher(["works_for"], {"person": "A"}, self.ontology)
        self.assertIn("RETURN DISTINCT t.node_id AS node_id, t.name AS name", cypher)

    def test_params_must_have_exactly_one_key(self):
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["works_for"], {}, self.ontology)

    def test_unsafe_relation_name_is_not_injected(self):
        ontology = copy.deepcopy(self.ontology)
        ontology.relations["x`) DETACH DELETE (n"] = ontology.relations["works_for"]
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["x`) DETACH DELETE (n"], {"p": "A"}, ontology)

    def test_unsafe_param_name_is_not_injected(self):
        with self.assertRaises(ValueError):
            query.chain_to_cypher(["works_for"], {"p OR true": "A"}, self.ontology)


class OracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph, cls.ontology = fixture_graph()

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
            self.assertEqual(names(query.traverse(self.graph, list(chain), params, self.ontology)), expected, chain)

    def test_alias_finds_start_node(self):
        got = query.traverse(self.graph, ["works_for"], {"person": "Phạm Nhật Vượng (Vingroup)"}, self.ontology)
        self.assertEqual(names(got), ["Vingroup"])

    def test_node_id_finds_start_node(self):
        start = next(n["node_id"] for n in self.graph["nodes"] if n["name"] == "Phạm Nhật Vượng")
        got = query.traverse(self.graph, ["works_for"], {"node_id": start}, self.ontology)
        self.assertEqual(names(got), ["Vingroup"])

    def test_same_relation_is_not_reused_within_one_path(self):
        # Cùng ngữ nghĩa với Cypher: đi xuôi rồi đi ngược cùng một cạnh không quay về chính mình.
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"person": "Nguyễn Văn Mẫu"}, self.ontology)
        self.assertNotIn("Nguyễn Văn Mẫu", names(got))

    def test_prebuilt_index_gives_same_answer(self):
        chain, params = ["works_for", "^subsidiary_of", "develops"], {"person": "Phạm Nhật Vượng"}
        index = query.adjacency(self.graph)
        self.assertEqual(query.traverse(self.graph, chain, params, self.ontology, index),
                         query.traverse(self.graph, chain, params, self.ontology))

    def test_every_supported_scenario_matches_expected_on_oracle(self):
        scenarios = yaml.safe_load((ROOT / "queries" / "scenarios.yaml").read_text(encoding="utf-8"))
        supported = [s for s in scenarios if s["status"] == "supported"]
        self.assertGreaterEqual(len(supported), 5)
        for s in supported:
            got = query.traverse(self.graph, s["relation_chain"], s["params"], self.ontology)
            self.assertTrue(query.matches_expected(s["expected"], got), s["id"])

    def test_stored_query_equals_generated_query(self):
        scenarios = yaml.safe_load((ROOT / "queries" / "scenarios.yaml").read_text(encoding="utf-8"))
        for s in (s for s in scenarios if s["status"] == "supported"):
            self.assertEqual(s["query"], query.chain_to_cypher(s["relation_chain"], s["params"], self.ontology), s["id"])


class ParallelEdgeTest(unittest.TestCase):
    """Cạnh song song không được dùng để quay lại node vừa đi qua."""

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(ROOT / "eval" / "graph" / "silver")
        cls.parallel = parallel_edge_graph()

    def chain(self):
        return ["^subsidiary_of", "^works_for", "works_for"]

    def test_oracle_does_not_return_to_the_company_it_came_from(self):
        # Người X chỉ làm ở A (hai cạnh): "còn làm ở đâu" không được trả lại A. Người Y làm ở A và B.
        got = query.traverse(self.parallel, self.chain(), {"node_id": "g"}, self.ontology)
        self.assertEqual(names(got), ["Công ty A", "Công ty B"])  # nhờ Y; X không đóng góp thêm gì

    def test_oracle_without_the_other_person_returns_nothing(self):
        graph = {**self.parallel, "relationships": [r for r in self.parallel["relationships"]
                                                    if r["source_id"] != "y"]}
        got = query.traverse(graph, self.chain(), {"node_id": "g"}, self.ontology)
        self.assertEqual(names(got), [])  # trước khi sửa: trả "Công ty A" qua cạnh song song

    def test_cypher_has_matching_distinct_condition(self):
        cypher = query.chain_to_cypher(self.chain(), {"node_id": "g"}, self.ontology)
        self.assertIn("MATCH p = ", cypher)
        self.assertIn("NOT (startNode(relationships(p)[1]) = startNode(relationships(p)[2])", cypher)

    def test_chain_without_repeated_relation_is_unchanged(self):
        cypher = query.chain_to_cypher(["works_for"], {"node_id": "g"}, self.ontology)
        self.assertNotIn("relationships(p)", cypher)
        self.assertTrue(cypher.startswith("MATCH (s:"))


class HomonymTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph, cls.ontology = homonym_graph(), load_ontology(FIXTURES)

    def test_two_nodes_with_same_name_are_two_results(self):
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"person": "Người Xuất Phát"}, self.ontology)
        self.assertEqual(got, [{"node_id": "p-a", "name": "Nguyễn Văn Hùng"},
                               {"node_id": "p-b", "name": "Nguyễn Văn Hùng"}])

    def test_expected_counts_each_homonym(self):
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"person": "Người Xuất Phát"}, self.ontology)
        self.assertTrue(query.matches_expected(["Nguyễn Văn Hùng", "Nguyễn Văn Hùng"], got))
        self.assertFalse(query.matches_expected(["Nguyễn Văn Hùng"], got))

    def test_expected_by_node_id(self):
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"person": "Người Xuất Phát"}, self.ontology)
        self.assertTrue(query.matches_expected(["p-a", "p-b"], got))
        self.assertTrue(query.matches_expected(["p-a", "Nguyễn Văn Hùng"], got))
        self.assertFalse(query.matches_expected(["p-a", "p-c"], got))
        self.assertFalse(query.matches_expected(["p-a"], got))

    def test_start_by_name_uses_every_homonym(self):
        got = query.traverse(self.graph, ["works_for"], {"person": "Nguyễn Văn Hùng"}, self.ontology)
        self.assertEqual(names(got), ["Công ty Một"])

    def test_start_by_node_id_picks_one_homonym(self):
        got = query.traverse(self.graph, ["works_for", "^works_for"], {"node_id": "p-a"}, self.ontology)
        self.assertEqual([r["node_id"] for r in got], ["p-b", "p-start"])


if __name__ == "__main__":
    unittest.main()
