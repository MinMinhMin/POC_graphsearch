import contextlib
import io
import json
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest import mock

from src.entity.__main__ import main, parser
from src.entity.grouping import kinddata, wiki
from src.entity.grouping.inputs import Item
from src.entity.tests.test_wiki import LIVING, write_dump

SYLLABLES = ("Lan", "Mai", "Cúc", "Đào", "Hạnh", "Thảo", "Vân", "Yến")


def title_in(split, taken=()):
    """Một tên chỉ có chữ cái mà wiki.split_of xếp vào tập split."""
    for first, second in product(SYLLABLES, repeat=2):
        found = f"Ngô {first} {second}"
        if wiki.split_of(found) == split and found not in taken:
            return found
    raise AssertionError(split)


class Infobox(unittest.TestCase):
    def test_the_first_infobox_name_is_lowercased_and_trimmed(self):
        self.assertEqual(kinddata.first_infobox("{{Infobox company\n| name = X\n}}"), "infobox company")
        self.assertEqual(kinddata.first_infobox("{{Thông tin trường học|tên=Y}}"), "thông tin trường học")
        self.assertEqual(kinddata.first_infobox("{{ infobox_airline | a=1 }}"), "infobox airline")

    def test_no_infobox_or_one_after_the_first_12000_characters_is_none(self):
        self.assertIsNone(kinddata.first_infobox("Một bài không có hộp thông tin."))
        self.assertIsNone(kinddata.first_infobox("x" * 12000 + "{{Infobox company|a=1}}"))

    def test_the_lists_only_name_boxes_of_their_own_kind(self):
        found = kinddata.templates()
        self.assertEqual(sorted(found), ["Location", "Organization"])
        self.assertIn("infobox company", found["Organization"])
        self.assertIn("thông tin khu dân cư", found["Location"])
        self.assertFalse(set(found["Organization"]) & set(found["Location"]))
        for name in ("infobox award", "infobox film awards", "infobox airliner accident"):
            self.assertTrue(all(name not in names for names in found.values()), name)


class PageIndex(unittest.TestCase):
    PAGES = [
        ("Công ty A", 0, None, "{{Infobox company\n| name = A\n}}'''Công ty A''' là một công ty."),
        ("Hãng A", 0, "Công ty A", "#REDIRECT [[Công ty A]]"),
        ("Ngô Lan", 0, None, "{{Infobox person|name=B}} '''Ngô Lan''' là người." + LIVING),
        ("Hà Nội", 0, None, "{{Thông tin khu dân cư|tên=Hà Nội}} '''Hà Nội''' là thủ đô."),
        ("Bài C", 0, None, "Công ty [[Công ty A|A]] ở [[Hà Nội]]."),
    ]

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dump = Path(directory.name) / "dump.xml.bz2"
        write_dump(self.dump, self.PAGES)

    def test_pages_of_a_kind_and_their_redirects(self):
        pages, redirects = kinddata.page_index(wiki.pages(self.dump), "Organization", share=1.0)
        self.assertEqual((pages, redirects), ({"Công ty A"}, {"Hãng A": "Công ty A"}))
        pages, redirects = kinddata.page_index(wiki.pages(self.dump), "Location", share=1.0)
        self.assertEqual((pages, redirects), ({"Hà Nội"}, {}))

    def test_the_share_keeps_a_stable_part_of_the_pages(self):
        everything, _ = kinddata.page_index(wiki.pages(self.dump), "Organization", share=1.0)
        nothing, _ = kinddata.page_index(wiki.pages(self.dump), "Organization", share=0.0)
        self.assertEqual((len(everything), len(nothing)), (1, 0))

    def test_person_is_not_a_kind_with_a_template_list(self):
        with self.assertRaises(ValueError):
            kinddata.page_index(wiki.pages(self.dump), "Person")


class ActedRoles(unittest.TestCase):
    """Tên vai diễn không liên kết ("đóng vai Vince") là việc của dữ liệu người; tổ chức và địa điểm không nhận."""
    PAGES = [("Công ty A", 0, None, "{{Infobox company\n| name = A\n}}'''Công ty A''' là một công ty."),
             ("Phim D", 0, None, "Anh Nam đóng vai Vince. Phim do [[Công ty A|Hãng A]] sản xuất."),
             ("Phim E", 0, None, "Anh Nam đóng vai Vince.")]

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.dump = self.root / "dump.xml.bz2"
        write_dump(self.dump, self.PAGES)
        self.index = kinddata.page_index(wiki.pages(self.dump), "Organization", share=1.0)

    def names(self, **options):
        found = {}
        for title, _, content in wiki.pages(self.dump):
            rows = wiki.rows(title, content, *self.index, **options)
            found[title] = sorted((item.name, person, role) for row in rows for item, person, role in row)
        return found

    def test_by_default_an_acted_name_is_a_role_node_as_for_people(self):
        self.assertEqual(self.names()["Phim D"], [("Hãng A", "Công ty A", False), ("Vince", "vai:vince", True)])
        self.assertEqual(self.names()["Phim E"], [("Vince", "vai:vince", True)])

    def test_without_roles_only_the_nodes_of_the_kind_remain(self):
        found = self.names(roles=False)
        self.assertEqual(found["Phim D"], [("Hãng A", "Công ty A", False)])
        self.assertEqual(found["Phim E"], [])

    def test_a_link_right_after_a_role_cue_is_not_a_role_when_roles_are_off(self):
        content = "Anh Nam đóng vai [[Công ty A|Hãng A]]."
        index = ({"Công ty A"}, {})
        self.assertEqual([role for row in wiki.rows("Phim F", content, *index) for _, _, role in row], [True])
        self.assertEqual([role for row in wiki.rows("Phim F", content, *index, roles=False) for _, _, role in row],
                         [False])

    def test_a_build_without_roles_counts_none(self):
        self.assertEqual(wiki.build(self.dump, self.root / "with", index=self.index)["role_nodes"], 2)
        self.assertEqual(wiki.build(self.dump, self.root / "without", index=self.index, roles=False)["role_nodes"], 0)

    def test_the_wiki_command_turns_roles_off_for_kinds_other_than_people(self):
        with mock.patch.object(wiki, "build", return_value={}) as build, \
                mock.patch.object(wiki, "pages", return_value=iter(())), contextlib.redirect_stdout(io.StringIO()):
            main(["wiki", "--dump", "d", "--kind", "Organization", "--out", str(self.root / "o")])
        self.assertIs(build.call_args.kwargs["roles"], False)


class Leakage(unittest.TestCase):
    @staticmethod
    def node(number, entity, article, sentence=None):
        sentence = sentence or f"Câu riêng của {article} số {number}."
        item = Item(f"{article}#{number}~p1", f"{article}#{number}", "X", article, (), ((sentence, ((0, 1),)),), "")
        return (item, entity, False)

    def test_what_the_test_share_with_train_is_counted_node_by_node(self):
        split = {"train": [self.node(0, "E1", "A1", "Chung."), self.node(1, "E2", "A2")],
                 "val": [], "test": [self.node(0, "E1", "A3", "Chung."), self.node(1, "E9", "A2"),
                                     self.node(5, "E8", "A8")]}
        found = wiki.leakage(split)
        self.assertEqual(found["test"], {"nodes": 3, "entities": 1, "articles": 1, "paragraphs": 1, "sentences": 2,
                                         "entities_share": 1 / 3, "articles_share": 1 / 3, "paragraphs_share": 1 / 3,
                                         "sentences_share": 2 / 3})            # đoạn A2#1 chung nên câu cũng chung
        self.assertEqual(found["val"]["nodes"], 0)
        self.assertEqual(found["val"]["articles_share"], 0.0)

    def test_nothing_in_common_is_all_zero(self):
        found = wiki.leakage({"train": [self.node(0, "E1", "A1")], "val": [self.node(0, "E2", "A2")], "test": []})
        self.assertEqual({found["val"][key] for key in ("entities", "articles", "paragraphs", "sentences")}, {0})

    def test_a_leak_stops_a_clean_build(self):
        leaky = {"val": {"nodes": 2, "entities": 0, "articles": 0, "paragraphs": 0, "sentences": 1},
                 "test": {"nodes": 2, "entities": 0, "articles": 0, "paragraphs": 0, "sentences": 0}}
        with self.assertRaisesRegex(wiki.LeakError, "val.*sentences"):
            wiki.require_clean(leaky)
        wiki.require_clean({"val": dict(leaky["val"], sentences=0), "test": leaky["test"]})


class CleanBuild(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.dump = self.root / "dump.xml.bz2"
        train_person = title_in("train")
        test_person = title_in("test")
        train_article = title_in("train", (train_person,))
        test_article = title_in("test", (test_person,))
        for title in (train_person, test_person):
            self.assertNotEqual(wiki.split_of(title), "val")
        pages = [(train_person, 0, None, f"'''{train_person}''' là ca sĩ." + LIVING),
                 (test_person, 0, None, f"'''{test_person}''' là ca sĩ." + LIVING),
                 (f"Bài {train_article}", 0, None, f"[[{train_person}]] gặp [[{test_person}]] ở nhà."),
                 (f"Bài {test_article}", 0, None, f"[[{test_person}]] hát và [[{train_person}]] nghe.")]
        # bài nguồn nằm ở tập của chính tên bài; dùng tên bài làm tiêu đề thật
        pages[2] = (train_article, 0, None, pages[2][3])
        pages[3] = (test_article, 0, None, pages[3][3])
        write_dump(self.dump, pages)
        self.index = wiki.person_index(wiki.pages(self.dump))
        self.names = (train_person, test_person, train_article, test_article)

    def read(self, folder):
        return {split: [json.loads(line) for line in (folder / f"nodes.{split}.jsonl").read_text("utf-8").splitlines()]
                for split in ("train", "val", "test")}

    def test_the_default_build_leaks_through_shared_articles(self):
        summary = wiki.build(self.dump, self.root / "mixed", index=self.index)
        self.assertGreater(summary["leakage"]["test"]["articles"], 0)
        self.assertNotIn("clean", summary)

    def test_a_clean_build_keeps_only_nodes_whose_entity_and_article_share_a_set(self):
        summary = wiki.build(self.dump, self.root / "clean", index=self.index, clean=True)
        leak = summary["leakage"]
        for split in ("val", "test"):
            self.assertEqual({leak[split][key] for key in ("entities", "articles", "paragraphs", "sentences")}, {0})
        self.assertGreater(summary["clean"]["dropped"], 0)
        self.assertEqual(summary["clean"]["kept"], summary["nodes"])
        for split, rows in self.read(self.root / "clean").items():
            for row in rows:
                article = row["record_id"].rsplit("#", 1)[0]
                self.assertEqual((wiki.split_of(row["person"]), wiki.split_of(article)), (split, split))

    def test_text_copied_between_articles_is_dropped_from_the_test_sets_not_from_train(self):
        train_person, test_person, train_article, test_article = self.names
        sentence = f"[[{train_person}]] gặp [[{test_person}]] ở nhà."
        dump = self.root / "copied.xml.bz2"
        write_dump(dump, [(train_person, 0, None, f"'''{train_person}''' là ca sĩ." + LIVING),
                          (test_person, 0, None, f"'''{test_person}''' là ca sĩ." + LIVING),
                          (train_article, 0, None, sentence), (test_article, 0, None, sentence)])
        index = wiki.person_index(wiki.pages(dump))
        with self.assertRaises(wiki.LeakError):                 # chưa bỏ chữ chép lại thì bị phát hiện
            wiki.require_clean(wiki.leakage(self.split_by_bucket(dump, index)))
        summary = wiki.build(dump, self.root / "copied", index=index, clean=True)
        self.assertEqual(summary["clean"]["dropped_shared_text"], 1)
        found = self.read(self.root / "copied")
        articles = {split: sorted({row["record_id"].rsplit("#", 1)[0] for row in rows}) for split, rows in found.items()}
        self.assertEqual(articles, {"train": sorted([train_person, train_article]), "val": [], "test": [test_person]})
        self.assertEqual({summary["leakage"]["test"][key] for key in wiki.LEAK_KEYS}, {0})

    @staticmethod
    def split_by_bucket(dump, index):
        """Các tập khi chỉ giữ node có tập của thực thể bằng tập của bài, chưa bỏ chữ chép lại."""
        by_split = {split: [] for split in wiki.SPLITS}
        for title, _, content in wiki.pages(dump):
            for row in wiki.rows(title, content, *index, wiki.person_names(*index)):
                for item, person, role in row:
                    if wiki.split_of(person) == wiki.split_of(wiki.article_of(item.record_id)):
                        by_split[wiki.split_of(person)].append((item, person, role))
        return by_split

    def test_a_leak_in_a_clean_build_writes_nothing(self):
        found = {"val": {"nodes": 1, "entities": 0, "articles": 0, "paragraphs": 0, "sentences": 1},
                 "test": {"nodes": 1, "entities": 0, "articles": 0, "paragraphs": 0, "sentences": 0}}
        with mock.patch.object(wiki, "leakage", return_value=found), self.assertRaises(wiki.LeakError):
            wiki.build(self.dump, self.root / "never", index=self.index, clean=True)
        self.assertFalse((self.root / "never").exists())

    def test_the_commands(self):
        arguments = parser().parse_args(["wiki", "--dump", "d", "--kind", "Organization"])
        self.assertEqual((arguments.kind, arguments.share, arguments.per_page), ("Organization", 0.2, 30))
        self.assertEqual(parser().parse_args(["wiki", "--dump", "d"]).kind, "Person")
        wiki.build(self.dump, self.root / "audited", index=self.index)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["wiki-audit", "--data", str(self.root / "audited")]), 0)
        self.assertGreater(json.loads(output.getvalue())["test"]["articles"], 0)


if __name__ == "__main__":
    unittest.main()
