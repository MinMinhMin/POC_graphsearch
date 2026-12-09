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


class CacheKey(unittest.TestCase):
    def test_the_person_key_is_the_one_the_cached_scores_were_stored_under(self):
        expected = (f"knowledgator/gliner-relex-multi-v1.0@e990d9ba6f471b846f7d78bf7e4b4dab11761ada|người|"
                    f"{','.join(relations.LOCAL_LABELS)}")
        self.assertEqual(local.cache_key(), expected)
        self.assertEqual(local.cache_key(relations.PERSON_PERSON), expected)

    def test_each_other_pair_has_its_own_key_that_names_its_entities_and_labels(self):
        keys = {local.cache_key(profile) for profile in relations.PROFILES.values()}
        self.assertEqual(len(keys), 6)
        key = local.cache_key(relations.profile_for("Person", "Organization"))
        self.assertIn("|người,tổ chức|", key)
        self.assertIn("làm việc cho", key)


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

    def test_another_profile_scores_a_stated_tie_above_a_shared_list(self):
        score = local.load("auto")
        profile = relations.profile_for("Organization", "Location")
        texts = ["Công ty Mai Linh đặt tại Hà Nội.", "Danh sách gồm Công ty Mai Linh, Hà Nội và nhiều nơi khác."]
        items = [(text, {side: [(text.index(name), text.index(name) + len(name))]
                         for side, name in (("A", "Công ty Mai Linh"), ("B", "Hà Nội"))}, profile) for text in texts]
        stated, listed = score(items)
        self.assertGreater(stated["score"], listed["score"])
        self.assertEqual(stated["kind"], "located_in")


if __name__ == "__main__":
    unittest.main()
