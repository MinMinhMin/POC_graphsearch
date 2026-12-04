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

    def test_first_sentence_keeps_abbreviations(self):
        self.assertEqual(text.first_sentence("TS. Lê An dạy học. Ông sinh ở Huế."), "TS. Lê An dạy học.")
        self.assertEqual(text.first_sentence("Dòng một\nDòng hai"), "Dòng một")

    def test_model_input_is_name_and_first_sentence(self):
        record = support.record("r1", "Lê An", "Lê An là ca sĩ. Câu hai.")
        self.assertEqual(text.model_input(record), ("Lê An", "Lê An. Lê An là ca sĩ."))
        self.assertEqual(text.model_input(record, {"name_description_mismatch"}), ("Lê An", "Lê An"))
        self.assertEqual(text.model_input(support.record("r2", "Lê Ba")), ("Lê Ba", "Lê Ba"))

    def test_description_falls_back_to_attrs_and_is_cut(self):
        record = support.record("r1", "Lê An", description="")
        record["attrs"]["description"] = "a" * 900
        self.assertEqual(len(text.model_input(record)[1]), len("Lê An. ") + text.SENTENCE_LIMIT)


if __name__ == "__main__":
    unittest.main()
