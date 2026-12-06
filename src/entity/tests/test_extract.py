import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from src.entity import extract, models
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

    def test_every_record_gets_a_result_per_segment(self):
        stats = self.run_one()
        found = self.load()
        self.assertEqual(sorted(found), [r["id"] for r in support.RECORDS])
        self.assertEqual(len(found["a1"]), 3)                       # tên và hai câu mô tả
        self.assertEqual((stats["records"], stats["records_with_person"], stats["persons"], stats["model"]),
                         (7, 6, 9, "nlphust"))
        for key in ("seconds", "load_seconds", "ram_peak_mb", "vram_peak_mb", "device", "cache_key"):
            self.assertIn(key, stats)

    def test_stats_count_spans_of_each_kind_and_gliner_only_people(self):
        stats = self.run_one()
        self.assertEqual(stats["by_kind"], {"Person": 9, "Organization": 1, "Location": 0})
        self.assertEqual(self.run_one("gliner")["by_kind"], {"Person": 7, "Organization": 0, "Location": 0})

    def test_name_and_description_sentences_are_read_but_not_a_flagged_description(self):
        self.run_one()
        self.assertIn("Trần Văn Cường (giữ)", FakeBackend.seen)
        self.assertIn("Ông là bạn của Lê Lợi.", FakeBackend.seen)
        self.assertNotIn("Hari Won hát.", FakeBackend.seen)

    def test_second_run_loads_no_model_and_writes_the_same(self):
        self.run_one()
        first = (self.cache / "nlphust.jsonl").read_bytes()
        FakeBackend.loads.clear()
        stats = self.run_one()
        self.assertEqual((FakeBackend.loads, stats["computed"]), ([], 0))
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

    def test_without_a_choice_only_the_default_model_nlphust_runs(self):
        code, output = self.ws.run("extract")
        self.assertEqual((code, FakeBackend.loads), (0, ["nlphust"]), output)

    def test_command_runs_one_model(self):
        code, output = self.ws.run("extract", "--model", "nlphust")
        self.assertEqual(code, 0, output)
        self.assertIn("9 đoạn tên người trong 6 bản ghi", output)

    def test_all_runs_each_model_in_turn_and_reports_free_memory(self):
        code, output = self.ws.run("extract", "--model", "all")
        self.assertEqual(code, 0, output)
        self.assertEqual(FakeBackend.loads, ["nlphust", "gliner"])
        self.assertEqual(output.count("VRAM sau khi"), 2)
        stats = json.loads((self.cache / "gliner.stats.json").read_text(encoding="utf-8"))
        self.assertEqual(stats["vram_after_mb"], 12)

    def test_model_failure_is_a_message(self):
        def broken(*args, **kwargs):
            raise models.ModelError("không thấy GPU: dùng --device cpu")
        with mock.patch.object(models, "load", broken):
            code, output = self.ws.run("extract", "--model", "gliner")
        self.assertEqual(code, 1)
        self.assertIn("--device cpu", output)
        self.assertNotIn("Traceback", output)
        self.assertIsNone(self.load("gliner"))

    def test_duplicate_record_id_fails(self):
        self.ws.write_records(support.RECORDS + support.RECORDS[:1])
        code, output = self.ws.run("extract", "--model", "gliner")
        self.assertEqual(code, 1)
        self.assertIn("a1", output)


class Spawn(unittest.TestCase):
    def test_child_process_output_and_exit_code(self):
        lines = []
        self.assertEqual(extract.spawn(["extract", "--help"], lines.append), 0)
        self.assertTrue(any("--model" in line for line in lines))

    @unittest.skipUnless(hasattr(os, "mkfifo") and Path("/proc/self/task").is_dir(), "cần Linux")
    def test_stopping_the_run_of_all_models_also_stops_the_model_process(self):
        def children(pid):
            found = Path(f"/proc/{pid}/task/{pid}/children")
            return [int(x) for x in found.read_text().split()] if found.is_file() else []

        def alive(pid):
            try:
                return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
            except OSError:
                return False

        def wait_for(condition):
            for _ in range(200):
                if condition():
                    return True
                time.sleep(0.05)
            return False

        with tempfile.TemporaryDirectory() as tmp:
            pipe = Path(tmp) / "data.jsonl"
            os.mkfifo(pipe)                                  # tiến trình con đứng chờ ở bước đọc data
            parent = subprocess.Popen(
                [sys.executable, "-m", "src.entity", "extract", "--model", "all", "--data", str(pipe),
                 "--out", str(Path(tmp) / "out")], cwd=extract.ROOT, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            found = []
            try:
                self.assertTrue(wait_for(lambda: children(parent.pid)))
                found = children(parent.pid)
                time.sleep(0.3)
                parent.terminate()
                parent.wait(timeout=20)
                self.assertTrue(wait_for(lambda: not any(map(alive, found))), "tiến trình model còn chạy")
            finally:
                for pid in [parent.pid, *found]:
                    if alive(pid):
                        os.kill(pid, 9)
                parent.wait(timeout=20)

    def test_input_hash_follows_the_text(self):
        self.assertNotEqual(extract.input_hash([("canonical_name", "a")]), extract.input_hash([("description", "a")]))


if __name__ == "__main__":
    unittest.main()
