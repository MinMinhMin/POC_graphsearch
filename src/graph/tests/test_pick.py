"""Test danh sách bước có chiều của pick.py (menu hướng E của ranker). Không cần mạng hay database."""
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import pick

ROOT = Path(__file__).resolve().parents[3]
MOCKB = ROOT / "eval" / "graph" / "mockb"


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

    def test_unknown_relation_falls_back_to_relation_labels(self):
        self.assertEqual(pick._labels("works_for", None), pick.STEP_NOUNS["works_for"])
        self.assertEqual(pick._labels("made_up_relation", None)[0], "made up relation")


if __name__ == "__main__":
    unittest.main()
