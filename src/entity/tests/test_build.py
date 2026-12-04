import tempfile
import unittest
from unittest import mock

import yaml

from contract.check import check_directory
from src.entity import build, models
from src.entity.tests import support
from src.entity.tests.support import FakeBackend


class Decide(unittest.TestCase):
    VOTES = {"nlphust": True, "gliner": False, "nli": True}

    def test_decisions(self):
        expected = {"nlphust": True, "gliner": False, "nli": True, "majority": True, "any": True, "all": False}
        self.assertEqual({d: build.decide(d, self.VOTES) for d in build.DECISIONS}, expected)
        self.assertFalse(build.decide("majority", {"nlphust": True, "gliner": False, "nli": False}))

    def test_models_needed(self):
        self.assertEqual(build.models_for("gliner"), ("gliner",))
        self.assertEqual(build.models_for("majority"), ("nlphust", "gliner", "nli"))


class Build(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)

    def build(self, *extra):
        code, text = self.ws.run("build", *extra)
        self.assertEqual(code, 0, text)
        return text

    def types(self):
        return {key: node["node_type"] for key, node in self.ws.by("out/nodes.jsonl", "node_id").items()}

    def test_one_node_per_record_person_or_other(self):
        self.build()
        self.assertEqual(self.types(), {"a1": "Person", "b2": "Other", "c3": "Other", "d4": "Person",
                                        "e5": "Person", "f6": "Person"})
        rows = self.ws.by("out/id_map.jsonl", "record_id")
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows["e5"]["flags"], ["name_description_mismatch"])
        self.assertEqual((rows["a1"]["method"], rows["a1"]["node_id"]), ("identity", "a1"))
        self.assertEqual(check_directory(self.ws.out, self.ws.ontology, self.ws.data, self.ws.record_flags).errors, [])

    def test_missing_results_are_computed_first_and_only_for_the_needed_model(self):
        self.build()
        self.assertEqual(FakeBackend.loads, ["nlphust"])

    def test_decision_by_several_models(self):
        self.build("--decision", "majority")
        self.assertEqual((self.types()["d4"], self.types()["c3"]), ("Person", "Other"))
        self.build("--decision", "any")
        self.assertEqual(self.types()["c3"], "Person")
        self.build("--decision", "all")
        self.assertEqual(self.types()["d4"], "Other")
        differing = [row["record_id"] for row in self.ws.rows("out/entity/disagreements.jsonl")]
        self.assertEqual(differing, ["c3", "d4"])

    def test_node_keeps_other_names_and_says_who_decided(self):
        self.ws.write_records((*support.RECORDS, support.record("g7", "Lê &amp; Ba"), support.record("h8", "  ")))
        self.build()
        nodes = self.ws.by("out/nodes.jsonl", "node_id")
        self.assertEqual(nodes["e5"]["aliases"], ["Bích Trần", "T. Bích"])
        self.assertEqual((nodes["g7"]["name"], nodes["g7"]["aliases"]), ("Lê & Ba", ["Lê &amp; Ba"]))
        self.assertEqual(nodes["h8"]["name"], "h8")
        self.assertEqual(nodes["a1"]["attributes"],
                         {"type_status": "tentative", "decided_by": "nlphust", "votes": {"nlphust": True}})

    def test_noisy_name_is_cleaned_for_the_node_but_not_for_the_model(self):
        self.ws = support.Workspace(self.ws.root, records=(support.record("f6", "Lê Bá Cường (giữ)"),),
                                    flags={"f6": "name_noise"})
        self.build()
        [node] = self.ws.rows("out/nodes.jsonl")
        self.assertEqual((node["name"], node["aliases"]), ("Lê Bá Cường", ["Lê Bá Cường (giữ)"]))
        self.assertEqual(FakeBackend.seen, ["Lê Bá Cường (giữ)"])

    def test_rebuild_is_identical_without_loading_a_model(self):
        self.build()
        first = {n: (self.ws.out / n).read_bytes() for n in ("nodes.jsonl", "id_map.jsonl")}
        FakeBackend.loads.clear()
        self.build()
        self.assertEqual(FakeBackend.loads, [])
        self.assertEqual({n: (self.ws.out / n).read_bytes() for n in first}, first)

    def test_changed_data_runs_the_model_again(self):
        self.build()
        FakeBackend.loads.clear()
        self.ws.write_records((support.record("a1", "Tên đã đổi"), *support.RECORDS[1:]))
        self.build()
        self.assertEqual(FakeBackend.loads, ["nlphust"])
        self.assertEqual(self.types()["a1"], "Other")

    def test_failing_model_stops_the_build(self):
        def broken(*args, **kwargs):
            raise models.ModelError("không thấy GPU: dùng --device cpu")
        with mock.patch.object(models, "load", broken):
            code, text = self.ws.run("build")
        self.assertEqual(code, 1)
        self.assertIn("--device cpu", text)
        self.assertFalse((self.ws.out / "nodes.jsonl").exists())

    def test_update_ontology(self):
        self.build("--update-ontology")
        text = (self.ws.ontology / "node_types.yaml").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# chú thích đầu file\n"))
        items = {item["name"]: item for item in yaml.safe_load(text)}
        self.assertEqual((items["Person"]["record_count"], items["Other"]["record_count"]), (4, 2))
        self.assertEqual(items["Other"]["example_record_ids"], ["b2", "c3"])
        self.assertEqual(items["Person"]["path_groups"], ["Nhóm › Con"])
        self.assertEqual(items["Person"]["attributes"], ["decided_by", "type_status", "votes"])


if __name__ == "__main__":
    unittest.main()
