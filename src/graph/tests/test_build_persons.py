"""Dựng graph từ dữ liệu có người đã gom (docs/contract.md mục 2.10; docs/handoff/graph-query.md mục 4 và 7).

Sáu ca bàn giao yêu cầu: hai node người cùng bản ghi; hai bằng chứng cho một quan hệ đối xứng đổi chiều; cạnh tự nối sau khi gom;
lô chỉ có bản gom mới; membership/persons thiếu hoặc lệch; fixtures như cũ. Thêm: thuộc tính suy ra (derive.py) và cách đọc phẳng
(profile.view), và quan hệ có hướng nhưng hỏi cả hai chiều (semantic.is_symmetric).
"""
import json
import tempfile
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


def typed(node_id, node_type, name):
    return {"node_id": node_id, "node_type": node_type, "name": name, "aliases": [],
            "attributes": {"record": {"canonical_name": name}}, "source_ids": [node_id.split("~")[0]]}


def with_places():
    """Hai người đã gom (two_people), một tổ chức (không gộp) và một địa điểm nhắc ở hai bản ghi (gộp)."""
    b = two_people()
    b["nodes"] += [typed("r1~o1", "Organization", "Vin"), typed("r1~l1", "Location", "Hà Nội"),
                   typed("r2~l1", "Location", "Hà Nội")]
    b["id_map"] += [id_row(i, i.split("~")[0], "mentioned") for i in ("r1~o1", "r1~l1", "r2~l1")]
    b["edges"] += [edge("works_for", "r2~p2", "r1~o1", "r2"), edge("born_in", "r1~p1", "r2~l1", "r2"),
                   edge("located_in", "r1~o1", "r1~l1", "r1"), edge("located_in", "r1~l1", "r2~l1", "r1")]
    b["organizations"] = [{"organization_id": "r1~o1", "name": "Vin", "aliases": [], "node_ids": ["r1~o1"], "source_ids": ["r1"]}]
    b["membership_organization"] = [{"node_id": "r1~o1", "organization_id": "r1~o1", "status": "single", "score": None}]
    b["locations"] = [{"location_id": "r1~l1", "name": "Hà Nội", "aliases": [], "node_ids": ["r1~l1", "r2~l1"],
                       "source_ids": ["r1", "r2"]}]
    b["membership_location"] = [{"node_id": n, "location_id": "r1~l1", "status": "grouped", "score": 0.9}
                                for n in ("r1~l1", "r2~l1")]
    return b


class OrganizationAndLocationGroupingTest(unittest.TestCase):
    def test_edges_move_to_the_group_of_their_endpoint_type(self):
        graph, rejected, _ = build_from(with_places())
        by_id = {n["node_id"]: n["node_type"] for n in graph["nodes"]}
        self.assertEqual({"r1~p1": "Person", "r1~p2": "Person", "r1~o1": "Organization", "r1~l1": "Location"}, by_id)
        got = {(r["relation_type"], r["source_id"], r["target_id"]) for r in graph["relationships"]}
        self.assertEqual({("spouse_of", "r1~p1", "r1~p2"), ("works_for", "r1~p1", "r1~o1"), ("born_in", "r1~p1", "r1~l1"),
                          ("located_in", "r1~o1", "r1~l1")}, got)
        self.assertFalse(any(n["external"] for n in graph["nodes"]))
        [loop] = rejected  # hai lần nhắc cùng một địa điểm: cạnh giữa chúng thành tự nối
        self.assertEqual("source và target là cùng một địa điểm sau khi gom (locations.jsonl)", loop["reason"])

    def test_type_without_grouping_files_keeps_every_node(self):
        b = with_places()
        b["locations"], b["membership_location"] = [], []
        graph, rejected, _ = build_from(b)
        self.assertEqual(2, sum(n["node_type"] == "Location" for n in graph["nodes"]))
        self.assertEqual([], rejected)

    def test_half_a_pair_of_grouping_files_is_refused(self):
        b = with_places()
        b["membership_organization"] = []
        with self.assertRaises(ValueError) as caught:
            build.apply_batch(build.empty_state(), b)
        self.assertIn("organizations.jsonl", str(caught.exception))


class IncrementalLoadTest(unittest.TestCase):
    """Nạp tiếp dữ liệu mới lên dữ liệu đã nạp (không reset)."""

    def test_diff_counts_new_changed_and_unchanged_rows(self):
        state = build.apply_batch(build.empty_state(), two_people())
        same = build.diff_batch(state, two_people())
        self.assertEqual({"new": 0, "changed": 0, "unchanged": 4}, same["nodes"])
        self.assertEqual({"new": 0, "changed": 0, "unchanged": 2}, same["edges"])

        later = two_people()
        later["nodes"].append(node("r3~p1", "Lan", "r3"))
        later["edges"][0]["provenance"]["evidence"] = "bằng chứng khác"
        later["edges"].append(edge("friend_of", "r1~p1", "r1~p2", "r1"))
        diff = build.diff_batch(state, later)
        self.assertEqual({"new": 1, "changed": 0, "unchanged": 4}, diff["nodes"])
        # khóa cạnh là mã băm cả dòng: cạnh nội dung khác là cạnh MỚI (cạnh cũ vẫn ở lại), không phải "đổi"
        self.assertEqual({"new": 2, "changed": 0, "unchanged": 1}, diff["edges"])
        self.assertEqual(4, len(state["nodes"]))  # diff_batch không sửa state

    def test_batch_with_only_new_rows_keeps_what_was_loaded(self):
        state = build.apply_batch(build.empty_state(), two_people())
        extra = batch([node("r3~p1", "Lan", "r3")], [id_row("r3~p1", "r3")])
        state = build.apply_batch(state, extra)
        self.assertEqual({"r1~p1", "r1~p2", "r2~p1", "r2~p2", "r3~p1"}, set(state["nodes"]))
        self.assertEqual(2, len(state["edges"]))

    def test_derived_attributes_survive_a_records_file_that_only_has_new_records(self):
        from src.graph import cli, store
        records = [{"id": "r1", "canonical_name": "Vượng", "description": "Vượng (sinh năm 1968) là nam doanh nhân."},
                   {"id": "r2", "canonical_name": "Hương", "description": "Hương (sinh năm 1969) là nữ doanh nhân."}]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)

            def write(name, rows):
                (tmp / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

            b = two_people()
            for kind in ("nodes", "id_map", "edges", "membership", "persons"):
                write(f"{kind}.jsonl", b[kind])
            write("records.jsonl", records)
            memory = store.MemoryStore()
            cli.load_dir(memory, tmp, ROOT / "ontology", records=tmp / "records.jsonl")
            self.assertEqual(1968, memory.ledger["derived"]["r1~p1"]["birth_year"])

            write("later.jsonl", [{"id": "r9", "canonical_name": "Khác", "description": "Khác là một người."}])
            graph, _, _ = cli.load_dir(memory, tmp, ROOT / "ontology", records=tmp / "later.jsonl")  # lô sau: file bản ghi chỉ có r9
            self.assertEqual(1968, memory.ledger["derived"]["r1~p1"]["birth_year"])
            vuong = next(n for n in graph["nodes"] if n["node_id"] == "r1~p1")
            self.assertEqual(1968, profile.view(vuong["attributes"])["birth_year"])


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
