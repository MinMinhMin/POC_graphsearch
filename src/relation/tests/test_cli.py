"""Dòng lệnh python3 -m src.relation, model trên máy và Jev đều giả."""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.relation import jev, local
from src.relation.__main__ import main
from src.relation.tests import support


class Extract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.data, self.out = support.village().write(self.dir)
        self.scorer, self.service, self.keys = support.Scorer(), support.Jev(), []

        def transport(key):
            self.keys.append(key)
            return self.service
        for target, name, value in ((local, "load", lambda device: self.scorer()), (jev, "http_transport", transport)):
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


if __name__ == "__main__":
    unittest.main()
