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


class EntityNodeId(unittest.TestCase):
    def test_person_organization_location_suffixes_are_accepted(self):
        for suffix in ("p1", "o2", "l12"):
            self.assertTrue(ids.is_node_id_of(f"r1~{suffix}", ["r1"]), suffix)

    def test_unknown_or_zero_suffixes_are_rejected(self):
        for value in ("r1~x1", "r1~o0", "r1~o", "r2~o1"):
            self.assertFalse(ids.is_node_id_of(value, ["r1"]), value)

    def test_entity_node_id_and_record_of_node(self):
        self.assertEqual(ids.entity_node_id("r1", "l", 3), "r1~l3")
        self.assertEqual(ids.record_of_node("a-b~l12"), "a-b")
        self.assertEqual(ids.record_of_node("a-b"), "a-b")
        self.assertEqual(ids.record_of_node("a~b~o2"), "a~b")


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


class NodeEnds(unittest.TestCase):
    def test_a_node_end_is_already_the_final_id(self):
        self.assertEqual(ids.resolve_endpoint({"node_id": "c~p1"}, {"c~p1": "x"}, {"c~p1": "y"}), "c~p1")


class PeopleInRecords(unittest.TestCase):
    ROWS = [{"record_id": "a", "node_id": "a"},
            {"record_id": "b", "node_id": "b", "role": "subject"},
            {"record_id": "b", "node_id": "b~p1", "role": "mentioned"},
            {"record_id": "c", "node_id": "c~p1", "role": "mentioned"},
            {"record_id": "c", "node_id": "c~p2", "role": "mentioned"},
            {"record_id": "d", "node_id": "d~p1", "role": "mentioned"}]

    def test_person_node_id(self):
        self.assertEqual(ids.person_node_id("r1", 2), "r1~p2")

    def test_node_id_of_a_group(self):
        self.assertTrue(ids.is_node_id_of("b", ["c", "b"]))
        self.assertTrue(ids.is_node_id_of("b~p12", ["b"]))
        self.assertFalse(ids.is_node_id_of("b~p0", ["b"]))
        self.assertFalse(ids.is_node_id_of("c", ["b", "c"]))

    def test_record_map_prefers_the_subject_and_marks_ambiguity(self):
        self.assertEqual(ids.record_map(self.ROWS), {"a": "a", "b": "b", "c": None, "d": "d~p1"})

    def test_ambiguous_record_endpoint(self):
        found = ids.record_map(self.ROWS)
        with self.assertRaisesRegex(ValueError, "nhiều node"):
            ids.resolve_endpoint({"record_id": "c"}, found)
        self.assertEqual(ids.resolve_endpoint({"record_id": "c~p2"}, found), "c~p2")
        self.assertEqual(ids.resolve_endpoint({"record_id": "b"}, found), "b")


if __name__ == "__main__":
    unittest.main()
