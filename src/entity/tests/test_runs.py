"""Lần chạy tạo từ một file raw: thư mục kết quả mang theo dữ liệu, danh mục loại và chỗ lấy mô hình gom."""
import json
import tempfile
import unittest
from pathlib import Path

from src.entity import explore, kinds, runs
from src.entity.tests import support


class Names(unittest.TestCase):
    def test_a_name_is_suggested_from_the_file_name(self):
        self.assertEqual(runs.suggest_name("test_10.json"), "test_10")
        self.assertEqual(runs.suggest_name("Dữ liệu Đợt 2.jsonl"), "du-lieu-dot-2")
        self.assertEqual(runs.suggest_name("___.json"), "lan-chay")

    def test_a_bad_or_taken_name_says_why(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "cu").mkdir()
            self.assertEqual(runs.name_problem(root, "moi-1"), "")
            self.assertIn("đã có", runs.name_problem(root, "cu"))
            self.assertIn("không dấu", runs.name_problem(root, "thử một"))
            self.assertIn("không dấu", runs.name_problem(root, "../ra-ngoai"))
            self.assertIn("giữ riêng", runs.name_problem(root, "entity"))
            self.assertIn("Nhập tên", runs.name_problem(root, ""))


class Create(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = support.Workspace(tmp.name)
        self.records = [{"id": "a", "canonical_name": "Một"}, support.record("b", "Hai")]

    def make(self, **extra):
        return runs.create(self.ws.out, "demo", self.records, "raw.json", self.ws.ontology, **extra)

    def test_the_folder_holds_the_data_one_record_per_line_with_every_field(self):
        folder = self.make()
        rows = [json.loads(line) for line in (folder / "input.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual([row["id"] for row in rows], ["a", "b"])
        self.assertEqual((rows[0]["description"], rows[0]["attrs"], rows[0]["aliases"]), (None, {}, []))
        found = runs.read(folder)
        self.assertEqual((found["source"], found["records"]), ("raw.json", 2))
        self.assertTrue((folder / "ontology" / "node_types.yaml").is_file())

    def test_an_existing_folder_is_never_overwritten(self):
        self.make()
        with self.assertRaises(runs.RunError):
            self.make()

    def test_grouping_models_come_from_the_chosen_folder(self):
        source = self.ws.root / "trained"
        source.mkdir()
        self.assertEqual(runs.models_folder(self.make(models=source)), source.resolve())

    def test_a_folder_that_was_not_created_here_uses_its_own_models(self):
        self.assertIsNone(runs.read(self.ws.out))
        self.assertEqual(runs.models_folder(self.ws.out), self.ws.out)

    def test_every_page_reads_the_data_of_the_chosen_run(self):
        folder = self.make()
        configured = explore.Paths.from_env({"ENTITY_OUT": str(self.ws.out), "ENTITY_DATA": str(self.ws.data)})
        moved = explore.switched(configured, folder, {})
        self.assertEqual((moved.data, moved.eval, moved.ontology),
                         (folder / "input.jsonl", folder / "eval", folder / "ontology"))
        self.assertEqual(explore.switched(configured, self.ws.out, {}).data, self.ws.data)

    def test_a_new_run_is_listed_before_it_has_nodes(self):
        folder = self.make()
        found = explore.Paths.from_env({"ENTITY_OUT": str(self.ws.out)})
        self.assertIn(folder, explore.output_folders(found))
        inside = explore.Paths.from_env({"ENTITY_OUT": str(folder)})
        self.assertEqual(explore.output_root(inside), self.ws.out)


class ModelSources(unittest.TestCase):
    def test_folders_with_more_trained_kinds_come_first(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            for folder, trained in ((root, [kinds.PERSON]), (root / "full", list(kinds.ORDER)), (root / "empty", [])):
                folder.mkdir(exist_ok=True)
                for kind in trained:
                    model = kinds.model_dir(folder, kind)
                    model.mkdir(parents=True)
                    (model / "train.json").write_text("{}", "utf-8")
            self.assertEqual(runs.model_sources(root), [root / "full", root])


if __name__ == "__main__":
    unittest.main()
