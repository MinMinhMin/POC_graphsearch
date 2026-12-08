"""Các luật chung thay cho luật vá từng trường hợp (08/12): khớp dấu, từ quan hệ của lexicon, danh từ chỉ loại."""
import unittest

from src.graph import nl


class _FilterIndex:
    """Chỉ mục giả: chỉ có bảng giá trị lọc trên cạnh."""

    def __init__(self, values):
        self.values = values

    def filter_values(self):
        return [{"key": k, "relation": r, "attribute": "role", "count": 5} for k, r in self.values]


class AccentsFitTest(unittest.TestCase):
    def test_typed_marks_must_belong_to_the_name(self):
        self.assertFalse(nl.accents_fit("từng làm", "Tùng Lâm"))
        self.assertFalse(nl.accents_fit("Phương Ý là", "phường Ỷ La"))

    def test_spelling_variants_and_unaccented_typing_still_match(self):
        self.assertTrue(nl.accents_fit("Hoà", "Hòa"))
        self.assertTrue(nl.accents_fit("nguyen van hung", "Nguyễn Văn Hùng"))
        self.assertTrue(nl.accents_fit("Nguyễn Van Hung", "Nguyễn Văn Hùng"))


class RelationCueIsNotAFilterTest(unittest.TestCase):
    index = _FilterIndex([("hoi vien", "member_of"), ("quan ly", "works_for"), ("chu tich", "works_for")])

    def test_word_the_lexicon_declares_for_a_relation_is_not_a_role(self):
        self.assertIn("hội viên", nl.RELATION_CUES)
        self.assertIsNone(nl._find_filter("Ai là hội viên trực thuộc Hội X?", 0, 0, self.index))
        self.assertIsNone(nl._find_filter("Ai quản lý Hội X?", 0, 0, self.index))

    def test_role_the_lexicon_does_not_declare_stays_a_filter(self):
        self.assertEqual(nl._find_filter("Ai là chủ tịch của Hội X?", 0, 0, self.index)["key"], "chu tich")

    def test_unaccented_typing_is_left_as_before(self):
        # phần không dấu đóng băng: luật chỉ so trên chữ có dấu
        self.assertEqual(nl._find_filter("ai la hoi vien cua hoi x", 0, 0, self.index)["key"], "hoi vien")


class TypeNounTest(unittest.TestCase):
    def test_type_heads_are_type_nouns(self):
        self.assertTrue(nl._type_noun("diễn viên"))
        self.assertTrue(nl._type_noun("Nghệ sĩ"))
        self.assertFalse(nl._type_noun("chủ tịch"))
        self.assertFalse(nl._type_noun("dien vien"))  # không dấu: giữ như cũ


if __name__ == "__main__":
    unittest.main()
