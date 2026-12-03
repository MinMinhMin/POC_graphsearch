"""UI Streamlit, chạy bằng AppTest trên thư mục dữ liệu nhỏ. Bỏ qua nếu máy không cài streamlit."""
import importlib.util
import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import jsonschema

from src.entity.tests import support

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "src" / "entity" / "ui" / "app.py"
MAIN, FULL, LABELS = "Trích node từ data raw", "Chạy toàn bộ và kết quả", "Gán nhãn và chứng nhận"
RECORDS = (
    *support.RECORDS,
    support.record("m1", "NSND Bé Mơ", description="Hát nhạc trẻ."),
    support.record("m2", "Bé Mơ", description="Hát nhạc trẻ."),
)
MACHINE_VIEW = ("E2", "E4", "type_level", "type_signals", "tentative", "group:", "Person/", "node_type")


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
        self.ws = support.Workspace(tmp.name, records=RECORDS)
        env = {"ENTITY_DATA": self.ws.data, "ENTITY_OUT": self.ws.out, "ENTITY_EVAL": self.ws.eval,
               "ENTITY_ONTOLOGY": self.ws.ontology, "ENTITY_PATH_GROUPS": self.ws.path_groups,
               "ENTITY_RECORD_FLAGS": self.ws.record_flags, "ENTITY_CERTIFIED": self.ws.certified,
               "HF_HOME": Path(tmp.name) / "hf"}              # chưa tải model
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

    def text(self, app):
        found = []
        for kind in ("title", "header", "subheader", "markdown", "caption", "info", "success", "warning", "error",
                     "code", "json", "text"):
            found += [str(element.value) for element in app.get(kind)]
        found += [element.value.to_csv() for element in app.dataframe]
        return "\n".join(found)

    def widget(self, elements, label):
        return next(w for w in elements if w.label == label)

    def run_main(self):
        app = self.open()
        self.ok(app.radio(key="llm").set_value("tắt").run())
        return self.ok(app.button(key="run").click().run())

    def table(self, app, column):
        return next(element.value for element in app.dataframe if column in element.value.columns)

    def rows(self, relative):
        return self.ws.rows(relative)

    def test_every_page_opens_without_out(self):
        for page in (MAIN, FULL, LABELS):
            with self.subTest(page):
                self.assertIn(page, self.text(self.open(page)))
        self.assertFalse(self.ws.out.exists())

    def test_missing_model_is_explained(self):
        app = self.open()
        box = app.checkbox(key="use_model")
        self.assertEqual((box.value, box.disabled), (False, True))
        self.assertIn("fetch-models", self.text(app))

    def test_main_flow_from_raw_data_to_person_nodes(self):
        app = self.run_main()
        shown = self.text(app)
        for title in ("① Dữ liệu raw", "② Chạy trích node", "③ Theo từng chặng", "④ Node đầu ra"):
            self.assertIn(title, shown)
        nodes = self.table(app, "node_id")
        self.assertEqual(set(nodes["node_type"]), {"Person"})
        self.assertIn("a1", set(nodes["node_id"]))
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())
        self.ok(app.button(key="check").click().run())
        self.assertTrue(any("contract.check: đạt" in e.value for e in app.success))

    def test_pasted_json_runs(self):
        app = self.open()
        self.ok(app.radio(key="source").set_value("Dán JSON").run())
        record = support.record("p1", "Trần Thị Dán")
        self.ok(app.text_area(key="pasted").set_value(json.dumps(record, ensure_ascii=False)).run())
        self.ok(app.radio(key="llm").set_value("tắt").run())
        self.ok(app.button(key="run").click().run())
        self.assertEqual(list(self.table(app, "node_id")["name"]), ["Trần Thị Dán"])

    def test_bad_input_is_a_message(self):
        app = self.open()
        self.ok(app.radio(key="source").set_value("Dán JSON").run())
        self.ok(app.text_area(key="pasted").set_value('{"canonical_name": "x"}').run())
        self.assertTrue(any("thiếu id" in e.value for e in app.error))

    def test_llm_on_without_key_is_a_message(self):
        with mock.patch.dict(os.environ, {"CLOUD_BASE_URL": "", "CLOUD_API_KEY": ""}):
            app = self.open()
            self.ok(app.radio(key="llm").set_value("gọi thật").run())
            self.assertIn("gửi tới 9router", self.text(app))
            self.ok(app.button(key="run").click().run())
        self.assertTrue(any("CLOUD_API_KEY" in e.value for e in app.error))

    def test_full_run_page_builds_out(self):
        app = self.open(FULL)
        self.ok(app.radio(key="full_llm").set_value("tắt").run())
        self.ok(app.button(key="build").click().run())
        self.assertEqual(len(self.rows("out/id_map.jsonl")), len(RECORDS))
        self.assertEqual(set(self.table(app, "node_id")["node_type"]), {"Person"})
        self.ok(app.button(key="check_out").click().run())
        self.assertTrue(any("contract.check: đạt" in e.value for e in app.success))

    def build_and_sample(self, *options):
        code, text = self.ws.build()
        self.assertEqual(code, 0, text)
        code, text = self.ws.run("sample", *options, "--eval", str(self.ws.eval))
        self.assertEqual(code, 0, text)

    def labelling(self):
        app = self.open(LABELS)
        return self.ok(app.radio(key="step").set_value("Gán nhãn").run())

    def test_draw_sample(self):
        code, text = self.ws.build()
        self.assertEqual(code, 0, text)
        app = self.open(LABELS)
        self.ok(self.widget(app.selectbox, "Tầng (loại/mức)").set_value("Person/E2").run())
        self.ok(app.button(key="draw").click().run())
        [manifest] = (self.ws.eval / "samples").glob("*.json")
        self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["stratum"], "Person/E2")

    def test_labelling_hides_the_machine_answer_and_saves_the_label(self):
        self.build_and_sample("--stratum", "Person/E2")
        app = self.labelling()
        shown = self.text(app)
        for marker in MACHINE_VIEW:
            self.assertNotIn(marker, shown)
        self.assertNotIn("Person", " ".join(self.widget(app.selectbox, "Mẫu").options))
        kind = self.widget(app.selectbox, "Loại đúng của bản ghi")
        self.assertIsNone(kind.value)                                   # không điền sẵn
        self.ok(app.text_input(key="labeler").set_value("người thử").run())
        self.widget(app.selectbox, "Loại đúng của bản ghi").set_value("Person")     # trong form: gửi cùng nút lưu
        self.ok(self.widget(app.button, "Lưu nhãn").click().run())
        [row] = self.rows("eval/entity/labels.jsonl")
        schema = json.loads((ROOT / "contract" / "schemas" / "entity_label.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(row, schema)
        self.assertEqual((row["expected_node_type"], row["labeler"], row["same_entity_as"]), ("Person", "người thử", []))

    def test_label_needs_a_choice_and_a_name(self):
        self.build_and_sample("--stratum", "Person/E2")
        app = self.labelling()
        self.ok(self.widget(app.button, "Lưu nhãn").click().run())
        self.assertTrue(app.error)
        self.assertFalse((self.ws.eval / "labels.jsonl").exists())

    def test_pair_labelling(self):
        self.build_and_sample("--merge", "M2")
        app = self.labelling()
        self.assertIsNone(self.widget(app.radio, "Hai bản ghi này").value)
        self.ok(app.text_input(key="labeler").set_value("người thử").run())
        self.widget(app.radio, "Hai bản ghi này").set_value("Khác đối tượng")
        self.ok(self.widget(app.button, "Lưu nhãn").click().run())
        [row] = self.rows("eval/entity/merge_labels.jsonl")
        self.assertEqual((row["record_id_a"], row["record_id_b"], row["same"]), ("m1", "m2", False))

    def test_score_step(self):
        self.build_and_sample("--stratum", "Person/E2")
        app = self.open(LABELS)
        self.ok(app.radio(key="step").set_value("Chấm").run())
        self.ok(app.button(key="score").click().run())
        self.assertIn("còn thiếu", self.text(app))


if __name__ == "__main__":
    unittest.main()
