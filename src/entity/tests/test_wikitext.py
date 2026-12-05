import unittest

from src.entity.grouping import wikitext


def one(source):
    found = wikitext.paragraphs(source)
    assert len(found) == 1, found
    return found[0]


def linked(paragraph):
    return [(paragraph.text[a:b], target) for a, b, target in paragraph.links]


class Links(unittest.TestCase):
    def test_links_with_and_without_a_label_point_at_their_text(self):
        found = one("Ông học [[Trần Nhân Tông]] và [[Huyền Quang|sư Huyền Quang]].")
        self.assertEqual(found.text, "Ông học Trần Nhân Tông và sư Huyền Quang.")
        self.assertEqual(linked(found), [("Trần Nhân Tông", "Trần Nhân Tông"), ("sư Huyền Quang", "Huyền Quang")])

    def test_target_is_cleaned(self):
        self.assertEqual(linked(one("Gặp [[nguyễn_A#Tiểu sử|ông]].")), [("ông", "Nguyễn A")])
        self.assertEqual(wikitext.target_title(":lê  Lợi"), "Lê Lợi")

    def test_templates_tables_files_references_and_comments_are_removed(self):
        source = ("{{Thông tin nhân vật\n|tên = [[A]]\n|khác = {{nhỏ|[[B]]}}\n}}\n"
                  "{| class=\"wikitable\"\n|-\n| [[C]]\n|}\n"
                  "[[Tập tin:x.jpg|nhỏ|Ảnh [[D]] và [[E]]]]\n"
                  "Ông<ref name=a/> là<ref>[[F]]</ref> người<!-- [[G]] --> tốt{{cần nguồn}}.\n"
                  "[[Thể loại:Sinh năm 1990]]\n[[en:Someone]]\n")
        found = one(source)
        self.assertEqual((found.text, found.links), ("Ông là người tốt.", ()))

    def test_namespaces_written_with_underscores_or_as_tep_are_removed(self):
        source = ("[[Tập_tin:x.jpg|nhỏ|[[Hồ Chí Minh]] ở đây]]\n[[Tệp:y.jpg|chú thích]]\n"
                  "Lào là nước.[[Thể_loại:Nước]]")
        found = one(source)
        self.assertEqual((found.text, found.links), ("Lào là nước.", ()))

    def test_an_unclosed_link_does_not_swallow_the_rest(self):
        first, second = wikitext.paragraphs("Ông [[Nguyễn A gặp [[Trần B]].\n\nĐoạn sau có [[Lê C]].")
        self.assertEqual((first.text, linked(first)), ("Ông Nguyễn A gặp Trần B.", [("Trần B", "Trần B")]))
        self.assertEqual((second.text, linked(second)), ("Đoạn sau có Lê C.", [("Lê C", "Lê C")]))

    def test_stray_closing_brackets_are_dropped(self):
        found = one("Ranh giới ]]hội tụ]] của [[Lê C]].")
        self.assertEqual((found.text, linked(found)), ("Ranh giới hội tụ của Lê C.", [("Lê C", "Lê C")]))

    def test_brackets_closed_only_on_a_later_line_are_not_one_link(self):
        first, second = wikitext.paragraphs("[[Mở đầu\n\ngiữa [[Lê C]] hết]]")
        self.assertEqual((first.text, second.text, linked(second)), ("Mở đầu", "giữa Lê C hết", [("Lê C", "Lê C")]))

    def test_headings_and_lists_are_dropped_and_blank_lines_split(self):
        found = wikitext.paragraphs("Câu một\nnối tiếp.\n\n== Mục ==\n* [[A]]\n: thụt\nCâu hai.")
        self.assertEqual([p.text for p in found], ["Câu một nối tiếp.", "Câu hai."])

    def test_bold_names_quotes_html_and_entities(self):
        found = one("'''Trấn Thành''', tên thật ''' [[Huỳnh Trấn Thành|Huỳnh Trấn Thành]] ''' (<small>sinh</small>&nbsp;1987) "
                    "là ''MC'' [http://x.vn trang]. ( ) __TOC__")
        self.assertEqual(found.text, "Trấn Thành, tên thật Huỳnh Trấn Thành (sinh 1987) là MC trang.")
        self.assertEqual([found.text[a:b].strip() for a, b in found.bold], ["Trấn Thành", "Huỳnh Trấn Thành"])
        self.assertEqual(linked(found), [("Huỳnh Trấn Thành", "Huỳnh Trấn Thành")])


class Pages(unittest.TestCase):
    def test_redirects(self):
        self.assertEqual(wikitext.redirect_target("#REDIRECT [[trấn Thành]]"), "Trấn Thành")
        self.assertEqual(wikitext.redirect_target("#đổi [[A#b]]"), "A")
        self.assertIsNone(wikitext.redirect_target("Chữ thường [[A]]"))

    def test_person_pages_are_known_by_the_lifetime_template(self):
        for source in ("{{Thời gian sống|1384|1437}}", "{{thời gian sống |sinh=1516}}", "{{ Thời_gian_sống|1942}}",
                       "{{Thời gian sống}}"):
            self.assertTrue(wikitext.is_person("x\n" + source), source)
        for source in ("{{Thời gian sống của hạt|1}}", "Thời gian sống của hạt nhân", "{{Thời gian|1990}}"):
            self.assertFalse(wikitext.is_person(source), source)

    def test_person_pages_are_known_by_their_categories(self):
        for name in ("Sinh năm 1990", "Mất năm 1969", "Nhân vật còn sống", "Người còn sống", "Sinh 1254",
                     "Mất thế kỷ 14"):
            self.assertTrue(wikitext.is_person(f"x\n[[Thể loại:{name}|A]]"), name)
        for name in ("Sinh vật", "Sinh thái học", "Mất ngủ"):
            self.assertFalse(wikitext.is_person(f"[[Thể loại:{name}]]"), name)
        self.assertTrue(wikitext.is_person("[[Thể_loại:Sinh_năm_1990]]"))


if __name__ == "__main__":
    unittest.main()
