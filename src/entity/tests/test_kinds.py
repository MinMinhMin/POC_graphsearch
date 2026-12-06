import unittest
from pathlib import Path

from contract import ids
from src.entity import kinds


class Registry(unittest.TestCase):
    def test_order_and_short_codes(self):
        self.assertEqual(kinds.ORDER, ("Person", "Organization", "Location"))
        shorts = [kinds.KINDS[name].short for name in kinds.ORDER]
        self.assertEqual(len(set(shorts)), 3)
        self.assertTrue(all(short in ids.ENTITY_SHORTS for short in shorts))

    def test_labels(self):
        self.assertEqual(kinds.KINDS["Organization"].ner, "ORGANIZATION")
        self.assertEqual(kinds.KINDS["Location"].local_entity, "địa điểm")
        self.assertEqual(kinds.KINDS["Person"].id_key, "person_id")
        self.assertEqual(kinds.KINDS["Location"].id_key, "location_id")

    def test_parse_sorts_and_validates(self):
        self.assertEqual(kinds.parse(["Location", "Person"]), ("Person", "Location"))
        self.assertEqual(kinds.parse(["Person", "Person"]), ("Person",))
        for bad in ([], ["Event"], ["Person", "Event"]):
            with self.assertRaises(ValueError):
                kinds.parse(bad)

    def test_node_id(self):
        self.assertEqual(kinds.node_id("r1", "Organization", 3), "r1~o3")
        self.assertEqual(kinds.node_id("r1", "Person", 1), ids.person_node_id("r1", 1))

    def test_group_files_keep_person_names(self):
        self.assertEqual(kinds.group_files("Person"),
                         ("persons.jsonl", "membership.jsonl", "suggestions.jsonl", "grouping_summary.json"))
        self.assertEqual(kinds.group_files("Organization"),
                         ("organizations.jsonl", "membership.organization.jsonl", "suggestions.organization.jsonl",
                          "grouping_summary.organization.json"))

    def test_paths(self):
        self.assertEqual(kinds.model_dir("out", "Person"), Path("out/entity/grouping-model"))
        self.assertEqual(kinds.eval_report("out", "Person"), Path("out/entity/grouping/eval.json"))
        self.assertEqual(kinds.preview_dir("out", "Person"), Path("out/entity/grouping/preview"))
        self.assertEqual(kinds.wiki_dir("Person"), Path("data/wiki"))
        self.assertEqual(kinds.model_dir("out", "Location"), Path("out/entity/grouping-location/model"))
        self.assertEqual(kinds.eval_report("out", "Location"), Path("out/entity/grouping-location/eval.json"))
        self.assertEqual(kinds.preview_dir("out", "Organization"), Path("out/entity/grouping-organization/preview"))
        self.assertEqual(kinds.wiki_dir("Organization"), Path("data/wiki-organization"))


if __name__ == "__main__":
    unittest.main()
