import unittest

from contract import merge


def provenance(record_id="r1", confidence=0.5, extracted_at="", field="description", evidence="e"):
    return {"record_id": record_id, "field": field, "evidence": evidence, "method": "llm",
            "confidence": confidence, "extracted_at": extracted_at}


def edge(confidence=0.5, extracted_at="", record_id="r1", **attributes):
    return {"attributes": attributes, "provenance": provenance(record_id, confidence, extracted_at)}


def seen(mention_id, name, record_id="r1"):
    """Một lần quan sát: (đầu mention, provenance của cạnh)."""
    return {"mention_id": mention_id, "name": name, "node_type": "Company"}, provenance(record_id)


class MergeProvenance(unittest.TestCase):
    def test_same_observation_is_kept_once_with_the_stronger_values(self):
        older = provenance(confidence=0.5, extracted_at="2026-01-01")
        newer = provenance(confidence=0.9, extracted_at="2026-02-01")
        other = provenance("r2")
        self.assertEqual(merge.merge_provenance([older, other, newer]), [newer, other])

    def test_equal_confidence_prefers_the_latest_extraction(self):
        older, newer = provenance(extracted_at="2026-01-01"), provenance(extracted_at="2026-02-01")
        self.assertEqual(merge.merge_provenance([newer, older]), [newer])

    def test_different_evidence_stays_separate(self):
        items = [provenance(evidence="a"), provenance(evidence="b")]
        self.assertEqual(merge.merge_provenance(items), items)


class MergeAttributes(unittest.TestCase):
    def test_empty_values_are_filled_from_other_edges(self):
        merged = merge.merge_attributes([edge(0.9, role=None, end_date=""), edge(0.1, role="CEO", end_date=None)])
        self.assertEqual(merged, {"role": "CEO", "end_date": None})

    def test_conflict_keeps_the_most_confident_value_and_records_the_rest(self):
        merged = merge.merge_attributes([edge(0.6, role="Chủ tịch"), edge(0.9, role="Giám đốc"),
                                         edge(0.5, role="Giám đốc")])
        self.assertEqual(merged, {"role": "Giám đốc", "conflicts": {"role": ["Chủ tịch"]}})

    def test_equal_confidence_prefers_the_latest_then_the_first_edge(self):
        latest = merge.merge_attributes([edge(extracted_at="2026-01-01", role="cũ"),
                                         edge(extracted_at="2026-02-01", role="mới")])
        self.assertEqual(latest["role"], "mới")
        first = merge.merge_attributes([edge(role="trước"), edge(role="sau")])
        self.assertEqual(first["role"], "trước")


class ExternalNode(unittest.TestCase):
    def test_name_is_the_commonest_spelling_of_the_representative(self):
        observed = [seen("m:1", "VINGROUP", "r1"), seen("m:1", "Vingroup", "r2"), seen("m:1", "Vingroup", "r3"),
                    seen("m:2", "Tập đoàn Vingroup", "r4")]
        self.assertEqual(merge.external_node("m:1", observed), {
            "node_id": "m:1", "node_type": "Company", "name": "Vingroup",
            "aliases": ["Tập đoàn Vingroup", "VINGROUP"], "attributes": {}, "source_ids": [], "external": True})

    def test_loading_the_same_observation_again_does_not_change_the_name(self):
        once = [seen("m:1", "B", "r1"), seen("m:1", "b", "r2")]
        self.assertEqual(merge.external_node("m:1", once + [once[1], once[1]]),
                         merge.external_node("m:1", once))

    def test_spelling_tie_takes_the_smallest_string(self):
        node = merge.external_node("m:1", [seen("m:1", "b", "r1"), seen("m:1", "B", "r2")])
        self.assertEqual((node["name"], node["aliases"]), ("B", ["b"]))

    def test_representative_without_any_mention_is_an_error(self):
        with self.assertRaises(ValueError):
            merge.external_node("m:1", [seen("m:2", "x")])


if __name__ == "__main__":
    unittest.main()
