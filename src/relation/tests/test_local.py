"""Model lọc trên máy. Phần chạy model thật bỏ qua nếu chưa cài thư viện hoặc chưa tải model."""
import os
import tempfile
import unittest
from unittest import mock

from src.relation import local, relations


class Missing(unittest.TestCase):
    def test_a_model_not_yet_downloaded_says_which_command_fetches_it(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HF_HUB_CACHE": tmp}):
            found = local.problem()
        self.assertRegex(found, "fetch-model|requirements")


@unittest.skipIf(local.problem(), "cần thư viện và model lọc: python -m src.relation fetch-model")
class Real(unittest.TestCase):
    def test_a_stated_family_tie_scores_far_above_a_shared_list(self):
        score = local.load("auto")
        texts = ["Trịnh Tông là con của Ngọc Hoan.", "Dự lễ có Trịnh Tông, Ngọc Hoan và nhiều khách khác."]
        items = []
        for text in texts:
            items.append((text, {side: [(text.index(name), text.index(name) + len(name))]
                                 for side, name in (("A", "Trịnh Tông"), ("B", "Ngọc Hoan"))}))
        stated, listed = score(items)
        self.assertGreater(stated["score"], 0.5)
        self.assertGreater(stated["score"], listed["score"])
        self.assertIn(stated["kind"], relations.KINDS)
        self.assertIn(stated["source"], ("A", "B"))


if __name__ == "__main__":
    unittest.main()
