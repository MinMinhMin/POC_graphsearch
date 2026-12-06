"""Test câu Cypher điền sẵn giá trị (query.inline_params): dán thẳng vào Neo4j Browser mà không cần :param. Không cần database."""
import re
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import engine, query

ROOT = Path(__file__).resolve().parents[3]
ontology = load_ontology(ROOT / "eval" / "graph" / "mockb")


class LiteralTest(unittest.TestCase):
    def test_scalars(self):
        self.assertEqual(query.cypher_literal(None), "null")
        self.assertEqual(query.cypher_literal(True), "true")
        self.assertEqual(query.cypher_literal(False), "false")
        self.assertEqual(query.cypher_literal(0), "0")
        self.assertEqual(query.cypher_literal(51), "51")
        self.assertEqual(query.cypher_literal(2.5), "2.5")
        self.assertEqual(query.cypher_literal("Hà Nội FC"), "'Hà Nội FC'")  # dấu tiếng Việt giữ nguyên, không \u

    def test_bool_is_not_treated_as_int(self):
        self.assertEqual(query.cypher_literal(True), "true")  # isinstance(True, int) là True: phải xét bool trước

    def test_string_escapes(self):
        self.assertEqual(query.cypher_literal("O'Brien"), r"'O\'Brien'")
        self.assertEqual(query.cypher_literal("a\\b"), r"'a\\b'")
        self.assertEqual(query.cypher_literal("a\nb\tc\rd"), r"'a\nb\tc\rd'")
        self.assertEqual(query.cypher_literal("a\x01b"), r"'a\u0001b'")
        self.assertEqual(query.cypher_literal('say "hi"'), "'say \"hi\"'")  # nháy kép không cần thoát trong nháy đơn

    def test_a_string_ending_in_backslash_cannot_swallow_the_closing_quote(self):
        self.assertEqual(query.cypher_literal("end\\"), "'end\\\\'")

    def test_collections(self):
        self.assertEqual(query.cypher_literal([1, "a", None]), "[1, 'a', null]")
        self.assertEqual(query.cypher_literal(("a", "b")), "['a', 'b']")
        self.assertEqual(query.cypher_literal({"k": [1]}), "{`k`: [1]}")

    def test_unrepresentable_values_are_errors(self):
        for value in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                query.cypher_literal(value)
        with self.assertRaises(TypeError):
            query.cypher_literal(object())


class InlineTest(unittest.TestCase):
    def test_every_parameter_is_replaced(self):
        out = query.inline_params("MATCH (s) WHERE s.id = $a AND s.x IN [$b, $a] RETURN s LIMIT $n", {"a": "x1", "b": 2, "n": 50})
        self.assertEqual(out, "MATCH (s) WHERE s.id = 'x1' AND s.x IN [2, 'x1'] RETURN s LIMIT 50")

    def test_parameter_inside_a_string_literal_is_left_alone(self):
        self.assertEqual(query.inline_params("RETURN '$x' AS a, \"$x\" AS b, $x AS c", {"x": 1}), "RETURN '$x' AS a, \"$x\" AS b, 1 AS c")

    def test_a_quote_inside_a_string_literal_does_not_end_it(self):
        self.assertEqual(query.inline_params(r"RETURN 'it\'s $x' AS a, $x AS b", {"x": 1}), r"RETURN 'it\'s $x' AS a, 1 AS b")

    def test_values_are_not_substituted_again(self):
        self.assertEqual(query.inline_params("RETURN $x, $y", {"x": "$y", "y": 2}), "RETURN '$y', 2")

    def test_missing_parameter_is_an_error_not_left_as_is(self):
        with self.assertRaises(KeyError) as error:
            query.inline_params("RETURN $x, $nope", {"x": 1})
        self.assertIn("nope", str(error.exception))

    def test_unused_parameters_are_ignored(self):
        self.assertEqual(query.inline_params("RETURN $x", {"x": 1, "extra": 2}), "RETURN 1")

    def test_text_without_parameters_is_unchanged(self):
        text = "MATCH (s:`Person`)-[:`works_for`]->(t) RETURN t"
        self.assertEqual(query.inline_params(text, {}), text)

    def test_hostile_entity_name_stays_one_string(self):
        name = "x' OR 1=1 //\n\\"
        out = query.inline_params("MATCH (s) WHERE s.name = $p RETURN s", {"p": name})
        self.assertEqual(out, "MATCH (s) WHERE s.name = 'x\\' OR 1=1 //\\n\\\\' RETURN s")
        body = out.split("= ", 1)[1].rsplit(" RETURN", 1)[0]
        self.assertTrue(re.fullmatch(r"'(?:[^'\\]|\\.)*'", body), body)  # đúng một literal, không thoát ra ngoài nháy


class GeneratedQueriesTest(unittest.TestCase):
    PARAMS = {"node_id": "n-123", "limit": 50, "paths": 5}

    def test_path_query_has_no_parameter_left_and_keeps_the_values(self):
        for chain in (["^works_for"], ["works_for", "^studied_at"], ["^participates_in", "participates_in", "^participates_in"]):
            cypher = query.chain_to_path_cypher(chain, {"node_id": "n-123"}, ontology)
            self.assertIn("$", cypher)
            out = query.inline_params(cypher, self.PARAMS)
            self.assertNotIn("$", out, chain)
            self.assertIn("s.node_id = 'n-123'", out)
            self.assertTrue(out.rstrip().endswith("LIMIT 50"), out)
            self.assertIn("ps[..5]", out)

    def test_answer_query_needs_only_the_start_node(self):
        out = query.inline_params(query.chain_to_cypher(["^works_for"], {"node_id": "n-123"}, ontology), {"node_id": "n-123"})
        self.assertNotIn("$", out)
        self.assertIn("s.node_id = 'n-123'", out)

    def test_name_anchored_query_repeats_the_name_for_the_alias_test(self):
        cypher = query.chain_to_cypher(["works_for"], {"person": "O'Hara"}, ontology)
        out = query.inline_params(cypher, {"person": "O'Hara"})
        self.assertIn(r"(s.name = 'O\'Hara' OR 'O\'Hara' IN s.aliases)", out)

    def test_neighbourhood_query(self):
        out = query.inline_params(engine.NEIGHBOURHOOD_CYPHER, {"node_id": "n-9", "limit": 50, "min_confidence": 0.5})
        self.assertIn("{node_id: 'n-9'}", out)
        self.assertTrue(out.endswith("LIMIT 50"))
        self.assertNotIn("$", out)

    def test_only_values_changed_not_the_shape_of_the_query(self):
        cypher = query.chain_to_path_cypher(["^works_for", "works_for"], {"node_id": "n-123"}, ontology)
        out = query.inline_params(cypher, self.PARAMS)
        self.assertEqual(out.replace("'n-123'", "$node_id").replace("LIMIT 50", "LIMIT $limit").replace("[..5]", "[..$paths]"), cypher)


if __name__ == "__main__":
    unittest.main()
