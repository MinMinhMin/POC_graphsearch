"""Trang xem kết quả tìm quan hệ, chạy bằng AppTest. Bỏ qua nếu không cài streamlit."""
import importlib.util
import json
import unittest

from src.entity import kinds
from src.entity.tests.test_ui import CODES, UiCase
from src.relation import browse, pipeline
from src.relation.tests import support

PAGE = "Quan hệ"


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Relations(UiCase):
    def extracted(self, send=True):
        data, out = support.village().write(self.ws.root)
        pipeline.run(data, out, support.ROOT / "ontology", support.Scorer(), support.Jev() if send else None,
                     now=lambda: "2026-12-06T08:00:00+00:00")

    def extracted_kinds(self, built=None):
        data, out = (built or support.workplace()).write(self.ws.root)
        pipeline.run(data, out, support.ROOT / "ontology", support.Scorer(), support.Jev(),
                     now=lambda: "2026-12-06T08:00:00+00:00", kinds=kinds.ORDER)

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

    def test_a_run_over_several_kinds_shows_each_pair_type_and_filters_by_it(self):
        self.extracted_kinds()
        app = self.open(PAGE)
        self.assertEqual(self.metrics(app), {"Cặp ứng viên": "3", "Cạnh quan hệ": "3", "Thực thể có quan hệ": "5",
                                             "Tiền hỏi Jev (USD)": "0.0003"})
        profiles = self.table(app, "Cặp loại node")
        self.assertEqual(list(profiles["Cặp loại node"]), ["Người – Tổ chức", "Tổ chức – Địa điểm", "Địa điểm – Địa điểm"])
        self.assertEqual(list(profiles["Cạnh"]), [1, 1, 1])
        self.assertIn("chưa kiểm chứng", self.text(app))
        self.assertEqual(len(self.table(app, "Bên thứ nhất")), 3)
        app = self.ok(app.selectbox(key="relation_profile").set_value("Person-Organization").run())
        edges = self.table(app, "Bên thứ nhất")
        self.assertEqual(edges[["Bên thứ nhất", "Quan hệ", "Bên thứ hai", "Loại hai bên"]].values.tolist(),
                         [["Hùng", "làm việc cho", "Mai Linh", "Người → Tổ chức"]])

    def test_dropped_pairs_follow_the_pair_type_filter(self):
        self.extracted_kinds(support.mixed())
        app = self.ok(self.open(PAGE).radio(key="relation_step").set_value("gate_low").run())
        self.assertEqual(list(self.table(app, "Điểm ở bước bỏ")["Bên A"]), ["Giang"])
        app = self.ok(app.selectbox(key="relation_profile").set_value("Organization-Location").run())
        self.assertIn("Không cặp nào khớp", self.text(app))
        app = self.ok(app.selectbox(key="relation_profile").set_value("Person-Person").run())
        self.assertEqual(list(self.table(app, "Điểm ở bước bỏ")["Bên A"]), ["Giang"])

    def test_a_result_written_before_there_were_several_kinds_still_opens(self):
        self.extracted()
        base = pipeline.folder(self.ws.out)
        older = {"end_a": "person_a", "end_b": "person_b", "source_end": "source_person", "target_end": "target_person"}
        rows = [{older.get(key, key): value for key, value in row.items() if key not in ("kind_a", "kind_b", "profile")}
                for row in browse.load(self.ws.out).rows]
        (base / "pairs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
        summary = json.loads((base / "summary.json").read_text("utf-8"))
        for key in ("kinds", "by_profile"):
            summary.pop(key)
        summary["people_with_relation"] = summary.pop("entities_with_relation")
        (base / "summary.json").write_text(json.dumps(summary), "utf-8")
        app = self.open(PAGE)
        self.assertEqual(self.metrics(app)["Người có quan hệ"], "6")
        self.assertEqual(len(self.table(app, "Người thứ nhất")), 3)
        self.assertNotIn("relation_profile", [box.key for box in app.selectbox])

    def test_a_new_grouping_is_pointed_out(self):
        self.extracted()
        path = self.ws.out / "membership.jsonl"
        rows = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
        rows[0]["person_id"] = "khac"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
        self.assertIn("lần gom người khác", self.text(self.open(PAGE)))


if __name__ == "__main__":
    unittest.main()
