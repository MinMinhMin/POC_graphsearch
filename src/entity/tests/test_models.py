import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import cache, certify, models
from src.entity.tests import support

ROOT = Path(__file__).resolve().parents[3]


def entity(label, text, whole=None, score=0.9, start=0):
    return {"start": start, "end": start + len(text), "text": text, "label": label, "score": score}


def types(signal):
    return None if signal is None else set(signal.types)


class NerSignal(unittest.TestCase):
    NAME = "Nguyễn Văn An"

    def test_labels_map_to_types(self):
        cases = [("person", {"Person"}), ("organization", {"School", "Organization", "Company"}),
                 ("location", {"Place"})]
        for label, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(types(models.ner_signal(self.NAME, [entity(label, self.NAME)])), expected)

    def test_entity_must_cover_most_of_the_name(self):
        self.assertIsNone(models.ner_signal(self.NAME, [entity("person", "Nguyễn Văn")]))
        self.assertEqual(types(models.ner_signal(self.NAME, [entity("person", "Nguyễn Văn A")])), {"Person"})

    def test_scores_near_the_threshold_give_nothing(self):
        self.assertIsNone(models.ner_signal(self.NAME, [entity("person", self.NAME, score=0.54)]))
        self.assertIsNotNone(models.ner_signal(self.NAME, [entity("person", self.NAME, score=0.55)]))

    def test_no_entities(self):
        self.assertIsNone(models.ner_signal(self.NAME, []))


class ClsSignal(unittest.TestCase):
    NAME = "Áo tơi"

    def test_only_entities_over_the_name_count(self):
        self.assertIsNone(models.cls_signal(self.NAME, [entity("địa điểm", "làng quê", start=20)]))
        found = models.cls_signal(self.NAME, [entity("đồ vật", self.NAME, score=0.7),
                                              entity("hoạt động", self.NAME, score=0.9),
                                              entity("địa điểm", "làng quê", score=0.99, start=20)])
        self.assertEqual(types(found), {"Activity"})

    def test_every_node_type_has_a_label(self):
        self.assertEqual(sorted(models.CLS_LABELS.values()), sorted(support.TYPES))


class Cache(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cache.jsonl"

    def test_round_trip_and_truncated_last_line(self):
        first = cache.JsonlCache(self.path)
        first.put({first.key("a"): [1], first.key("b"): [2]})
        whole = self.path.read_text(encoding="utf-8")
        self.path.write_text(whole[:-6], encoding="utf-8")          # cắt dở dòng cuối
        second = cache.JsonlCache(self.path)
        self.assertEqual(second.get(second.key("a")), [1])
        self.assertIsNone(second.get(second.key("b")))
        second.put({second.key("b"): [3]})
        self.assertEqual(cache.JsonlCache(self.path).get(cache.JsonlCache.key("b")), [3])

    def test_memory_only_without_path(self):
        memory = cache.JsonlCache(None)
        memory.put({memory.key("a"): 1})
        self.assertEqual(memory.get(memory.key("a")), 1)


class FakePredictor:
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, texts, labels):
        FakePredictor.calls.extend(texts)
        found = []
        for text in texts:
            if text.startswith("Phơi đồ") and "hoạt động" in labels:
                found.append([entity("hoạt động", "Phơi đồ ngoài ban công")])
            else:
                found.append([])
        return found


class BuildWithModel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = support.Workspace(tmp.name)
        FakePredictor.calls = []
        patcher = mock.patch.object(models, "GlinerPredictor", FakePredictor)
        patcher.start()
        self.addCleanup(patcher.stop)

    def build(self, *extra):
        code, text = self.ws.run("build", *extra)
        self.assertEqual(code, 0, text)

    def levels(self):
        return {r["record_id"]: r["type_level"] for r in self.ws.rows("out/entity/records.jsonl")}

    def test_model_runs_only_for_records_below_e2(self):
        self.build()
        names = {text.split(". ")[0] for text in FakePredictor.calls}
        self.assertEqual(names, {"Ban nhạc Ví Dụ", "Phơi đồ ngoài ban công"})
        self.assertEqual(self.levels(), {"a1": "E2", "b2": "E2", "c3": "C", "d4": "E3", "e5": "E1", "f6": "E2"})
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        self.assertIn("cls:Activity", nodes["d4"]["attributes"]["type_signals"])

    def test_second_run_uses_the_cache_and_is_identical(self):
        self.build()
        first = (self.ws.out / "nodes.jsonl").read_bytes()
        FakePredictor.calls = []
        self.build()
        self.assertEqual(FakePredictor.calls, [])
        self.assertEqual((self.ws.out / "nodes.jsonl").read_bytes(), first)

    def test_cache_of_another_revision_is_not_used(self):
        self.build()
        FakePredictor.calls = []
        with mock.patch.object(models, "GLINER", (models.GLINER[0], "0" * 40)):
            self.build()
        self.assertTrue(FakePredictor.calls)

    def test_model_key_separates_model_dependent_levels(self):
        without = certify.versions(self.ws.path_groups, self.ws.record_flags)
        with_model = certify.versions(self.ws.path_groups, self.ws.record_flags, models.model_key())
        self.assertEqual(without["E2"], with_model["E2"])
        for level in ("E3", "E4", "L", "C"):
            self.assertNotEqual(without[level], with_model[level])
        self.build()
        strata = json.loads((self.ws.out / "entity" / "strata.json").read_text(encoding="utf-8"))
        self.assertEqual(strata["model_key"], models.model_key())

    def test_no_model_does_not_import_torch(self):
        code = ("import sys; from src.entity.__main__ import main; "
                f"main({['build', '--no-model', *self.ws.options()]!r}); print('torch' in sys.modules)")
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "False", result.stderr)


if __name__ == "__main__":
    unittest.main()
