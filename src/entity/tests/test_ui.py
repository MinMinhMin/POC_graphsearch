"""UI Streamlit, chạy bằng AppTest trên thư mục dữ liệu nhỏ với model giả. Bỏ qua nếu không cài streamlit."""
import importlib.util
import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from src.entity import gold, models
from src.entity.tests import support

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "src" / "entity" / "ui" / "app.py"
MAIN, COMPARE, LABELS = "Tìm người", "So sánh model", "Gán nhãn"
TITLES = ("NlpHUST", "GLiNER", "mDeBERTa", "✓", "✗", "Kết luận")
CODES = ("E1", "E2", "E4", "type_level", "tầng")


class Config(unittest.TestCase):
    def test_listens_locally_and_sends_no_statistics(self):
        config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["server"]["address"], "127.0.0.1")
        self.assertIs(config["browser"]["gatherUsageStats"], False)


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "cần streamlit (src/entity/requirements-ui.txt)")
class Ui(unittest.TestCase):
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

    def test_every_page_opens_without_out_and_shows_no_internal_code(self):
        for page in (MAIN, COMPARE, LABELS):
            with self.subTest(page):
                shown = self.text(self.open(page))
                self.assertIn(page, shown)
                for code in CODES:
                    self.assertNotIn(code, shown)
        self.assertFalse(self.ws.out.exists())

    def test_missing_model_is_explained(self):
        with mock.patch.object(models, "problem", lambda name: "chưa tải model: chạy fetch-models"):
            app = self.open()
            box = app.checkbox(key="use_gliner")
            self.assertEqual((box.value, box.disabled), (False, True))
            self.assertIn("fetch-models", self.text(app))

    def test_main_flow_counts_people_and_others(self):
        app = self.click(self.open(), "run")
        self.assertEqual((self.metrics(app)["Người"], self.metrics(app)["Khác"]), ("4", "2"))
        rows = self.table(app, "Kết luận")
        self.assertEqual(list(rows.columns)[:2], ["Tên", "Kết luận"])
        self.ok(app.radio(key="filter").set_value("Các model bất đồng").run())
        self.assertEqual(sorted(self.table(app, "Kết luận")["id"]), ["c3", "d4"])
        self.ok(app.selectbox(key="decision").set_value("all").run())
        self.assertEqual(self.metrics(app)["Người"], "3")
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_pasted_records_and_bad_input(self):
        app = self.open()
        self.ok(app.radio(key="source").set_value("Dán JSON").run())
        self.ok(app.text_area(key="pasted").set_value('{"canonical_name": "x"}').run())
        self.assertTrue(any("thiếu id" in e.value for e in app.error))
        record = support.record("p1", "Nguyễn Văn An")
        self.ok(app.text_area(key="pasted").set_value(json.dumps(record, ensure_ascii=False)).run())
        self.click(app, "run")
        self.assertEqual(self.metrics(app)["Người"], "1")

    def test_no_model_selected_is_a_message(self):
        app = self.open()
        for name in models.MODELS:
            self.ok(app.checkbox(key=f"use_{name}").uncheck().run())
        self.click(app, "run")
        self.assertIn("chọn ít nhất một model", self.text(app))

    def test_compare_page_runs_all_models_and_writes_nodes(self):
        app = self.click(self.open(COMPARE), "run_all")
        self.assertEqual(len(self.table(app, "VRAM đỉnh (MB)")), 3)
        self.click(app, "build")
        self.assertEqual(len(self.ws.rows("out/nodes.jsonl")), 6)
        self.click(app, "check")
        self.assertTrue(any("contract.check: đạt" in e.value for e in app.success))

    def extracted(self):
        code, text = self.ws.run("extract", "--model", "all")
        self.assertEqual(code, 0, text)
        return self.open(COMPARE)

    def test_examples_are_shown_before_anything_is_written(self):
        app = self.extracted()
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.assertEqual((self.metrics(app)["Sẽ ghi: Người"], self.metrics(app)["Sẽ ghi: Khác"]), ("4", "2"))
        rows = self.table(app, "Kết luận")
        self.assertEqual(set(rows["Kết luận"]), {"Người"})
        self.assertIn("Nguyễn Văn An", set(rows["Tên"]))
        self.assertIn('"node_type": "Person"', self.text(app))
        self.ok(app.selectbox(key="full_decision").set_value("all").run())
        self.assertEqual(self.metrics(app)["Sẽ ghi: Người"], "3")
        self.ok(app.radio(key="preview_kind").set_value("Khác").run())
        self.assertEqual(set(self.table(app, "Kết luận")["Kết luận"]), {"Khác"})
        self.ok(app.text_input(key="preview_query").set_value("không có tên này").run())
        self.assertIn("Không có node nào khớp", self.text(app))
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_preview_says_how_it_differs_from_the_file_already_written(self):
        app = self.click(self.extracted(), "build")
        self.assertIn("giống với file đang có", self.text(app))
        self.ok(app.selectbox(key="full_decision").set_value("all").run())
        self.assertIn("1 bản ghi từ Người thành Khác", self.text(app))
        self.ok(app.radio(key="preview_source").set_value("File đang có trong out/").run())
        self.assertIn('"decided_by": "nlphust"', self.text(app))

    def labelling(self):
        for command in (("extract", "--model", "all"), ("sample-labels", "--random", "3", "--disagreement", "2")):
            code, text = self.ws.run(*command)
            self.assertEqual(code, 0, text)
        return self.open(LABELS)

    def test_sample_is_drawn_from_the_page(self):
        code, text = self.ws.run("extract", "--model", "all")
        self.assertEqual(code, 0, text)
        app = self.click(self.open(LABELS), "sample")
        self.assertIsNotNone(gold.read_manifest(self.ws.eval))
        self.assertIn("đã gán 0/", self.text(app))

    def test_labelling_hides_every_model_answer_and_saves_the_click(self):
        app = self.labelling()
        shown = self.text(app) + " ".join(b.label for b in app.button)
        for word in TITLES:
            self.assertNotIn(word, shown)
        self.click(app, "yes")
        self.assertIn("Thiếu tên người gán", self.text(app))
        self.assertFalse((self.ws.eval / "labels.jsonl").exists())
        self.ok(app.text_input(key="labeler").set_value("người thử").run())
        self.click(app, "yes")
        self.click(app, "no")
        self.click(app, "unsure")
        known = gold.answers(self.ws.eval)
        self.assertEqual(sorted(str(v) for v in known.values()), ["None", "Other", "Person"])
        self.assertIn("đã gán 3/", self.text(app))

    def test_without_labels_one_message_instead_of_empty_scores(self):
        self.labelling()
        shown = self.text(self.open(COMPARE))
        self.assertIn("Chưa gán bản ghi nào", shown)
        self.assertNotIn("chưa có nhãn nào", shown)

    def test_scores_are_told_in_sentences_after_labelling(self):
        self.labelling()
        manifest = gold.read_manifest(self.ws.eval)
        for key in manifest["random"] + manifest["disagreement"]:
            gold.save_label(self.ws.eval, key, "Person", "người thử")
        self.assertIn("bản ghi thật sự là người", self.text(self.open(COMPARE)))


if __name__ == "__main__":
    unittest.main()
