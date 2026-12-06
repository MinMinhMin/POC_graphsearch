import unittest

from src.entity.grouping import rowtitle
from src.entity.grouping.inputs import Item

WEDDING = "Hôm qua tại Huế, đám cưới của Lý Hải và Minh Hà đã diễn ra rất đông vui."


def item(name, sentences=(), record="r", others=(), title="Trang", status=""):
    marked = []
    for sentence in sentences:
        start = sentence.index(name)
        marked.append((sentence, ((start, start + len(name)),)))
    return Item(f"{record}~{name}", record, name, title, tuple(others), tuple(marked), status)


def around(title, first, last):
    """Số từ của title đứng trước tên first và sau tên last."""
    return len(title.split(first)[0].split()), len(title.split(last)[1].split())


class Title(unittest.TestCase):
    def test_it_is_a_short_stretch_of_a_real_sentence_that_names_two_people(self):
        members = [item("Lý Hải", [WEDDING]), item("Minh Hà", [WEDDING]), item("Chi", ["Chi hát."])]
        title = rowtitle.title_from(members)
        self.assertIn(title, WEDDING)
        self.assertIn("Lý Hải và Minh Hà", title)
        self.assertTrue(max(around(title, "Lý Hải", "Minh Hà")) <= rowtitle.AROUND, title)
        self.assertEqual(rowtitle.title_from(members), title)

    def test_the_words_kept_around_differ_between_sentences(self):
        found = set()
        for number in range(20):
            sentence = f"Số {number} rằng thì là Lý Hải và Minh Hà cùng đi chơi xa."
            found.add(around(rowtitle.title_from([item("Lý Hải", [sentence]), item("Minh Hà", [sentence])]),
                             "Lý Hải", "Minh Hà"))
        self.assertGreater(len(found), 3)

    def test_without_two_names_close_together_there_is_no_title(self):
        self.assertIsNone(rowtitle.title_from([item("Lý Hải", ["Lý Hải hát."]), item("Chi", ["Chi hát."])]))
        far = "Lý Hải " + "và " * 30 + "Chi."
        self.assertIsNone(rowtitle.title_from([item("Lý Hải", [far]), item("Chi", [far])]))

    def test_the_closest_two_names_win(self):
        loose = "Lý Hải đã gặp lại ở nhà hàng quen người bạn là Chi."
        tight = "Cả nhà đều rất mừng khi thấy Lý Hải, Minh Hà đến."
        members = [item("Lý Hải", [loose, tight]), item("Minh Hà", [tight]), item("Chi", [loose])]
        self.assertIn("Lý Hải, Minh Hà", rowtitle.title_from(members))

    def test_brackets_around_a_second_name_are_kept(self):
        sentence = "Bút Trà (Nguyễn Đức Nhuận) là nhà báo."
        title = rowtitle.title_from([item("Bút Trà", [sentence]), item("Nguyễn Đức Nhuận", [sentence])])
        self.assertTrue(title.startswith("Bút Trà (Nguyễn Đức Nhuận)"), title)


class Titled(unittest.TestCase):
    def test_the_people_in_the_title_lose_their_sentences_and_share_it(self):
        members = [(item("Lý Hải", [WEDDING], others=("Chi", "Minh Hà")), False),
                   (item("Minh Hà", [WEDDING], others=("Chi", "Lý Hải")), False),
                   (item("Chi", ["Chi hát."], others=("Lý Hải", "Minh Hà")), False)]
        title = rowtitle.title_from([found for found, _ in members])
        first, second, third = rowtitle.titled(members)
        self.assertEqual((first.title, first.others, first.sentences, first.status), (title, ("Minh Hà",), (), ""))
        self.assertEqual((second.title, second.others, second.sentences), (title, ("Lý Hải",), ()))
        self.assertIs(third, members[2][0])

    def test_a_role_is_converted_when_the_title_shows_it_is_a_role(self):
        shown = "Lý Hải đóng vai Chí Cùa trong bộ phim mới nhất vừa ra rạp của đạo diễn Minh Hà."
        members = [(item("Lý Hải", [shown]), False), (item("Chí Cùa", [shown]), True),
                   (item("Minh Hà", [shown]), False)]
        found = rowtitle.titled(members)
        self.assertEqual([x.sentences == () for x in found], [True, True, False])

    def test_nothing_changes_when_fewer_than_two_people_would_be_converted(self):
        hidden = "Chí Cùa gặp Lý Hải."
        members = [(item("Chí Cùa", [hidden]), True), (item("Lý Hải", [hidden]), False)]
        self.assertEqual(rowtitle.titled(members), [members[0][0], members[1][0]])


class Variant(unittest.TestCase):
    def test_every_row_that_can_be_converted_is_and_the_changed_nodes_are_listed(self):
        items = [item("Lý Hải", [WEDDING], "r1"), item("Chi", ["Chi hát."], "r2"), item("Minh Hà", [WEDDING], "r1")]
        found, changed = rowtitle.variant(items, [("a", False), ("b", False), ("c", False)])
        self.assertEqual(changed, [0, 2])
        self.assertIs(found[1], items[1])
        self.assertEqual((found[0].title, found[2].sentences), (found[2].title, ()))
        self.assertEqual([x.node_id for x in found], [x.node_id for x in items])


if __name__ == "__main__":
    unittest.main()
