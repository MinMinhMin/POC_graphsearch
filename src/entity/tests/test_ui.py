"""UI Streamlit, chạy bằng AppTest trên thư mục dữ liệu nhỏ với model giả. Bỏ qua nếu không cài streamlit."""
import importlib.util
import json
import os
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import yaml

from src.entity import gold, models
from src.entity.tests import support

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "src" / "entity" / "ui" / "app.py"
MAIN, COMPARE, LABELS = "Tìm node", "So sánh hai model", "Gán nhãn"
GROUP, GRADE = "Gom node", "Chấm cặp"
RELATION = "Quan hệ"
MODEL_WORDS = ("NlpHUST", "GLiNER", "Chỉ NlpHUST thấy", "<mark>")
CODES = ("E1", "E2", "E4", "type_level", "tầng", "mDeBERTa")


class Config(unittest.TestCase):
    def test_listens_locally_and_sends_no_statistics(self):
        config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["server"]["address"], "127.0.0.1")
        self.assertIs(config["browser"]["gatherUsageStats"], False)


class UiCase(unittest.TestCase):
    """Thư mục dữ liệu nhỏ, model giả và các thao tác dùng chung trên AppTest; không tự có test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        env = {"ENTITY_DATA": self.ws.data, "ENTITY_OUT": self.ws.out, "ENTITY_EVAL": self.ws.eval,
               "ENTITY_ONTOLOGY": self.ws.ontology, "ENTITY_PATH_GROUPS": self.ws.path_groups,
               "ENTITY_RECORD_FLAGS": self.ws.record_flags}
        patcher = mock.patch.dict(os.environ, {key: str(value) for key, value in env.items()})
        patcher.start()
        self.addCleanup(patcher.stop)

    def ok(self, app):
        self.assertEqual([e.value for e in app.exception], [])
        return app

    def open(self, page=MAIN):
        from streamlit.testing.v1 import AppTest
        app = self.ok(AppTest.from_file(str(APP), default_timeout=60).run())
        return app if page == MAIN else self.ok(app.radio(key="page").set_value(page).run())

    def click(self, app, key):
        return self.ok(app.button(key=key).click().run())

    def text(self, app):
        found = []
        for kind in ("title", "header", "subheader", "markdown", "caption", "info", "success", "warning", "error",
                     "code", "text"):
            found += [str(element.value) for element in app.get(kind)]
        found += [element.value.to_csv() for element in app.dataframe]
        return "\n".join(found)

    def table(self, app, column):
        return next(element.value for element in app.dataframe if column in element.value.columns)

    def metrics(self, app):
        return {m.label: m.value for m in app.metric}


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Ui(UiCase):
    def test_every_page_opens_without_out_and_shows_no_internal_code(self):
        for page in (MAIN, COMPARE, LABELS, GROUP, GRADE, RELATION):
            with self.subTest(page):
                shown = self.text(self.open(page))
                self.assertIn(page, shown)
                for code in CODES:
                    self.assertNotIn(code, shown)
        self.assertFalse(self.ws.out.exists())

    def test_missing_model_is_explained_and_cannot_be_run(self):
        with mock.patch.object(models, "problem", lambda name: "chưa tải model: chạy fetch-models"):
            app = self.open()
            self.assertTrue(app.button(key="run").disabled)
            self.assertIn("fetch-models", self.text(app))

    def test_one_model_extracts_people(self):
        app = self.click(self.open(), "run")
        self.assertEqual((self.metrics(app)["Node người"], self.metrics(app)["Node khác"]), ("8", "2"))
        names = set(self.table(app, "Tên người")["Tên người"])
        self.assertLessEqual({"Trấn Thành", "Hari Won", "Cụ Lan"}, names)
        self.ok(app.radio(key="model").set_value("gliner").run())
        self.click(app, "run")
        self.assertIn("Bà Cụ Lan", set(self.table(app, "Tên người")["Tên người"]))
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_other_kinds_can_be_chosen_and_each_gets_its_table(self):
        app = self.open()
        self.assertEqual([app.checkbox(key=f"kind_{kind}").value for kind in ("Person", "Organization", "Location")],
                         [True, False, False])
        self.ok(app.checkbox(key="kind_Organization").set_value(True).run())
        app = self.click(app, "run")
        shown = self.metrics(app)
        self.assertEqual((shown["Node người"], shown["Node tổ chức"], shown["Node khác"]), ("8", "1", "1"))
        self.assertNotIn("Node địa điểm", shown)
        self.assertEqual(list(self.table(app, "Tên tổ chức")["Tên tổ chức"]), ["Trường THPT Ví Dụ"])
        self.assertIn("Trấn Thành", set(self.table(app, "Tên người")["Tên người"]))
        self.assertIn("Bản ghi chưa xếp được loại (node khác)", [found.label for found in app.expander])

    def test_a_model_that_only_knows_people_switches_the_other_kinds_off(self):
        app = self.open()
        self.ok(app.checkbox(key="kind_Organization").set_value(True).run())
        app = self.ok(app.radio(key="model").set_value("gliner").run())
        box = app.checkbox(key="kind_Organization")
        self.assertEqual((box.disabled, box.value, app.checkbox(key="kind_Person").disabled), (True, False, False))
        self.assertIn("chỉ tách được người", self.text(app))
        app = self.click(app, "run")
        self.assertNotIn("Node tổ chức", self.metrics(app))
        self.assertEqual(self.metrics(app)["Node người"], "6")

    def test_at_least_one_kind_must_stay_chosen(self):
        app = self.open()
        app = self.ok(app.checkbox(key="kind_Person").set_value(False).run())
        self.assertTrue(app.button(key="run").disabled)
        self.assertIn("ít nhất một loại", self.text(app))

    def test_typed_nodes_can_be_written_to_out_for_the_grouping(self):
        app = self.compared()
        self.ok(app.checkbox(key="write_kind_Organization").set_value(True).run())
        self.click(app, "build")
        found = {n["node_type"] for n in self.ws.rows("out/nodes.jsonl")}
        self.assertEqual(found, {"Person", "Organization", "Other"})
        self.assertIn("1 node tổ chức", self.text(app))
        self.ok(app.radio(key="publish_model").set_value("gliner").run())
        self.assertTrue(app.checkbox(key="write_kind_Organization").disabled)

    def own_ontology(self):
        """Thư mục kết quả có danh mục loại riêng, như out/multi-update/ontology."""
        shutil.copytree(self.ws.ontology, self.ws.out / "ontology")
        os.environ["ENTITY_ONTOLOGY"] = str(self.ws.out / "ontology")
        return self.ws.out / "ontology" / "node_types.yaml"

    def test_writing_records_node_counts_in_an_ontology_kept_inside_the_folder(self):
        path = self.own_ontology()
        self.click(self.compared(), "build")
        counted = {t["name"]: t["record_count"] for t in yaml.safe_load(path.read_text("utf-8"))}
        people = sum(n["node_type"] == "Person" for n in self.ws.rows("out/nodes.jsonl"))
        self.assertEqual(counted["Person"], people)
        self.assertGreater(people, 0)

    def test_writing_leaves_a_shared_ontology_alone(self):
        before = (self.ws.ontology / "node_types.yaml").read_bytes()
        self.click(self.compared(), "build")
        self.assertEqual((self.ws.ontology / "node_types.yaml").read_bytes(), before)

    def test_writing_only_people_warns_when_out_has_other_kinds(self):
        app = self.compared()
        self.ok(app.checkbox(key="write_kind_Organization").set_value(True).run())
        self.click(app, "build")
        app = self.ok(app.checkbox(key="write_kind_Organization").set_value(False).run())
        self.assertIn("sẽ bỏ", self.text(app))

    def written_with_organizations(self, directory=None):
        extra = [] if directory is None else ["--out", str(directory)]
        code, text = self.ws.run("build", "--types", "Person", "Organization", *extra)
        self.assertEqual(code, 0, text)

    def test_the_sidebar_picks_which_result_folder_every_page_reads(self):
        code, text = self.ws.run("build")
        self.assertEqual(code, 0, text)
        second = self.ws.out / "multi"
        self.written_with_organizations(second)
        app = self.open(COMPARE)
        folder = app.selectbox(key="folder")
        self.assertEqual((folder.value, len(folder.options)), (str(self.ws.out), 2))
        self.assertFalse(app.checkbox(key="write_kind_Organization").value)
        app = self.ok(app.selectbox(key="folder").set_value(str(second)).run())
        self.assertIn(str(second), "\n".join(str(c.value) for c in app.sidebar.caption))
        self.assertTrue(app.checkbox(key="write_kind_Organization").value)
        self.assertEqual(self.metrics(app)["Sẽ ghi: Tổ chức"], "1")

    def test_writing_keeps_the_node_kinds_already_in_the_folder_by_default(self):
        self.written_with_organizations()
        app = self.open(COMPARE)
        chosen = [app.checkbox(key=f"write_kind_{kind}").value for kind in ("Person", "Organization", "Location")]
        self.assertEqual(chosen, [True, True, False])
        self.assertNotIn("sẽ bỏ", self.text(app))

    def test_the_preview_counts_each_node_kind_on_its_own(self):
        self.written_with_organizations()
        app = self.open(COMPARE)
        shown = self.metrics(app)
        self.assertEqual((shown["Sẽ ghi: Người"], shown["Sẽ ghi: Tổ chức"], shown["Sẽ ghi: Khác"]), ("8", "1", "1"))
        self.assertNotIn("Sẽ ghi: Địa điểm", shown)

    def test_the_default_model_alone_can_be_run_on_all_data(self):
        app = self.click(self.open(COMPARE), "run_default")
        self.assertTrue((self.ws.out / "models" / "nlphust" / "nodes.jsonl").exists())
        self.assertFalse((self.ws.out / "entity" / "person" / "gliner.jsonl").exists())
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.assertEqual(self.metrics(app)["Sẽ ghi: Người"], "8")

    def test_running_the_default_model_keeps_the_kinds_of_the_folder_in_the_preview(self):
        self.written_with_organizations()
        app = self.click(self.open(COMPARE), "run_default")
        self.assertEqual(self.metrics(app)["Sẽ ghi: Tổ chức"], "1")

    def test_combined_choice_on_the_main_page(self):
        app = self.open()
        self.ok(app.radio(key="model").set_value("combined").run())
        self.click(app, "run")
        self.assertEqual(self.metrics(app)["Node người"], "8")
        self.assertIn("cả hai", set(self.table(app, "Tên người")["Model thấy"]))

    def test_the_combined_version_can_be_written_to_out(self):
        app = self.compared()
        self.assertEqual(len(self.table(app, "VRAM đỉnh (MB)")), 3)
        self.ok(app.radio(key="publish_model").set_value("combined").run())
        self.assertEqual(self.metrics(app)["Sẽ ghi: Người"], "8")
        self.assertFalse(app.checkbox(key="drop_roles").value)
        self.click(app, "build")
        self.assertEqual({n["attributes"]["extracted_by"] for n in self.ws.rows("out/nodes.jsonl")}, {"combined"})
        self.click(app, "check")
        self.assertTrue(any("contract.check: đạt" in e.value for e in app.success))

    def test_pasted_records_and_bad_input(self):
        app = self.open()
        self.ok(app.radio(key="source").set_value("Dán JSON").run())
        self.ok(app.text_area(key="pasted").set_value('{"canonical_name": "x"}').run())
        self.assertTrue(any("thiếu id" in e.value for e in app.error))
        record = support.record("p1", "Đám cưới Trấn Thành và Hari Won")
        self.ok(app.text_area(key="pasted").set_value(json.dumps(record, ensure_ascii=False)).run())
        self.click(app, "run")
        self.assertEqual(sorted(self.table(app, "Tên người")["Tên người"]), ["Hari Won", "Trấn Thành"])

    def compared(self):
        app = self.click(self.open(COMPARE), "run_all")
        return app

    def test_two_models_run_on_all_data_and_differences_are_listed(self):
        app = self.compared()
        self.assertEqual(len(self.table(app, "VRAM đỉnh (MB)")), 3)
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.assertEqual(self.metrics(app)["Khác người"], "2")
        self.assertIn("a1", set(self.table(app, "Chỉ NlpHUST thấy")["record_id"]))
        self.ok(app.radio(key="kind").set_value("wording").run())             # nhãn hiển thị: viết khác
        self.assertEqual(list(self.table(app, "Chỉ NlpHUST thấy")["record_id"]), ["d4"])
        self.assertIn("<mark>Bà Cụ Lan</mark>", "".join(h.proto.body for h in app.get("html")))

    def test_preview_then_write_the_chosen_model_to_out(self):
        app = self.compared()
        self.ok(app.radio(key="publish_model").set_value("gliner").run())
        self.assertEqual(self.metrics(app)["Sẽ ghi: Người"], "6")
        self.assertIn('"node_type": "Person"', self.text(app))
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.click(app, "build")
        self.assertIn("Bà Cụ Lan", {n["name"] for n in self.ws.rows("out/nodes.jsonl")})
        self.assertIn("giống file đang có", self.text(app))
        self.click(app, "check")
        self.assertTrue(any("contract.check: đạt" in e.value for e in app.success))

    def labelling(self):
        for command in (("build",), ("build", "--model", "gliner", "--no-publish"),
                        ("sample-labels", "--random", "3", "--disagreement", "2")):
            code, text = self.ws.run(*command)
            self.assertEqual(code, 0, text)
        return self.open(LABELS)

    def test_sample_is_drawn_from_the_page(self):
        self.compared()
        app = self.click(self.open(LABELS), "sample")
        self.assertIsNotNone(gold.read_manifest(self.ws.eval))
        self.assertIn("đã gán 0/", self.text(app))

    def test_labelling_asks_for_names_and_hides_the_models(self):
        app = self.labelling()
        shown = self.text(app) + " ".join(b.label for b in app.button)
        for word in MODEL_WORDS:
            self.assertNotIn(word, shown)
        self.ok(app.text_input(key="labeler").set_value("người thử").run())
        self.click(app, "save")
        self.assertIn("Gõ ít nhất một tên", self.text(app))
        self.ok(app.text_area[0].set_value("Trấn Thành\nHari Won").run())
        self.click(app, "save")
        self.assertEqual(app.text_area[0].value, "")                     # bản ghi sau không mang tên cũ
        self.click(app, "nobody")
        self.click(app, "unsure")
        known = gold.answers(self.ws.eval)
        self.assertEqual(sorted(known.values(), key=str), sorted([["Trấn Thành", "Hari Won"], [], None], key=str))
        self.assertIn("đã gán 3/", self.text(app))

    def test_scores_are_told_in_sentences(self):
        self.labelling()
        self.assertIn("Chưa gán bản ghi nào", self.text(self.open(COMPARE)))
        manifest = gold.read_manifest(self.ws.eval)
        for key in manifest["random"] + manifest["disagreement"]:
            gold.save_answer(self.ws.eval, key, ["Trấn Thành"], "người thử")
        self.assertIn("người bạn ghi", self.text(self.open(COMPARE)))


if __name__ == "__main__":
    unittest.main()
