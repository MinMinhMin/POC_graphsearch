"""Trang xem kết quả tìm quan hệ, chạy bằng AppTest. Bỏ qua nếu không cài streamlit."""
import importlib.util
import json
import os
import shutil
import unittest
from unittest import mock

import yaml

from src.entity import kinds
from src.entity.tests.test_ui import CODES, UiCase
from src.relation import browse, jev, local, pipeline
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

    def extracted_job(self):
        data, out = support.hired().write(self.ws.root)
        pipeline.run(data, out, support.ROOT / "ontology", support.Scorer(), support.Jev(),
                     now=lambda: "2026-12-06T08:00:00+00:00", kinds=(kinds.PERSON, kinds.ORGANIZATION),
                     roles=support.Roles({support.HIRED: ["giám đốc", "trưởng ca"]}))

    def test_job_titles_and_dates_are_shown_with_the_candidates_jev_chose_from(self):
        self.extracted_job()
        app = self.open(PAGE)
        counted = self.table(app, "Cạnh có giá trị")
        self.assertEqual(counted[["Thuộc tính", "Cạnh có giá trị", "Trên số cạnh"]].values.tolist(),
                         [["Chức vụ", 1, 1], ["Ngày bắt đầu", 1, 1], ["Ngày kết thúc", 0, 1]])
        edges = self.table(app, "Chức vụ")
        self.assertEqual(edges[["Chức vụ", "Từ", "Đến"]].values.tolist(), [["giám đốc", "2019", ""]])
        asked = self.table(app, "Ứng viên")
        self.assertEqual(asked[["Hỏi về", "Ứng viên", "Jev chọn", "Điểm"]].values.tolist(),
                         [["Chức vụ", "giám đốc · trưởng ca", "giám đốc", 0.95], ["Mốc thời gian", "2019", "bắt đầu", 0.95]])
        self.assertIn("chức vụ khi chắc từ 0,7, ngày từ 0,9", self.text(app))

    def test_a_run_without_the_attribute_step_shows_no_job_columns(self):
        self.extracted_kinds()
        app = self.open(PAGE)
        self.assertNotIn("Chức vụ", self.text(app))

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


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Running(UiCase):
    """Chạy tìm quan hệ từ trang. Model trên máy và Jev đều giả: test không gọi mạng."""

    def setUp(self):
        super().setUp()
        self.scorer, self.service, self.keys = support.Scorer(), support.Jev(), []
        self.finder = support.Roles({"Hùng làm việc cho Mai Linh.": ["nhân viên"]})
        support.workplace().write(self.ws.root)
        shutil.copytree(support.ROOT / "ontology", self.ws.ontology, dirs_exist_ok=True)

        def transport(key):
            self.keys.append(key)
            return self.service
        for target, name, value in ((local, "load", lambda device: self.scorer()), (jev, "http_transport", transport),
                                    (jev, "load_key", lambda *a, **k: "khoa-thu"),
                                    (local, "load_roles", lambda device: self.finder())):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_estimate_costs_nothing_and_writes_no_result(self):
        app = self.click(self.open(PAGE), "relation_estimate")
        shown = self.metrics(app)
        self.assertEqual((shown["Cặp ứng viên"], shown["Cặp phải hỏi Jev"]), ("3", "3"))
        self.assertIn("Ước tính trả thêm (USD)", shown)
        self.assertIn("USD cho 1 triệu node", shown)
        self.assertEqual((self.keys, self.service.states), ([], []))
        self.assertFalse((pipeline.folder(self.ws.out) / "summary.json").exists())
        self.assertFalse((self.ws.out / "edges.jsonl").exists())

    def test_a_paid_run_needs_an_estimate_and_a_tick_and_never_shows_the_key(self):
        app = self.open(PAGE)
        self.assertTrue(app.button(key="relation_run").disabled)
        app = self.click(app, "relation_estimate")
        self.assertTrue(app.button(key="relation_run").disabled)
        self.assertIn("api.typesafe.ai", self.text(app) + app.checkbox(key="relation_confirm").label)
        app = self.ok(app.checkbox(key="relation_confirm").set_value(True).run())
        app = self.click(app, "relation_run")
        self.assertEqual(self.keys, ["khoa-thu"])
        self.assertTrue((self.ws.out / "edges.jsonl").is_file())
        self.assertEqual(self.metrics(app)["Cạnh quan hệ"], "3")
        self.assertNotIn("khoa-thu", self.text(app))

    def test_a_run_records_edge_counts_in_an_ontology_kept_inside_the_folder(self):
        shutil.copytree(self.ws.ontology, self.ws.out / "ontology")
        os.environ["ENTITY_ONTOLOGY"] = str(self.ws.out / "ontology")
        app = self.click(self.open(PAGE), "relation_estimate")
        app = self.ok(app.checkbox(key="relation_confirm").set_value(True).run())
        self.click(app, "relation_run")
        found = yaml.safe_load((self.ws.out / "ontology" / "relation_types.yaml").read_text("utf-8"))
        self.assertEqual(sum(t.get("evidence_count") or 0 for t in found), 3)
        self.assertEqual((self.ws.ontology / "relation_types.yaml").read_bytes(),
                         (support.ROOT / "ontology" / "relation_types.yaml").read_bytes())

    def test_job_titles_are_extracted_unless_unticked_and_the_choice_needs_its_own_estimate(self):
        app = self.click(self.open(PAGE), "relation_estimate")
        app = self.ok(app.checkbox(key="relation_confirm").set_value(True).run())
        app = self.ok(app.checkbox(key="relation_attributes").set_value(False).run())
        self.assertTrue(app.button(key="relation_run").disabled)
        app = self.click(app, "relation_estimate")
        app = self.click(app, "relation_run")
        self.assertEqual((self.finder.loads, self.service.asked["attributes"]), (0, []))
        app = self.ok(app.checkbox(key="relation_attributes").set_value(True).run())
        app = self.click(app, "relation_estimate")
        self.assertEqual(self.metrics(app)["Cạnh phải hỏi chức vụ, thời gian"], "1")
        self.assertEqual(self.service.asked["attributes"], [])
        app = self.ok(app.checkbox(key="relation_confirm").set_value(True).run())
        app = self.click(app, "relation_run")
        self.assertEqual(len(self.service.asked["attributes"]), 1)
        self.assertIn("nhân viên", self.table(app, "Chức vụ")["Chức vụ"].tolist())

    def test_changing_the_chosen_kinds_asks_for_a_new_estimate(self):
        app = self.click(self.open(PAGE), "relation_estimate")
        app = self.ok(app.checkbox(key="relation_confirm").set_value(True).run())
        self.assertFalse(app.button(key="relation_run").disabled)
        app = self.ok(app.checkbox(key="run_kind_Location").set_value(False).run())
        self.assertTrue(app.button(key="relation_run").disabled)
        self.assertNotIn("Cặp phải hỏi Jev", self.metrics(app))


if __name__ == "__main__":
    unittest.main()
