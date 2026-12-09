"""Test dựng graph, nạp lại, cập nhật. Không cần database."""
import json
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import build
from src.graph.store import MemoryStore

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "fixtures"


def normal(graph):
    """So graph không phụ thuộc thứ tự và ontology_version (docs/contract.md mục 1.2)."""
    nodes = sorted(({**n, "aliases": sorted(n["aliases"]), "source_ids": sorted(n["source_ids"])}
                    for n in graph["nodes"]), key=lambda n: n["node_id"])
    rels = sorted(({**r, "provenance": sorted(r["provenance"], key=build.canonical)}
                   for r in graph["relationships"]), key=build.canonical)
    return nodes, rels


def load(*dirs):
    state = build.empty_state()
    for directory in dirs:
        batch, _ = build.read_batch(directory)
        state = build.apply_batch(state, batch)
    return state


class BuildGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(FIXTURES)

    def build(self, *dirs):
        return build.build_graph(load(*dirs), self.ontology)

    def test_first_batch_matches_expected_graph(self):
        graph, rejected, _ = self.build(FIXTURES)
        expected = json.loads((FIXTURES / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(normal(graph), normal(expected))
        self.assertEqual((len(graph["nodes"]), len(graph["relationships"])), (12, 13))

    def test_rejected_edges_match_fixture(self):
        _, rejected, _ = self.build(FIXTURES)
        expected = [json.loads(line) for line in (FIXTURES / "rejected_edges.jsonl").read_text("utf-8").splitlines()]
        key = lambda row: build.canonical(row["edge"])
        self.assertEqual(sorted(map(key, rejected)), sorted(map(key, expected)))
        self.assertEqual({r["reason"] for r in rejected},
                         {"cạnh tự nối chính mình", "mô tả của bản ghi bị cờ name_description_mismatch"})

    def test_update_batch_matches_expected_graph(self):
        graph, _, _ = self.build(FIXTURES, FIXTURES / "update")
        expected = json.loads((FIXTURES / "update" / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(normal(graph), normal(expected))

    def test_loading_same_batch_again_changes_nothing(self):
        once = self.build(FIXTURES, FIXTURES / "update")[0]
        twice = self.build(FIXTURES, FIXTURES, FIXTURES / "update", FIXTURES / "update")[0]
        self.assertEqual(normal(once), normal(twice))

    def test_later_batch_wins_for_nodes_sharing_source_ids(self):
        # Nạp lại lô gốc sau lô update đưa node fx-0001 về bản cũ (mục 2.10: node lô mới thay node cũ).
        graph = self.build(FIXTURES, FIXTURES / "update", FIXTURES)[0]
        node = next(n for n in graph["nodes"] if n["node_id"] == "fx-0001")
        self.assertEqual(node["source_ids"], ["fx-0001"])

    def test_no_external_node_for_rejected_only_mention(self):
        graph, _, _ = self.build(FIXTURES)
        names = {n["name"] for n in graph["nodes"]}
        self.assertNotIn("Công ty Mẫu B", names)

    def test_symmetric_relation_stored_once_with_sorted_ends(self):
        graph, _, _ = self.build(FIXTURES)
        spouse = [r for r in graph["relationships"] if r["relation_type"] == "spouse_of"]
        self.assertEqual(len(spouse), 1)
        self.assertLess(spouse[0]["source_id"], spouse[0]["target_id"])
        self.assertEqual(len(spouse[0]["provenance"]), 2)

    def test_conflicting_attribute_goes_to_conflicts(self):
        graph, _, _ = self.build(FIXTURES)
        rel = next(r for r in graph["relationships"]
                   if r["source_id"] == "fx-0001" and r["relation_type"] == "works_for"
                   and r["attributes"].get("start_date") is None)
        self.assertEqual(rel["attributes"]["role"], "Giám đốc")
        self.assertEqual(rel["attributes"]["conflicts"], {"role": ["Chủ tịch"]})

    def test_node_replaced_when_new_batch_shares_source_ids(self):
        state = load(FIXTURES, FIXTURES / "update")
        self.assertEqual(state["nodes"]["fx-0001"]["source_ids"], ["fx-0001", "fx-0003"])
        self.assertEqual(sum("fx-0001" in n["source_ids"] for n in state["nodes"].values()), 1)

    def test_edge_to_unknown_record_is_rejected(self):
        state = load(FIXTURES)
        edge = {"relation_type": "works_for", "source": {"record_id": "khong-co"},
                "target": {"mention_id": "m:9f432149db5f7afb", "name": "Công ty Mẫu A", "node_type": "Company"},
                "attributes": {"role": None, "start_date": None, "end_date": None},
                "provenance": {"record_id": "khong-co", "field": "canonical_name", "evidence": "x",
                               "method": "manual", "confidence": 1.0, "extracted_at": ""}}
        state["edges"][build.edge_key(edge)] = edge
        _, rejected, _ = build.build_graph(state, self.ontology)
        self.assertTrue(any("khong-co" in r["reason"] for r in rejected))


class MemoryStoreTest(unittest.TestCase):
    def test_state_and_graph_round_trip_through_file(self):
        import tempfile
        ontology = load_ontology(FIXTURES)
        state = load(FIXTURES)
        graph, _, _ = build.build_graph(state, ontology)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            store = MemoryStore(path)
            store.write_state(state)
            store.sync_graph(graph, ontology)
            again = MemoryStore(path)
            self.assertEqual(again.read_state(), state)
            self.assertEqual(normal(again.read_graph()), normal(graph))
            again.reset()
            self.assertIsNone(MemoryStore(path).read_graph())


if __name__ == "__main__":
    unittest.main()
