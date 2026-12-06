"""Đọc kết quả gom để xem trên giao diện."""
import json
import tempfile
import unittest
from pathlib import Path

from src.entity.grouping import browse, run
from src.entity.tests.test_group_run import node

NODES = [node("a1", "Trấn Thành", "r1", sentence="Trấn Thành dẫn chương trình"),
         node("a2", "Huỳnh Trấn Thành", "r2", sentence="Huỳnh Trấn Thành đóng phim"),
         node("a3", "Trấn Thành", "r3"), node("b1", "Hari Won", "r1", sentence="Hari Won hát"),
         node("c1", "Chi", "r4"), node("o1", "Huế", "r5", node_type="Other")]
PERSONS = [{"person_id": "a1", "name": "Trấn Thành", "aliases": ["Huỳnh Trấn Thành"], "node_ids": ["a1", "a2", "a3"],
            "source_ids": ["r1", "r2", "r3"]},
           {"person_id": "b1", "name": "Hari Won", "aliases": [], "node_ids": ["b1"], "source_ids": ["r1"]},
           {"person_id": "c1", "name": "Chi", "aliases": [], "node_ids": ["c1"], "source_ids": ["r4"]}]
MEMBERS = [{"node_id": n, "person_id": p, "status": s, "score": v} for n, p, s, v in
           (("a1", "a1", "grouped", 0.9), ("a2", "a1", "grouped", 0.8), ("a3", "a1", "grouped", 0.85),
            ("b1", "b1", "single", None), ("c1", "c1", "single", None))]
NEAR = [{"person_id_a": "a1", "person_id_b": "b1", "score": 0.7}, {"person_id_a": "a1", "person_id_b": "c1", "score": 0.75}]


def jsonl(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def written(directory, persons=PERSONS, members=MEMBERS, near=NEAR):
    directory.mkdir(parents=True, exist_ok=True)
    texts = (jsonl(persons), jsonl(members), jsonl(near), json.dumps({"nodes": len(members)}))
    for name, text in zip(run.FILES, texts):
        (directory / name).write_text(text, "utf-8")
    return directory


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        (self.out / "nodes.jsonl").write_text(jsonl(NODES), "utf-8")
        (self.out / "id_map.jsonl").write_text("", "utf-8")


class OtherKind(Folder):
    def test_a_kind_reads_its_own_nodes_files_and_key(self):
        school = dict(node("s1", "Trường A", "r7", node_type="Organization"), node_id="r7~o1")
        (self.out / "nodes.jsonl").write_text(jsonl([*NODES, school]), "utf-8")
        self.assertEqual(list(browse.load_nodes(self.out, "Organization").items), ["r7~o1"])
        groups = [{"organization_id": "r7~o1", "name": "Trường A", "aliases": [], "node_ids": ["r7~o1"],
                   "source_ids": ["r7"]}]
        members = [{"node_id": "r7~o1", "organization_id": "r7~o1", "status": "single", "score": None}]
        near = [{"organization_id_a": "r7~o1", "organization_id_b": "r7~o1", "score": 0.5}]
        directory = self.root / "tổ chức"
        directory.mkdir()
        texts = (jsonl(groups), jsonl(members), jsonl(near), json.dumps({"nodes": 1}))
        for name, text in zip(run.files_of("Organization"), texts):
            (directory / name).write_text(text, "utf-8")
        self.assertIsNone(browse.load_result(directory))                          # Person: không đủ file
        result = browse.load_result(directory, "Organization")
        self.assertEqual((result.kind, result.id_key, list(result.persons)), ("Organization", "organization_id",
                                                                              ["r7~o1"]))
        self.assertEqual(browse.search(result, "trường", 5)[1], 1)
        copy = self.root / "chép"
        browse.publish(directory, copy, "Organization")
        self.assertTrue(browse.identical(directory, copy, "Organization"))


class Reading(Folder):
    def test_person_nodes_with_the_path_of_their_row(self):
        nodes = [dict(found, attributes=found["attributes"] | {"record": {"canonical_name": "Đám cưới", "path": "B › X"}})
                 if found["node_id"] == "a1" else found for found in NODES]
        (self.out / "nodes.jsonl").write_text(jsonl(nodes), "utf-8")
        found = browse.load_nodes(self.out)
        self.assertEqual(list(found.items), ["a1", "a2", "a3", "b1", "c1"])
        self.assertEqual((found.items["a1"].title, found.paths["a1"], found.paths["b1"]), ("Đám cưới", "B › X", ""))

    def test_a_result_needs_all_four_files(self):
        folder = written(self.root / "kết quả")
        self.assertEqual(browse.load_result(folder).persons["a1"]["node_ids"], ["a1", "a2", "a3"])
        for name in run.FILES:
            written(folder)
            (folder / name).unlink()
            self.assertIsNone(browse.load_result(folder))

    def test_suggestions_are_listed_from_both_sides_closest_first(self):
        result = browse.load_result(written(self.root / "r"))
        self.assertEqual(result.near["a1"], [("c1", 0.75), ("b1", 0.7)])
        self.assertEqual(result.near["b1"], [("a1", 0.7)])
        self.assertEqual(result.member["a2"]["score"], 0.8)

    def test_a_result_made_from_other_nodes_is_stale(self):
        nodes = browse.load_nodes(self.out)
        self.assertFalse(browse.stale(nodes, browse.load_result(written(self.root / "r"))))
        self.assertTrue(browse.stale(nodes, browse.load_result(written(self.root / "s", members=MEMBERS[:-1]))))


class Search(Folder):
    def test_by_name_or_other_spelling_biggest_first(self):
        result = browse.load_result(written(self.root / "r"))
        found, total = browse.search(result, "  huỳnh TRẤN ", 10)
        self.assertEqual(([p["person_id"] for p in found], total), (["a1"], 1))
        found, total = browse.search(result, "", 2)
        self.assertEqual(([p["person_id"] for p in found], total), (["a1", "c1"], 3))
        self.assertEqual(browse.search(result, "không ai", 10), ([], 0))


class Shown(unittest.TestCase):
    def test_the_name_is_marked_and_the_text_of_the_data_stays_text(self):
        self.assertEqual(browse.highlighted("<b>An</b> & An", ((3, 5), (12, 14))),
                         "&lt;b&gt;<mark>An</mark>&lt;/b&gt; &amp; <mark>An</mark>")
        self.assertEqual(browse.highlighted("không đánh dấu", ()), "không đánh dấu")


class Publish(Folder):
    def test_the_four_files_are_copied_and_the_node_files_are_left_alone(self):
        preview = written(self.root / "r")
        self.assertFalse(browse.identical(preview, self.out))
        before = (self.out / "nodes.jsonl").read_bytes()
        browse.publish(preview, self.out)
        self.assertTrue(browse.identical(preview, self.out))
        for name in run.FILES:
            self.assertEqual((self.out / name).read_bytes(), (preview / name).read_bytes())
        self.assertEqual((self.out / "nodes.jsonl").read_bytes(), before)

    def test_an_incomplete_result_is_not_published(self):
        preview = written(self.root / "r")
        (preview / "suggestions.jsonl").unlink()
        with self.assertRaises(OSError):
            browse.publish(preview, self.out)
        self.assertFalse((self.out / "persons.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
