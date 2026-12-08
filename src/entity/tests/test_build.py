import tempfile
import unittest
from unittest import mock

import yaml

from contract.check import check_directory
from src.entity import build, models, text
from src.entity.grouping import inputs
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


def _find(segment, names):
    return [[segment.index(n), segment.index(n) + len(n), 0.9] for n in names if n in segment]


def typed_results(record, per_segment, flags=frozenset()):
    """Kết quả thô giả của một bản ghi. per_segment: số thứ tự đoạn -> {"person"|"org"|"loc": [tên]}."""
    raws = []
    for number, (_, segment) in enumerate(text.segments(record, flags)):
        wanted = per_segment.get(number, {})
        raws.append({"spans": _find(segment, wanted.get("person", ())),
                     "typed": {"ORGANIZATION": _find(segment, wanted.get("org", ())),
                               "LOCATION": _find(segment, wanted.get("loc", ()))}})
    return {record["id"]: raws}


class TypedNodes(unittest.TestCase):
    ALL = ("Person", "Organization", "Location")

    def assemble(self, record, per_segment, types=ALL, model="nlphust"):
        results = typed_results(record, per_segment)
        return build.assemble([record], {}, results, model, types=types)

    def test_unselected_kinds_are_ignored_even_when_extracted(self):
        record = support.record("a", "Nguyễn Văn An", "Nguyễn Văn An làm ở Công ty Mai Linh.")
        per = {0: {"person": ["Nguyễn Văn An"]}, 1: {"person": ["Nguyễn Văn An"], "org": ["Công ty Mai Linh"]}}
        only_people = build.assemble([record], {}, typed_results(record, per), "nlphust", types=("Person",))
        plain = build.assemble([record], {}, {"a": [{"spans": raw["spans"]} for raw in typed_results(record, per)["a"]]},
                               "nlphust")
        self.assertEqual(only_people[:2], plain[:2])
        self.assertEqual([n["node_id"] for n in only_people[0]], ["a~p1"])

    def test_organization_in_title_keeps_its_qualifier_in_the_name_but_not_in_the_mention(self):
        record = support.record("s", "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)")
        nodes, id_map, _ = self.assemble(record, {0: {"org": ["Trường THCS Tân Hà"], "loc": ["Lâm Hà", "Lâm Đồng"]}})
        by_id = {node["node_id"]: node for node in nodes}
        school = by_id["s~o1"]
        self.assertEqual(school["name"], "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)")
        self.assertEqual((school["attributes"]["mentions"][0]["start"], school["attributes"]["mentions"][0]["end"]),
                         (0, 18))
        self.assertEqual([(by_id[key]["node_type"], by_id[key]["name"]) for key in ("s~l1", "s~l2")],
                         [("Location", "Lâm Hà"), ("Location", "Lâm Đồng")])
        self.assertEqual(inputs.status(school["name"], record["canonical_name"], (), (), ()), "name_only")

    def test_qualifier_is_only_for_organization_and_location_titles(self):
        record = support.record("d", "Phơi đồ", "Công ty Mai Linh (Hà Nội) ở Hà Nội.")
        nodes, _, _ = self.assemble(record, {1: {"org": ["Công ty Mai Linh"]}})
        self.assertEqual([n["name"] for n in nodes if n["node_type"] == "Organization"], ["Công ty Mai Linh"])
        person = support.record("p", "Nguyễn Văn An (ca sĩ)")
        nodes, _, _ = self.assemble(person, {0: {"person": ["Nguyễn Văn An"]}})
        self.assertEqual([n["name"] for n in nodes if n["node_type"] == "Person"], ["Nguyễn Văn An"])

    def test_the_same_string_as_two_kinds_makes_two_nodes(self):
        record = support.record("h", "Hà Nội", "Hà Nội tuyển dụng.")
        nodes, id_map, _ = self.assemble(record, {0: {"loc": ["Hà Nội"]}, 1: {"org": ["Hà Nội"]}})
        self.assertEqual(sorted(n["node_id"] for n in nodes), ["h~l1", "h~o1"])
        self.assertEqual(len({row["node_id"] for row in id_map}), 2)

    def test_the_same_name_twice_in_a_record_is_one_node_with_two_mentions(self):
        record = support.record("t", "Hà Nội", "Hà Nội là thủ đô. Hà Nội đông.")
        nodes, _, _ = self.assemble(record, {0: {"loc": ["Hà Nội"]}, 1: {"loc": ["Hà Nội"]}, 2: {"loc": ["Hà Nội"]}})
        self.assertEqual([(n["node_id"], len(n["attributes"]["mentions"])) for n in nodes], [("t~l1", 3)])

    def roles(self, record, per_segment):
        nodes, id_map, _ = self.assemble(record, per_segment)
        return {row["node_id"]: row["role"] for row in id_map}, {n["node_id"]: n["node_type"] for n in nodes}

    def test_a_person_in_the_title_stays_the_subject_even_with_a_place_in_the_title(self):
        roles, types = self.roles(support.record("a", "Nguyễn Văn An (Hà Nội)"),
                                  {0: {"person": ["Nguyễn Văn An"], "loc": ["Hà Nội"]}})
        self.assertEqual(roles, {"a~p1": "subject", "a~l1": "mentioned"})
        self.assertNotIn("Other", types.values())

    def test_a_single_organization_in_a_title_without_people_is_the_subject(self):
        roles, types = self.roles(support.record("b", "Công ty Mai Linh"), {0: {"org": ["Công ty Mai Linh"]}})
        self.assertEqual(roles, {"b~o1": "subject"})
        self.assertNotIn("Other", types.values())

    def test_several_typed_nodes_in_a_title_without_people_leave_the_record_as_other(self):
        record = support.record("c", "Công ty Mai Linh khai trương tại Hà Nội")
        roles, types = self.roles(record, {0: {"org": ["Công ty Mai Linh"], "loc": ["Hà Nội"]}})
        self.assertEqual(roles, {"c": "subject", "c~o1": "mentioned", "c~l1": "mentioned"})
        self.assertEqual(types["c"], "Other")

    def test_a_typed_node_named_like_the_whole_title_is_the_subject_instead_of_an_other_node(self):
        record = support.record("c", "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)")
        roles, types = self.roles(record, {0: {"org": ["Trường THCS Tân Hà"], "loc": ["Lâm Hà", "Lâm Đồng"]}})
        self.assertEqual(roles, {"c~o1": "subject", "c~l1": "mentioned", "c~l2": "mentioned"})
        self.assertNotIn("Other", types.values())

    def test_the_title_match_ignores_case_and_spacing_and_also_covers_names_found_in_the_description(self):
        for kind, key, value in (("org", "o1", "Công Ty Mai Linh"), ("person", "p1", "NGUYỄN VĂN AN")):
            with self.subTest(kind=kind):
                record = support.record("m", " ".join(value.casefold().split()).replace(" ", "  ", 1),
                                        f"{value} tuyển dụng.")
                roles, types = self.roles(record, {1: {kind: [value]}})
                self.assertEqual(roles, {f"m~{key}": "subject"})
                self.assertNotIn("Other", types.values())

    def test_two_typed_nodes_named_like_the_title_keep_the_other_node(self):
        record = support.record("h", "Hà Nội", "Hà Nội tuyển dụng. Hà Nội đông.")
        roles, types = self.roles(record, {1: {"org": ["Hà Nội"]}, 2: {"loc": ["Hà Nội"]}})
        self.assertEqual(roles, {"h": "subject", "h~o1": "mentioned", "h~l1": "mentioned"})
        self.assertEqual(types["h"], "Other")

    def test_a_record_without_any_name_keeps_its_other_node(self):
        roles, types = self.roles(support.record("n", "Phơi đồ ngoài ban công"), {})
        self.assertEqual((roles, types), ({"n": "subject"}, {"n": "Other"}))

    def test_the_node_taking_over_from_an_other_node_gets_the_records_other_names(self):
        record = support.record("c", "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)", aliases=["THCS Tân Hà"])
        nodes, _, _ = self.assemble(record, {0: {"org": ["Trường THCS Tân Hà"], "loc": ["Lâm Hà", "Lâm Đồng"]}})
        found = {node["node_id"]: node["aliases"] for node in nodes}
        self.assertEqual(found, {"c~o1": ["THCS Tân Hà"], "c~l1": [], "c~l2": []})

    def test_typed_nodes_found_only_in_the_description_leave_the_record_as_other(self):
        record = support.record("e", "Phơi đồ", "Công ty Mai Linh ở Hà Nội.")
        roles, types = self.roles(record, {1: {"org": ["Công ty Mai Linh"], "loc": ["Hà Nội"]}})
        self.assertEqual(roles["e"], "subject")
        self.assertEqual(types, {"e": "Other", "e~o1": "Organization", "e~l1": "Location"})

    def test_a_model_that_cannot_find_a_kind_is_refused(self):
        record = support.record("a", "Nguyễn Văn An")
        for model in ("gliner", build.COMBINED):
            with self.assertRaisesRegex(build.BuildError, "Location"):
                build.assemble([record], {}, typed_results(record, {}), model, types=("Person", "Location"))

    def test_summary_counts_nodes_by_type(self):
        record = support.record("c", "Trường THCS Tân Hà khai giảng tại Lâm Hà, Lâm Đồng")
        _, _, summary = self.assemble(record, {0: {"org": ["Trường THCS Tân Hà"], "loc": ["Lâm Hà", "Lâm Đồng"]}})
        self.assertEqual(summary["nodes_by_type"], {"Person": 0, "Organization": 1, "Location": 2, "Other": 1})
        self.assertEqual((summary["person_nodes"], summary["other_nodes"]), (0, 1))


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

    def test_types_option_builds_organizations_and_passes_the_contract(self):
        text = self.build("--types", "Person", "Organization", "Location")
        nodes = self.nodes()
        self.assertEqual(nodes["b2~o1"]["node_type"], "Organization")
        self.assertEqual(nodes["b2~o1"]["name"], "Trường THPT Ví Dụ")
        self.assertNotIn("b2", nodes)                                    # tên dòng có đúng một tổ chức: không còn Other
        self.assertIn("Organization", text)
        self.assertEqual(check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags).errors, [])

    def test_person_only_build_is_the_same_with_the_explicit_option(self):
        self.build()
        first = {n: (self.ws.out / n).read_bytes() for n in ("nodes.jsonl", "id_map.jsonl")}
        self.build("--types", "Person")
        self.assertEqual({n: (self.ws.out / n).read_bytes() for n in first}, first)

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
