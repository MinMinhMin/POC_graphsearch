"""Câu hỏi tuổi: tính từ năm sinh, không đoán khi graph không có. Không cần database."""
import datetime
import unittest

from src.graph import engine

TODAY = datetime.date(2026, 12, 6)


def ask(attributes):
    out = {"notes": [], "status": None, "error": None, "result": None}
    plan = type("P", (), {"attribute": "age"})()
    engine._answer_attribute(out, plan, {"name": "Phạm Nhật Vượng", "attributes": attributes}, TODAY)
    return out


class AgeTest(unittest.TestCase):
    def test_age_is_computed_from_the_birth_year_with_a_note_on_how(self):
        out = ask({"birth_year": 1968})
        self.assertEqual(out["status"], "answered")
        self.assertEqual(out["result"]["attribute"], {"key": "age", "label": "tuổi", "value": 58})
        self.assertIn("năm sinh 1968 đến năm 2026", out["notes"][0])
        self.assertIn("lệch một tuổi", out["notes"][0])

    def test_year_is_read_from_a_text_date_or_a_numeric_string(self):
        for attributes in ({"birth_date": "1968-08-05"}, {"birth_year": "1968"}, {"born": "5 tháng 8 năm 1968"}):
            with self.subTest(attributes):
                self.assertEqual(ask(attributes)["result"]["attribute"]["value"], 58)

    def test_a_stored_age_is_used_as_is_without_a_derivation_note(self):
        out = ask({"age": 57, "birth_year": 1968})
        self.assertEqual(out["result"]["attribute"]["value"], 57)
        self.assertEqual(out["notes"], [])

    def test_no_birth_year_means_no_info_not_a_guess(self):
        for attributes in ({}, {"birth_year": None}, {"revenue": 5}):
            with self.subTest(attributes):
                out = ask(attributes)
                self.assertEqual(out["status"], "no_info")
                self.assertIn("không có năm sinh hay tuổi", out["error"])
                self.assertIsNone(out["result"])

    def test_an_implausible_year_is_refused(self):
        for year in (2030, 1500):
            with self.subTest(year):
                self.assertEqual(ask({"birth_year": year})["status"], "no_info")

    def test_birth_year_question_is_unchanged(self):
        out = {"notes": [], "status": None, "error": None, "result": None}
        engine._answer_attribute(out, type("P", (), {"attribute": "birth"})(), {"name": "X", "attributes": {"birth_year": 1968}}, TODAY)
        self.assertEqual(out["result"]["attribute"], {"key": "birth_year", "label": "ngày hoặc năm sinh", "value": 1968})


if __name__ == "__main__":
    unittest.main()
