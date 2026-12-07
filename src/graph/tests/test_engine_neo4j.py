"""Hỏi đáp trên Neo4j thật với bộ silver. Bỏ qua trừ khi đặt NEO4J_TEST=1 (test xóa sạch database đang kết nối).

  NEO4J_TEST=1 python3 -m unittest src.graph.tests.test_engine_neo4j
"""
import os
import unittest
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import engine, latency, query, resolve
from src.graph.cli import load_dir

ROOT = Path(__file__).resolve().parents[3]
SILVER = ROOT / "eval" / "graph" / "silver"
MOCKB = ROOT / "eval" / "graph" / "mockb"


@unittest.skipUnless(os.environ.get("NEO4J_TEST") == "1", "đặt NEO4J_TEST=1 để chạy với Neo4j thật")
class EngineNeo4jTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from src.graph.store import Neo4jStore
        cls.store = Neo4jStore()
        cls.ontology = load_ontology(SILVER)
        load_dir(cls.store, SILVER, SILVER, reset=True)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()

    def ask(self, question, **kwargs):
        return engine.answer(question, self.store, self.ontology, mode="rules", **kwargs)

    def test_silver_scenarios_from_question_text(self):
        """Câu hỏi -> chuỗi -> Cypher trên Neo4j: khớp expected và khớp bản đối chiếu Python."""
        graph = self.store.read_graph()
        scenarios = yaml.safe_load((SILVER / "scenarios.yaml").read_text(encoding="utf-8"))
        for s in (s for s in scenarios if s["status"] == "supported"):
            with self.subTest(s["id"]):
                out = self.ask(s["question"])
                self.assertEqual(out["status"], "answered", out["error"])
                self.assertEqual(out["plan"]["chain"], s["relation_chain"])
                rows = out["result"]["rows"]
                self.assertTrue(query.matches_expected(s["expected"], rows))
                oracle = query.traverse(graph, s["relation_chain"], {"node_id": out["start"]["node_id"]},
                                        self.ontology)
                self.assertEqual(sorted(r["node_id"] for r in rows), sorted(r["node_id"] for r in oracle))
                # Đồ thị vẽ ra chứa node xuất phát và mọi kết quả.
                drawn = {n["node_id"] for n in out["result"]["graph"]["nodes"]}
                self.assertLessEqual({out["start"]["node_id"], *(r["node_id"] for r in rows)}, drawn)

    def test_ambiguous_name_asks_to_choose_then_runs_with_node_id(self):
        out = self.ask("Nguyễn Thanh Thủy học ở đâu?")
        self.assertEqual(out["status"], "choose")
        self.assertEqual(len(out["candidates"]), 2)
        chosen = next(c for c in out["candidates"] if "đàn tranh" in c["name"])
        out = self.ask("Nguyễn Thanh Thủy học ở đâu?", node_id=chosen["node_id"])
        self.assertEqual([r["name"] for r in out["result"]["rows"]], ["Học viện Âm nhạc Quốc gia Việt Nam"])

    def test_same_base_name_asks_instead_of_picking_the_exact_match(self):
        out = self.ask("Lệ Quyên là ai?")
        self.assertEqual(out["status"], "choose")
        self.assertEqual(len(out["candidates"]), 5)
        self.assertEqual(out["candidates"][0]["name"], "Lệ Quyên")  # khớp đúng tên đứng đầu danh sách

    def test_qualifier_in_brackets_selects_one_node_without_asking(self):
        out = self.ask("Lệ Quyên (bolero) làm việc ở đâu?")
        self.assertEqual((out["status"], out["start"]["name"], out["result"]["rows"]), ("answered", "Lệ Quyên (bolero)", []))

    def test_chosen_node_id_skips_the_question(self):
        node_id = next(c["node_id"] for c in self.ask("Lệ Quyên là ai?")["candidates"] if "bolero" in c["name"])
        out = self.ask("Lệ Quyên là ai?", node_id=node_id)
        self.assertEqual((out["status"], out["start"]["name"]), ("answered", "Lệ Quyên (bolero)"))

    def test_attribute_the_node_does_not_have_is_refused_not_guessed(self):
        out = self.ask("Phạm Nhật Vượng sinh năm nào?")
        self.assertEqual(out["status"], "no_info")
        self.assertIsNone(out["result"])
        self.assertIn("không có thông tin", out["error"])

    def test_attribute_the_node_has_is_answered(self):
        node = self.store.read("MATCH (n:Entity {name: 'Phạm Nhật Vượng'}) RETURN n.node_id AS id")[0]["id"]
        try:
            self.store.query("MATCH (n:Entity {node_id: $id}) SET n.attributes_json = $json",
                             {"id": node, "json": '{"birth_year": 1968}'})
            out = self.ask("Phạm Nhật Vượng sinh năm nào?")
            self.assertEqual(out["status"], "answered")
            self.assertEqual(out["result"]["attribute"]["value"], 1968)
        finally:
            self.store.query("MATCH (n:Entity {node_id: $id}) SET n.attributes_json = '{}'", {"id": node})

    def test_empty_reading_switches_to_alternative(self):
        out = self.ask("Những ai thuộc Vinschool?")
        self.assertEqual(out["plan"]["chain"], ["^part_of"])
        self.assertEqual(len(out["result"]["rows"]), 8)
        self.assertTrue(out["notes"])

    def test_evidence_travels_with_edges(self):
        out = self.ask("Phạm Thanh Thúy làm việc ở công ty thuộc tập đoàn nào?")
        edges = out["result"]["graph"]["edges"]
        self.assertTrue(edges)
        self.assertTrue(all(e["provenance"] and e["provenance"][0]["evidence"] for e in edges))

    def test_name_lookup_runs_in_database(self):
        index = resolve.StoreIndex(self.store)
        self.assertEqual([c["name"] for c in index.find("pham thanh thuy")], ["Phạm Thanh Thúy"])
        self.assertEqual({c["name"] for c in index.partial("van toan")}, {"Nguyễn Văn Toàn", "Phạm Văn Toàn"})
        self.assertEqual(index.partial('"x" OR y:*'), [])  # ký tự Lucene đặc biệt được thoát

    def test_reload_leaves_no_orphan_name_keys(self):
        load_dir(self.store, SILVER, SILVER, reset=False)
        orphans = self.store.query("MATCH (k:NameKey) WHERE NOT (k)-[:NAMES]->() RETURN count(k) AS c")[0]["c"]
        self.assertEqual(orphans, 0)

    def test_timings_add_up(self):
        t = self.ask("Ai từng thi đấu cho Hoàng Anh Gia Lai?")["timings"]
        self.assertGreater(t["total_ms"], 0)
        self.assertGreater(t["cypher_ms"], 0)
        self.assertLessEqual(t["parse_ms"] + t["resolve_ms"] + t["cypher_ms"], t["total_ms"] + 0.01)
        self.assertLessEqual(t["neo4j_server_ms"], t["cypher_ms"] + 1)  # server báo theo ms nguyên
        self.assertEqual(t["llm_ms"], 0)
        self.assertGreater(t["db_calls"], 0)
        self.assertIn("timings", self.ask("Hôm nay trời đẹp không?"))  # có cả khi lỗi

    def test_bench(self):
        report = latency.bench(self.store, self.ontology, ["Ai từng thi đấu cho Hoàng Anh Gia Lai?"],
                               mode="rules", repeats=3, warmup=1)
        self.assertEqual(report["overall"]["total_ms"]["n"], 3)
        self.assertEqual(report["questions"][0]["status"], "answered")
        self.assertEqual(report["questions"][0]["hops"], 1)

    def test_generated_queries_run_read_only(self):
        with self.assertRaises(Exception) as caught:
            self.store.read("CREATE (n:Injected) RETURN n")
        self.assertIn("AccessMode", str(caught.exception))
        self.assertEqual(self.store.query("MATCH (n:Injected) RETURN count(n) AS c")[0]["c"], 0)

    def test_meta_records_dataset(self):
        self.assertEqual(Path(self.store.get_meta()["ontology_dir"]), SILVER)


@unittest.skipUnless(os.environ.get("NEO4J_TEST") == "1", "đặt NEO4J_TEST=1 để chạy với Neo4j thật")
class EngineMockbNeo4jTest(unittest.TestCase):
    """Dataset mockb: danh sách dài hơn giới hạn, bản ghi trùng hẳn tên, thuộc tính birth_year lấy từ mô tả.

    Nạp mockb vào database (xóa sạch trước); chạy xong nạp lại bộ bạn cần.
    """

    @classmethod
    def setUpClass(cls):
        from src.graph.store import Neo4jStore
        cls.store = Neo4jStore()
        cls.ontology = load_ontology(MOCKB)
        load_dir(cls.store, MOCKB, MOCKB, reset=True)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()

    def ask(self, question, **kwargs):
        return engine.answer(question, self.store, self.ontology, mode="rules", **kwargs)

    def test_list_longer_than_limit_is_cut_and_says_so(self):
        # mockb v2 (sau khi dọn bản ghi trùng, eval/graph/mockb/README.md): đội tuyển có 33 người; v1 là 57
        question = "Ai từng khoác áo đội tuyển bóng đá quốc gia Việt Nam?"
        out = self.ask(question, limit=20)
        self.assertEqual((out["status"], len(out["result"]["rows"]), out["result"]["truncated"]), ("answered", 20, True))
        self.assertEqual(out["result"]["params"]["limit"], 20)  # tham số hiển thị là giới hạn người dùng đặt
        full = self.ask(question, limit=100)
        self.assertEqual((len(full["result"]["rows"]), full["result"]["truncated"]), (33, False))
        exact = self.ask(question, limit=33)  # đúng bằng số kết quả: không phải bị cắt
        self.assertEqual((len(exact["result"]["rows"]), exact["result"]["truncated"]), (33, False))

    def test_same_base_name_lists_every_node(self):
        # mockb v2: hai bản ghi "Lê Hồng Hạnh" trùng hẳn của v1 đã gộp thành một node (eval/graph/mockb/dedupe_mockb.py)
        out = self.ask("Lê Hồng Hạnh làm việc ở đâu?")
        names = sorted(c["name"] for c in out["candidates"])
        self.assertEqual(out["status"], "choose")
        self.assertEqual(names, ["Lê Hồng Hạnh", "Lê Hồng Hạnh (luật)", "Lê Hồng Hạnh (nhà báo)"])

    def test_qualifier_among_duplicates_selects_without_asking(self):
        out = self.ask("Lê Hồng Hạnh (nhà báo) làm việc ở đâu?")
        self.assertEqual((out["status"], out["start"]["name"]), ("answered", "Lê Hồng Hạnh (nhà báo)"))

    def test_birth_year_from_description_is_answered_and_missing_one_is_refused(self):
        out = self.ask("Bằng Kiều sinh năm nào?")
        self.assertEqual((out["status"], out["result"]["attribute"]["value"]), ("answered", 1973))
        out = self.ask("Nguyễn Năng An sinh năm nào?")
        self.assertEqual((out["status"], out["result"]), ("no_info", None))

    def test_two_entities_in_one_question_are_refused(self):
        out = self.ask("So sánh số nhân viên của FPT và Vingroup")
        self.assertEqual(out["status"], "error")
        self.assertIn("hai thực thể", out["error"])

    def test_meta_records_mockb(self):
        self.assertEqual(Path(self.store.get_meta()["ontology_dir"]), MOCKB)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(os.environ.get("NEO4J_TEST") == "1", "đặt NEO4J_TEST=1 để chạy với Neo4j thật")
class EngineFilterNeo4jTest(unittest.TestCase):
    """Lọc theo chức vụ, thành tích, vị trí trên mockb: Cypher thật phải cho đúng tập node như bản đối chiếu bằng Python
    và như đáp án độc lập trong bộ eval/graph/bench/mockb/roles. Xóa sạch database rồi nạp mockb."""

    @classmethod
    def setUpClass(cls):
        from src.graph.store import Neo4jStore
        cls.store = Neo4jStore()
        cls.ontology = load_ontology(MOCKB)
        load_dir(cls.store, MOCKB, MOCKB, reset=True)
        cls.questions = yaml.safe_load((ROOT / "eval/graph/bench/mockb/roles/questions.yaml").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.store.close()

    def test_cypher_equals_expected_for_every_filter_question(self):
        checked = 0
        for q in self.questions:
            if q["kind"] not in ("answer", "empty") or not q["filters"] or q["variant"] != "dau":
                continue
            with self.subTest(q["id"]):
                result = engine.run_chain(self.store, q["chain"], q["start"][0], self.ontology, limit=200, filters=q["filters"])
                self.assertEqual(sorted(r["node_id"] for r in result["rows"]), q["expected"])
                # Giá trị thật trên cạnh được trả kèm và đều khớp cụm đã hỏi.
                key = q["filters"][0]["attribute"]
                for row in result["rows"]:
                    self.assertTrue(any(plain_key(v).startswith(plain_key(q["filters"][0]["value"])) for v in row["filter_values"][key]))
                # Câu "trả lời" (chỉ node cuối) cho cùng tập.
                final = self.store.read(result["answer_cypher"], {**result["answer_params"]})
                self.assertEqual(sorted(r["node_id"] for r in final), q["expected"])
                checked += 1
        self.assertGreater(checked, 40)

    def test_inlined_cypher_returns_the_same_rows_as_the_parameterised_one(self):
        q = next(q for q in self.questions if q["question"] == "Ai là chủ tịch tập đoàn Vingroup?")
        result = engine.run_chain(self.store, q["chain"], q["start"][0], self.ontology, limit=50, filters=q["filters"])
        text = query.inline_params(result["cypher"], result["params"])
        self.assertNotIn("$", text)
        rows = self.store.read(text)
        self.assertEqual(sorted(r["node_id"] for r in rows), q["expected"])

    def test_the_users_questions_end_to_end(self):
        for question in ("Ai là chủ tịch tập đoàn Vingroup?", "Chủ tịch Vingroup là ai"):
            with self.subTest(question):
                out = engine.answer(question, self.store, self.ontology, mode="rules")
                self.assertEqual(out["status"], "answered", out["error"])
                self.assertEqual(out["plan"]["chain"], ["^works_for"])
                names = {r["name"] for r in out["result"]["rows"]}
                self.assertIn("Phạm Nhật Vượng", names)
                self.assertFalse(names & {"Nguyễn Việt Quang", "Vũ Hà Văn"})  # phó chủ tịch, giám đốc
                self.assertIn("key_role", out["result"]["cypher"])

    def test_age_of_the_chairman_end_to_end(self):
        """"Tuổi của chủ tịch tập đoàn Vingroup": chuỗi và bộ lọc tìm ra người, tuổi hiện trên từng người, không đoán."""
        import datetime
        out = engine.answer("Tuổi của chủ tịch tập đoàn Vingroup", self.store, self.ontology, mode="rules")
        self.assertEqual(out["status"], "answered", out["error"])
        self.assertEqual((out["plan"]["chain"], out["plan"]["attribute"]), (["^works_for"], "age"))
        rows = {r["name"]: r["attribute"] for r in out["result"]["rows"]}
        self.assertEqual(rows["Phạm Nhật Vượng"], datetime.date.today().year - 1968)
        self.assertIsNone(rows["Phạm Nhật Minh Hoàng"])  # node không có năm sinh: để trống, không đoán
        self.assertIn("attributes_json", out["result"]["cypher"])
        self.assertTrue(any("chưa tính theo ngày sinh" in n for n in out["notes"]))

    def test_empty_filtered_result_lists_the_values_the_node_does_have(self):
        q = next(q for q in self.questions if q["kind"] == "empty" and q["variant"] == "dau" and q["filters"][0]["attribute"] == "role"
                 and q["chain"] == ["^works_for"])
        out = engine.answer(q["question"], self.store, self.ontology, mode="rules")
        self.assertEqual((out["status"], out["result"]["rows"]), ("answered", []))
        self.assertTrue(any("Không có cạnh nào ở bước 1" in n for n in out["notes"]), out["notes"])

    def test_old_load_without_keys_is_reported_not_silently_empty(self):
        # database nạp bằng bản cũ: không có khóa lọc và cũng chưa có sync_hash (nạp lại mới ghi lại cạnh đó)
        self.store.query("MATCH ()-[r:works_for]->() WHERE r.key_role IS NOT NULL WITH r LIMIT 1 REMOVE r.key_role, r.sync_hash")
        try:
            self.assertGreater(self.store.missing_filter_keys(), 0)
            out = engine.answer("Ai là chủ tịch tập đoàn Vingroup?", self.store, self.ontology, mode="rules")
            self.assertIn("nạp bằng bản cũ", out["error"])
            self.assertNotEqual(out["status"], "answered")
        finally:
            load_dir(self.store, MOCKB, MOCKB, reset=False)  # nạp lại không --reset đặt lại khóa
        self.assertEqual(self.store.missing_filter_keys(), 0)

    def test_vocabulary_from_the_database_equals_the_one_from_the_graph(self):
        from src.graph import edgefilter
        from src.graph.tests.test_edgefilter import mockb_graph
        expected = {(v["relation"], v["attribute"], v["key"], v["count"]) for v in edgefilter.values_of(mockb_graph())}
        got = {(v["relation"], v["attribute"], v["key"], v["count"]) for v in self.store.filter_values()}
        self.assertEqual(got, expected)


def plain_key(text):
    from src.graph import edgefilter
    return edgefilter.key(text)
