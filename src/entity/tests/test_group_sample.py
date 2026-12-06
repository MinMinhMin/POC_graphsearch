import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from contract import ids
from src.entity.__main__ import main, parser
from src.entity.grouping import inputs, sample
from src.entity.grouping.inputs import Item


def item(node, name, record=None, sentence="Có {} ở đây.", status=""):
    sentences = ()
    if sentence:
        value = sentence.format(name)
        start = value.index(name)
        sentences = ((value, ((start, start + len(name)),)),)
    return Item(node, record or f"r-{node}", name, f"Dòng {node}", (), sentences, status)


def world():
    """(items, membership): người A đông nhất, người B có hai node, một node đứng một mình."""
    items = [item("a1", "Lê An"), item("a2", "Lê An"), item("a3", "An"), item("a4", "Lê An", record="r-a1"),
             item("a5", "Lê An", sentence=""), item("a6", "Lê An", sentence="Anh đóng vai {} trong phim."),
             item("b1", "Chi"), item("b2", "Chi"), item("c1", "Lê An")]
    membership = [{"node_id": found.node_id, "person_id": {"a": "a1", "b": "b1", "c": "c1"}[found.node_id[0]],
                   "score": None if found.node_id == "c1" else 0.9} for found in items]
    return items, membership


class Pairs(unittest.TestCase):
    def test_every_pair_is_inside_one_person_and_is_what_its_kind_says(self):
        items, membership = world()
        person = {row["node_id"]: row["person_id"] for row in membership}
        found = sample.pairs(items, membership, seed=1, wanted=tuple((kind, 3) for kind, _ in sample.SAMPLE), famous=1)
        self.assertEqual({kind for kind, _, _ in found}, {kind for kind, _ in sample.SAMPLE})
        self.assertEqual(len(found), len({frozenset((a.node_id, b.node_id)) for _, a, b in found}))
        for kind, a, b in found:
            self.assertEqual(person[a.node_id], person[b.node_id])
            self.assertNotEqual(a.node_id, b.node_id)
            same_name = ids.normalize_name(a.name) == ids.normalize_name(b.name)
            checks = {"cùng tên, khác dòng": same_name and a.record_id != b.record_id,
                      "khác tên": not same_name and a.record_id != b.record_id,
                      "cùng dòng": a.record_id == b.record_id,
                      "ít thông tin": not a.sentences or not b.sentences,
                      "có chữ chỉ vai": "a6" in (a.node_id, b.node_id),
                      "người có nhiều lần nhắc": person[a.node_id] == "a1"}
            self.assertTrue(checks[kind], (kind, a.node_id, b.node_id))

    def test_persons_take_turns_and_the_seed_decides(self):
        items, membership = world()
        wanted = (("cùng tên, khác dòng", 2),)
        found = sample.pairs(items, membership, seed=1, wanted=wanted)
        self.assertEqual({a.node_id[0] for _, a, _ in found}, {"a", "b"})
        self.assertEqual(found, sample.pairs(items, membership, seed=1, wanted=wanted))


class OtherKind(unittest.TestCase):
    def test_pairs_follow_whatever_group_key_the_membership_rows_use(self):
        items, membership = world()
        membership = [{"node_id": row["node_id"], "organization_id": row["person_id"], "score": row["score"]}
                      for row in membership]
        found = sample.pairs(items, membership, wanted=(("khác tên", 2),))
        self.assertTrue(found)
        self.assertEqual(found, sample.pairs(items, *[world()[1]], wanted=(("khác tên", 2),)))

    def test_the_sheet_names_the_kind(self):
        items, membership = world()
        found = sample.pairs(items, membership, wanted=(("khác tên", 1),))
        person = sample.sheet(found, membership, {}, kind="Person")
        organization = sample.sheet(found, membership, {}, kind="Organization")
        self.assertIn("cùng một người", person)
        self.assertIn("điểm trong người này", person)
        self.assertIn("cùng một tổ chức", organization)
        self.assertNotIn("cùng một người", organization)
        self.assertEqual(person, sample.sheet(found, membership, {}))

    def test_the_command_reads_the_files_of_the_chosen_kind(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            nodes = [{"node_id": f"r{n}~o1", "node_type": "Organization", "name": "Công ty A", "source_ids": [f"r{n}"],
                      "attributes": {"record": {"canonical_name": f"Dòng {n}", "path": "B › Nhóm"}, "mentions": [
                          {"field": "description", "start": 0, "end": 9, "text": "Công ty A hát."}]}} for n in "12"]
            rows = lambda found: "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in found)
            (root / "nodes.jsonl").write_text(rows(nodes), "utf-8")
            (root / "id_map.jsonl").write_text("", "utf-8")
            (root / "membership.organization.jsonl").write_text(
                rows([{"node_id": f"r{n}~o1", "organization_id": "r1~o1", "score": 0.9} for n in "12"]), "utf-8")
            (root / "data.jsonl").write_text(rows([{"id": "r1", "description": "Công ty."}]), "utf-8")
            review = root / "mau.md"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["group-sample", "--type", "Organization", "--out", str(root), "--data",
                                       str(root / "data.jsonl"), "--review", str(review)]), 0)
            self.assertIn("cùng một tổ chức", review.read_text("utf-8"))


class Sheet(unittest.TestCase):
    def test_each_pair_has_its_text_an_empty_mark_and_its_node_ids(self):
        items, membership = world()
        found = sample.pairs(items, membership, wanted=(("khác tên", 2),))
        paths = {found_item.node_id: "B › Nhóm" for found_item in items}
        sheet = sample.sheet(found, membership, paths, {found[0][1].node_id: "Mô tả riêng của dòng."})
        self.assertIn("Mô tả riêng của dòng.", sheet)
        self.assertEqual(sheet.count("\n**Chấm:** \n"), 2)
        for _, a, b in found:
            self.assertIn(f"<!-- {a.node_id} | {b.node_id} -->", sheet)
            self.assertIn("B › Nhóm", sheet)
            for sentence in (*a.sentences, *b.sentences):
                self.assertIn(inputs.marked(*sentence), sheet)


class Command(unittest.TestCase):
    def test_a_graded_sheet_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            nodes = [{"node_id": n, "node_type": "Person", "name": "Lê An", "source_ids": [f"r{n}"],
                      "attributes": {"record": {"canonical_name": f"Dòng {n}", "path": "B › Nhóm"}, "mentions": [
                          {"field": "description", "start": 0, "end": 5, "text": "Lê An hát."}]}} for n in "12"]
            rows = lambda found: "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in found)
            (root / "nodes.jsonl").write_text(rows(nodes), "utf-8")
            (root / "id_map.jsonl").write_text("", "utf-8")
            (root / "membership.jsonl").write_text(
                rows([{"node_id": n, "person_id": "1", "score": 0.9} for n in "12"]), "utf-8")
            (root / "data.jsonl").write_text(rows([{"id": "r1", "description": "Ca sĩ  quê Huế."}]), "utf-8")
            review = root / "mau.md"
            command = ["group-sample", "--out", str(root), "--data", str(root / "data.jsonl"), "--review", str(review)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(command), 0)
                self.assertIn("Ca sĩ quê Huế.", review.read_text("utf-8"))
                self.assertEqual(main(command), 0)                          # chưa chấm thì ghi lại được
                graded = review.read_text("utf-8").replace("**Chấm:** \n", "**Chấm:** Cùng\n")
                review.write_text(graded, "utf-8")
                self.assertEqual(main(command), 1)
            self.assertEqual(review.read_text("utf-8"), graded)

    def test_defaults(self):
        found = parser().parse_args(["group-sample"])
        self.assertEqual((found.run, found.out, found.review),
                         (sample.main, "out", "out/review/group_pairs_sample.md"))


if __name__ == "__main__":
    unittest.main()
