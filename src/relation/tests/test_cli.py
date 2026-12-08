"""Dòng lệnh python3 -m src.relation, model trên máy và Jev đều giả."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import kinds
from src.relation import jev, local, pipeline
from src.relation.__main__ import main
from src.relation.tests import support


class Cli(unittest.TestCase):
    build = staticmethod(support.village)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data, self.out = self.build().write(self.dir)
        self.scorer, self.service, self.keys = support.Scorer(), support.Jev(), []

        def transport(key):
            self.keys.append(key)
            return self.service
        self.finder = support.Roles()
        for target, name, value in ((local, "load", lambda device: self.scorer()), (jev, "http_transport", transport),
                                    (local, "load_roles", lambda device: self.finder())):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ, {}, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(jev.KEY, None)

    def extract(self, *extra, key="khoa-thu"):
        env = self.dir / ".env"
        env.write_text(f"{jev.KEY}={key}\n", encoding="utf-8")
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["extract", "--data", str(self.data), "--out", str(self.out), "--ontology",
                         str(support.ROOT / "ontology"), "--env", str(env), *extra])
        return code, said.getvalue()


class Extract(Cli):
    def test_extract_writes_the_edges_and_says_what_it_cost_without_showing_the_key(self):
        code, said = self.extract()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.keys, ["khoa-thu"])
        self.assertTrue((self.out / "edges.jsonl").is_file())
        self.assertIn("3 cạnh", said)
        self.assertIn("USD", said)
        self.assertNotIn("khoa-thu", said)

    def test_without_a_key_nothing_runs(self):
        code, said = self.extract(key="")
        self.assertEqual(code, 1)
        self.assertIn(jev.KEY, said)
        self.assertEqual(self.scorer.seen, [])

    def test_no_api_needs_no_key_and_says_how_much_would_be_asked(self):
        code, said = self.extract("--no-api", key="")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.keys, [])
        self.assertIn("5 cặp", said)
        self.assertFalse((self.out / "edges.jsonl").exists())


    def test_a_preview_writes_only_where_it_is_sent_and_never_the_ontology(self):
        where = self.dir / "preview"
        code, said = self.extract("--no-api", "--to", str(where), key="")
        self.assertEqual(code, 0, said)
        self.assertTrue((where / "summary.json").is_file())
        self.assertFalse((self.out / "relation" / "summary.json").exists())
        self.assertIn(str(where), said)
        code, said = self.extract("--to", str(where), "--update-ontology")
        self.assertEqual(code, 1)
        self.assertIn("--to", said)
        self.assertEqual(self.keys, [])


class ExtractKinds(Cli):
    build = staticmethod(support.workplace)
    ALL = ("--types", kinds.PERSON, kinds.ORGANIZATION, kinds.LOCATION)

    def test_without_types_only_people_are_asked_for(self):
        code, said = self.extract()
        self.assertEqual(code, 0, said)
        self.assertIn("0 cặp ứng viên", said)
        self.assertEqual(self.scorer.loads, 0)

    def test_the_chosen_kinds_are_run_and_every_profile_says_its_pairs_edges_and_cost(self):
        code, said = self.extract(*self.ALL)
        self.assertEqual(code, 0, said)
        self.assertIn("3 cạnh", said)
        for title in ("Người – Tổ chức", "Tổ chức – Địa điểm", "Địa điểm – Địa điểm"):
            [line] = [line for line in said.splitlines() if line.startswith(f"  {title}")]
            self.assertIn("1 cặp", line)
            self.assertIn("1 cạnh", line)
            self.assertIn("USD", line)
        self.assertNotIn("Người – Người", said)

    def test_without_jev_the_estimate_adds_up_the_profiles_still_waiting(self):
        code, said = self.extract(*self.ALL, "--no-api", key="")
        self.assertEqual(code, 0, said)
        wanted = pipeline.estimate_usd({"Person-Organization": 1, "Organization-Location": 1, "Location-Location": 1})
        self.assertIn(f"{wanted:.4f} USD", said)
        self.assertIn("còn 3 cặp", said)

    def test_job_titles_and_dates_are_filled_unless_switched_off(self):
        self.finder.spans = {"Hùng làm việc cho Mai Linh.": ["nhân viên"]}
        code, said = self.extract(*self.ALL, "--no-attributes")
        self.assertEqual((code, self.finder.loads, self.service.asked["attributes"]), (0, 0, []), said)
        self.assertNotIn("chức vụ", said)
        code, said = self.extract(*self.ALL)
        self.assertEqual((code, self.finder.loads), (0, 1), said)
        [line] = [line for line in said.splitlines() if line.startswith("chức vụ, thời gian")]
        self.assertIn("1 cạnh", line)
        self.assertIn("chức vụ 1", line)
        edges = [json.loads(line) for line in (self.out / "edges.jsonl").read_text("utf-8").splitlines()]
        self.assertIn({"role": "nhân viên", "start_date": None, "end_date": None},
                      [edge["attributes"] for edge in edges])

    def test_without_jev_the_unasked_job_title_questions_are_priced_too(self):
        self.finder.spans = {"Hùng làm việc cho Mai Linh.": ["nhân viên"]}
        self.extract(*self.ALL, "--no-attributes")
        code, said = self.extract(*self.ALL, "--no-api", "--to", str(self.dir / "preview"), key="")
        self.assertEqual(code, 0, said)
        self.assertIn("1 cạnh chưa hỏi Jev về chức vụ, thời gian", said)
        self.assertIn(f"{pipeline.estimate_attributes_usd(1):.4f} USD", said)
        self.assertIn("chưa ghi", said)

    def test_an_unknown_kind_is_refused_with_the_kinds_that_exist(self):
        code, said = self.extract("--types", "Event")
        self.assertEqual(code, 1)
        self.assertIn("Person, Organization, Location", said)
        self.assertEqual(self.scorer.seen, [])

    def test_a_chosen_kind_without_grouping_names_the_command(self):
        self.data, self.out = support.workplace().write(self.dir / "half", skip=(kinds.LOCATION,))
        code, said = self.extract(*self.ALL)
        self.assertEqual(code, 1)
        self.assertIn("group --type Location", said)


if __name__ == "__main__":
    unittest.main()
