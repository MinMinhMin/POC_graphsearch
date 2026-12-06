import unicodedata
import unittest

from src.entity import text
from src.entity.tests import support


class Cleaning(unittest.TestCase):
    def test_clean_only_normalises_characters(self):
        self.assertEqual(text.clean("  Lê&amp;  Ba \n (ca sĩ) "), "Lê& Ba (ca sĩ)")
        self.assertEqual(text.clean(unicodedata.normalize("NFD", "Hà")), "Hà")

    def test_name_is_never_empty(self):
        self.assertEqual(text.node_name(support.record("r1", "  ", aliases=["Bé Bi"])), "Bé Bi")
        self.assertEqual(text.node_name(support.record("r2", "")), "r2")

    def test_sentences_keep_abbreviations(self):
        self.assertEqual(text.sentences("TS. Lê An dạy học. Ông sinh ở Huế.\nCâu ba"),
                         ["TS. Lê An dạy học.", "Ông sinh ở Huế.", "Câu ba"])
        self.assertEqual(text.sentences("  "), [])

    def test_a_long_sentence_is_cut_between_words(self):
        parts = text.sentences("Lê " * 300)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= text.SENTENCE_LIMIT and p.endswith("Lê") for p in parts))

    def test_segments_are_the_name_then_every_description_sentence(self):
        record = support.record("r1", "Lê An", "Một. Hai.")
        record["attrs"]["description"] = "Ba."
        self.assertEqual(text.segments(record), [("canonical_name", "Lê An"), ("description", "Một."),
                                                 ("description", "Hai."), ("attrs.description", "Ba.")])
        self.assertEqual(text.segments(record, {"name_description_mismatch"}), [("canonical_name", "Lê An")])

    def test_the_same_description_twice_is_read_once(self):
        record = support.record("r1", "Lê An", "Một.")
        record["attrs"]["description"] = "Một."
        self.assertEqual(len(text.segments(record)), 2)


if __name__ == "__main__":
    unittest.main()
