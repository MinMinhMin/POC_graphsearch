"""Thuộc tính của cạnh: ứng viên mốc thời gian và chức vụ, câu hỏi Jev, và việc ghi giá trị."""
import unittest

from src.relation import attributes


def dates(text):
    return [(found["text"], found["start"], found["end"], found["range"]) for found in attributes.dates(text)]


class Dates(unittest.TestCase):
    def test_years_months_and_full_dates_are_copied_and_normalised(self):
        self.assertEqual(dates("Ông vào Bộ năm 2016."), [("2016", "2016", None, False)])
        self.assertEqual(dates("Từ tháng 5 năm 2018 ông làm ở đó."), [("tháng 5 năm 2018", "2018-05", None, False)])
        self.assertEqual(dates("Ngày 23 tháng 12 năm 1973 ông sinh."), [("23 tháng 12 năm 1973", "1973-12-23", None, False)])
        self.assertEqual(dates("Bổ nhiệm 7/4/2021, đến 12/2022 thôi."),
                         [("7/4/2021", "2021-04-07", None, False), ("12/2022", "2022-12", None, False)])

    def test_a_range_is_one_candidate_with_both_ends(self):
        self.assertEqual(dates("Đại sứ giai đoạn 2014–2018, sau đó giảng dạy."), [("2014–2018", "2014", "2018", True)])
        self.assertEqual(dates("Làm việc từ năm 2001 đến năm 2005."), [("2001 đến năm 2005", "2001", "2005", True)])
        self.assertEqual(dates("(1944 – 2014) là đại biểu."), [("1944 – 2014", "1944", "2014", True)])

    def test_numbers_that_are_not_dates_are_ignored(self):
        self.assertEqual(dates("Công ty có 2.000 người, vốn 1.950.000 đồng, mã 120195."), [])
        self.assertEqual(dates("Ngày 45 tháng 13 năm 2020."), [("2020", "2020", None, False)])

    def test_a_backward_pair_of_years_is_two_dates_not_a_range(self):
        self.assertEqual([row[3] for row in dates("Khóa 2020-2015 lạ.")], [False, False])


class Roles(unittest.TestCase):
    def test_the_names_of_the_two_ends_are_not_roles_and_repeats_keep_the_best(self):
        found = [{"text": "AIC", "score": 0.9}, {"text": "Chủ tịch", "score": 0.6}, {"text": "chủ tịch", "score": 0.8},
                 {"text": "Chủ tịch AIC", "score": 0.5}, {"text": "Nhàn", "score": 0.7}]
        self.assertEqual(attributes.roles(found, ("Nguyễn Thị Thanh Nhàn", "AIC")), ["chủ tịch", "Chủ tịch AIC"])

    def test_at_most_a_few_best_candidates_in_reading_order(self):
        found = [{"text": f"chức {n}", "score": n / 20} for n in range(10)]
        self.assertEqual(attributes.roles(found, ("a", "b")), [f"chức {n}" for n in range(4, 10)])


EDGE = {"title": "Tôn Sinh Thành", "sentence": "Đại sứ giai đoạn 2014–2018, sau đó làm giảng viên cao cấp tại Học viện.",
        "name_a": "Tôn Sinh Thành", "name_b": "Học viện", "kind": "works_for"}


class Questions(unittest.TestCase):
    def test_every_question_reads_only_the_title_and_the_evidence_sentence(self):
        asked = attributes.questions(EDGE, ["Đại sứ", "giảng viên cao cấp"], attributes.dates(EDGE["sentence"]))
        self.assertEqual(sorted(asked), ["date0", "role"])
        for question in asked.values():
            self.assertTrue(question["instructions"].startswith(
                f"{EDGE['title']}\n{EDGE['sentence']}\nA: Tôn Sinh Thành. B: Học viện. Quan hệ: A làm việc cho B."))
        self.assertEqual(asked["role"]["type"], "choice")
        self.assertEqual(list(asked["role"]["criteria"]), ["Đại sứ", "giảng viên cao cấp", "không nêu"])
        self.assertEqual(asked["date0"]["type"], "noul")

    def test_one_role_candidate_is_a_yes_or_no_question(self):
        asked = attributes.questions(EDGE, ["giảng viên cao cấp"], [])
        self.assertEqual((asked["role"]["type"], "giảng viên cao cấp" in asked["role"]["instructions"]),
                         ("noul", True))

    def test_a_single_date_asks_start_end_or_neither(self):
        asked = attributes.questions(EDGE, [], attributes.dates("Ông vào năm 2016."))
        self.assertEqual(list(asked["date0"]["criteria"]), ["bắt đầu", "kết thúc", "không thuộc quan hệ này"])

    def test_nothing_found_asks_nothing(self):
        self.assertEqual(attributes.questions(EDGE, [], []), {})


def choice(**probabilities):
    return {"type": "choice", "probabilities": {key.replace("_", " "): value for key, value in probabilities.items()}}


def noul(value):
    return {"type": "noul", "noul": value}


class Values(unittest.TestCase):
    def test_a_sure_role_and_a_sure_range_are_written(self):
        found = attributes.values({"role": choice(giảng_viên=0.95, không_nêu=0.05), "date0": noul(0.97)},
                                  ["giảng viên", "Đại sứ"], attributes.dates("2014–2018"))
        self.assertEqual(found, {"role": "giảng viên", "start_date": "2014", "end_date": "2018"})

    def test_anything_unsure_or_not_stated_stays_empty(self):
        found = attributes.values({"role": choice(không_nêu=0.95, x=0.05), "date0": noul(0.6)}, ["x", "y"],
                                  attributes.dates("2014–2018"))
        self.assertEqual(found, {"role": None, "start_date": None, "end_date": None})
        self.assertEqual(attributes.values({"role": noul(0.69)}, ["x"], []),
                         {"role": None, "start_date": None, "end_date": None})

    def test_a_job_title_needs_less_certainty_than_a_date(self):
        years = attributes.dates("2014–2018")
        self.assertEqual(attributes.values({"role": noul(0.7), "date0": noul(0.89)}, ["x"], years),
                         {"role": "x", "start_date": None, "end_date": None})
        self.assertEqual(attributes.values({"role": noul(0.69), "date0": noul(0.9)}, ["x"], years),
                         {"role": None, "start_date": "2014", "end_date": "2018"})

    def test_single_dates_fill_the_side_they_were_given_and_the_surest_wins(self):
        found = attributes.values(
            {"date0": choice(bắt_đầu=0.91, kết_thúc=0.09), "date1": choice(bắt_đầu=0.99),
             "date2": choice(kết_thúc=0.95)}, [], attributes.dates("năm 2010, năm 2012 và năm 2019"))
        self.assertEqual(found, {"role": None, "start_date": "2012", "end_date": "2019"})

    def test_only_relations_in_scope_get_attributes(self):
        self.assertEqual(attributes.SCOPE, ("works_for", "member_of", "owns"))


if __name__ == "__main__":
    unittest.main()
