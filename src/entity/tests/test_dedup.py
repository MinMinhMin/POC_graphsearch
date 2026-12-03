import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from contract.check import check_directory
from src.entity import certify, dedup, levels, llm, names
from src.entity.signals import RecordFlag, signal
from src.entity.tests import support, test_llm

BIO = "(sinh năm 1968) là một doanh nhân sáng lập Vingroup."


class BirthYear(unittest.TestCase):
    def test_patterns(self):
        cases = [("Cao Thị Ngọc Dung (sinh ngày 8 tháng 10 năm 1957, quê quán tại Quảng Ngãi)", 1957),
                 ("Ông (sinh năm 1952 tại Phú Thọ)", 1952),
                 ("Bà sinh ngày 14/12/1968 tại Huế.", 1968),
                 ("Nguyễn Thị Định (1920–1992), còn được gọi là Ba Định", 1920),
                 ("Trường thành lập năm 1975", None),
                 ("Học sinh năm 2020 đạt giải.", None),
                 ("", None)]
        for text, year in cases:
            with self.subTest(text=text):
                self.assertEqual(dedup.birth_year(text), year)


class Pairs(unittest.TestCase):
    def setup_records(self, *records, flags=None, types=None):
        self.records = {r["id"]: r for r in records}
        self.flags = {k: RecordFlag(frozenset(v)) for k, v in (flags or {}).items()}
        self.names = {k: names.clean_name(r, False, {}) for k, r in self.records.items()}
        self.decisions = {k: levels.Decision((types or {}).get(k, "Person"), "E2", (signal("group", "Person"),))
                          for k in self.records}
        return dedup.candidate_pairs(self.records, self.names, self.flags)

    def blockers(self, *ids):
        return dedup.blockers(list(ids), self.records, self.names, self.flags, self.decisions)

    def test_m1_hold_pair_with_identical_description(self):
        pairs = self.setup_records(
            support.record("a", "Áo A", description="Giống nhau."),
            support.record("b", "Áo B", description="Giống nhau.", g500k_hold={"source_entity_id": "a"}),
            support.record("c", "Áo C", description="Khác.", g500k_hold={"source_entity_id": "a"}),
            support.record("d", "Áo D", description="Giống nhau.", g500k_hold={"source_entity_id": "không có"}))
        self.assertEqual(pairs["M1"], [("a", "b")])

    def test_m2_same_name_path_and_description(self):
        pairs = self.setup_records(
            support.record("a", "Lê  An", description="Mô tả."), support.record("b", "lê an", description="Mô tả."),
            support.record("c", "Lê An", support.HOME, description="Mô tả."),
            support.record("d", "Lê Ba"), support.record("e", "Lê Ba"))
        self.assertEqual(pairs["M2"], [("a", "b")])

    def test_m3_qualifier_found_in_the_other_description(self):
        pairs = self.setup_records(
            support.record("a", "Phạm Nhật Vượng (Vingroup)"),
            support.record("b", "Phạm Nhật Vượng", description=BIO),
            support.record("c", "Phạm Nhật Vượng (Hàng không)"))
        self.assertEqual(pairs["M3"], [("a", "b")])

    def test_mismatched_description_is_no_evidence(self):
        pairs = self.setup_records(
            support.record("a", "Lê An (Vingroup)", description=BIO),
            support.record("b", "Lê An", description=BIO, g500k_hold={"source_entity_id": "a"}),
            flags={"b": ["name_description_mismatch"]})
        self.assertEqual({rule: found for rule, found in pairs.items() if found}, {})

    def test_blockers(self):
        self.setup_records(
            support.record("a", "Lê An", description="(sinh năm 1950)"),
            support.record("b", "Lê An", description="(sinh năm 1960)"),
            support.record("c", "Trường THPT Chu Văn An (Thái Nguyên)", support.SCHOOL),
            support.record("d", "Trường THPT Chu Văn An (An Giang)", support.SCHOOL),
            support.record("e", "Lê An"),
            {**support.record("f", "Lê An", description="(sinh năm 1950)"),
             "attrs": {"path": "B › x › y", "description": "(sinh năm 1951)"}},
            flags={"e": ["test_record"]}, types={"c": "School", "d": "School"})
        self.assertIn("năm sinh", " ".join(self.blockers("a", "b")))
        self.assertIn("địa điểm", " ".join(self.blockers("c", "d")))
        self.assertIn("thử", " ".join(self.blockers("a", "e")))
        self.assertIn("hai năm sinh", " ".join(self.blockers("a", "f")))
        self.assertIn("khác loại", " ".join(self.blockers("a", "c")))

    def test_blockers_are_checked_on_the_whole_group(self):
        self.setup_records(
            support.record("a", "Lê An", description="(sinh năm 1950)"), support.record("b", "Lê An"),
            support.record("c", "Lê An", description="(sinh năm 1960)"))
        groups, review = dedup.merge_groups({"M2": [("a", "b"), ("b", "c")]}, {"M2": 0.99}, self.records, self.names,
                                            self.flags, self.decisions)
        self.assertEqual([g["record_ids"] for g in groups], [["a", "b"]])
        self.assertEqual([(r["record_ids"], "năm sinh" in r["reason"]) for r in review], [(["b", "c"], True)])

    def test_uncertified_rule_merges_nothing(self):
        self.setup_records(support.record("a", "Lê An"), support.record("b", "Lê An"))
        groups, review = dedup.merge_groups({"M2": [("a", "b")]}, {}, self.records, self.names, self.flags,
                                            self.decisions)
        self.assertEqual(groups, [])
        self.assertEqual((review[0]["kind"], review[0]["rule"]), ("merge_candidate", "M2"))

    def test_llm_candidates(self):
        self.setup_records(
            support.record("a", "NSND Lê An", description="Một."), support.record("b", "Lê An", description="Hai."),
            support.record("c", "Lê An"), support.record("d", "Lê An", support.HOME, description="Ba."),
            support.record("e", "Lê Ba", description="(sinh năm 1950) x"),
            support.record("f", "Lê Ba", description="(sinh năm 1960) y"),
            support.record("g", "Lê Cu", description="x"), support.record("h", "Lê Cu", description="y"),
            types={"d": "Activity"})
        found = dedup.llm_candidates(self.records, self.names, self.flags, self.decisions, {("g", "h")})
        self.assertEqual(found, [("a", "b")])


class MergedBuild(unittest.TestCase):
    RECORDS = (
        support.record("a1", "NSND Bé Mơ", description="Hát nhạc trẻ.", dang="Danh nhân"),
        support.record("b2", "Bé Mơ", description="Hát nhạc trẻ.", g500k_hold={"source_entity_id": "a1"}),
        support.record("c3", "Trần Ba", description="Trần Ba (sinh năm 1980) là một ca sĩ.", aka=["Ba Bi"]),
        support.record("d4", "Trần Ba", description="Trần Ba sinh năm 1980, hát nhạc trẻ."),
    )

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = support.Workspace(tmp.name, records=self.RECORDS, flags={})
        self.env = Path(tmp.name) / ".env"
        self.env.write_text("CLOUD_BASE_URL=http://llm.invalid/v1\nCLOUD_API_KEY=k\n", encoding="utf-8")
        transport = test_llm.Transport(lambda rows: [{"i": r["i"], "verdict": "same", "reason": "cùng năm sinh"}
                                                     for r in rows])
        patcher = mock.patch.object(llm, "http_transport", lambda *a, **k: transport)
        patcher.start()
        self.addCleanup(patcher.stop)

    def build(self):
        code, text = self.ws.run("build", "--no-model", "--llm", "on", "--env", str(self.env))
        self.assertEqual(code, 0, text)

    def certify(self, *rules):
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        entries = [{"stratum": f"merge/{rule}", "population": 1, "sample_size": 1, "errors": 0, "lower_bound": 0.991,
                    "passed": True, "rule_version": strata["rule_versions"]["merge-llm" if rule == "M4" else "merge"]}
                   for rule in rules]
        self.ws.certified.write_text(yaml.safe_dump(entries), encoding="utf-8")

    def test_nothing_is_merged_before_certification(self):
        self.build()
        self.assertEqual(len(self.ws.rows("out/nodes.jsonl")), 4)
        candidates = {(r["rule"], tuple(r["record_ids"])) for r in self.ws.rows("out/entity/merge_candidates.jsonl")}
        self.assertEqual(candidates, {("M1", ("a1", "b2")), ("M2", ("a1", "b2")), ("M4", ("c3", "d4"))})
        review = {r["rule"] for r in self.ws.rows("out/entity/review.jsonl") if r["kind"] == "merge_candidate"}
        self.assertEqual(review, {"M1", "M2", "M4"})

    def test_certified_rules_merge(self):
        self.build()
        self.certify("M1", "M4")
        self.build()
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        self.assertEqual(sorted(nodes), ["a1", "c3"])
        self.assertEqual(nodes["a1"]["name"], "Bé Mơ")
        self.assertIn("NSND Bé Mơ", nodes["a1"]["aliases"])
        self.assertEqual(nodes["a1"]["source_ids"], ["a1", "b2"])
        self.assertEqual(nodes["a1"]["attributes"]["type_level"], "E4")       # mức yếu nhất trong nhóm
        self.assertEqual(nodes["c3"]["attributes"]["birth_year"], 1980)
        self.assertEqual(nodes["c3"]["attributes"]["field"], support.SINGER[1])
        rows = self.ws.by("out/id_map.jsonl", "record_id")
        self.assertEqual((rows["a1"]["method"], rows["a1"]["confidence"]), ("identity", 1.0))
        self.assertEqual((rows["b2"]["method"], rows["b2"]["confidence"], rows["b2"]["node_id"]), ("rule", 0.991, "a1"))
        self.assertTrue(rows["b2"]["reason"].startswith("M1:"))
        self.assertEqual((rows["d4"]["method"], rows["d4"]["node_id"]), ("llm", "c3"))
        self.assertIn("cùng năm sinh", rows["d4"]["reason"])
        result = check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags)
        self.assertEqual(result.errors, [])

    def test_merged_node_is_confirmed_only_when_every_member_is(self):
        self.build()
        self.certify("M1")
        entries = yaml.safe_load(self.ws.certified.read_text(encoding="utf-8"))
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        entries.append({**entries[0], "stratum": "Person/E2", "population": 1000, "sample_size": 313,
                        "rule_version": strata["rule_versions"]["E2"]})
        self.ws.certified.write_text(yaml.safe_dump(entries), encoding="utf-8")
        self.build()
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        self.assertEqual(nodes["a1"]["attributes"]["type_status"], "tentative")

    def test_llm_rule_is_sampled_only_after_every_pair_is_answered(self):
        self.build()
        self.ws.write_records((*self.RECORDS,
                               support.record("e5", "Lý Tư", description="Lý Tư sinh năm 1990 là ca sĩ."),
                               support.record("f6", "Lý Tư", description="Lý Tư (sinh năm 1990) hát rock.")))
        code, text = self.ws.run("build", "--no-model", "--llm", "cache", "--env", str(self.env))
        self.assertEqual(code, 0, text)
        sample = ("sample", "--merge", "M4", "--eval", str(self.ws.eval))
        code, text = self.ws.run(*sample)
        self.assertEqual(code, 1, text)                    # một cặp đã trả lời, một cặp còn chờ
        self.assertIn("chưa trả lời", text)
        self.build()
        code, text = self.ws.run(*sample)
        self.assertEqual(code, 0, text)

    def entry(self, stratum, level, population, sample_size):
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        return {"stratum": stratum, "population": population, "sample_size": sample_size, "errors": 0,
                "lower_bound": 0.991, "passed": True, "rule_version": strata["rule_versions"][level]}

    def statuses(self):
        return {key: node["attributes"]["type_status"]
                for key, node in self.ws.by("out/nodes.jsonl", "node_id").items()}

    def test_full_labelling_does_not_cover_members_added_later(self):
        self.build()
        count = sum(row["type_level"] == "E2" for row in self.ws.rows("out/entity/records.jsonl"))
        for population, sample_size, expected in ((count, count, "confirmed"), (count - 1, count - 1, "tentative"),
                                                  (count - 1, count - 2, "confirmed")):
            with self.subTest(population=population, sample_size=sample_size):
                self.ws.certified.write_text(
                    yaml.safe_dump([self.entry("Person/E2", "E2", population, sample_size)]), encoding="utf-8")
                self.build()
                self.assertEqual(self.statuses()["c3"], expected)

    def test_fully_labelled_rule_stops_merging_when_it_gets_new_pairs(self):
        self.build()
        self.certify("M1")                                   # gán toàn bộ đúng 1 cặp
        self.ws.write_records((*self.RECORDS, support.record("e5", "Lý Tư", description="Một."),
                               support.record("f6", "Lý Tư Tư", description="Một.",
                                              g500k_hold={"source_entity_id": "e5"})))
        self.build()
        self.assertEqual(len(self.ws.rows("out/nodes.jsonl")), 6)

    def test_person_titles(self):
        self.build()
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        self.assertEqual(nodes["a1"]["attributes"]["titles"], ["NSND"])


if __name__ == "__main__":
    unittest.main()
