"""Schema linking, lược đồ con, gợi ý prompt, embedder (giả lập) và chọn node theo loại. Chạy offline."""
import tempfile
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import embed, engine, nl, pick, resolve, retrieval, schema_linker, semantic

ROOT = Path(__file__).resolve().parents[3]


class LinkerTest(unittest.TestCase):
    CASES = (("Vợ của Lê Lợi là ai?", {"spouse_of"}), ("Lê Lợi sinh ra ở đâu?", {"born_in"}),
             ("Lê Lợi đang sinh sống ở đâu?", {"lives_in"}), ("Công ty A đặt trụ sở ở đâu?", {"located_in"}),
             ("Lê Lợi là thành viên của hội nào?", {"member_of"}), ("Ai sở hữu công ty A?", {"owns"}),
             ("Lê Lợi làm việc ở đâu?", {"works_for"}), ("cap tren cua le loi la ai", {"superior_of"}))

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(ROOT / "ontology")

    def test_recall_at_4(self):
        for question, gold in self.CASES:
            with self.subTest(question=question):
                self.assertLessEqual(gold, set(schema_linker.link(question, self.ontology).top(4)))

    def test_pruned_subschema_keeps_seeds_and_confusables(self):
        linking = schema_linker.link("Lê Lợi sinh ra ở đâu?", self.ontology)
        self.assertFalse(linking.full)
        self.assertLessEqual({"born_in", "lives_in"}, linking.relations)
        self.assertLess(len(linking.relations), len(self.ontology.relations))
        self.assertEqual(set(schema_linker.subontology(self.ontology, linking).relations), set(linking.relations))

    def test_expansion_recovers_the_intermediate_relation(self):
        small = type(self.ontology)(self.ontology.node_types, {n: self.ontology.relations[n]
                                    for n in ("works_for", "located_in", "spouse_of", "friend_of")})
        found = schema_linker.SchemaGraph(small).connecting({"Person"}, {"located_in"}, max_hops=2)
        self.assertEqual(found, {"works_for", "located_in"})

    def test_low_confidence_or_small_schema_keeps_everything(self):
        unknown = schema_linker.link("Lê Lợi thế nào nhỉ", self.ontology)
        self.assertTrue(unknown.full and not unknown.confident)
        self.assertEqual(unknown.relations, set(self.ontology.relations))
        small = load_ontology(ROOT / "eval" / "graph" / "silver")
        self.assertTrue(schema_linker.link("Ai làm việc tại X?", small, prune_threshold=len(small.relations)).full)

    def test_hints_name_the_confusable_pair_and_idiom(self):
        question = "ba xa cua le loi la ai"
        linking = schema_linker.link(question, self.ontology, (13, 19))
        text = schema_linker.hint_text(question, linking, self.ontology, (13, 19))
        self.assertIn("spouse_of", text)
        self.assertIn("partner_of", text)
        self.assertIn("bà xã", text)

    def test_pick_ids_follow_the_pruned_view(self):
        index = resolve.NameIndex({"nodes": [{"node_id": "a", "name": "Lê Lợi", "aliases": [], "node_type": "Person",
                                              "attributes": {}}], "relationships": []})
        view, hints = nl.schema_view("Lê Lợi sinh ra ở đâu?", index, self.ontology, "prune")
        code = next(v["id"] for v in pick.vocabulary(view) if v["step"] == "born_in")

        class Client:
            def complete_json(self, system, user):
                self.user = user
                return {"intent": "relation", "entity": "Lê Lợi", "entity_type": "Person", "steps": [code]}

        client = Client()
        plan = pick.pick_parse("Lê Lợi sinh ra ở đâu?", client, self.ontology, index, subschema="prune")
        self.assertEqual(plan.chain, ["born_in"])
        self.assertIn("born_in", hints)
        with self.assertRaises(ValueError):
            nl.schema_view("x", index, self.ontology, "everything")

    def test_every_relation_has_labels(self):
        self.assertEqual(semantic.missing(self.ontology), [])

    def test_offline_retrieval_report(self):
        questions = [{"question": "Vợ của Lê Lợi là ai?", "chain": ["spouse_of"], "start_names": ["Lê Lợi"],
                      "node_filters": [{"step": 0, "attribute": "gender", "value": "nữ"}]}]
        report = retrieval.evaluate(questions, self.ontology)
        self.assertEqual((report["n"], report["schema"]["recall@4"]), (1, 1.0))
        self.assertIn("graph_vir2", retrieval.render(report))


class EmbedderTest(unittest.TestCase):
    def embedder(self, directory, fail=False):
        class Fake(embed.Embedder):
            posted = []

            def _post(self, texts):
                if fail:
                    raise OSError("không có mạng")
                self.posted.append(list(texts))
                return [[float(len(t)), 1.0] for t in texts]

        return Fake("http://host/v1/chat/completions", "k", "m", cache_path=Path(directory) / "e.json")

    def test_vectors_are_cached_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.embedder(tmp)
            self.assertEqual(first.url, "http://host/v1/embeddings")
            vectors = first(["a", "bb", "a"])
            self.assertEqual((vectors[0], vectors[0], first.posted), (vectors[2], [1.0, 1.0], [["a", "bb"]]))
            second = self.embedder(tmp)
            second.posted.clear()
            self.assertEqual(second(["bb"]), [[2.0, 1.0]])
            self.assertEqual(second.posted, [])

    def test_failure_returns_none_and_stops_calling(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = self.embedder(tmp, fail=True)
            self.assertIsNone(broken(["a"]))
            self.assertTrue(broken.failed)
            ontology = load_ontology(ROOT / "ontology")
            self.assertTrue(schema_linker.link("Vợ của X", ontology, embed=broken).ranked)

    def test_dense_ranker_changes_the_ranking(self):
        ontology = load_ontology(ROOT / "ontology")
        graph = schema_linker.SchemaGraph(ontology)

        def fake(texts):
            return [[1.0, 0.0] if t in (graph.documents["confronts"], "câu lạ") else [0.0, 1.0] for t in texts]

        self.assertEqual(schema_linker.link("câu lạ", ontology, embed=fake).ranked[0][0], "confronts")


def candidate(node_id, name, node_type="Person", relations=0):
    return {"node_id": node_id, "name": name, "node_type": node_type, "n_relations": relations}


class TypeAwareResolutionTest(unittest.TestCase):
    def test_spelling_variant_without_relations_only(self):
        chosen = candidate("a", "Tai Tzu Ying", relations=1)
        self.assertTrue(resolve.is_spelling_variant(chosen, candidate("b", "Tai Tzu-ying")))
        self.assertFalse(resolve.is_spelling_variant(chosen, candidate("b", "Tai Tzu-ying", relations=2)))
        self.assertFalse(resolve.is_spelling_variant(chosen, candidate("b", "Tai Tzu Ying")))          # trùng hẳn tên
        self.assertFalse(resolve.is_spelling_variant(chosen, candidate("b", "Tai Tzu Ying (VĐV)")))    # phần phân biệt
        self.assertFalse(resolve.is_spelling_variant(chosen, candidate("b", "Tai Tzu-ying", "Location")))
        self.assertFalse(resolve.is_spelling_variant(candidate("a", "Vũ Văn Dũng"), candidate("b", "Vũ Văn Dung")))

    def start(self, nodes, plan, question, relationships=()):
        index = resolve.NameIndex({"nodes": [{"aliases": [], "attributes": {}, **n} for n in nodes],
                                   "relationships": list(relationships)})
        out = {"status": "error", "candidates": [], "homonyms": [], "notes": [], "start": None, "error": None}

        class Store:
            def read(self, cypher, params):
                return [{"n": {"node_id": params["node_id"], "name": "x", "node_type": "Person"}}]

        engine._start_node(out, plan, Store(), index, load_ontology(ROOT / "ontology"), None, question)
        return out

    @staticmethod
    def node(node_id, name, node_type="Person"):
        return {"node_id": node_id, "name": name, "node_type": node_type}

    def test_false_ask_regression_punctuation_variant(self):
        nodes = [self.node("a", "Tai Tzu Ying"), self.node("b", "Tai Tzu-ying"), self.node("o", "Ai Đó")]
        edges = [{"relation_type": "confronts", "source_id": "a", "target_id": "o", "attributes": {}, "provenance": []}]
        out = self.start(nodes, nl.Plan("Tai Tzu Ying", ["confronts"], "rules"), "Tai Tzu Ying doi dau voi ai", edges)
        self.assertEqual((out["status"], (out["start"] or {}).get("node_id")), ("error", "a"))
        self.assertTrue(any("dấu câu" in n for n in out["notes"]))
        overview = self.start(nodes, nl.Plan("Tai Tzu Ying", [], "rules", intent="overview"), "Tai Tzu Ying", edges)
        self.assertEqual(overview["status"], "choose")

    def test_wrong_candidates_regression_keeps_every_same_name_person_but_not_other_accents(self):
        nodes = [{"node_id": "vo", "name": "Võ Văn Dũng", "node_type": "Person", "aliases": ["Vũ Văn Dũng"]},
                 self.node("vu", "Vũ Văn Dũng"),
                 {"node_id": "khac", "name": "Trần Phương", "node_type": "Person", "aliases": ["Vũ Văn Dung"]}]
        out = self.start(nodes, nl.Plan("Vũ Văn Dũng", ["parent_of"], "rules"), "Con của Vũ Văn Dũng là ai?")
        self.assertEqual((out["status"], {c["node_id"] for c in out["candidates"]}), ("choose", {"vo", "vu"}))

    def test_type_hints_filter_homonyms_of_another_type(self):
        nodes = [self.node("p", "Hà Tiên"), self.node("l", "Hà Tiên", "Location"), self.node("o", "Hà Tiên", "Organization")]
        for plan, question, expected in (
                (nl.Plan("Hà Tiên", [], "rules", intent="attribute", attribute="birth"), "Hà Tiên sinh năm nào", "p"),
                (nl.Plan("Hà Tiên", [], "rules", intent="overview"), "Giới thiệu về công ty Hà Tiên", "o"),
                (nl.Plan("Hà Tiên", ["located_in"], "rules"), "Hà Tiên nằm ở đâu", None)):
            with self.subTest(question=question):
                out = self.start(nodes, plan, question)
                if expected:
                    self.assertEqual(out["start"]["node_id"], expected)
                else:  # địa điểm và tổ chức đều hợp lệ cho located_in: vẫn hỏi lại, không đoán
                    self.assertEqual({c["node_id"] for c in out["candidates"]}, {"l", "o"})
        self.assertEqual(self.start(nodes, nl.Plan("Hà Tiên", [], "rules", intent="overview"), "Hà Tiên là gì")["status"], "choose")


if __name__ == "__main__":
    unittest.main()
