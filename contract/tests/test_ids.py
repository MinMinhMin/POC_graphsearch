import unicodedata
import unittest

from contract import ids


class NormalizeName(unittest.TestCase):
    def test_nfc_lowercase_and_collapsed_spaces_keep_diacritics(self):
        decomposed = unicodedata.normalize("NFD", "  Tập   Đoàn\tVingroup ")
        self.assertEqual(ids.normalize_name(decomposed), "tập đoàn vingroup")


class NodeId(unittest.TestCase):
    def test_smallest_record_id_of_the_group(self):
        self.assertEqual(ids.node_id(["7a", "16", "e1"]), "16")

    def test_empty_group_is_rejected(self):
        with self.assertRaises(ValueError):
            ids.node_id([])


class MentionId(unittest.TestCase):
    def test_non_person_ignores_source_record_and_spelling_noise(self):
        a = ids.mention_id("Company", "Vingroup", "r1")
        b = ids.mention_id("Company", "  VINGROUP ", "r2")
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("m:"))

    def test_node_type_changes_the_id(self):
        self.assertNotEqual(
            ids.mention_id("Company", "Times City", "r1"),
            ids.mention_id("Project", "Times City", "r1"),
        )

    def test_persons_with_the_same_name_from_two_records_stay_apart(self):
        self.assertNotEqual(
            ids.mention_id("Person", "Nguyễn Văn A", "r1"),
            ids.mention_id("Person", "Nguyễn Văn A", "r2"),
        )

    def test_person_without_source_record_is_rejected(self):
        with self.assertRaises(ValueError):
            ids.mention_id("Person", "Nguyễn Văn A")


class ResolveEndpoint(unittest.TestCase):
    def test_record_goes_through_id_map(self):
        self.assertEqual(ids.resolve_endpoint({"record_id": "b"}, {"b": "a"}, {}), "a")

    def test_record_without_maps_keeps_its_id(self):
        self.assertEqual(ids.resolve_endpoint({"record_id": "b"}), "b")

    def test_mention_follows_representative_then_node(self):
        mention_map = {"m:1": "m:2", "m:2": "a"}
        self.assertEqual(ids.resolve_endpoint({"mention_id": "m:1"}, {}, mention_map), "a")

    def test_unmapped_mention_stays_external(self):
        self.assertEqual(ids.resolve_endpoint({"mention_id": "m:9"}, {}, {}), "m:9")

    def test_mention_map_cycle_is_an_error(self):
        with self.assertRaises(ValueError):
            ids.resolve_endpoint({"mention_id": "m:1"}, {}, {"m:1": "m:2", "m:2": "m:1"})


class RelationKey(unittest.TestCase):
    def test_direction_matters_when_not_symmetric(self):
        self.assertNotEqual(
            ids.relation_key("owns", "a", "b", None),
            ids.relation_key("owns", "b", "a", None),
        )

    def test_symmetric_relation_sorts_both_ends(self):
        self.assertEqual(
            ids.relation_key("x", "b", "a", None, symmetric=True),
            ids.relation_key("x", "a", "b", None, symmetric=True),
        )

    def test_start_date_separates_and_empty_equals_none(self):
        self.assertNotEqual(
            ids.relation_key("works_for", "a", "b", "2019"),
            ids.relation_key("works_for", "a", "b", None),
        )
        self.assertEqual(
            ids.relation_key("works_for", "a", "b", ""),
            ids.relation_key("works_for", "a", "b", None),
        )


if __name__ == "__main__":
    unittest.main()
