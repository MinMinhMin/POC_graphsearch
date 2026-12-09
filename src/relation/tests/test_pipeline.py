"""Luồng ba bước: model trên máy lọc, Jev hỏi có quan hệ không, rồi hỏi quan hệ gì."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from contract import check, validate
from src.entity import kinds
from src.entity.cache import JsonlCache
from src.relation import attributes, jev, local, pairs, pipeline, relations
from src.relation.tests import support

ONTOLOGY = support.ROOT / "ontology"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data, self.out = support.village().write(self.dir)
        self.scorer, self.jev = support.Scorer(), support.Jev()

    def run_it(self, send="fake", **options):
        return pipeline.run(self.data, self.out, ONTOLOGY, self.scorer, self.jev if send == "fake" else send,
                            now=lambda: "2026-12-06T08:00:00+00:00", **options)

    def rows(self, relative):
        return [json.loads(line) for line in (self.out / relative).read_text("utf-8").splitlines()]

    def edge(self, kind):
        [found] = [e for e in self.rows("edges.jsonl") if e["relation_type"] == kind]
        return found


class Flow(Case):
    def test_a_pair_passing_all_three_steps_becomes_an_edge_with_its_evidence(self):
        self.run_it()
        self.assertEqual(self.edge("parent_of"), {
            "relation_type": "parent_of", "source": {"node_id": "r1~p1"}, "target": {"node_id": "r1~p2"},
            "attributes": {},
            "provenance": {"record_id": "r1", "field": "description", "evidence": "Ngọc Hoan là mẹ của  Trịnh Tông.",
                           "method": "model", "confidence": 0.97, "extracted_at": "2026-12-06T08:00:00+00:00"}})

    def test_each_step_only_asks_about_pairs_that_passed_the_one_before(self):
        self.run_it()
        self.assertEqual(len(self.scorer.seen), 6)
        self.assertEqual(sorted(a for a, _ in self.jev.asked["noul"]), ["An", "Giang", "Khoa", "Minh", "Ngọc Hoan"])
        self.assertEqual(sorted(a for a, _ in self.jev.asked["choice"]), ["An", "Khoa", "Minh", "Ngọc Hoan"])

    def test_every_pair_keeps_why_it_stopped_and_the_summary_counts_the_steps(self):
        summary = self.run_it()
        stopped = {row["name_a"]: row["status"] for row in self.rows("relation/pairs.jsonl")}
        self.assertEqual(stopped, {"Ngọc Hoan": "edge", "An": "edge", "Cúc": "local_low", "Giang": "gate_low",
                                   "Khoa": "type_low", "Minh": "edge"})
        self.assertEqual({key: summary["counts"][key] for key in
                          ("pairs", "local_passed", "gate_passed", "edges", "no_evidence", "waiting")},
                         {"pairs": 6, "local_passed": 5, "gate_passed": 4, "edges": 3, "no_evidence": 0, "waiting": 0})
        self.assertEqual(summary["edges_by_type"], {"friend_of": 1, "mentor_of": 1, "parent_of": 1})
        self.assertEqual((summary["entities_with_relation"], summary["complete"]), (6, True))
        self.assertEqual(summary["tokens"], {"gate": 5000, "type": 4000})
        self.assertAlmostEqual(summary["usd"], 9000 * jev.USD_PER_TOKEN)
        self.assertEqual(summary, json.loads((self.out / "relation" / "summary.json").read_text("utf-8")))

    def test_the_direction_follows_the_chosen_answer_and_split_answers_still_count(self):
        self.run_it()
        edge = self.edge("mentor_of")
        self.assertEqual((edge["source"], edge["target"], edge["provenance"]["confidence"]),
                         ({"node_id": "r6~p2"}, {"node_id": "r6~p1"}, 0.5))

    def test_a_symmetric_relation_runs_from_the_smaller_person_id(self):
        self.run_it()
        edge = self.edge("friend_of")
        self.assertEqual((edge["source"], edge["target"]), ({"node_id": "r2~p2"}, {"node_id": "r2~p1"}))
        [row] = [r for r in self.rows("relation/pairs.jsonl") if r["name_a"] == "An"]
        self.assertEqual((row["source_end"], row["target_end"]), ("p-a-binh", "p-z-an"))

    def test_the_edges_and_report_pass_the_contract_checks(self):
        self.run_it()
        result = check.check_directory(self.out, ontology_dir=ONTOLOGY, data=self.data)
        self.assertEqual(result.errors, [])
        self.assertLessEqual({"edges.jsonl", "reports/relation.json"}, set(result.checked))
        ontology = validate.load_ontology(ONTOLOGY)
        types = {node["node_id"]: node["node_type"] for node in self.rows("nodes.jsonl")}
        for edge in self.rows("edges.jsonl"):
            self.assertEqual(validate.validate_edge(edge, ontology, types), [])
        metrics = {m["name"]: m for m in
                   json.loads((self.out / "reports" / "relation.json").read_text("utf-8"))["metrics"]}
        self.assertEqual(metrics["edges"]["value"], 3)
        self.assertIsNone(metrics["edge_precision"]["value"])


class PersonPerson(Case):
    def test_the_cache_keys_of_the_person_person_profile_are_the_ones_already_paid_for(self):
        self.run_it()
        [pair, *_] = pairs.candidates(*(getattr(support.village(), name) for name in
                                        ("records", "nodes", "membership", "id_rows")))[0]
        base = self.out / "relation" / "cache"
        self.assertIsNotNone(JsonlCache(base / "local.jsonl").get(
            JsonlCache.key(local.cache_key(), pair.text, pair.spans)))
        asked = relations.gate_question(pairs.passage(pair), pair.name_a, pair.name_b)
        self.assertIsNotNone(JsonlCache(base / "jev.jsonl").get(jev._key(relations.RULE, asked)))
        self.assertEqual({call.get("profile") for call in JsonlCache(base / "jev_calls.jsonl").values.values()}, {None})

    def test_choosing_only_people_changes_nothing(self):
        self.run_it()
        first = (self.out / "edges.jsonl").read_bytes(), (self.out / "relation" / "pairs.jsonl").read_bytes()
        self.run_it(kinds=(kinds.PERSON,))
        self.assertEqual(((self.out / "edges.jsonl").read_bytes(), (self.out / "relation" / "pairs.jsonl").read_bytes()),
                         first)


class Kinds(unittest.TestCase):
    ALL = (kinds.PERSON, kinds.ORGANIZATION, kinds.LOCATION)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data, self.out = support.workplace().write(self.dir)
        self.scorer, self.jev = support.Scorer(), support.Jev()

    def run_it(self, **options):
        return pipeline.run(self.data, self.out, ONTOLOGY, self.scorer, self.jev,
                            now=lambda: "2026-12-06T08:00:00+00:00", **options)

    def rows(self, relative):
        return [json.loads(line) for line in (self.out / relative).read_text("utf-8").splitlines()]

    def test_a_person_and_an_organization_make_a_works_for_edge_that_passes_the_contract(self):
        summary = self.run_it(kinds=self.ALL)
        edges = {(e["relation_type"], e["source"]["node_id"], e["target"]["node_id"]) for e in self.rows("edges.jsonl")}
        self.assertEqual(edges, {("works_for", "w1~p1", "w1~o1"), ("located_in", "w2~o1", "w2~l1"),
                                 ("located_in", "w3~l2", "w3~l1")})
        self.assertEqual((summary["counts"]["edges"], summary["complete"], summary["kinds"]), (3, True, list(self.ALL)))
        result = check.check_directory(self.out, ontology_dir=ONTOLOGY, data=self.data)
        self.assertEqual(result.errors, [])
        row = next(r for r in self.rows("relation/pairs.jsonl") if r["profile"] == "Person-Organization")
        self.assertEqual((row["end_a"], row["end_b"], row["kind_a"], row["kind_b"], row["source_end"],
                          row["target_end"]), ("p-hung", "o-mailinh", "Person", "Organization", "p-hung", "o-mailinh"))

    def test_each_profile_asks_the_local_model_and_jev_with_its_own_labels_and_rule(self):
        self.run_it(kinds=self.ALL)
        self.assertEqual(sorted(self.scorer.profiles),
                         ["Location-Location", "Organization-Location", "Person-Organization"])
        self.assertEqual(sorted(set(self.jev.states)), sorted(
            relations.PROFILE_BY_KEY[key].rule for key in ("Location-Location", "Organization-Location",
                                                           "Person-Organization")))
        self.assertEqual(self.scorer.loads, 1)

    def test_the_summary_splits_pairs_and_cost_by_profile_and_the_parts_add_up(self):
        summary = self.run_it(kinds=self.ALL)
        by_profile = summary["by_profile"]
        self.assertEqual(list(by_profile), ["Person-Organization", "Organization-Location", "Location-Location"])
        self.assertEqual({key: (found["pairs"], found["local_passed"], found["gate_passed"], found["edges"],
                                found["waiting"]) for key, found in by_profile.items()},
                         {key: (1, 1, 1, 1, 0) for key in by_profile})
        total = sum(summary["tokens"].values())
        self.assertEqual(sum(sum(found["tokens"].values()) for found in by_profile.values()), total)
        self.assertAlmostEqual(sum(found["usd"] for found in by_profile.values()), summary["usd"])
        self.assertEqual(summary["entities_with_relation"], 5)

    def test_a_second_run_pays_nothing_and_writes_the_same_files(self):
        self.run_it(kinds=self.ALL)
        names = ("edges.jsonl", "relation/pairs.jsonl", "relation/summary.json", "reports/relation.json")
        first, asked = [(self.out / name).read_bytes() for name in names], json.dumps(self.jev.asked)
        self.run_it(kinds=self.ALL)
        self.assertEqual([(self.out / name).read_bytes() for name in names], first)
        self.assertEqual((json.dumps(self.jev.asked), self.scorer.loads), (asked, 1))

    def test_a_kind_not_chosen_is_not_read_even_without_its_grouping(self):
        self.data, self.out = support.workplace().write(self.dir / "narrow", skip=(kinds.ORGANIZATION, kinds.LOCATION))
        summary = self.run_it()
        self.assertEqual((summary["counts"]["pairs"], summary["by_profile"], self.scorer.loads), (0, {}, 0))

    def test_a_chosen_kind_without_its_grouping_file_names_the_command_and_writes_nothing(self):
        self.data, self.out = support.workplace().write(self.dir / "half", skip=(kinds.ORGANIZATION,))
        with self.assertRaisesRegex(pipeline.RelationError, "group --type Organization"):
            self.run_it(kinds=(kinds.PERSON, kinds.ORGANIZATION))
        self.assertFalse((self.out / "relation").exists())

    def test_a_chosen_kind_whose_grouping_misses_nodes_names_the_command_and_writes_nothing(self):
        (self.out / "membership.organization.jsonl").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(pairs.PairError, "group --type Organization"):
            self.run_it(kinds=(kinds.PERSON, kinds.ORGANIZATION))
        self.assertFalse((self.out / "relation").exists())

    def test_the_summary_remembers_the_grouping_of_every_chosen_kind(self):
        summary = self.run_it(kinds=self.ALL)
        rows = [row for kind in self.ALL for row in self.rows(kinds.group_files(kind)[1])]
        self.assertEqual(summary["membership"], pipeline.membership_mark(rows))
        rows[-1] = {**rows[-1], "location_id": "khac"}
        self.assertNotEqual(summary["membership"], pipeline.membership_mark(rows))

    def test_counts_and_examples_of_the_new_relations_are_written_back(self):
        ontology = self.dir / "ontology"
        shutil.copytree(ONTOLOGY, ontology)
        self.run_it(kinds=self.ALL)
        pipeline.update_ontology(ontology / "relation_types.yaml", self.rows("edges.jsonl"))
        found = {item["name"]: item for item in yaml.safe_load((ontology / "relation_types.yaml").read_text("utf-8"))}
        self.assertEqual((found["works_for"]["evidence_count"], found["located_in"]["evidence_count"],
                          found["located_in"]["example_record_ids"]), (1, 2, ["w2", "w3"]))


class Estimate(unittest.TestCase):
    def test_one_person_pair_costs_what_it_always_cost(self):
        expected = (pipeline.GATE_TOKENS + pipeline.TYPE_SHARE * pipeline.TYPE_TOKENS) * jev.USD_PER_TOKEN
        self.assertAlmostEqual(pipeline.estimate_usd({"Person-Person": 1}), expected)

    def test_a_profile_with_fewer_answers_asks_a_shorter_question(self):
        shorter = round(pipeline.TYPE_TOKENS * (2 + 3) / 27)
        expected = 2 * (pipeline.GATE_TOKENS + pipeline.TYPE_SHARE * shorter) * jev.USD_PER_TOKEN
        self.assertAlmostEqual(pipeline.estimate_usd({"Person-Location": 2}), expected)
        self.assertLess(pipeline.estimate_usd({"Person-Location": 2}), pipeline.estimate_usd({"Person-Person": 2}))

    def test_profiles_add_up_and_empty_costs_nothing(self):
        both = pipeline.estimate_usd({"Person-Person": 3, "Location-Location": 4})
        self.assertAlmostEqual(both, pipeline.estimate_usd({"Person-Person": 3}) + pipeline.estimate_usd({"Location-Location": 4}))
        self.assertEqual(pipeline.estimate_usd({}), 0)


class Rerun(Case):
    def written(self):
        names = ("edges.jsonl", "relation/pairs.jsonl", "relation/summary.json", "reports/relation.json")
        return [(self.out / name).read_bytes() for name in names]

    def test_a_second_run_pays_nothing_loads_no_model_and_writes_the_same_files(self):
        self.run_it()
        first, asked = self.written(), json.dumps(self.jev.asked)
        self.run_it()
        self.assertEqual((self.written(), json.dumps(self.jev.asked), self.scorer.loads), (first, asked, 1))

    def test_without_jev_the_local_filter_runs_and_no_edge_file_is_written(self):
        summary = self.run_it(send=None)
        self.assertEqual((summary["complete"], summary["counts"]["waiting"], summary["tokens"]), (False, 5, {}))
        self.assertFalse((self.out / "edges.jsonl").exists())
        self.assertFalse((self.out / "reports" / "relation.json").exists())
        self.assertEqual({r["status"] for r in self.rows("relation/pairs.jsonl")}, {"local_low", "waiting_gate"})

    def test_a_trial_run_goes_aside_and_leaves_the_full_result_alone(self):
        self.run_it()
        first = self.written()
        summary = self.run_it(limit=2)
        self.assertEqual((summary["counts"]["pairs"], summary["complete"], self.written()), (2, False, first))
        self.assertTrue((self.out / "relation" / "trial" / "pairs.jsonl").is_file())

    def test_a_run_sent_elsewhere_leaves_the_result_alone_but_shares_its_cache(self):
        self.run_it()
        first, asked, where = self.written(), json.dumps(self.jev.asked), self.dir / "aside"
        summary = self.run_it(to=where)
        self.assertEqual((summary["complete"], self.written(), json.dumps(self.jev.asked), self.scorer.loads),
                         (True, first, asked, 1))
        names = ("edges.jsonl", "pairs.jsonl", "summary.json", "reports/relation.json")
        self.assertEqual([(where / name).read_bytes() for name in names[:3]], first[:3])
        self.assertTrue((where / "reports" / "relation.json").is_file())
        (self.out / "relation" / "cache" / "jev.jsonl").unlink()
        summary = self.run_it(send=None, to=self.dir / "estimate")
        self.assertEqual((summary["counts"]["waiting"], self.written()), (5, first))
        self.assertFalse((self.dir / "estimate" / "edges.jsonl").exists())

    def test_a_missing_grouping_says_what_to_run_first(self):
        (self.out / "membership.jsonl").unlink()
        with self.assertRaisesRegex(pipeline.RelationError, "gom người"):
            self.run_it()

    def test_the_summary_remembers_which_grouping_it_was_made_from(self):
        summary = self.run_it()
        rows = self.rows("membership.jsonl")
        self.assertEqual(summary["membership"], pipeline.membership_mark(rows))
        rows[0]["person_id"] = "khac"
        self.assertNotEqual(summary["membership"], pipeline.membership_mark(rows))


class Ontology(Case):
    def test_counts_and_examples_are_written_back_for_the_extracted_kinds(self):
        ontology = self.dir / "ontology"
        shutil.copytree(ONTOLOGY, ontology)
        self.run_it()
        pipeline.update_ontology(ontology / "relation_types.yaml", self.rows("edges.jsonl"))
        text = (ontology / "relation_types.yaml").read_text("utf-8")
        self.assertTrue(text.startswith("# [relation]"))
        found = {item["name"]: item for item in yaml.safe_load(text)}
        self.assertEqual((found["parent_of"]["evidence_count"], found["parent_of"]["example_record_ids"]), (1, ["r1"]))
        self.assertEqual(found["spouse_of"]["evidence_count"], 0)
        poc = {name for name, item in found.items() if item["origin"] == "poc"}
        self.assertEqual((len(poc), set(found)), (7, poc | set(relations.KINDS)))

    def test_only_the_count_and_example_lines_change_and_writing_twice_changes_nothing(self):
        path = self.dir / "relation_types.yaml"
        before = (ONTOLOGY / "relation_types.yaml").read_text("utf-8")
        path.write_text(before, "utf-8")
        self.run_it()
        pipeline.update_ontology(path, self.rows("edges.jsonl"))
        after = path.read_text("utf-8")
        changed = [new for old, new in zip(before.splitlines(), after.splitlines(), strict=True) if old != new]
        self.assertTrue(changed)
        self.assertTrue(all(line.startswith(("  evidence_count:", "  example_record_ids:")) for line in changed),
                        changed)
        pipeline.update_ontology(path, self.rows("edges.jsonl"))
        self.assertEqual(path.read_text("utf-8"), after)



class Attributes(unittest.TestCase):
    TWO = (kinds.PERSON, kinds.ORGANIZATION)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data, self.out = support.hired().write(self.dir)
        self.scorer, self.jev = support.Scorer(), support.Jev()
        self.finder = support.Roles({support.HIRED: ["giám đốc"]})

    def run_it(self, send="fake", **options):
        return pipeline.run(self.data, self.out, ONTOLOGY, self.scorer, self.jev if send == "fake" else send,
                            now=lambda: "2026-12-06T08:00:00+00:00", **{"kinds": self.TWO, **options})

    def rows(self, relative):
        return [json.loads(line) for line in (self.out / relative).read_text("utf-8").splitlines()]

    def test_an_edge_in_scope_gets_the_role_and_date_its_sentence_states(self):
        summary = self.run_it(roles=self.finder)
        [edge] = self.rows("edges.jsonl")
        self.assertEqual(edge["attributes"], {"role": "giám đốc", "start_date": "2019", "end_date": None})
        [row] = self.rows("relation/pairs.jsonl")
        self.assertEqual((row["attributes"]["roles"], [d["text"] for d in row["attributes"]["dates"]],
                          sorted(row["attributes"]["answers"]), row["attributes"]["values"]),
                         (["giám đốc"], ["2019"], ["date0", "role"], edge["attributes"]))
        self.assertEqual(summary["attributes"],
                         {"edges": 1, "role": 1, "start_date": 1, "end_date": 0, "questions": 2, "waiting": 0})
        self.assertIn(attributes.RULE, self.jev.states)
        self.assertEqual(summary["tokens"]["attributes"], 2000)
        self.assertEqual(summary["by_profile"]["Person-Organization"]["tokens"]["attributes"], 2000)
        self.assertEqual(check.check_directory(self.out, ontology_dir=ONTOLOGY, data=self.data).errors, [])

    def test_without_a_role_finder_edges_stay_as_before(self):
        summary = self.run_it()
        self.assertEqual([edge["attributes"] for edge in self.rows("edges.jsonl")], [{}])
        self.assertNotIn("attributes", summary)

    def test_other_relations_stay_empty_and_the_finder_is_never_loaded(self):
        self.data, self.out = support.village().write(self.dir / "people")
        summary = self.run_it(roles=self.finder, kinds=(kinds.PERSON,))
        self.assertEqual([edge["attributes"] for edge in self.rows("edges.jsonl")], [{}, {}, {}])
        self.assertEqual((self.finder.loads, summary["attributes"]["edges"]), (0, 0))

    def test_without_jev_the_new_questions_wait_and_no_edge_file_is_written(self):
        self.run_it()
        where = self.dir / "preview"
        summary = self.run_it(send=None, roles=self.finder, to=where)
        self.assertEqual((summary["attributes"]["questions"], summary["attributes"]["waiting"], summary["complete"]),
                         (2, 1, False))
        self.assertFalse((where / "edges.jsonl").exists())

    def test_a_second_run_pays_nothing_and_does_not_load_the_finder_again(self):
        self.run_it(roles=self.finder)
        names = ("edges.jsonl", "relation/pairs.jsonl", "relation/summary.json", "reports/relation.json")
        first, asked = [(self.out / name).read_bytes() for name in names], json.dumps(self.jev.asked)
        self.run_it(roles=self.finder)
        self.assertEqual([(self.out / name).read_bytes() for name in names], first)
        self.assertEqual((json.dumps(self.jev.asked), self.finder.loads), (asked, 1))


if __name__ == "__main__":
    unittest.main()
