"""Test với Neo4j thật. Bỏ qua trừ khi đặt NEO4J_TEST=1 (test xóa sạch database đang kết nối).

  docker compose up -d neo4j
  NEO4J_TEST=1 python3 -m unittest src.graph.tests.test_neo4j
"""
import json
import os
import unittest
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import build, query
from src.graph.store import Neo4jStore
from src.graph.tests.test_build import normal

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures"


@unittest.skipUnless(os.environ.get("NEO4J_TEST") == "1", "đặt NEO4J_TEST=1 để chạy với Neo4j thật")
class Neo4jTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Neo4jStore()
        cls.ontology = load_ontology(FIXTURES)
        cls.version = build.ontology_version(FIXTURES)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()

    def load(self, directory):
        batch, _ = build.read_batch(directory)
        state = build.apply_batch(self.store.read_state(), batch)
        graph, _, _ = build.build_graph(state, self.ontology, self.version)
        self.store.write_state(state)
        self.store.sync_graph(graph, self.ontology)

    def count(self):
        graph = self.store.read_graph()
        return len(graph["nodes"]), len(graph["relationships"])

    def test_load_reload_update_export_and_queries(self):
        self.store.reset()
        self.load(FIXTURES)
        self.assertEqual(self.count(), (12, 13))
        expected = json.loads((FIXTURES / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(normal(self.store.read_graph()), normal(expected))

        self.load(FIXTURES)  # nạp lại cùng lô: không sinh trùng
        self.assertEqual(self.count(), (12, 13))

        self.load(FIXTURES / "update")
        self.assertEqual(self.count(), (13, 14))
        expected = json.loads((FIXTURES / "update" / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(normal(self.store.read_graph()), normal(expected))

        graph = self.store.read_graph()
        scenarios = yaml.safe_load((ROOT / "queries" / "scenarios.yaml").read_text(encoding="utf-8"))
        for s in (s for s in scenarios if s["status"] == "supported"):
            result = query.run_scenario(self.store, s, graph, self.ontology, repeats=1)
            self.assertIsNotNone(result["actual"], s["id"])
            self.assertEqual(result["oracle"], result["actual"], s["id"])
            self.assertTrue(result["passed"], s["id"])

    def test_second_load_writes_only_what_is_new_or_changed(self):
        self.store.reset()
        self.load(FIXTURES)
        first = self.store.last_sync
        self.assertEqual((12, 13), (first["nodes_written"], first["relationships_written"]))

        self.load(FIXTURES)  # không có gì mới: ghi 0
        again = self.store.last_sync
        self.assertEqual((0, 0, 0, 0), (again["nodes_written"], again["relationships_written"],
                                        again["nodes_removed"], again["relationships_removed"]))
        self.assertEqual((12, 13), (again["nodes"], again["relationships"]))

        self.load(FIXTURES / "update")  # lô cập nhật: một node và một quan hệ mới, phần còn lại không bị ghi lại
        update = self.store.last_sync
        self.assertLess(update["nodes_written"], 12)
        self.assertEqual((13, 14), (update["nodes"], update["relationships"]))
        self.assertEqual(self.count(), (13, 14))
        expected = json.loads((FIXTURES / "update" / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(normal(self.store.read_graph()), normal(expected))

    def test_database_loaded_by_an_older_version_is_rewritten_once(self):
        self.store.reset()
        self.load(FIXTURES)
        self.store.query("MATCH (n:Entity) REMOVE n.sync_hash")
        self.store.query("MATCH (:Entity)-[r]->(:Entity) REMOVE r.sync_hash")
        self.load(FIXTURES)
        self.assertEqual((12, 13), (self.store.last_sync["nodes_written"], self.store.last_sync["relationships_written"]))
        self.load(FIXTURES)
        self.assertEqual(0, self.store.last_sync["nodes_written"])

    def test_external_nodes_get_external_label(self):
        self.store.reset()
        self.load(FIXTURES)
        external = self.store.query("MATCH (n:Entity:External) RETURN count(n) AS c")[0]["c"]
        company = self.store.query("MATCH (n:Entity:Company) RETURN count(n) AS c")[0]["c"]
        self.assertEqual(external, 8)  # 12 node, 4 node có bản ghi
        self.assertEqual(company, 4)


if __name__ == "__main__":
    unittest.main()
