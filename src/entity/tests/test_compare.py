import tempfile
import unittest

from src.entity import compare
from src.entity.tests import support


class MatchKey(unittest.TestCase):
    def test_titles_notes_and_case_do_not_matter(self):
        for a, b in (("Bà Trần Thị Mai", "trần thị mai"), ("NSND Lê An (chèo)", "Lê An"), ("vua Tự Đức", "Tự Đức"),
                     ("Bà Cụ Lan", "Cụ Lan")):
            with self.subTest(a=a):
                self.assertEqual(compare.match_key(a), compare.match_key(b))
        self.assertEqual(compare.match_key("Bà"), "bà")
        self.assertNotEqual(compare.match_key("Trấn Thành"), compare.match_key("Hari Won"))


class TwoModels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        for model in ("nlphust", "gliner"):
            code, text = self.ws.run("build", "--model", model, "--no-publish")
            self.assertEqual(code, 0, text)
        self.a = self.ws.rows("out/models/nlphust/nodes.jsonl")
        self.b = self.ws.rows("out/models/gliner/nodes.jsonl")
        self.ids = [r["id"] for r in support.RECORDS]

    def test_each_record_is_same_wording_different_or_without_people(self):
        self.assertEqual(compare.differences(self.a, self.b, self.ids),
                         {"a1": "different", "b2": "different", "c3": "same", "d4": "wording", "e5": "none",
                          "f6": "same", "g7": "same"})

    def test_who_saw_what(self):
        people = compare.by_record(self.a), compare.by_record(self.b)
        found = compare.compare_record(people[0]["a1"], people[1]["a1"])
        self.assertEqual((found["both"], found["only_a"], found["only_b"]), (["Nguyễn Văn An"], ["Lê Lợi"], []))
        found = compare.compare_record(people[0]["d4"], people[1]["d4"])
        self.assertEqual((found["kind"], found["both"]), ("wording", ["Cụ Lan ↔ Bà Cụ Lan"]))


if __name__ == "__main__":
    unittest.main()
