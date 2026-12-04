import os
import tempfile
import unittest
from unittest import mock

from src.entity import models


def ner(*spans):
    return {"spans": [list(span) for span in spans]}


class Reading(unittest.TestCase):
    NAME = "Trần Vũ (nhà văn)"                    # 17 ký tự

    def test_person_span_at_the_start_covering_enough_of_the_name(self):
        self.assertTrue(models.is_person("nlphust", self.NAME, ner((0, 7, 0.2))))
        self.assertFalse(models.is_person("nlphust", self.NAME, ner((0, 5, 0.9))))            # phủ dưới 30%
        self.assertFalse(models.is_person("nlphust", self.NAME, ner()))

    def test_span_must_begin_within_twelve_characters_and_inside_the_name(self):
        name = "x" * 20
        self.assertTrue(models.is_person("nlphust", name, ner((12, 18, 0.9))))
        self.assertFalse(models.is_person("nlphust", name, ner((13, 19, 0.9))))
        self.assertFalse(models.is_person("nlphust", "Lê", ner((4, 30, 0.9))))                # nằm ở mô tả

    def test_only_the_part_inside_the_name_counts(self):
        self.assertFalse(models.is_person("nlphust", "x" * 14, ner((12, 60, 0.9))))            # trong tên chỉ 2/14

    def test_gliner_needs_its_score(self):
        self.assertFalse(models.is_person("gliner", self.NAME, ner((0, 7, 0.54))))
        self.assertTrue(models.is_person("gliner", self.NAME, ner((0, 7, 0.55))))

    def test_sentence_classifier_uses_its_score(self):
        self.assertTrue(models.is_person("nli", self.NAME, {"score": 0.5}))
        self.assertFalse(models.is_person("nli", self.NAME, {"score": 0.49}))

    def test_recognised_segments(self):
        text = "Trần Vũ (nhà văn). Bạn của Lê An."
        self.assertEqual(models.segments("nlphust", ner((0, 7, 0.9), (27, 32, 0.9)), text), ["Trần Vũ", "Lê An"])
        self.assertEqual(models.segments("gliner", ner((0, 7, 0.1)), text), [])
        self.assertEqual(models.segments("nli", {"score": 0.9}, text), [])


class Registry(unittest.TestCase):
    def test_three_pinned_models(self):
        self.assertEqual(list(models.MODELS), ["nlphust", "gliner", "nli"])
        keys = {models.cache_key(name) for name in models.MODELS}
        self.assertEqual(len(keys), 3)
        for name, spec in models.MODELS.items():
            self.assertEqual(len(spec.revision), 40)
            self.assertIn(spec.revision, models.cache_key(name))
            self.assertIn("model.safetensors", spec.files)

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
