import bz2
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from xml.sax.saxutils import escape

from src.entity.__main__ import main
from src.entity.grouping import inputs, wiki

LIVING = "\n[[Thể loại:Nhân vật còn sống]]"
PAGES = [
    ("Trấn Thành", 0, None, "'''Trấn Thành''', tên thật '''Huỳnh Trấn Thành''', là MC." + LIVING),
    ("Huỳnh Trấn Thành", 0, "Trấn Thành", "#REDIRECT [[Trấn Thành]]"),
    ("MC Thành", 0, "Huỳnh Trấn Thành", "#đổi [[Huỳnh Trấn Thành]]"),
    ("Hari Won", 0, None, "'''Hari Won''' kết hôn với [[MC Thành|Trấn Thành]]. [[Trấn Thành|anh]] vui." + LIVING),
    ("Phim X", 0, None,
     "[[Hari Won]] đóng vai [[Nguyễn Thị Lộ]] trong phim. Cô giữ vai trò chính bên [[Trấn Thành]].\n\n"
     "[[Lê Hoàng (đạo diễn)|Lê Hoàng]] gặp [[Lê Hoàng (ca sĩ)|Lê Hoàng]] và [[Hari Won]]."),
    ("Nguyễn Thị Lộ", 0, None, "'''Nguyễn Thị Lộ''' là nữ quan.\n[[Thể loại:Mất năm 1442]]"),
    ("Lê Hoàng (đạo diễn)", 0, None, "'''Lê Hoàng''' là đạo diễn." + LIVING),
    ("Lê Hoàng (ca sĩ)", 0, None, "'''Lê Hoàng''' là ca sĩ." + LIVING),
    ("Thảo luận:Hari Won", 1, None, "[[Trấn Thành]]" + LIVING),
]


def write_dump(path, pages=PAGES):
    body = "".join(
        f"<page><title>{escape(title)}</title><ns>{ns}</ns>"
        + (f'<redirect title="{escape(target)}" />' if target else "")
        + f"<revision><text>{escape(content)}</text></revision></page>"
        for title, ns, target, content in pages)
    path.write_bytes(bz2.compress(f'<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">{body}</mediawiki>'
                                  .encode("utf-8")))


class WithDump(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.dump = self.root / "dump.xml.bz2"
        write_dump(self.dump)
        self.persons, self.redirects = wiki.person_index(wiki.pages(self.dump))
        self.text = {title: content for title, _, _, content in PAGES}

    def rows(self, title):
        return wiki.rows(title, self.text[title], self.persons, self.redirects)


class Index(WithDump):
    def test_only_articles_are_read_and_redirect_chains_are_followed(self):
        self.assertNotIn("Thảo luận:Hari Won", [title for title, _, _ in wiki.pages(self.dump)])
        self.assertEqual(self.persons, {"Trấn Thành", "Hari Won", "Nguyễn Thị Lộ", "Lê Hoàng (đạo diễn)",
                                        "Lê Hoàng (ca sĩ)"})
        self.assertEqual(self.redirects, {"Huỳnh Trấn Thành": "Trấn Thành", "MC Thành": "Trấn Thành"})


class Rows(WithDump):
    def test_the_lead_gives_the_real_name_and_the_stage_name(self):
        (row,) = self.rows("Trấn Thành")
        found = {item.name: (item, person, role) for item, person, role in row}
        self.assertEqual(set(found), {"Trấn Thành", "Huỳnh Trấn Thành"})
        self.assertEqual({person for _, person, _ in found.values()}, {"Trấn Thành"})
        self.assertEqual(inputs.render(found["Trấn Thành"][0]),
                         "[M] Trấn Thành [/M] | Tiêu đề: Trấn Thành | Cùng dòng: Huỳnh Trấn Thành | "
                         "[M] Trấn Thành [/M], tên thật Huỳnh Trấn Thành, là MC.")
        self.assertEqual(found["Huỳnh Trấn Thành"][0].record_id, "Trấn Thành#0")
        self.assertEqual(found["Trấn Thành"][0].node_id, "Trấn Thành#0~p1")

    def test_links_through_redirects_and_lowercase_labels(self):
        (row,) = self.rows("Hari Won")
        self.assertEqual({(item.name, person) for item, person, _ in row},
                         {("Hari Won", "Hari Won"), ("Trấn Thành", "Trấn Thành")})

    def test_roles_are_marked_but_not_the_word_vai_tro(self):
        first, second = self.rows("Phim X")
        self.assertEqual({item.name: role for item, _, role in first},
                         {"Hari Won": False, "Nguyễn Thị Lộ": True, "Trấn Thành": False})
        self.assertEqual([item.name for item, _, _ in second], ["Hari Won"])      # "Lê Hoàng" trỏ hai người

    def test_role_wording(self):
        for before in ("đóng vai ", "trong vai vua ", "hóa thân thành bà ", "Vai diễn "):
            self.assertTrue(wiki.is_role(before + "A", len(before)), before)
        for before in ("giữ vai trò ", "vai trò của ", "tạivai "):
            self.assertFalse(wiki.is_role(before + "A", len(before)), before)

    def test_people_with_the_same_title_share_a_split(self):
        self.assertEqual(wiki.split_of("Lê Hoàng (ca sĩ)"), wiki.split_of("lê hoàng (đạo diễn)"))
        found = {wiki.split_of(f"Người {n}") for n in range(300)}
        self.assertEqual(found, {"train", "val", "test"})


class UnlinkedRoles(WithDump):
    def found(self, content, title="Phim Z"):
        return [{item.name: (item, person, role) for item, person, role in row}
                for row in wiki.rows(title, content, self.persons, self.redirects)]

    def test_a_capitalized_name_after_a_role_cue_is_a_role_of_its_own(self):
        (row,) = self.found("[[Trấn Thành]] đóng vai Chí Cùa. Chí Cùa gặp [[Hari Won]] thủ vai bà Tám.")
        self.assertEqual({name: (person, role) for name, (_, person, role) in row.items()},
                         {"Trấn Thành": ("Trấn Thành", False), "Chí Cùa": ("vai:chí cùa", True),
                          "Hari Won": ("Hari Won", False), "Tám": ("vai:tám", True)})
        self.assertEqual([len(spans) for _, spans in row["Chí Cùa"][0].sentences], [1, 1])
        self.assertIn("Chí Cùa", row["Trấn Thành"][0].others)

    def test_names_of_people_long_runs_and_ordinary_words_are_not_roles(self):
        (row,) = self.found("[[Trấn Thành]] đóng vai Hari Won, vai vua Lê Hoàng, vai diễn của Lan, giữ vai trò Chủ "
                            "tịch, thủ vai Một Hai Ba Bốn Năm, đóng vai [[Chí Phèo]].")
        self.assertEqual(set(row), {"Trấn Thành"})

    def test_one_word_running_into_a_lowercase_word_is_taken_for_a_cut_title(self):
        (row,) = self.found("[[Trấn Thành]] đóng vai Tiến sĩ giỏi, vai Đại úy, thủ vai Khôi, vai “Bond” và vai Chí Cùa "
                            "trong phim.")
        self.assertEqual(set(row), {"Trấn Thành", "Khôi", "Bond", "Chí Cùa"})

    def test_a_page_without_person_links_is_still_read_when_it_names_a_role(self):
        (row,) = self.found("Diễn viên mới nhận vai Oanh.")
        self.assertEqual({name: (person, role) for name, (_, person, role) in row.items()},
                         {"Oanh": ("vai:oanh", True)})

    def test_the_build_counts_them(self):
        write_dump(self.dump, PAGES + [("Phim Y", 0, None, "[[Hari Won]] đóng vai Chí Cùa.")])
        summary = wiki.build(self.dump, self.root / "w")
        self.assertEqual((summary["role_nodes"], summary["unlinked_role_nodes"]), (2, 1))


class Build(WithDump):
    def read(self, folder):
        return {split: [json.loads(line) for line in (folder / f"nodes.{split}.jsonl").read_text("utf-8").splitlines()]
                for split in ("train", "val", "test")}

    def test_nodes_are_written_by_split_capped_and_reproducible(self):
        first, second = self.root / "one", self.root / "two"
        summary = wiki.build(self.dump, first)
        wiki.build(self.dump, second)
        for name in ("nodes.train.jsonl", "nodes.val.jsonl", "nodes.test.jsonl", "summary.json"):
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)
        nodes = [node for rows in self.read(first).values() for node in rows]
        self.assertEqual(summary["nodes"], len(nodes))
        self.assertEqual(summary["person_pages"], 5)
        self.assertEqual(summary["role_nodes"], 1)
        self.assertGreater(summary["pairs"]["same_person_other_name"], 0)
        capped = wiki.build(self.dump, self.root / "three", per_person=1)
        self.assertEqual(capped["nodes"], capped["persons"])

    def test_nodes_can_be_read_back_as_items_with_truth(self):
        wiki.build(self.dump, self.root / "one")
        items, truth = wiki.read_nodes(self.root / "one" / "nodes.train.jsonl")
        self.assertEqual(len(items), len(truth))
        for item in items:
            self.assertIn("[M]", inputs.render(item))

    def test_groups_without_a_fitting_pair_do_not_shorten_the_sample(self):
        def node(number, name, person):
            return (inputs.Item(f"r{number}~p1", f"r{number}", name, "T", (), (), ""), person, False)

        nodes = []
        for n in range(20):      # cùng tiếng cuối, hai cách viết nhưng chỉ một người: không có cặp "tên gần"
            nodes += [node(len(nodes), f"An X{n}", f"một {n}"), node(len(nodes) + 1, f"X{n}", f"một {n}")]
        for n in range(10):      # hai người, hai tên cùng tiếng cuối
            nodes += [node(len(nodes), f"Lan Y{n}", f"lan {n}"), node(len(nodes) + 1, f"Mai Y{n}", f"mai {n}")]
        found = [pair for pair in wiki.sample_pairs(nodes) if pair[0] == "tên gần, khác người"]
        self.assertEqual(len(found), 10)

    def test_sample_pairs_and_command(self):
        output, sample = io.StringIO(), self.root / "sample.md"
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["wiki", "--dump", str(self.dump), "--out", str(self.root / "w"), "--sample", str(sample)])
        self.assertEqual(code, 0, output.getvalue())
        written = sample.read_text("utf-8")
        self.assertIn("vai và người thật", written)
        self.assertIn("[M]", written)


if __name__ == "__main__":
    unittest.main()
