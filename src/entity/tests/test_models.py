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
