"""Hai trang gom người, chạy bằng AppTest: model trích là giả, bộ mã hóa gom là model rất nhỏ chạy đường thật.
Bỏ qua nếu không cài streamlit hoặc torch."""
import contextlib
import importlib.util
import io
import json
import unittest

from src.entity import kinds
from src.entity.__main__ import main
from src.entity.grouping import run
from src.entity.tests import support
from src.entity.tests.test_group_encoder import tiny_model
from src.entity.tests.test_group_run import MARKED, TRAINED
from src.entity.tests.test_ui import COMPARE, GRADE, GROUP, UiCase

MEASURED = {"at_merge": {"pairs": {"all": {"precision": 0.989, "recall": 0.833}}}}
APART, TOGETHER = 1.01, -1.0                # ngưỡng làm không cặp nào gộp, và làm mọi node gộp một người


@unittest.skipUnless(importlib.util.find_spec("streamlit") and importlib.util.find_spec("torch"),
                     "cần streamlit và torch (src/entity/requirements-ui.txt, requirements.txt)")
class Grouping(UiCase):
    def extracted(self, *types):
        code, said = self.ws.run("build", *(["--types", *types] if types else []))
        self.assertEqual(code, 0, said)

    def trained(self, merge, passed=True, kind=kinds.PERSON):
        model = kinds.model_dir(self.ws.out, kind)
        tiny_model(model)
        (model / "train.json").write_text(json.dumps(TRAINED), "utf-8")
        measured = MARKED | {"merge_threshold": merge, "suggest_threshold": -1.0, "test": MEASURED}
        report = kinds.eval_report(self.ws.out, kind)
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps({"gate": {"passed": passed}, "modes": {"marked": measured}}), "utf-8")
        return model, report

    def grouped(self, merge):
        """Page gom, sau khi đã bấm chạy gom trên CPU."""
        self.extracted()
        self.trained(merge)
        app = self.open(GROUP)
        self.ok(app.selectbox(key="group_device").set_value("cpu").run())
        return self.click(app, "group_run")

    def written(self, merge):
        """Kết quả gom nằm sẵn trong out/."""
        self.extracted()
        model, report = self.trained(merge)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["group", "--out", str(self.ws.out), "--model", str(model), "--report", str(report),
                                   "--device", "cpu"]), 0)

    def html(self, app):
        return "".join(element.proto.body for element in app.get("html"))

    def numbers(self, app):
        """(node người trước khi gom, sau khi gom, số bớt được)."""
        shown = self.metrics(app)
        return tuple(shown[title] for title in ("Node người trước khi gom", "Node người sau khi gom", "Bớt được"))

    def preview(self, name):
        return self.ws.out / "entity" / "grouping" / "preview" / name

    def test_without_extracted_nodes_both_pages_say_what_to_do_first(self):
        app = self.open(GROUP)
        self.assertTrue(app.button(key="group_run").disabled)
        self.assertIn(COMPARE, self.text(app))
        self.assertIn(GROUP, self.text(self.open(GRADE)))

    def test_a_run_goes_to_a_preview_and_leaves_out_alone(self):
        app = self.grouped(APART)
        self.assertTrue(all(self.preview(name).is_file() for name in run.FILES))
        self.assertFalse((self.ws.out / "persons.jsonl").exists())
        self.assertEqual(self.numbers(app), ("8", "8", "0 (0.0%)"))
        self.assertEqual(self.metrics(app)["Mô hình tìm ra được"], "83.3%")
        self.assertIn("Điểm", self.table(app, "Điểm").columns)          # cặp gợi ý của người đang xem

    def chosen(self, app, kind):
        return self.ok(app.selectbox(key="group_kind").set_value(kind).run())

    def test_the_kind_to_group_is_chosen_and_goes_to_its_own_preview(self):
        self.extracted("Person", "Organization")
        self.trained(APART, kind="Organization")
        app = self.open(GROUP)
        self.assertEqual(app.selectbox(key="group_kind").value, "Person")
        self.chosen(app, "Organization")
        self.ok(app.selectbox(key="group_device").set_value("cpu").run())
        app = self.click(app, "group_run")
        preview = kinds.preview_dir(self.ws.out, "Organization")
        self.assertTrue(all((preview / name).is_file() for name in kinds.group_files("Organization")))
        self.assertFalse(kinds.preview_dir(self.ws.out, "Person").exists())
        shown = self.metrics(app)
        self.assertEqual((shown["Node tổ chức trước khi gom"], shown["Node tổ chức sau khi gom"]), ("1", "1"))
        self.assertIn("organizations.jsonl", self.text(app))
        self.assertNotIn("Node người trước khi gom", shown)

    def test_a_grouped_kind_is_written_to_out_under_its_own_file_names(self):
        self.extracted("Person", "Organization")
        self.trained(APART, kind="Organization")
        app = self.chosen(self.open(GROUP), "Organization")
        self.ok(app.selectbox(key="group_device").set_value("cpu").run())
        self.click(app, "group_run")
        app = self.click(app, "group_publish")
        names = kinds.group_files("Organization")
        self.assertTrue(all((self.ws.out / name).is_file() for name in names))
        self.assertFalse((self.ws.out / "persons.jsonl").exists())
        self.assertIn(f"Đã ghi vào out/: {', '.join(names)}", self.text(app))

    def test_a_kind_without_nodes_in_out_says_which_build_to_run(self):
        self.extracted()
        self.trained(APART, kind="Organization")
        app = self.chosen(self.open(GROUP), "Organization")
        self.assertTrue(app.button(key="group_run").disabled)
        self.assertIn("build --types", self.text(app))

    def test_a_kind_without_a_model_cannot_be_run(self):
        self.extracted("Person", "Organization")
        app = self.chosen(self.open(GROUP), "Location")
        self.assertTrue(app.button(key="group_run").disabled)
        self.assertIn("Chưa chạy được", self.text(app))
        app = self.chosen(app, "Organization")
        self.assertTrue(app.button(key="group_run").disabled)
        self.assertIn("Chưa chạy được", self.text(app))

    def test_leaving_a_kind_ungrouped_needs_no_model_and_goes_through_the_preview(self):
        self.extracted("Person", "Organization")
        app = self.chosen(self.open(GROUP), "Organization")
        self.assertTrue(app.button(key="group_run").disabled)                    # chưa có mô hình
        app = self.ok(app.radio(key="group_how_Organization").set_value("Không gom, mỗi node một nhóm").run())
        app = self.click(app, "group_run")
        preview, names = kinds.preview_dir(self.ws.out, "Organization"), kinds.group_files("Organization")
        self.assertTrue(all((preview / name).is_file() for name in names))
        self.assertFalse(any((self.ws.out / name).exists() for name in names))
        shown = self.metrics(app)
        self.assertEqual((shown["Node tổ chức trước khi gom"], shown["Node tổ chức sau khi gom"]), ("1", "1"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["group", "--out", str(self.ws.out), "--type", "Organization", "--no-merge"]), 0)
        self.assertEqual([(preview / name).read_bytes() for name in names],
                         [(self.ws.out / name).read_bytes() for name in names])

    def test_search_by_name_shows_the_nodes_of_a_person_with_the_name_marked(self):
        app = self.grouped(TOGETHER)
        # 7 node gộp một người; "Lê Bá" chỉ có tên nên không đem so
        self.assertEqual(self.numbers(app), ("8", "2", "6 (75.0%)"))
        made = self.table(app, "Loại node sau khi gom")
        self.assertEqual([tuple(row) for row in made.itertuples(index=False)],
                         [("Gộp từ hai node trở lên", 1, 7), ("Đứng một mình (đã so, không gộp)", 0, 0),
                          ("Chỉ có tên nên không đem so", 1, 1), ("Tổng", 2, 8)])
        self.assertIn("persons.jsonl", self.text(app))
        self.ok(app.text_input(key="group_query").set_value("hari won").run())
        self.assertEqual(list(self.table(app, "Tên khác")["Số node"]), [7])
        self.assertIn("<mark>Nguyễn Văn An</mark> là một ca sĩ", self.html(app))
        self.ok(app.text_input(key="group_query").set_value("không có ai tên này").run())
        self.assertIn("Không người nào", self.text(app))

    def test_the_preview_is_written_to_out_only_on_the_button(self):
        app = self.grouped(APART)
        nodes = (self.ws.out / "nodes.jsonl").read_bytes()
        app = self.click(app, "group_publish")
        for name in run.FILES:
            self.assertEqual((self.ws.out / name).read_bytes(), self.preview(name).read_bytes())
        self.assertEqual((self.ws.out / "nodes.jsonl").read_bytes(), nodes)
        self.assertIn("Đã ghi vào out/", self.text(app))
        self.assertTrue(app.button(key="group_publish").disabled)

    def test_a_preview_of_older_nodes_cannot_be_written(self):
        self.grouped(APART)
        self.ws.write_records(support.RECORDS[:3])
        self.extracted()
        app = self.open(GROUP)
        self.assertTrue(app.button(key="group_publish").disabled)
        self.assertIn("chạy gom lại", self.text(app))

    def test_a_model_that_did_not_pass_the_measurements_cannot_be_run(self):
        self.extracted()
        self.trained(APART, passed=False)
        app = self.open(GROUP)
        self.assertTrue(app.button(key="group_run").disabled)
        self.assertIn("mức yêu cầu", self.text(app))

    def test_accuracy_measured_on_our_own_data_is_shown_instead_of_saying_it_was_not(self):
        self.extracted("Person", "Organization")
        _, report = self.trained(APART, kind="Organization")
        measured = {"groups": {"khác tên": {"right": 43, "wrong": 7, "unsure": 2, "precision": 0.86},
                               "cùng dòng": {"right": 0, "wrong": 0, "unsure": 0, "precision": None}},
                    "same": 203, "found": 148, "found_by_name": 173}
        saved = json.loads(report.read_text("utf-8")) | {"real": {"goal": 0.85, "gate": {"measured": measured}}}
        report.write_text(json.dumps(saved), "utf-8")
        app = self.chosen(self.open(GROUP), "Organization")
        shown = self.table(app, "Đúng trên data của mình")
        self.assertEqual([tuple(row) for row in shown.itertuples(index=False)], [("khác tên", "86.0%", 50)])
        said = self.text(app)
        self.assertNotIn("chưa đo", said)
        self.assertIn("mô hình gộp được 148", said)
        self.assertIn("chỉ gộp tên trùng được 173", said)
        self.assertIn("không phải người", said)

    def test_a_sample_of_merged_pairs_only_does_not_claim_how_many_were_found(self):
        self.extracted("Person", "Organization")
        _, report = self.trained(APART, kind="Organization")
        measured = {"groups": {"khác tên": {"right": 142, "wrong": 14, "unsure": 4, "precision": 0.91}},
                    "same": 0, "found": 0, "found_by_name": 0}       # không có cặp rút độc lập để đếm sót
        saved = json.loads(report.read_text("utf-8")) | {"real": {"goal": 0.85, "gate": {"measured": measured}}}
        report.write_text(json.dumps(saved), "utf-8")
        said = self.text(self.chosen(self.open(GROUP), "Organization"))
        self.assertNotIn("Trong 0 cặp", said)
        self.assertIn("không cho biết còn sót bao nhiêu", said)

    def test_pairs_are_graded_by_a_named_person_without_seeing_scores(self):
        self.written(TOGETHER)
        app = self.open(GRADE)
        self.assertIn("đã chấm 0/", self.text(app))
        self.assertIn("<mark>", self.html(app))
        self.assertNotIn("Điểm trong người", self.html(app) + self.text(app))
        saved = self.ws.eval / "group_pairs.jsonl"
        app = self.click(app, "grade_same")
        self.assertIn("tên người chấm", self.text(app))
        self.assertFalse(saved.exists())
        self.ok(app.text_input(key="grader").set_value("người thử").run())
        for key in ("grade_same", "grade_different", "grade_unsure"):
            app = self.click(app, key)
        rows = self.ws.rows("eval/entity/group_pairs.jsonl")
        self.assertEqual(sorted(row["label"] for row in rows), ["different", "same", "unsure"])
        self.assertEqual({row["labeler"] for row in rows}, {"người thử"})
        self.assertIn("đã chấm 3/", self.text(app))
        counted = self.table(app, "Loại cặp").set_index("Loại cặp").loc["Tất cả"]
        self.assertEqual((counted["Đã chấm"], counted["Đúng"]), (3, "50.0%"))


if __name__ == "__main__":
    unittest.main()
