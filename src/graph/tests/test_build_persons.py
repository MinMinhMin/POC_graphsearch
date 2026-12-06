"""Dựng graph từ dữ liệu có người đã gom (TASK_SPLIT.md 2.10; docs/handoff/graph-query.md mục 4 và 7).

Sáu ca bàn giao yêu cầu: hai node người cùng bản ghi; hai bằng chứng cho một quan hệ đối xứng đổi chiều; cạnh tự nối sau khi gom;
lô chỉ có bản gom mới; membership/persons thiếu hoặc lệch; fixtures như cũ. Thêm: thuộc tính suy ra (derive.py) và cách đọc phẳng
(profile.view), và quan hệ có hướng nhưng hỏi cả hai chiều (semantic.is_symmetric).
"""
import json
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import build, derive, profile, query, semantic

ROOT = Path(__file__).resolve().parents[3]
ONTOLOGY = load_ontology(ROOT / "ontology")


def node(node_id, name, record):
    return {"node_id": node_id, "node_type": "Person", "name": name, "aliases": [],
            "attributes": {"record": {"canonical_name": name}}, "source_ids": [record]}


def id_row(node_id, record, role="subject"):
    return {"record_id": record, "node_id": node_id, "method": "rule", "confidence": 1.0, "reason": "test",
            "flags": [], "role": role}


def edge(relation, a, b, record, evidence="bằng chứng"):
    return {"relation_type": relation, "source": {"node_id": a}, "target": {"node_id": b}, "attributes": {},
            "provenance": {"record_id": record, "field": "description", "evidence": evidence, "method": "model",
                           "confidence": 0.9, "extracted_at": "2026-12-05T00:00:00+00:00"}}


def batch(nodes=(), id_map=(), edges=(), membership=(), persons=()):
    return {"nodes": list(nodes), "id_map": list(id_map), "mention_map": [], "edges": list(edges),
            "membership": list(membership), "persons": list(persons)}


def grouping(groups, names):
    """groups: person_id -> [node_id]; trả (membership, persons)."""
    membership = [{"node_id": n, "person_id": p, "status": "grouped", "score": 1.0} for p, ns in groups.items() for n in ns]
    persons = [{"person_id": p, "name": names[p], "aliases": [], "node_ids": sorted(ns),
                "source_ids": sorted({n.split("~")[0] for n in ns})} for p, ns in groups.items()]
    return membership, persons


def two_people():
    """Vượng ở r1~p1 và r2~p1; Hương ở r1~p2 và r2~p2. Cạnh spouse_of ở cả hai bản ghi, đầu cạnh ngược chiều nhau."""
    nodes = [node("r1~p1", "Vượng", "r1"), node("r1~p2", "Hương", "r1"),
             node("r2~p1", "Hương", "r2"), node("r2~p2", "Vượng", "r2")]
    id_map = [id_row("r1~p1", "r1"), id_row("r1~p2", "r1", "mentioned"),
              id_row("r2~p1", "r2"), id_row("r2~p2", "r2", "mentioned")]
    membership, persons = grouping({"r1~p1": ["r1~p1", "r2~p2"], "r1~p2": ["r1~p2", "r2~p1"]},
                                   {"r1~p1": "Vượng", "r1~p2": "Hương"})
    edges = [edge("spouse_of", "r1~p1", "r1~p2", "r1"), edge("spouse_of", "r2~p1", "r2~p2", "r2")]
    return batch(nodes, id_map, edges, membership, persons)


def build_from(*batches, derived=None):
    state = build.empty_state()
    for b in batches:
        state = build.apply_batch(state, b)
    if derived is not None:
        state = build.apply_batch(state, batch(), derived=derived)
    return build.build_graph(state, ONTOLOGY)


class PersonGroupingTest(unittest.TestCase):
    def test_two_person_nodes_of_one_record_both_survive(self):
        state = build.apply_batch(build.empty_state(), two_people())
        self.assertEqual({"r1~p1", "r1~p2", "r2~p1", "r2~p2"}, set(state["nodes"]))
        self.assertEqual(4, len(state["id_map"]))  # khóa (record_id, node_id): hai dòng của r1 không đè nhau

    def test_one_relationship_two_evidences_after_grouping(self):
        graph, rejected, _ = build_from(two_people())
        self.assertEqual([], rejected)
        self.assertEqual(["r1~p1", "r1~p2"], sorted(n["node_id"] for n in graph["nodes"]))  # thành viên không xuất riêng
        [rel] = graph["relationships"]
        self.assertEqual(("spouse_of", "r1~p1", "r1~p2"), (rel["relation_type"], rel["source_id"], rel["target_id"]))
        self.assertEqual(2, len(rel["provenance"]))
        vuong = next(n for n in graph["nodes"] if n["node_id"] == "r1~p1")
        self.assertEqual({"r1~p1", "r2~p2"}, set(vuong["attributes"]["members"]))
        self.assertFalse(any(n["external"] for n in graph["nodes"]))

    def test_edge_between_two_nodes_of_the_same_person_is_rejected(self):
        b = two_people()
        b["edges"].append(edge("friend_of", "r1~p1", "r2~p2", "r1"))
        graph, rejected, _ = build_from(b)
        self.assertEqual(1, len(rejected))
        self.assertIn("cùng một người", rejected[0]["reason"])
        self.assertEqual(1, len(graph["relationships"]))

    def test_batch_with_only_new_grouping_regroups_without_reloading_edges(self):
        split = {"r1~p1": ["r1~p1"], "r2~p2": ["r2~p2"], "r1~p2": ["r1~p2", "r2~p1"]}
        membership, persons = grouping(split, {"r1~p1": "Vượng", "r2~p2": "Vượng", "r1~p2": "Hương"})
        graph, rejected, _ = build_from(two_people(), batch(membership=membership, persons=persons))
        self.assertEqual([], rejected)
        self.assertEqual(3, len(graph["nodes"]))
        self.assertEqual(2, len(graph["relationships"]))  # hai Vượng chưa gộp: mỗi người một quan hệ

    def test_missing_or_mismatched_grouping_files_refuse_to_load(self):
        b = two_people()
        with self.assertRaises(ValueError):
            build.apply_batch(build.empty_state(), {**b, "persons": []})
        b["persons"][0]["node_ids"] = ["r1~p1"]  # persons nói Vượng chỉ có một node, membership nói hai
        with self.assertRaises(ValueError):
            build_from(b)

    def test_fixtures_build_as_before(self):
        fixtures = ROOT / "fixtures"
        state = build.apply_batch(build.empty_state(), build.read_batch(fixtures)[0])
        graph, _, _ = build.build(state, fixtures)
        expected = json.loads((fixtures / "graph.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(n["node_id"] for n in expected["nodes"]), [n["node_id"] for n in graph["nodes"]])
        self.assertEqual(len(expected["relationships"]), len(graph["relationships"]))


class DerivedAttributesTest(unittest.TestCase):
    def test_derived_from_subject_records_only_and_read_flat(self):
        state = build.apply_batch(build.empty_state(), two_people())
        records = [{"id": "r1", "canonical_name": "Vượng", "description": "Vượng (sinh năm 1968) là nam doanh nhân."},
                   {"id": "r2", "canonical_name": "Hương", "description": "Hương (sinh năm 1969) là nữ doanh nhân."}]
        derived = derive.derive_all(state, records)
        # Vượng là chủ thể của r1 (r1~p1), Hương là chủ thể của r2 (r2~p1): mỗi người chỉ lấy mô tả của bản ghi về chính mình
        self.assertEqual(1968, derived["r1~p1"]["birth_year"])
        self.assertEqual(1969, derived["r1~p2"]["birth_year"])
        graph, _, _ = build_from(two_people(), derived=derived)
        huong = next(n for n in graph["nodes"] if n["node_id"] == "r1~p2")
        self.assertIn("members", huong["attributes"])
        self.assertEqual(1969, profile.view(huong["attributes"])["birth_year"])
        self.assertNotIn("members", profile.view(huong["attributes"]))

    def test_old_style_attributes_are_read_unchanged(self):
        attributes = {"gender": "nữ", "birth_year": 1990}
        self.assertIs(attributes, profile.view(attributes))

    def test_profile_column_only_for_contract_nodes(self):
        # thuộc tính rỗng của node dạng cũ không sinh profile_json "{}" che mất attributes_json (coalesce đọc profile_json trước)
        from src.graph import store
        plain = {"node_id": "a", "node_type": "Person", "name": "A", "aliases": [], "source_ids": [], "external": False,
                 "attributes": {}}
        self.assertNotIn("profile_json", store.node_props(plain))
        grouped = {**plain, "attributes": {"members": {"a": {}}, "derived": {"gender": "nữ"}}}
        self.assertEqual('{"gender":"nữ"}', store.node_props(grouped)["profile_json"].replace(" ", ""))


class AskBothDirectionsTest(unittest.TestCase):
    def test_directed_relative_of_is_asked_in_both_directions(self):
        self.assertFalse(ONTOLOGY.relations["relative_of"]["symmetric"])  # ontology chung: có hướng
        self.assertTrue(semantic.is_symmetric("relative_of", ONTOLOGY))
        self.assertTrue(semantic.is_symmetric("confronts", ONTOLOGY))
        self.assertFalse(semantic.is_symmetric("parent_of", ONTOLOGY))
        self.assertIn("-[:`relative_of`]-(", query.chain_pattern(["relative_of"], ONTOLOGY))
        self.assertIn("<-[:`parent_of`]-", query.chain_pattern(["^parent_of"], ONTOLOGY))

    def test_bench_oracle_reads_questions_the_same_way(self):
        import sys
        sys.path.insert(0, str(ROOT / "eval/graph/bench/realb"))
        from rawgraph import ASK_BOTH_DIRECTIONS
        self.assertEqual(semantic.BOTH_DIRECTIONS, ASK_BOTH_DIRECTIONS)


class GroundedOntologyTest(unittest.TestCase):
    def test_only_relations_and_types_present_in_the_graph(self):
        relations = {name: (1 if name in ("parent_of", "spouse_of") else 0) for name in ONTOLOGY.relations}
        types = {name: (5 if name in ("Person", "Other") else 0) for name in ONTOLOGY.node_types}
        grounded = semantic.grounded(ONTOLOGY, relations, types)
        self.assertEqual({"parent_of", "spouse_of"}, set(grounded.relations))
        self.assertEqual({"Person", "Other"}, set(grounded.node_types))
        self.assertNotIn("works_for", grounded.relations)  # có trong ontology chung, 0 cạnh trong dữ liệu thật

    def test_no_counts_or_nothing_to_drop_keeps_the_ontology(self):
        self.assertIs(ONTOLOGY, semantic.grounded(ONTOLOGY, None))
        self.assertIs(ONTOLOGY, semantic.grounded(ONTOLOGY, {name: 0 for name in ONTOLOGY.relations}))
        everything = semantic.grounded(ONTOLOGY, {n: 1 for n in ONTOLOGY.relations}, {n: 1 for n in ONTOLOGY.node_types})
        self.assertIs(ONTOLOGY, everything)


if __name__ == "__main__":
    unittest.main()
