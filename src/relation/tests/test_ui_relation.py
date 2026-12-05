"""Trang xem kết quả tìm quan hệ, chạy bằng AppTest. Bỏ qua nếu không cài streamlit."""
import importlib.util
import json
import unittest

from src.entity.tests.test_ui import CODES, UiCase
from src.relation import pipeline
from src.relation.tests import support

PAGE = "Quan hệ"


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Relations(UiCase):
    def extracted(self, send=True):
        data, out = support.village().write(self.ws.root)
        pipeline.run(data, out, support.ROOT / "ontology", support.Scorer(), support.Jev() if send else None,
                     now=lambda: "2026-12-06T08:00:00+00:00")

    def html(self, app):
        return "".join(element.proto.body for element in app.get("html"))

    def test_before_a_run_the_page_says_which_command_to_use(self):
        shown = self.text(self.open(PAGE))
        self.assertIn("python3 -m src.relation extract", shown)
        self.assertIn("tính tiền", shown)

    def test_the_page_shows_what_each_step_kept_and_what_it_cost(self):
        self.extracted()
        app = self.open(PAGE)
        self.assertEqual(self.metrics(app), {"Cặp người ứng viên": "6", "Cạnh quan hệ": "3",
                                             "Người có quan hệ": "6", "Tiền hỏi Jev (USD)": "0.0004"})
        steps = self.table(app, "Số cặp giữ lại")
        self.assertEqual(list(steps["Số cặp giữ lại"]), [6, 5, 4, 3, 3])
        kinds = self.table(app, "Số cạnh")
        self.assertEqual(sorted(kinds["Loại quan hệ"]), ["Bạn bè", "Cha mẹ – con", "Thầy – trò"])
        shown = self.text(app)
        self.assertIn("chưa được người chấm", shown)
        for code in CODES:
            self.assertNotIn(code, shown + self.html(app))

    def test_edges_can_be_filtered_and_opened_to_their_evidence(self):
        self.extracted()
        app = self.open(PAGE)
        self.assertEqual(len(self.table(app, "Người thứ nhất")), 3)
        app = self.ok(app.selectbox(key="relation_kind").set_value("parent_of").run())
        edges = self.table(app, "Người thứ nhất")
        self.assertEqual(edges[["Người thứ nhất", "Quan hệ", "Người thứ hai"]].values.tolist(),
                         [["Ngọc Hoan", "là cha hoặc mẹ của", "Trịnh Tông"]])
        shown = self.html(app)
        self.assertIn("<mark>Trịnh Tông</mark>", shown)
        self.assertIn("Ngọc Hoan là mẹ của  Trịnh Tông.", shown)
        app = self.ok(app.text_input(key="relation_query").set_value("không ai").run())
        self.assertIn("Không cạnh nào khớp", self.text(app))

    def test_dropped_pairs_can_be_read_step_by_step(self):
        self.extracted()
        app = self.open(PAGE)
        app = self.ok(app.radio(key="relation_step").set_value("gate_low").run())
        dropped = self.table(app, "Điểm ở bước bỏ")
        self.assertEqual(dropped[["Người A", "Người B", "Điểm ở bước bỏ"]].values.tolist(), [["Giang", "Hà", 0.5]])
        self.assertIn("<mark>Giang</mark>", self.html(app))

    def test_an_unfinished_run_says_how_many_pairs_still_wait(self):
        self.extracted(send=False)
        app = self.open(PAGE)
        self.assertIn("còn 5 cặp chưa hỏi Jev", self.text(app))
        self.assertIn("Không cạnh nào khớp", self.text(app))

    def test_a_new_grouping_is_pointed_out(self):
        self.extracted()
        path = self.ws.out / "membership.jsonl"
        rows = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
        rows[0]["person_id"] = "khac"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
        self.assertIn("lần gom người khác", self.text(self.open(PAGE)))


if __name__ == "__main__":
    unittest.main()
