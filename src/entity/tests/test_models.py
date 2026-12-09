import os
import tempfile
import unittest
from unittest import mock

from src.entity import models


class Registry(unittest.TestCase):
    def test_two_pinned_models(self):
        self.assertEqual(list(models.MODELS), ["nlphust", "gliner"])
        for name, spec in models.MODELS.items():
            self.assertEqual(len(spec.revision), 40)
            self.assertIn(spec.revision, models.cache_key(name))
            self.assertIn("model.safetensors", spec.files)

    def test_gliner_is_asked_in_vietnamese(self):
        self.assertEqual(models.GLINER_LABELS[0], "tên người")
        self.assertIn("tên người", models.cache_key("gliner"))

    def test_gliner_needs_its_score(self):
        raw = {"spans": [[0, 3, 0.54], [4, 7, 0.55]]}
        self.assertEqual(models.person_spans("gliner", raw), [(4, 7, 0.55)])
        self.assertEqual(len(models.person_spans("nlphust", raw)), 2)

    def test_spans_of_each_kind(self):
        raw = {"spans": [[0, 3, 0.9]], "typed": {"ORGANIZATION": [[5, 9, 0.8]], "LOCATION": [[10, 12, 0.7]]}}
        self.assertEqual(models.spans_of("nlphust", raw, "Person"), [(0, 3, 0.9)])
        self.assertEqual(models.spans_of("nlphust", raw, "Organization"), [(5, 9, 0.8)])
        self.assertEqual(models.spans_of("nlphust", raw, "Location"), [(10, 12, 0.7)])
        self.assertEqual(models.spans_of("nlphust", {"spans": []}, "Location"), [])
        self.assertEqual(models.spans_of("gliner", raw, "Organization"), [])

    def test_only_nlphust_supports_other_kinds(self):
        self.assertTrue(all(models.supports("nlphust", kind) for kind in ("Person", "Organization", "Location")))
        self.assertTrue(models.supports("gliner", "Person"))
        self.assertFalse(models.supports("gliner", "Location"))

    def test_nlphust_cache_key_names_all_three_labels_and_gliner_key_is_unchanged(self):
        self.assertTrue(models.cache_key("nlphust").endswith("|PERSON,ORGANIZATION,LOCATION|first"))
        self.assertTrue(models.cache_key("gliner").endswith(
            "tên người,địa điểm,tổ chức|0.5|a0484667b22365f84929a935b5e50a51f71f159d"))

    def test_nlphust_groups_split_pieces_by_label(self):
        text = "Ông Nguyễn Văn An làm ở Trường THCS Tân Hà tại Lâm Đồng"
        entities = [
            {"entity_group": "PERSON", "start": 4, "end": 10, "score": 0.9},
            {"entity_group": "PERSON", "start": 11, "end": 17, "score": 0.8},
            {"entity_group": "ORGANIZATION", "start": 24, "end": 42, "score": 0.95},
            {"entity_group": "LOCATION", "start": 47, "end": 55, "score": 0.97},
            {"entity_group": "MISCELLANEOUS", "start": 0, "end": 3, "score": 0.99},
        ]
        found = models.group_entities(text, entities)
        self.assertEqual(found["spans"], [[4, 17, 0.8]])
        self.assertEqual(found["typed"], {"ORGANIZATION": [[24, 42, 0.95]], "LOCATION": [[47, 55, 0.97]]})

    def test_missing_model_is_explained(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HF_HOME": tmp, "HF_HUB_CACHE": ""}):
            for name in models.MODELS:
                with self.subTest(name):
                    self.assertRegex(models.problem(name), "fetch-models|requirements-model")

    def test_not_enough_video_memory_says_how_much(self):
        spec = models.MODELS["gliner"]
        with self.assertRaisesRegex(models.ModelError, f"100 MB.*{spec.vram_mb} MB"):
            models.check_memory(spec, 100)
        models.check_memory(spec, spec.vram_mb)


if __name__ == "__main__":
    unittest.main()
