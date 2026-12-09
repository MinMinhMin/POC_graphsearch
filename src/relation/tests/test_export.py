"""graph.json dựng thẳng từ các file của thư mục kết quả (docs/contract.md 2.7, 2.10), không cần graph database."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import jsonschema

from src.relation import export
from src.relation.__main__ import main

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def comparable(graph):
    """Bỏ ontology_version và thứ tự, đúng cách docs/contract.md so hai graph."""
    text = lambda value: json.dumps(value, sort_keys=True, ensure_ascii=False)
    relationships = [{**r, "provenance": sorted(r["provenance"], key=text)} for r in graph["relationships"]]
    return sorted(graph["nodes"], key=lambda n: n["node_id"]), sorted(relationships, key=text)


class Fixtures(unittest.TestCase):
    def test_the_fixtures_build_their_expected_graph(self):
        graph, rejected = export.build(FIXTURES, FIXTURES)
        expected = json.loads((FIXTURES / "graph.json").read_text("utf-8"))
        self.assertEqual(comparable(graph), comparable(expected))
        lines = (FIXTURES / "rejected_edges.jsonl").read_text("utf-8").splitlines()
        self.assertEqual(len(rejected), len([line for line in lines if line.strip()]))


def node(node_id, kind, name, record):
    return {"node_id": node_id, "node_type": kind, "name": name, "aliases": [], "attributes": {"n": node_id},
            "source_ids": [record]}


def edge(source, target, record, kind="knows"):
    return {"relation_type": kind, "source": {"node_id": source}, "target": {"node_id": target}, "attributes": {},
            "provenance": {"record_id": record, "field": "description", "evidence": f"câu của {record}",
                           "method": "model", "confidence": 0.9, "extracted_at": "2026-12-09T00:00:00+00:00"}}


class Grouped(unittest.TestCase):
    NODES = [node("r1~p1", "Person", "Quốc Khánh", "r1"), node("r1~p2", "Person", "Mai", "r1"),
             node("r2~p1", "Person", "Trần Quốc Khánh", "r2"), node("r2~p2", "Person", "Mai", "r2")]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        for name, text in (("node_types.yaml", "- {name: Person}\n"), ("mention_types.yaml", "[]\n"),
                           ("relation_types.yaml", "- {name: knows, symmetric: true, source: {types: [Person]}, "
                                                   "target: {types: [Person]}, attributes: []}\n")):
            (self.out / name).write_text(text, "utf-8")
        self.write("nodes", self.NODES)
        self.write("id_map", [{"record_id": n["source_ids"][0], "node_id": n["node_id"], "flags": [],
                               "role": "mentioned"} for n in self.NODES])

    def write(self, name, rows):
        (self.out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                "utf-8")

    def group(self, groups):
        self.write("persons", [{"person_id": key, "name": key, "aliases": [], "node_ids": members,
                                "source_ids": sorted({m.split("~")[0] for m in members})}
                               for key, members in groups.items()])
        self.write("membership", [{"node_id": member, "person_id": key, "status": "grouped", "score": 1.0}
                                  for key, members in groups.items() for member in members])

    def test_each_group_is_one_node_and_its_edges_join_the_groups(self):
        self.group({"r1~p1": ["r1~p1", "r2~p1"], "r1~p2": ["r1~p2", "r2~p2"]})
        self.write("edges", [edge("r1~p1", "r1~p2", "r1"), edge("r2~p2", "r2~p1", "r2")])
        graph, rejected = export.build(self.out, self.out)
        self.assertEqual([n["node_id"] for n in graph["nodes"]], ["r1~p1", "r1~p2"])
        self.assertEqual(sorted(graph["nodes"][0]["attributes"]["members"]), ["r1~p1", "r2~p1"])
        self.assertEqual(len(graph["relationships"]), 1)
        found = graph["relationships"][0]
        self.assertEqual((found["source_id"], found["target_id"], len(found["provenance"])), ("r1~p1", "r1~p2", 2))
        self.assertEqual(rejected, [])

    def test_an_edge_inside_one_group_is_rejected_with_the_reason(self):
        self.group({"r1~p1": ["r1~p1", "r1~p2"]})
        self.write("edges", [edge("r1~p1", "r1~p2", "r1")])
        graph, rejected = export.build(self.out, self.out)
        self.assertEqual(graph["relationships"], [])
        self.assertIn("cùng một người", rejected[0]["reason"])

    def test_a_grouping_of_other_nodes_stops_the_export(self):
        self.group({"cu~p1": ["cu~p1"]})
        with self.assertRaisesRegex(export.ExportError, "gom lại"):
            export.build(self.out, self.out)

    def test_a_folder_without_nodes_says_so(self):
        (self.out / "nodes.jsonl").unlink()
        with self.assertRaisesRegex(export.ExportError, "Tách node"):
            export.build(self.out, self.out)

    def test_the_command_writes_a_graph_in_the_agreed_format(self):
        self.group({"r1~p1": ["r1~p1", "r2~p1"]})
        self.write("edges", [edge("r1~p1", "r1~p2", "r1")])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["export", "--out", str(self.out), "--ontology", str(self.out)]), 0)
        graph = json.loads((self.out / "graph.json").read_text("utf-8"))
        jsonschema.validate(graph, json.loads((FIXTURES.parent / "contract" / "schemas" / "graph.schema.json")
                                              .read_text("utf-8")))
        self.assertEqual((len(graph["nodes"]), len(graph["relationships"])), (3, 1))
        self.assertTrue((self.out / "rejected_edges.jsonl").is_file())


if __name__ == "__main__":
    unittest.main()
