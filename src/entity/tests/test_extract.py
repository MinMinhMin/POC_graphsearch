import json
import tempfile
import unittest
from unittest import mock

from src.entity import extract, models, text
from src.entity.tests import support
from src.entity.tests.support import FakeBackend


class Extract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        self.flags = extract.read_flags(self.ws.record_flags)
        self.records = extract.load_records(self.ws.data)
        self.cache = self.ws.out / "entity" / "person"

    def run_one(self, name="nlphust"):
        return extract.run_one(name, self.records, self.flags, self.ws.out, self.cache)

    def load(self, name="nlphust"):
        return extract.load_results(self.ws.out, name, self.records, self.flags)

    def test_every_record_gets_a_raw_result(self):
        stats = self.run_one()
        self.assertEqual(sorted(self.load()), [r["id"] for r in support.RECORDS])
        self.assertEqual((stats["records"], stats["persons"], stats["model"]), (6, 4, "nlphust"))
        for key in ("seconds", "load_seconds", "ram_peak_mb", "vram_peak_mb", "device", "cache_key"):
            self.assertIn(key, stats)

    def test_flagged_description_is_not_shown_to_the_model(self):
        self.run_one()
        self.assertIn("Trần Thị Bích (Vingroup)", FakeBackend.seen)
        self.assertIn("Nguyễn Văn An. Nguyễn Văn An là một ca sĩ.", FakeBackend.seen)

    def test_second_run_loads_no_model_and_writes_the_same(self):
        self.run_one()
        first = (self.cache / "nlphust.jsonl").read_bytes()
        FakeBackend.loads.clear()
        stats = self.run_one()
        self.assertEqual((FakeBackend.loads, stats["cached"]), ([], 6))
        self.assertEqual((self.cache / "nlphust.jsonl").read_bytes(), first)

    def test_incomplete_or_stale_results_are_not_used(self):
        self.assertIsNone(self.load())
        self.run_one()
        path = self.cache / "nlphust.jsonl"
        full = path.read_text(encoding="utf-8")
        path.write_text("\n".join(full.splitlines()[:-1]) + "\n", encoding="utf-8")
        self.assertIsNone(self.load())
        path.write_text(full, encoding="utf-8")
        changed = [dict(self.records[0], canonical_name="Tên mới"), *self.records[1:]]
        self.assertIsNone(extract.load_results(self.ws.out, "nlphust", changed, self.flags))
        with mock.patch.dict(models.MODELS, {"nlphust": models.MODELS["nlphust"].__class__(
                **{**models.MODELS["nlphust"].__dict__, "revision": "0" * 40})}):
            self.assertIsNone(self.load())

    def test_command_runs_one_model(self):
        code, output = self.ws.run("extract", "--model", "nlphust")
        self.assertEqual(code, 0, output)
        self.assertIn("4 là người", output)

    def test_all_runs_each_model_in_turn_and_reports_free_memory(self):
        code, output = self.ws.run("extract", "--model", "all")
        self.assertEqual(code, 0, output)
        self.assertEqual(FakeBackend.loads, ["nlphust", "gliner", "nli"])
        self.assertEqual(output.count("VRAM sau khi"), 3)
        stats = json.loads((self.cache / "gliner.stats.json").read_text(encoding="utf-8"))
        self.assertEqual(stats["vram_after_mb"], 12)

    def test_model_failure_is_a_message(self):
        def broken(*args, **kwargs):
            raise models.ModelError("không thấy GPU: dùng --device cpu")
        with mock.patch.object(models, "load", broken):
            code, output = self.ws.run("extract", "--model", "nli")
        self.assertEqual(code, 1)
        self.assertIn("--device cpu", output)
        self.assertNotIn("Traceback", output)
        self.assertIsNone(self.load("nli"))

    def test_duplicate_record_id_fails(self):
        self.ws.write_records(support.RECORDS + support.RECORDS[:1])
        code, output = self.ws.run("extract", "--model", "nli")
        self.assertEqual(code, 1)
        self.assertIn("a1", output)


class Spawn(unittest.TestCase):
    def test_child_process_output_and_exit_code(self):
        lines = []
        self.assertEqual(extract.spawn(["extract", "--help"], lines.append), 0)
        self.assertTrue(any("--model" in line for line in lines))

    def test_input_hash_follows_the_text(self):
        self.assertNotEqual(extract.input_hash(text.clean("a")), extract.input_hash(text.clean("b")))


if __name__ == "__main__":
    unittest.main()
