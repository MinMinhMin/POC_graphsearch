import tempfile
import unittest
from unittest import mock

import yaml

from contract.check import check_directory
from src.entity import build, models
from src.entity.tests import support
from src.entity.tests.support import FakeBackend


class Persons(unittest.TestCase):
    def test_punctuation_and_single_letters_are_not_people(self):
        record = support.record("x", "A, B (Lê An).")
        raws = [{"spans": [[1, 3, 0.9], [3, 4, 0.9], [5, 13, 0.9]]}]
        found = build.persons(record, frozenset(), "nlphust", raws)
        self.assertEqual([(p.name, p.mentions[0]["start"], p.mentions[0]["end"]) for p in found], [("Lê An", 6, 11)])


class Names(unittest.TestCase):
    def test_pronouns_and_bare_titles_are_not_names(self):
        for value in ("Ông", "ông", "cô", "ông bà", "Họ", "Hoa hậu", "nghệ nhân", "Cậu bé", "NSND"):
            with self.subTest(value=value):
                self.assertFalse(build.is_name(value))

    def test_names_with_such_words_are_kept(self):
        for value in ("Ông Lê An", "Cụ Lan", "Bà Triệu", "Anh Thơ", "Trường Giang", "Nữ công nhân", "Wowy"):
            with self.subTest(value=value):
                self.assertTrue(build.is_name(value))

    def test_a_pronoun_span_makes_no_node(self):
        record = support.record("x", "Ông Ba. Ông hát.")
        found = build.persons(record, frozenset(), "gliner", [{"spans": [[0, 6, 0.9], [8, 11, 0.9]]}])
        self.assertEqual([p.name for p in found], ["Ông Ba"])


class Build(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)

    def build(self, *extra):
        code, text = self.ws.run("build", *extra)
        self.assertEqual(code, 0, text)
        return text

    def nodes(self, directory="out"):
        return self.ws.by(f"{directory}/nodes.jsonl", "node_id")

    def mapping(self):
        found = {}
        for row in self.ws.rows("out/id_map.jsonl"):
            found.setdefault(row["record_id"], []).append((row["node_id"], row["role"]))
        return found

    def test_one_node_per_person_and_an_other_node_when_the_name_has_nobody(self):
        self.build()
        nodes = self.nodes()
        self.assertEqual({key: (n["node_type"], n["name"]) for key, n in nodes.items()}, {
            "a1~p1": ("Person", "Nguyễn Văn An"), "a1~p2": ("Person", "Lê Lợi"),
            "b2": ("Other", "Trường THPT Ví Dụ"), "b2~p1": ("Person", "Lê Lợi"),
            "c3~p1": ("Person", "Trấn Thành"), "c3~p2": ("Person", "Hari Won"),
            "d4~p1": ("Person", "Cụ Lan"), "e5": ("Other", "Phơi đồ ngoài ban công"),
            "f6~p1": ("Person", "Trần Văn Cường"), "g7~p1": ("Person", "Lê Bá")})
        self.assertEqual(self.mapping(), {
            "a1": [("a1~p1", "subject"), ("a1~p2", "mentioned")],
            "b2": [("b2", "subject"), ("b2~p1", "mentioned")],
            "c3": [("c3~p1", "mentioned"), ("c3~p2", "mentioned")],
            "d4": [("d4~p1", "subject")], "e5": [("e5", "subject")], "f6": [("f6~p1", "subject")],
            "g7": [("g7~p1", "subject")]})
        self.assertEqual(check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags).errors, [])

    def test_a_person_node_says_where_it_was_found_and_keeps_the_record_metadata(self):
        self.build()
        node = self.nodes()["a1~p1"]
        self.assertEqual([(m["field"], m["text"]) for m in node["attributes"]["mentions"]],
                         [("canonical_name", "Nguyễn Văn An"), ("description", "Nguyễn Văn An là một ca sĩ.")])
        self.assertEqual((node["attributes"]["extracted_by"], node["attributes"]["type_status"]),
                         ("nlphust", "tentative"))
        owner = self.nodes()["f6~p1"]
        self.assertEqual(owner["aliases"], ["C. Trần", "Cường Trần", "Trần Văn Cường (giữ)"])
        self.assertEqual((owner["attributes"]["record"]["dang"], owner["attributes"]["record"]["canonical_name"]),
                         ("Danh nhân", "Trần Văn Cường (giữ)"))
        row = next(r for r in self.ws.rows("out/id_map.jsonl") if r["node_id"] == "a1~p2")
        self.assertEqual((row["method"], row["confidence"], row["flags"]), ("rule", 0.9, []))
        self.assertIn("description", row["reason"])

    def test_each_model_keeps_its_own_output(self):
        self.build()
        self.build("--model", "gliner", "--no-publish")
        self.assertEqual(FakeBackend.loads, ["nlphust", "gliner"])
        self.assertIn("Cụ Lan", self.nodes()["d4~p1"]["name"])                    # out/ vẫn là của nlphust
        self.assertEqual(self.nodes("out/models/gliner")["d4~p1"]["name"], "Bà Cụ Lan")
        self.assertEqual(self.nodes("out/models/nlphust"), self.nodes())
        self.assertNotIn("a1~p2", self.nodes("out/models/gliner"))

    def test_combined_build_takes_people_from_both_models(self):
        text = self.build("--model", "combined")
        self.assertEqual(FakeBackend.loads, ["nlphust", "gliner"])
        nodes = self.nodes()
        self.assertEqual((nodes["d4~p1"]["name"], nodes["d4~p1"]["aliases"]), ("Cụ Lan", ["Bà Cụ Lan"]))
        self.assertEqual(nodes["d4~p1"]["attributes"]["found_by"], ["gliner", "nlphust"])
        self.assertEqual(nodes["a1~p2"]["attributes"]["found_by"], ["nlphust"])
        self.assertEqual(nodes["a1~p1"]["attributes"]["extracted_by"], "combined")
        self.assertEqual(self.nodes("out/models/combined"), nodes)
        summary = (self.ws.out / "entity" / "summary.json").read_text(encoding="utf-8")
        self.assertIn('"both": 6', summary)
        self.assertIn("Kết hợp", text)
        self.assertEqual(check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags).errors, [])

    def test_rebuild_is_identical_without_loading_a_model(self):
        self.build()
        first = {n: (self.ws.out / n).read_bytes() for n in ("nodes.jsonl", "id_map.jsonl")}
        FakeBackend.loads.clear()
        self.build()
        self.assertEqual(FakeBackend.loads, [])
        self.assertEqual({n: (self.ws.out / n).read_bytes() for n in first}, first)

    def test_changed_data_runs_the_model_again(self):
        self.build()
        FakeBackend.loads.clear()
        self.ws.write_records((support.record("a1", "Không ai"), *support.RECORDS[1:]))
        self.build()
        self.assertEqual(FakeBackend.loads, ["nlphust"])
        self.assertEqual(self.nodes()["a1"]["node_type"], "Other")

    def test_failing_model_stops_the_build(self):
        def broken(*args, **kwargs):
            raise models.ModelError("không thấy GPU: dùng --device cpu")
        with mock.patch.object(models, "load", broken):
            code, text = self.ws.run("build")
        self.assertEqual(code, 1)
        self.assertIn("--device cpu", text)
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_summary_and_ontology(self):
        self.build("--update-ontology")
        summary = (self.ws.out / "entity" / "summary.json").read_text(encoding="utf-8")
        for expected in ('"person_nodes": 8', '"other_nodes": 2', '"records_with_person": 6',
                         '"records_with_several_in_name": 1'):
            self.assertIn(expected, summary)
        content = (self.ws.ontology / "node_types.yaml").read_text(encoding="utf-8")
        items = {item["name"]: item for item in yaml.safe_load(content)}
        self.assertEqual((items["Person"]["record_count"], items["Other"]["record_count"]), (8, 2))
        self.assertEqual(items["Person"]["example_record_ids"], ["a1", "b2", "c3", "d4", "f6"])


if __name__ == "__main__":
    unittest.main()
