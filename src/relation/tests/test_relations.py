"""Danh sách quan hệ người – người và câu hỏi gửi Jev."""
import unittest

import yaml

from src.relation import relations
from src.relation.tests.support import ROOT


def declared():
    return {item["name"]: item for item in
            yaml.safe_load((ROOT / "ontology" / "relation_types.yaml").read_text(encoding="utf-8"))}


class List(unittest.TestCase):
    def test_every_kind_between_two_people_is_declared_for_people_in_the_ontology(self):
        found = declared()
        people = relations.PROFILES[("Person", "Person")]
        names = {kind for _, kind, _ in people.options}
        self.assertEqual(len(names), 16)
        for name in names:
            with self.subTest(name):
                self.assertIn(name, found)
                self.assertEqual(found[name]["symmetric"], relations.KINDS[name].symmetric)
                self.assertTrue(all("Person" in found[name][side]["types"] for side in ("source", "target")))

    def test_every_kind_has_a_title_and_a_sentence(self):
        found = declared()
        for name, kind in relations.KINDS.items():
            with self.subTest(name):
                self.assertIn(name, found)
                self.assertTrue(kind.title and kind.says)
                self.assertEqual(found[name]["symmetric"], kind.symmetric)

    def test_a_directed_kind_is_offered_both_ways_and_a_symmetric_one_once(self):
        for name in {found for _, found, _ in relations.OPTIONS}:
            sides = sorted(str(side) for _, found, side in relations.OPTIONS if found == name)
            self.assertEqual(sides, ["None"] if relations.KINDS[name].symmetric else ["A", "B"], name)

    def test_the_local_model_labels_name_known_kinds(self):
        self.assertLessEqual(set(relations.LOCAL_LABELS.values()), set(relations.KINDS))
        self.assertEqual(len(relations.LOCAL_LABELS), 14)


class Profiles(unittest.TestCase):
    PAIRS = (("Person", "Person"), ("Person", "Organization"), ("Person", "Location"),
             ("Organization", "Organization"), ("Organization", "Location"), ("Location", "Location"))

    def test_there_is_one_profile_for_each_of_the_six_pairs_in_registry_order(self):
        self.assertEqual(tuple(relations.PROFILES), self.PAIRS)
        for pair, profile in relations.PROFILES.items():
            self.assertEqual(profile.ends, pair)
            self.assertEqual(profile.key, "-".join(pair))

    def test_the_other_order_finds_the_same_profile(self):
        self.assertIs(relations.profile_for("Location", "Person"), relations.PROFILES[("Person", "Location")])
        self.assertIs(relations.profile_for("Person", "Person"), relations.PERSON_PERSON)
        with self.assertRaises(ValueError):
            relations.profile_for("Person", "Event")

    def test_the_person_profile_is_the_one_that_was_measured_word_for_word(self):
        profile = relations.PERSON_PERSON
        self.assertIs(profile.options, relations.OPTIONS)
        self.assertIs(profile.local_labels, relations.LOCAL_LABELS)
        self.assertIs(profile.negative, relations.NEGATIVE)
        self.assertEqual((profile.rule, profile.entities), (relations.RULE, ("người",)))

    def test_every_option_is_a_known_kind_that_the_ontology_allows_between_those_two_kinds(self):
        found = declared()
        for pair, profile in relations.PROFILES.items():
            for answer, name, source in profile.options:
                with self.subTest(pair=pair, answer=answer):
                    self.assertIn(name, relations.KINDS)
                    start = pair[1 if source == "B" else 0]
                    end = pair[0 if source == "B" else 1]
                    sources, targets = (found[name][side]["types"] for side in ("source", "target"))
                    if source is None:
                        self.assertTrue(set(pair) <= set(sources) and set(pair) <= set(targets))
                        self.assertTrue(relations.KINDS[name].symmetric)
                    else:
                        self.assertIn(start, sources)
                        self.assertIn(end, targets)
                        self.assertFalse(relations.KINDS[name].symmetric)

    def test_a_directed_kind_is_offered_both_ways_between_the_same_kind_and_the_local_labels_are_known_kinds(self):
        for pair, profile in relations.PROFILES.items():
            self.assertLessEqual(set(profile.local_labels.values()), {kind for _, kind, _ in profile.options})
            if pair[0] == pair[1]:
                for name in {kind for _, kind, _ in profile.options}:
                    sides = sorted(str(side) for _, kind, side in profile.options if kind == name)
                    self.assertEqual(sides, ["None"] if relations.KINDS[name].symmetric else ["A", "B"], (pair, name))

    def test_the_local_model_is_told_the_entity_names_of_each_end(self):
        self.assertEqual(relations.profile_for("Person", "Organization").entities, ("người", "tổ chức"))
        self.assertEqual(relations.profile_for("Location", "Location").entities, ("địa điểm",))

    def test_each_profile_has_its_own_rule_naming_the_two_ends(self):
        rules = [profile.rule for profile in relations.PROFILES.values()]
        self.assertEqual(len(set(rules)), 6)
        self.assertIn("tổ chức", relations.profile_for("Person", "Organization").rule)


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

    def test_the_type_question_of_another_pair_has_that_pairs_answers_and_three_ways_to_say_none(self):
        profile = relations.profile_for("Organization", "Location")
        asked = relations.type_question("Đoạn.", "Công ty A", "Hà Nội", profile)
        self.assertEqual(list(asked["criteria"]),
                         [*(answer for answer, _, _ in profile.options), *profile.negative])
        self.assertEqual(profile.negative, ("không quan hệ", "cùng một thực thể", "không đúng loại"))
        found = relations.read_type({"A đặt tại B": 0.7, "không quan hệ": 0.3}, profile)
        self.assertEqual((found["kind"], found["source"], found["relation_sum"]), ("located_in", "A", 0.7))

    def test_a_symmetric_answer_has_no_source(self):
        self.assertEqual(relations.read_type({"bạn bè": 0.99})["source"], None)


if __name__ == "__main__":
    unittest.main()
