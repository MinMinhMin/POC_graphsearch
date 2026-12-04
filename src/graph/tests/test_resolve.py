"""Test tìm node xuất phát theo tên. Không cần database."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from src.graph import cli, resolve
from src.graph.store import MemoryStore

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def node(node_id, node_type, name, aliases=()):
    return {"node_id": node_id, "node_type": node_type, "name": name, "aliases": list(aliases),
            "attributes": {}, "source_ids": [node_id], "external": False}


def rel(source, target, relation_type="works_for"):
    return {"relation_type": relation_type, "source_id": source, "target_id": target,
            "attributes": {}, "provenance": []}


GRAPH = {
    "nodes": [
        node("p-hung-1", "Person", "Nguyễn Văn Hùng"),
        node("p-hung-2", "Person", "Nguyễn Văn Hùng"),
        node("p-hung-3", "Person", "Nguyễn Văn Hưng"),
        node("p-vuong", "Person", "Phạm Nhật Vượng",
             ["Phạm Nhật Vượng (Chủ tịch Vingroup)", "Phạm Thu Hương - Phó Chủ tịch Vingroup"]),
        node("p-nsnd", "Person", "NSND Thanh Hoa"),
        node("p-tung", "Person", "Sơn Tùng M-TP"),
        node("c-vin", "Company", "Vingroup"),
        node("c-fpt", "Company", "FPT"),
        node("p-tai", "Person", "Vingroup"),
    ],
    "relationships": [rel("p-hung-1", "c-vin"), rel("p-hung-2", "c-fpt"), rel("p-vuong", "c-vin")],
}


def ids(found):
    return [c["node_id"] for c in found]


class KeyTest(unittest.TestCase):
    def test_fold_removes_vietnamese_marks(self):
        self.assertEqual(resolve.fold("Đặng Thị Hường"), "Dang Thi Huong")

    def test_clean_key_drops_brackets_titles_punctuation(self):
        self.assertEqual(resolve.clean_key("  TS.  Nguyễn Văn A (Hà Nội) "), "nguyễn văn a")
        self.assertEqual(resolve.clean_key("NSND Thanh Hoa"), "thanh hoa")
        self.assertEqual(resolve.clean_key("Bằng Kiều (rock)"), "bằng kiều")

    def test_title_is_kept_when_nothing_else_remains(self):
        self.assertEqual(resolve.clean_key("Bà Triệu"), "bà triệu")

    def test_head_before_dash_is_a_key(self):
        self.assertIn("phạm thu hương", resolve.keys("Phạm Thu Hương - Phó Chủ tịch Vingroup", "clean"))


class FindTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = resolve.NameIndex(GRAPH)

    def find(self, text, types=None):
        return resolve.resolve(self.index, text, types)

    def test_exact_name_with_same_name_returns_all_homonyms(self):
        status, found = self.find("Nguyễn Văn Hùng")
        self.assertEqual((status, sorted(ids(found))), ("many", ["p-hung-1", "p-hung-2"]))
        self.assertEqual({c["match"] for c in found}, {"exact"})

    def test_case_and_spaces_do_not_matter(self):
        self.assertEqual(sorted(ids(self.find("  nguyễn   văn hùng ")[1])), ["p-hung-1", "p-hung-2"])
        self.assertEqual(self.find("phạm nhật vượng")[0], "one")

    def test_missing_marks_still_finds_but_marks_win_when_present(self):
        status, found = self.find("nguyen van hung")
        self.assertEqual((status, sorted(ids(found))), ("many", ["p-hung-1", "p-hung-2", "p-hung-3"]))
        self.assertEqual({c["match"] for c in found}, {"folded"})
        self.assertEqual(ids(self.find("Nguyễn Văn Hưng")[1]), ["p-hung-3"])

    def test_alias_with_brackets_and_dash(self):
        self.assertEqual(ids(self.find("Phạm Thu Hương")[1]), ["p-vuong"])
        self.assertEqual(self.find("Phạm Thu Hương")[1][0]["matched"], "Phạm Thu Hương - Phó Chủ tịch Vingroup")

    def test_title_in_query_or_in_name(self):
        self.assertEqual(ids(self.find("Thanh Hoa")[1]), ["p-nsnd"])
        self.assertEqual(ids(self.find("nsnd thanh hoa")[1]), ["p-nsnd"])

    def test_punctuation_in_name(self):
        self.assertEqual(ids(self.find("son tung m tp")[1]), ["p-tung"])

    def test_type_filter_falls_through_to_next_level(self):
        self.assertEqual(sorted(ids(self.find("Vingroup")[1])), ["c-vin", "p-tai"])
        self.assertEqual(ids(self.find("Vingroup", {"Company"})[1]), ["c-vin"])

    def test_none(self):
        self.assertEqual(self.find("Không Có Người Này"), ("none", []))

    def test_candidates_show_neighbours_and_most_connected_first(self):
        found = self.find("Nguyễn Văn Hùng")[1]
        by_id = {c["node_id"]: c for c in found}
        self.assertEqual(by_id["p-hung-1"]["neighbours"][0]["name"], "Vingroup")
        self.assertEqual(by_id["p-hung-2"]["neighbours"][0]["name"], "FPT")
        self.assertIn("works_for→ FPT", resolve.describe(by_id["p-hung-2"]))


class CliTest(unittest.TestCase):
    """find và ask với backend memory."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state = str(Path(cls.tmp.name) / "state.json")
        store = MemoryStore(cls.state)
        store.sync_graph(GRAPH, None)
        cls.base = ["--backend", "memory", "--ontology", str(FIXTURES), "--out", cls.tmp.name,
                    "--state", cls.state]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, command, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([command, *args, *self.base])
        return code, out.getvalue()

    def test_ask_by_name_without_marks(self):
        code, out = self.run_cli("ask", "--name", "pham nhat vuong", "--chain", "works_for")
        self.assertEqual(code, 0)
        self.assertIn("Vingroup", out)

    def test_ask_stops_and_lists_candidates_when_name_is_ambiguous(self):
        code, out = self.run_cli("ask", "--name", "Nguyễn Văn Hùng", "--chain", "works_for")
        self.assertEqual(code, 2)
        self.assertIn("p-hung-1", out)
        self.assertIn("p-hung-2", out)
        self.assertNotIn("kết quả", out)

    def test_ask_with_node_id_picks_one_homonym(self):
        code, out = self.run_cli("ask", "--node-id", "p-hung-2", "--chain", "works_for")
        self.assertEqual(code, 0)
        self.assertIn("FPT", out)
        self.assertNotIn("Vingroup", out)

    def test_ask_unknown_name_and_bad_arguments(self):
        self.assertEqual(self.run_cli("ask", "--name", "Không Có", "--chain", "works_for")[0], 1)
        self.assertEqual(self.run_cli("ask", "--chain", "works_for")[0], 1)
        self.assertEqual(self.run_cli("ask", "--node-id", "x", "--chain", "works_for")[0], 1)

    def test_find_exit_code(self):
        self.assertEqual(self.run_cli("find", "Vingroup", "--type", "Company")[0], 0)
        self.assertEqual(self.run_cli("find", "Không Có")[0], 1)


if __name__ == "__main__":
    unittest.main()
