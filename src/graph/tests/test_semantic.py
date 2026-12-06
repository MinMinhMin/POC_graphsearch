"""Semantic layer (src/graph/semantic.py, src/graph/lexicon.yaml): nạp, kiểm lỗi, phủ ontology."""
import tempfile
import unittest
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import nl, pick, semantic, social, vir2

ROOT = Path(__file__).resolve().parents[3]
ONTOLOGIES = ["ontology", "eval/graph/realb", "eval/graph/mockb", "eval/graph/silver", "fixtures"]


class LexiconTest(unittest.TestCase):
    def test_every_relation_of_every_ontology_in_use_has_vietnamese_labels(self):
        for directory in ONTOLOGIES:
            with self.subTest(ontology=directory):
                self.assertEqual([], semantic.missing(load_ontology(ROOT / directory)))

    def test_parsers_read_the_same_objects(self):
        self.assertIs(nl.RELATION_LABELS, semantic.RELATION_LABELS)
        self.assertIs(nl.NOUNS, semantic.ORG_NOUNS)
        self.assertIs(pick.STEP_NOUNS, semantic.STEP_NOUNS)
        self.assertIs(vir2.SEMANTIC_CONCEPTS, semantic.CONCEPTS)
        self.assertEqual(social.TERMS, semantic.PERSON_TERMS)

    def test_both_directions_only_names_known_relations(self):
        self.assertLessEqual(semantic.BOTH_DIRECTIONS, set(semantic.RELATION_LABELS))

    def _broken(self, change):
        raw = yaml.safe_load(semantic.PATH.read_text(encoding="utf-8"))
        change(raw)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lexicon.yaml"
            path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
            with self.assertRaises(semantic.LexiconError) as caught:
                semantic.load(path)
        return str(caught.exception)

    def test_unknown_relation_is_refused_with_its_place(self):
        message = self._broken(lambda raw: raw["person_terms"][0]["hops"][0].__setitem__(0, "uncle_of"))
        self.assertIn("person_terms[0]", message)
        self.assertIn("uncle_of", message)

    def test_bad_pattern_side_and_labels_are_refused(self):
        self.assertIn("org_verbs[0]", self._broken(lambda raw: raw["org_verbs"][0].__setitem__("pattern", "(làm việc")))
        self.assertIn("bên", self._broken(lambda raw: raw["person_terms"][1]["hops"][0].__setitem__(1, "left")))
        self.assertIn("relations.parent_of.step",
                      self._broken(lambda raw: raw["relations"]["parent_of"].__setitem__("step", ["con"])))


if __name__ == "__main__":
    unittest.main()
