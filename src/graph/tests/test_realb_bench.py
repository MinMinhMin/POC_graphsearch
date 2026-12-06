"""Test bộ sinh câu hỏi của realb (eval/graph/bench/realb): hàm duyệt đáp án đọc thẳng file jsonl và các quy tắc chọn người.

Dựng một dataset nhỏ trong thư mục tạm nên không cần data/ (gitignore) hay Neo4j."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "eval/graph/bench/realb"))

import make_kin  # noqa: E402
from rawgraph import RawGraph  # noqa: E402


def write(directory, name, rows):
    (directory / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def end(mention, name):
    return {"mention_id": mention, "name": name, "node_type": "Person"}


def edge(relation, source, target, confidence):
    return {"relation_type": relation, "source": source, "target": target, "attributes": {},
            "provenance": {"confidence": confidence}}


class RawGraphTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        node = lambda i, name, sex=None, aliases=(): {"node_id": i, "name": name, "aliases": list(aliases),
                                                      "attributes": {"gender": sex} if sex else {}}
        write(d, "nodes.jsonl", [node("a", "Lê Lợi", "nam"), node("b", "Lê Tư Tề", "nam"), node("c", "Lê Ngọc Hân", "nữ"),
                                 node("d", "Lê Bí Ẩn"), node("e", "Bà Lê Chân", "nữ"), node("f", "Lê Chân", "nữ")])
        write(d, "mention_map.jsonl", [{"mention_id": f"m:{i}", "target_id": i} for i in "abcdef"])
        (d / "relation_types.yaml").write_text(
            "- {name: parent_of, symmetric: false}\n- {name: spouse_of, symmetric: true}\n", encoding="utf-8")
        m = lambda i, n: end(f"m:{i}", n)
        write(d, "edges.jsonl", [
            edge("parent_of", m("a", "Lê Lợi"), m("b", "Lê Tư Tề"), 0.9),
            edge("parent_of", m("a", "Lê Lợi"), m("c", "Lê Ngọc Hân"), 0.4),
            edge("parent_of", m("a", "Lê Lợi"), m("c", "Lê Ngọc Hân"), 0.8),   # cạnh trùng: lấy độ tin cậy lớn nhất
            edge("parent_of", m("a", "Lê Lợi"), m("d", "Lê Bí Ẩn"), 0.9),
            edge("spouse_of", m("c", "Lê Ngọc Hân"), m("a", "Lê Lợi"), 0.7),   # đối xứng: viết ngược chiều vẫn tìm được từ a
            edge("parent_of", m("a", "Lê Lợi"), m("a", "Lê Lợi"), 0.9),        # tự nối: bỏ
        ])
        cls.g = RawGraph(d)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_edges_merge_to_the_highest_confidence_and_self_loops_are_dropped(self):
        self.assertEqual(self.g.edges["parent_of", "a", "c"], 0.8)
        self.assertNotIn(("parent_of", "a", "a"), self.g.edges)

    def test_gender_filter_excludes_unknown(self):
        self.assertEqual(self.g.answer("a", ["parent_of"], [(0, "nam")]), {"b"})   # d chưa rõ giới tính: không tính
        self.assertEqual(self.g.answer("a", ["parent_of"], [(0, "nữ")]), {"c"})
        self.assertEqual(self.g.answer("a", ["parent_of"]), {"b", "c", "d"})

    def test_threshold_applies_to_every_edge(self):
        self.assertEqual(self.g.answer("a", ["parent_of"], min_confidence=0.85), {"b", "d"})
        self.assertEqual(self.g.answer("a", ["parent_of"], min_confidence=0.95), set())

    def test_reverse_and_symmetric_steps(self):
        self.assertEqual(self.g.answer("b", ["^parent_of"]), {"a"})
        self.assertEqual(self.g.answer("a", ["spouse_of"]), {"c"})
        self.assertEqual(self.g.answer("c", ["spouse_of"]), {"a"})

    def test_a_path_does_not_walk_back_over_the_same_edge(self):
        # b -> cha a -> con của a: gồm b? không (loại node xuất phát) và không đi lại cạnh đã dùng
        self.assertEqual(self.g.answer("b", ["^parent_of", "parent_of"]), {"c", "d"})


class MakerRulesTest(unittest.TestCase):
    def test_without_marks_is_a_typed_question(self):
        self.assertEqual(make_kin.without_marks("Con trai của Đặng Văn Ngữ là ai?"), "con trai cua dang van ngu la ai")

    def test_honorifics_make_names_non_unique(self):
        self.assertEqual(make_kin.strip_titles("ba le chan"), "le chan")
        self.assertEqual(make_kin.strip_titles("anh to"), "anh to")      # "anh" không phải chức danh: không bỏ
        self.assertEqual(make_kin.strip_titles("ba chan"), "ba chan")    # còn dưới hai từ thì giữ

    def test_clean_drops_the_parenthetical(self):
        self.assertEqual(make_kin.clean("Lê Hồng Hạnh (luật)"), "Lê Hồng Hạnh")

    def test_frames_use_only_relations_the_vocabulary_knows(self):
        from contract.validate import load_ontology
        ontology = load_ontology(ROOT / "eval/graph/realb")
        for code, chain, node_filters, *_ in make_kin.FRAMES:
            for step in chain:
                self.assertIn(step.lstrip("^"), ontology.relations, code)
            for step, value in node_filters:
                self.assertLess(step, len(chain), code)
                self.assertIn(value, ("nam", "nữ"), code)


class FreshBenchTest(unittest.TestCase):
    """Kiểm tính sạch, tính độc lập đáp án và chống rò rỉ của tập fresh (eval/graph/bench/realb/fresh_questions.yaml)."""

    FRESH = ROOT / "eval/graph/bench/realb/fresh_questions.yaml"
    OLD = ROOT / "eval/graph/bench/realb/questions.yaml"
    REALB = ROOT / "eval/graph/realb"

    def test_fresh_file_exists_and_has_zero_leakage_with_dev_test_and_vir2_bank(self):
        import yaml
        from src.graph import vir2

        self.assertTrue(self.FRESH.exists(), "thiếu fresh_questions.yaml")
        fresh = yaml.safe_load(self.FRESH.read_text(encoding="utf-8")) or []
        old = yaml.safe_load(self.OLD.read_text(encoding="utf-8")) or []
        self.assertGreaterEqual(len(fresh), 50)
        self.assertTrue(all(q["split"] == "fresh" and q["dataset"] == "realb" for q in fresh))

        # 0% trùng node xuất phát với dev/test cũ
        old_starts = {nid for q in old for nid in (q.get("start") or [])}
        fresh_starts = {nid for q in fresh for nid in (q.get("start") or [])}
        self.assertTrue(fresh_starts.isdisjoint(old_starts),
                        f"tập fresh bị trùng thực thể với dev/test: {fresh_starts & old_starts}")

        # 0% trùng mã nhóm hay câu hỏi với dev/test cũ và kho ví dụ vir2.DEFAULT_BANK
        old_groups = {q["group"] for q in old}
        fresh_groups = {q["group"] for q in fresh}
        bank_groups = {ex.semantic_group_id for ex in vir2.DEFAULT_BANK}
        self.assertTrue(fresh_groups.isdisjoint(old_groups))
        self.assertTrue(fresh_groups.isdisjoint(bank_groups))

        bank_texts = {vir2._fold(ex.question) for ex in vir2.DEFAULT_BANK}
        old_texts = {vir2._fold(q["question"]) for q in old}
        for q in fresh:
            folded = vir2._fold(q["question"])
            self.assertNotIn(folded, bank_texts, q["id"])
            self.assertNotIn(folded, old_texts, q["id"])

        # Đủ tất cả các loại câu hỏi quan trọng kể cả empty (chỗ test cũ bị thiếu)
        kinds = {q["kind"] for q in fresh}
        self.assertEqual(kinds, {"answer", "empty", "ambiguous", "attribute", "overview", "out_of_scope"})

    def test_fresh_answers_match_query_traverse_and_names_resolve_cleanly(self):
        if not (self.REALB / "nodes.jsonl").exists():
            self.skipTest("chưa có eval/graph/realb/nodes.jsonl (cần data/ và make_realb.py)")
        import yaml
        from contract.validate import load_ontology
        from src.graph import build, query, resolve

        fresh = yaml.safe_load(self.FRESH.read_text(encoding="utf-8")) or []
        ontology = load_ontology(self.REALB)
        batch, _ = build.read_batch(self.REALB)
        graph, _, _ = build.build_graph(build.apply_batch(build.empty_state(), batch), ontology)
        adj = query.adjacency(graph)
        index = resolve.NameIndex(graph)

        for q in fresh:
            with self.subTest(q["id"]):
                if q["kind"] in ("answer", "empty"):
                    rows = query.traverse(
                        graph, q["chain"], {query.NODE_ID_PARAM: q["start"][0]}, ontology, adj,
                        node_filters=q.get("node_filters"), min_confidence=make_kin.THRESHOLD)
                    self.assertEqual(sorted(r["node_id"] for r in rows), sorted(q["expected"]))
                if q["kind"] in ("answer", "empty", "attribute", "overview"):
                    # Tên không mơ hồ khi tra trên cả có dấu lẫn bỏ dấu
                    name = q["start_names"][0]
                    for form in (name, make_kin.without_marks(name)):
                        status, cands = resolve.resolve(index, form)
                        self.assertEqual(status, "one", f"{q['id']} form={form!r} -> {len(cands)} ứng viên")
                        self.assertEqual(cands[0]["node_id"], q["start"][0])
                elif q["kind"] == "ambiguous":
                    # Trùng tên thật: phải trả nhiều ứng viên khớp đúng tập start
                    name = q["question"].split("của ", 1)[-1].split("cua ", 1)[-1].rsplit(" là", 1)[0].rsplit(" la", 1)[0]
                    cands = resolve.candidates_all(index, name)
                    self.assertEqual({c["node_id"] for c in cands}, set(q["start"]))


if __name__ == "__main__":
    unittest.main()
