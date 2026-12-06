"""Danh sách quan hệ người – người và câu hỏi gửi Jev."""
import unittest

import yaml

from src.relation import relations
from src.relation.tests.support import ROOT


class List(unittest.TestCase):
    def test_every_kind_the_pipeline_writes_is_declared_for_two_people_in_the_ontology(self):
        declared = {item["name"]: item for item in
                    yaml.safe_load((ROOT / "ontology" / "relation_types.yaml").read_text(encoding="utf-8"))}
        self.assertEqual(len(relations.KINDS), 16)
        for name, kind in relations.KINDS.items():
            with self.subTest(name):
                self.assertIn(name, declared)
                self.assertEqual(declared[name]["symmetric"], kind.symmetric)
                self.assertEqual([declared[name][side]["types"] for side in ("source", "target")],
                                 [["Person"], ["Person"]])

    def test_a_directed_kind_is_offered_both_ways_and_a_symmetric_one_once(self):
        for name, kind in relations.KINDS.items():
            sides = sorted(str(side) for _, found, side in relations.OPTIONS if found == name)
            self.assertEqual(sides, ["None"] if kind.symmetric else ["A", "B"], name)

    def test_the_local_model_labels_name_known_kinds(self):
        self.assertLessEqual(set(relations.LOCAL_LABELS.values()), set(relations.KINDS))
        self.assertEqual(len(relations.LOCAL_LABELS), 14)


class Questions(unittest.TestCase):
    def test_the_yes_no_question_carries_only_the_passage_and_the_two_names(self):
        self.assertEqual(relations.gate_question("An là bạn của Bình.", "An", "Bình"),
                         {"type": "noul",
                          "instructions": "An là bạn của Bình.\nA: An. B: Bình. Có quan hệ trực tiếp?"})

    def test_the_type_question_offers_every_option_and_the_three_ways_to_say_none(self):
        asked = relations.type_question("Đoạn.", "An", "Bình")
        self.assertEqual((asked["type"], asked["instructions"]), ("choice", "Đoạn.\nA: An. B: Bình."))
        self.assertEqual(len(asked["criteria"]), 27)
        self.assertEqual(list(asked["criteria"])[-3:], ["không quan hệ", "cùng một người", "không phải người"])

    def test_the_answer_is_the_likeliest_relation_and_the_chance_that_there_is_one(self):
        found = relations.read_type({"A thầy B": 0.4, "B thầy A": 0.5, "không quan hệ": 0.1})
        self.assertEqual((found["kind"], found["source"], found["probability"], found["relation_sum"]),
                         ("mentor_of", "B", 0.5, 0.9))
        self.assertEqual(found["top"][:2], [["B thầy A", 0.5], ["A thầy B", 0.4]])

    def test_a_symmetric_answer_has_no_source(self):
        self.assertEqual(relations.read_type({"bạn bè": 0.99})["source"], None)


if __name__ == "__main__":
    unittest.main()
