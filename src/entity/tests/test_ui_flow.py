"""Luồng chính trên giao diện: một file raw -> thư mục kết quả đặt tên -> tách node -> gom -> xuất graph.json. Model
giả, mô hình gom tí hon."""
import importlib.util
import json
import unittest

from src.entity import kinds, runs
from src.entity.tests import support
from src.entity.tests.test_ui import UiCase

DATA, EXTRACT, GROUP, RELATION, EXPORT = "Nạp dữ liệu", "Tách node", "Gom node", "Quan hệ", "Xuất kết quả"
RECORDS = [support.record("p1", "Đám cưới Trấn Thành và Hari Won"), support.record("p2", "Trấn Thành")]


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Flow(UiCase):
    def first_page(self):
        from streamlit.testing.v1 import AppTest
        from src.entity.tests.test_ui import APP
        return self.ok(AppTest.from_file(str(APP), default_timeout=60).run())

    def filled(self, name="demo", records=RECORDS):
        """Trang đầu, đã dán dữ liệu và đặt tên."""
        app = self.first_page()
        self.ok(app.radio(key="new_source").set_value("Dán JSON").run())
        self.ok(app.text_area(key="new_pasted").set_value(json.dumps(records, ensure_ascii=False)).run())
        return self.ok(app.text_input(key="new_name").set_value(name).run())

    def created(self):
        return self.click(self.filled(), "create")

    def go(self, app, page):
        return self.ok(app.radio(key="page").set_value(page).run())

    def test_the_app_opens_on_loading_data(self):
        app = self.first_page()
        self.assertEqual(app.radio(key="page").value, DATA)
        self.assertTrue(app.button(key="create").disabled)
        self.assertFalse(self.ws.out.exists())

    def test_a_raw_file_and_a_name_make_a_run_and_move_to_the_next_step(self):
        app = self.created()
        folder = self.ws.out / "demo"
        self.assertEqual(runs.read(folder)["records"], 2)
        self.assertEqual(app.selectbox(key="folder").value, str(folder))
        self.assertEqual(app.radio(key="page").value, EXTRACT)

    def test_a_name_that_cannot_be_used_blocks_creating(self):
        app = self.filled("thử một")
        self.assertTrue(app.button(key="create").disabled)
        self.assertIn("không dấu", self.text(app))

    def test_bad_records_are_explained(self):
        app = self.filled(records=[{"canonical_name": "x"}])
        self.assertTrue(app.button(key="create").disabled)
        self.assertIn("thiếu id", self.text(app))

    def test_each_step_reads_what_the_previous_one_wrote(self):
        app = self.created()
        folder = self.ws.out / "demo"
        self.click(app, "extract")
        names = {json.loads(line)["name"] for line in (folder / "nodes.jsonl").read_text("utf-8").splitlines()}
        self.assertLessEqual({"Trấn Thành", "Hari Won"}, names)
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

        self.go(app, GROUP)
        self.click(app, "group_all")                       # không có mô hình nào: không gom, mỗi node một nhóm
        self.assertTrue((folder / kinds.group_files(kinds.PERSON)[1]).is_file())

        self.go(app, EXPORT)
        self.click(app, "export")
        graph = json.loads((folder / "graph.json").read_text("utf-8"))
        self.assertGreaterEqual(len(graph["nodes"]), 3)
        self.assertEqual(self.metrics(app)["Node trong graph"], str(len(graph["nodes"])))

    def test_reloading_the_page_stays_on_the_same_run(self):
        from streamlit.testing.v1 import AppTest
        from src.entity.tests.test_ui import APP
        app = self.created()
        self.assertEqual(app.query_params["run"], "demo")
        again = AppTest.from_file(str(APP), default_timeout=60)
        again.query_params["run"] = "demo"
        self.assertEqual(self.ok(again.run()).selectbox(key="folder").value, str(self.ws.out / "demo"))

    def test_a_command_that_succeeds_leaves_no_log_on_the_page(self):
        app = self.click(self.open("So sánh hai model"), "run_default")
        self.assertEqual([c.value for c in app.code if "->" in c.value], [])

    def test_a_folder_grouped_by_command_is_not_shown_as_not_grouped(self):
        code, said = self.ws.run("build")
        self.assertEqual(code, 0, said)
        (self.ws.out / "entity" / "summary.json").unlink()            # thư mục cũ không có số đếm
        (self.ws.out / kinds.group_files(kinds.PERSON)[1]).write_text("", "utf-8")
        app = self.first_page()
        self.assertIn("đã gom 1 loại", list(app.radio(key="page").proto.captions))

    def test_extracting_again_asks_first(self):
        app = self.created()
        self.click(app, "extract")
        self.assertTrue(app.button(key="extract").disabled)
        self.ok(app.checkbox(key="extract_again").set_value(True).run())
        self.assertFalse(app.button(key="extract").disabled)

    def test_steps_without_their_input_say_which_step_comes_first(self):
        app = self.created()
        for page in (GROUP, EXPORT):
            with self.subTest(page):
                self.assertIn(EXTRACT, self.text(self.go(app, page)))
        self.assertIn(GROUP, self.text(self.go(app, RELATION)))


if __name__ == "__main__":
    unittest.main()
