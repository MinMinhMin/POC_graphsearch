"""build.connected_only: nạp chỉ node có quan hệ (load_real_data.py mặc định bỏ node đơn độc)."""
import unittest

from src.graph import build


class ConnectedOnlyTest(unittest.TestCase):
    def test_drops_isolated_nodes_and_counts_them_by_type(self):
        graph = {"ontology_version": "v", "nodes": [
            {"node_id": "a", "node_type": "Person"}, {"node_id": "b", "node_type": "Organization"},
            {"node_id": "c", "node_type": "Person"}, {"node_id": "d", "node_type": "Location"}],
            "relationships": [{"relation_type": "works_for", "source_id": "a", "target_id": "b"}]}
        out = build.connected_only(graph)
        self.assertEqual([n["node_id"] for n in out["nodes"]], ["a", "b"])
        self.assertEqual(out["isolated"], {"Person": 1, "Location": 1})
        self.assertEqual(out["relationships"], graph["relationships"])
        self.assertEqual(len(graph["nodes"]), 4)  # không sửa graph gốc


if __name__ == "__main__":
    unittest.main()
