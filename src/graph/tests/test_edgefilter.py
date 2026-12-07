"""Test lọc theo thuộc tính của cạnh (chức vụ, thành tích, vị trí): src/graph/edgefilter.py và các lớp dùng nó.

Không cần mạng hay database. Dữ liệu là bộ mockb dựng trong bộ nhớ; đáp án mong đợi tính riêng từ danh sách cạnh thô
bằng so khớp chuỗi đơn giản, không gọi edgefilter, để test không tự chứng minh chính nó.
"""
import copy
import datetime
import json
import unicodedata
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.graph import build, edgefilter, engine, nl, pick, query, resolve, store
from src.graph.tests.test_nl import FakeClient

ROOT = Path(__file__).resolve().parents[3]
MOCKB = ROOT / "eval" / "graph" / "mockb"

VINGROUP = "Vingroup"


def plain(text):
    """Chữ thường, bỏ dấu, gộp khoảng trắng: bản viết lại độc lập của edgefilter.key cho đáp án mong đợi."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def mockb_graph():
    batch, _ = build.read_batch(MOCKB)
    state = build.apply_batch(build.empty_state(), batch)
    return build.build_graph(state, load_ontology(MOCKB))[0]


class Mockb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = mockb_graph()
        cls.ontology = load_ontology(MOCKB)
        cls.index = resolve.NameIndex(cls.graph)
        cls.nodes = {n["node_id"]: n for n in cls.graph["nodes"]}

    def node_id(self, name):
        found = [n["node_id"] for n in self.graph["nodes"] if n["name"] == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def expected_holders(self, relation, target_name, wanted, attribute="role"):
        """Tên các node nguồn có cạnh `relation` tới target mà giá trị `attribute` bằng wanted hoặc bắt đầu bằng wanted + cách."""
        target, wanted = self.node_id(target_name), plain(wanted)
        out = set()
        for rel in self.graph["relationships"]:
            value = plain(rel["attributes"].get(attribute) or "")
            if (rel["relation_type"] == relation and rel["target_id"] == target
                    and value and (value == wanted or value.startswith(wanted + " "))):
                out.add(self.nodes[rel["source_id"]]["name"])
        return sorted(out)


class KeyAndMatchTest(unittest.TestCase):
    def test_key_folds_case_accents_and_punctuation(self):
        self.assertEqual(edgefilter.key("Chủ tịch Hội đồng quản trị"), "chu tich hoi dong quan tri")
        self.assertEqual(edgefilter.key("  CHỦ   TỊCH. "), "chu tich")
        self.assertEqual(edgefilter.key("Phó Chủ tịch"), "pho chu tich")
        self.assertEqual(edgefilter.key("huy chương vàng"), "huy chuong vang")

    def test_key_of_nothing_is_empty(self):
        for value in (None, "", "   ", "---", 7):
            self.assertEqual(edgefilter.key(value), "")

    def test_match_by_leading_words(self):
        self.assertTrue(edgefilter.matches("chu tich", "chu tich"))
        self.assertTrue(edgefilter.matches("chu tich hoi dong quan tri", "chu tich"))
        self.assertTrue(edgefilter.matches("tong giam doc dieu hanh", "tong giam doc"))

    def test_chairman_is_not_vice_chairman_and_director_is_not_general_director(self):
        self.assertFalse(edgefilter.matches("pho chu tich", "chu tich"))
        self.assertFalse(edgefilter.matches("pho chu tich hoi dong quan tri", "chu tich"))
        self.assertFalse(edgefilter.matches("tong giam doc", "giam doc"))
        self.assertTrue(edgefilter.matches("pho chu tich", "pho chu tich"))

    def test_a_prefix_inside_a_word_does_not_match(self):
        self.assertFalse(edgefilter.matches("chu tich", "chu t"))
        self.assertFalse(edgefilter.matches("chu tich", "tich"))  # chỉ khớp từ đầu, không khớp giữa chừng

    def test_no_synonyms(self):
        self.assertFalse(edgefilter.matches("tong giam doc", "ceo"))
        self.assertFalse(edgefilter.matches("ceo", "tong giam doc"))

    def test_empty_never_matches(self):
        self.assertFalse(edgefilter.matches("", "chu tich"))
        self.assertFalse(edgefilter.matches("chu tich", ""))


class StorageTest(Mockb):
    def test_relationship_carries_the_normalised_key(self):
        rel = next(r for r in self.graph["relationships"] if r["attributes"].get("role") == "Chủ tịch Hội đồng quản trị")
        props = store.rel_props(rel)
        self.assertEqual(props["key_role"], "chu tich hoi dong quan tri")
        self.assertEqual(props["attr_role"], "Chủ tịch Hội đồng quản trị")  # cách viết gốc vẫn giữ để hiển thị

    def test_no_key_without_a_value(self):
        rel = next(r for r in self.graph["relationships"]
                   if r["relation_type"] == "works_for" and not r["attributes"].get("role"))
        self.assertNotIn("key_role", store.rel_props(rel))

    def test_value_without_letters_gets_an_empty_key_so_it_is_not_taken_for_an_old_load(self):
        rel = {"relation_type": "works_for", "source_id": "a", "target_id": "b", "attributes": {"role": "-"}, "provenance": []}
        props = store.rel_props(rel)
        self.assertEqual((props["attr_role"], props["key_role"]), ("-", ""))
        self.assertFalse(edgefilter.matches(props["key_role"], "chu tich"))

    def test_key_for_position_on_plays_for(self):
        rel = next(r for r in self.graph["relationships"] if r["attributes"].get("position") == "thủ môn")
        self.assertEqual(store.rel_props(rel)["key_position"], "thu mon")

    def test_filter_values_count_each_normalised_key_once_with_one_spelling(self):
        values = edgefilter.values_of(self.graph)
        by_key = {(v["relation"], v["attribute"], v["key"]): v for v in values}
        self.assertEqual(len(by_key), len(values))
        chairman = by_key["works_for", "role", "chu tich"]
        self.assertEqual(chairman["value"], "Chủ tịch")
        self.assertEqual(chairman["count"], sum(1 for r in self.graph["relationships"]
                                                if r["relation_type"] == "works_for"
                                                and plain(r["attributes"].get("role") or "") == "chu tich"))
        self.assertIn(("plays_for", "position", "thu mon"), by_key)
        self.assertIn(("participates_in", "role", "huy chuong vang"), by_key)

    def test_vocabulary_has_no_blank_keys(self):
        self.assertTrue(all(v["key"] for v in edgefilter.values_of(self.graph)))

    def test_filterable_attributes_follow_the_ontology(self):
        self.assertEqual(edgefilter.relation_attributes("works_for", self.ontology), ["role"])
        self.assertEqual(edgefilter.relation_attributes("participates_in", self.ontology), ["role"])
        self.assertEqual(edgefilter.relation_attributes("plays_for", self.ontology), ["position"])
        self.assertEqual(edgefilter.relation_attributes("subsidiary_of", self.ontology), [])

    def test_role_means_achievement_on_participates_in(self):
        self.assertEqual(edgefilter.label("role", "works_for"), "chức vụ")
        self.assertEqual(edgefilter.label("role", "participates_in"), "thành tích")
        self.assertEqual(edgefilter.label("position", "plays_for"), "vị trí")


class QueryFilterTest(Mockb):
    chain = ["^works_for"]
    chairman = [{"step": 0, "attribute": "role", "value": "chủ tịch"}]

    def test_cypher_filters_the_edge_at_the_step(self):
        params = {query.NODE_ID_PARAM: "x"}
        cypher = query.chain_to_cypher(self.chain, params, self.ontology, self.chairman)
        self.assertIn("relationships(p)[0].key_role = $role_0", cypher)
        self.assertIn("relationships(p)[0].key_role STARTS WITH ($role_0 + ' ')", cypher)
        self.assertEqual(query.filter_params(self.chairman), {"role_0": "chu tich"})

    def test_cypher_without_filter_is_unchanged(self):
        params = {query.NODE_ID_PARAM: "x"}
        self.assertNotIn("key_", query.chain_to_cypher(self.chain, params, self.ontology))
        self.assertEqual(query.chain_to_cypher(self.chain, params, self.ontology),
                         query.chain_to_cypher(self.chain, params, self.ontology, []))

    def test_path_cypher_returns_the_real_values(self):
        cypher = query.chain_to_path_cypher(self.chain, {query.NODE_ID_PARAM: "x"}, self.ontology, self.chairman)
        self.assertIn("collect(DISTINCT relationships(p)[0].attr_role) AS role_0_values", cypher)
        self.assertEqual(query.filter_value_columns(self.chairman)[0][0], "role_0_values")

    def test_the_value_goes_in_a_parameter_never_in_the_text(self):
        tricky = [{"step": 0, "attribute": "role", "value": "x' OR 1=1 //"}]
        cypher = query.chain_to_cypher(self.chain, {query.NODE_ID_PARAM: "x"}, self.ontology, tricky)
        self.assertNotIn("OR 1=1", cypher)
        self.assertEqual(query.filter_params(tricky), {"role_0": "x or 1 1"})

    def test_inlined_cypher_is_runnable_text_with_the_value_filled(self):
        cypher = query.chain_to_cypher(self.chain, {query.NODE_ID_PARAM: "m:abc"}, self.ontology, self.chairman)
        text = query.inline_params(cypher, {query.NODE_ID_PARAM: "m:abc", **query.filter_params(self.chairman)})
        self.assertIn("key_role = 'chu tich'", text)
        self.assertNotIn("$", text)

    def test_two_filters_on_two_steps_get_two_parameters(self):
        chain = ["plays_for", "^plays_for"]
        filters = [{"step": 0, "attribute": "position", "value": "thủ môn"},
                   {"step": 1, "attribute": "position", "value": "tiền đạo"}]
        self.assertIsNone(query.check_filters(chain, filters, self.ontology))
        self.assertEqual(query.filter_params(filters), {"position_0": "thu mon", "position_1": "tien dao"})
        cypher = query.chain_to_cypher(chain, {query.NODE_ID_PARAM: "x"}, self.ontology, filters)
        self.assertIn("relationships(p)[0].key_position = $position_0", cypher)
        self.assertIn("relationships(p)[1].key_position = $position_1", cypher)

    def test_check_filters_rejects_what_cannot_be_applied(self):
        def error(filters, chain=None):
            return query.check_filters(chain or self.chain, filters, self.ontology)
        self.assertIsNone(error(self.chairman))
        self.assertIn("bước", error([{"step": 3, "attribute": "role", "value": "x"}]))
        self.assertIn("bước", error([{"step": -1, "attribute": "role", "value": "x"}]))
        self.assertIn("bước", error([{"step": True, "attribute": "role", "value": "x"}]))
        self.assertIn("start_date", error([{"step": 0, "attribute": "start_date", "value": "2017"}]))  # ngày chưa hỗ trợ
        self.assertIn("không có thuộc tính position", error([{"step": 0, "attribute": "position", "value": "x"}]))
        self.assertIn("rỗng", error([{"step": 0, "attribute": "role", "value": " . "}]))
        self.assertIn("hai lần", error(self.chairman * 2))
        with self.assertRaises(ValueError):
            query.chain_to_cypher(self.chain, {query.NODE_ID_PARAM: "x"}, self.ontology,
                                  [{"step": 0, "attribute": "position", "value": "x"}])

    def test_default_step_is_the_last_one_with_the_attribute(self):
        self.assertEqual(query.default_filter_step(["^works_for"], "role", self.ontology), 0)
        self.assertEqual(query.default_filter_step(["^works_for", "works_for"], "role", self.ontology), 1)
        self.assertIsNone(query.default_filter_step(["^works_for"], "position", self.ontology))

    def holders(self, company, value, relation="^works_for"):
        filters = [{"step": 0, "attribute": "role", "value": value}]
        rows = query.traverse(self.graph, [relation], {query.NODE_ID_PARAM: self.node_id(company)}, self.ontology,
                              filters=filters)
        return [r["name"] for r in rows]

    def test_oracle_chairman_of_vingroup_matches_the_raw_edges(self):
        got = self.holders(VINGROUP, "chủ tịch")
        self.assertEqual(got, self.expected_holders("works_for", VINGROUP, "chủ tịch"))
        self.assertIn("Phạm Nhật Vượng", got)

    def test_oracle_chairman_excludes_vice_chairman_and_directors(self):
        chairmen = set(self.holders(VINGROUP, "chủ tịch"))
        vice = set(self.holders(VINGROUP, "phó chủ tịch"))
        self.assertIn("Nguyễn Việt Quang", vice)
        self.assertNotIn("Nguyễn Việt Quang", chairmen)  # chỉ có cạnh Phó Chủ tịch
        self.assertEqual(vice, set(self.expected_holders("works_for", VINGROUP, "phó chủ tịch")))
        self.assertNotIn("Vũ Hà Văn", chairmen)  # giám đốc

    def test_oracle_director_does_not_include_general_director(self):
        directors = set(self.holders(VINGROUP, "giám đốc"))
        self.assertEqual(directors, set(self.expected_holders("works_for", VINGROUP, "giám đốc")))
        self.assertNotIn("Bùi Hải Hưng (VinAI)", directors)  # Tổng Giám đốc
        self.assertIn("Vũ Hà Văn", directors)

    def test_oracle_unknown_value_is_empty_not_an_error(self):
        self.assertEqual(self.holders(VINGROUP, "chủ tịch nước"), [])

    def test_oracle_filter_is_insensitive_to_case_and_accents(self):
        self.assertEqual(self.holders(VINGROUP, "CHU TICH"), self.holders(VINGROUP, "chủ tịch"))

    def test_oracle_conflicting_values_keep_the_winning_one_only(self):
        # Phạm Nhật Vượng: role "Chủ tịch Hội đồng quản trị" thắng, "Chủ tịch" nằm trong conflicts: lọc theo "chủ tịch" vẫn
        # khớp qua tiền tố từ; còn "nhà sáng lập" là cạnh song song khác.
        self.assertIn("Phạm Nhật Vượng", self.holders(VINGROUP, "chủ tịch hội đồng quản trị"))
        self.assertIn("Phạm Nhật Vượng", self.holders(VINGROUP, "nhà sáng lập"))

    def test_oracle_participants_by_achievement(self):
        filters = [{"step": 0, "attribute": "role", "value": "huy chương vàng"}]
        target = next(r["target_id"] for r in self.graph["relationships"]
                      if r["relation_type"] == "participates_in" and r["attributes"].get("role") == "huy chương vàng")
        rows = query.traverse(self.graph, ["^participates_in"], {query.NODE_ID_PARAM: target}, self.ontology,
                              filters=filters)
        expected = {r["source_id"] for r in self.graph["relationships"]
                    if r["relation_type"] == "participates_in" and r["target_id"] == target
                    and plain(r["attributes"].get("role") or "") == "huy chuong vang"}
        self.assertEqual({r["node_id"] for r in rows}, expected)
        self.assertTrue(expected)

    def test_oracle_filter_on_second_step_only_constrains_that_step(self):
        # Công ty con của Vingroup rồi người giữ chức chủ tịch ở đó: bước 0 không lọc, bước 1 lọc.
        chain = ["^subsidiary_of", "^works_for"]
        group = {query.NODE_ID_PARAM: self.node_id(VINGROUP)}
        every = {r["name"] for r in query.traverse(self.graph, chain, group, self.ontology)}
        chairmen = {r["name"] for r in query.traverse(self.graph, chain, group, self.ontology, filters=[
            {"step": 1, "attribute": "role", "value": "chủ tịch"}])}
        self.assertTrue(chairmen < every)

    def test_oracle_parallel_edges_need_only_one_match(self):
        # Một người có hai cạnh works_for tới cùng công ty (khác start_date) mang hai chức vụ khác nhau: cạnh nào khớp thì
        # người đó được tính, đúng một lần, và chỉ cạnh khớp mới quyết định.
        company = self.node_id(VINGROUP)
        pairs = {}
        for r in self.graph["relationships"]:
            if r["relation_type"] == "works_for" and r["target_id"] == company:
                pairs.setdefault(r["source_id"], []).append(r)
        person = next(p for p, rels in pairs.items() if len(rels) >= 2)
        first, second = (copy.deepcopy(r) for r in pairs[person][:2])
        first["attributes"]["role"], second["attributes"]["role"] = "Phó Tổng Giám đốc", "Nhà sáng lập"
        graph = {"nodes": [self.nodes[person], self.nodes[company]], "relationships": [first, second]}

        def holders(value):
            return [r["node_id"] for r in query.traverse(graph, ["^works_for"], {query.NODE_ID_PARAM: company},
                                                         self.ontology, filters=[{"step": 0, "attribute": "role", "value": value}])]
        self.assertEqual(holders("nhà sáng lập"), [person])
        self.assertEqual(holders("phó tổng giám đốc"), [person])
        self.assertEqual(holders("chủ tịch"), [])


class RuleFilterTest(Mockb):
    def parse(self, question):
        return nl.rule_parse(question, self.index, self.ontology)

    def test_the_users_questions(self):
        for question in ("Ai là chủ tịch tập đoàn Vingroup?", "Chủ tịch Vingroup là ai", "Ai là chủ tịch của Vingroup"):
            with self.subTest(question):
                plan = self.parse(question)
                self.assertEqual((plan.entity, plan.chain), ("Vingroup", ["^works_for"]))
                self.assertEqual([(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in plan.filters],
                                 [(0, "role", "chu tich")])

    def test_chairman_and_vice_chairman_are_two_different_questions(self):
        chairman = self.parse("Ai là chủ tịch Vingroup?")
        vice = self.parse("Ai là phó chủ tịch Vingroup?")
        self.assertEqual(edgefilter.key(chairman.filters[0]["value"]), "chu tich")
        self.assertEqual(edgefilter.key(vice.filters[0]["value"]), "pho chu tich")

    def test_full_role_phrase_is_kept_whole(self):
        plan = self.parse("Ai là chủ tịch hội đồng quản trị của Vingroup?")
        self.assertEqual(edgefilter.key(plan.filters[0]["value"]), "chu tich hoi dong quan tri")

    def test_achievement_on_participates_in(self):
        plan = self.parse("Ai giành huy chương vàng ở SEA Games 31?")
        self.assertEqual(plan.chain, ["^participates_in"])
        self.assertEqual([(f["attribute"], edgefilter.key(f["value"])) for f in plan.filters], [("role", "huy chuong vang")])

    def test_position_on_plays_for(self):
        plan = self.parse("Thủ môn của Hà Nội FC là ai?")
        self.assertEqual(plan.chain, ["^plays_for"])
        self.assertEqual([(f["attribute"], edgefilter.key(f["value"])) for f in plan.filters], [("position", "thu mon")])

    def test_question_without_a_role_has_no_filter(self):
        for question in ("Ai làm việc ở Vingroup?", "Ai thi đấu cho Hà Nội FC?", "Phạm Nhật Vượng làm việc ở đâu?"):
            with self.subTest(question):
                self.assertEqual(self.parse(question).filters, [])

    def test_a_relation_word_next_to_the_role_keeps_its_chain(self):
        plan = self.parse("Ai làm chủ tịch ở Vingroup?")
        self.assertEqual(plan.chain, ["^works_for"])
        self.assertEqual(edgefilter.key(plan.filters[0]["value"]), "chu tich")

    def test_former_holder_is_refused_rather_than_answered_with_current_ones(self):
        for question in ("Ai là cựu chủ tịch Vingroup?", "Ai là nguyên chủ tịch của Vingroup?"):
            with self.subTest(question):
                with self.assertRaises(nl.ParseError):
                    self.parse(question)

    def test_a_role_that_the_data_never_uses_is_not_guessed(self):
        # "chủ tịch nước": dữ liệu chỉ có "chủ tịch" của tổ chức, và "Việt Nam" không phải node nào khớp đúng tên.
        with self.assertRaises(nl.ParseError):
            self.parse("Ai là chủ tịch nước của Việt Nam?")

    def test_achievement_asked_of_a_company_is_refused(self):
        with self.assertRaisesRegex(nl.ParseError, "nhưng thực thể là"):
            self.parse("Ai giành huy chương vàng ở Vingroup?")  # Company không có thành tích

    def test_person_as_the_start_reads_the_role_in_the_other_direction(self):
        plan = self.parse("Phạm Nhật Vượng là chủ tịch của công ty nào?")
        self.assertEqual(plan.chain, ["works_for"])
        self.assertEqual(edgefilter.key(plan.filters[0]["value"]), "chu tich")


class LlmFilterTest(Mockb):
    def parse(self, data, question="Ai là chủ tịch tập đoàn Vingroup?"):
        client = FakeClient(data)
        return nl.parse(question, self.index, self.ontology, client, mode="llm")[0], client

    base = {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"],
            "explanation": "x"}

    def test_filter_field_becomes_a_filter_on_the_matching_step(self):
        plan, _ = self.parse({**self.base, "filter": {"attribute": "role", "value": "chủ tịch"}})
        self.assertEqual(plan.filters, [{"step": 0, "attribute": "role", "value": "chủ tịch"}])

    def test_step_is_counted_from_one_by_the_llm(self):
        plan, _ = self.parse({**self.base, "filter": {"attribute": "role", "value": "chủ tịch", "step": 1}})
        self.assertEqual(plan.filters[0]["step"], 0)

    def test_null_or_missing_filter_means_no_filter_when_the_question_has_no_role(self):
        for data in ({**self.base, "filter": None}, dict(self.base)):
            self.assertEqual(self.parse(data, "Ai làm việc ở Vingroup?")[0].filters, [])

    def test_bad_filter_is_retried_once_with_the_error(self):
        client = FakeClient({**self.base, "filter": {"attribute": "role", "value": " . "}},
                            {**self.base, "filter": {"attribute": "role", "value": "chủ tịch"}})
        plan, _ = nl.parse("Ai là chủ tịch Vingroup?", self.index, self.ontology, client, mode="llm")
        self.assertEqual(len(plan.filters), 1)
        self.assertIn("filter.value", client.calls[1])

    def test_attribute_name_is_inferred_from_the_relation_when_missing_or_misspelled(self):
        for raw in ({"value": "chủ tịch"}, {"attribute": "chức vụ", "value": "chủ tịch"},
                    {"attribute": "huy chương đồng", "value": "chủ tịch"}):
            with self.subTest(raw):
                filters, error = nl.filters_field({"filter": raw}, ["^works_for"], self.ontology)
                self.assertEqual((error, filters), (None, [{"step": 0, "attribute": "role", "value": "chủ tịch"}]))
        filters, _ = nl.filters_field({"filter": {"value": "thủ môn"}}, ["^plays_for"], self.ontology)
        self.assertEqual(filters[0]["attribute"], "position")

    def test_a_relation_that_cannot_be_filtered_gets_an_error_not_a_guess(self):
        _, error = nl.filters_field({"filter": {"value": "x"}}, ["^subsidiary_of"], self.ontology)
        self.assertIsNotNone(error)

    def test_known_attribute_on_the_wrong_relation_is_still_an_error(self):
        _, error = nl.filters_field({"filter": {"attribute": "position", "value": "thủ môn"}}, ["^works_for"], self.ontology)
        self.assertIn("position", error)


class FormerHolderTest(Mockb):
    """"cựu", "nguyên": graph chưa lọc theo thời gian; không bộ phân tích nào được trả người đang giữ chức."""

    ok = {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"],
          "filter": {"attribute": "role", "value": "chủ tịch"}, "explanation": "x"}

    def test_llm_that_drops_the_former_marker_is_stopped(self):
        for question in ("Ai là cựu chủ tịch của Vingroup?", "ai la nguyen chu tich vingroup"):
            with self.subTest(question):
                with self.assertRaises(nl.OutOfScope):
                    nl.parse(question, self.index, self.ontology, FakeClient(dict(self.ok)), mode="llm")

    def test_auto_does_not_hand_a_former_holder_question_to_the_llm(self):
        client = FakeClient(dict(self.ok))
        with self.assertRaises(nl.OutOfScope):
            nl.parse("Ai là cựu chủ tịch của Vingroup?", self.index, self.ontology, client)
        self.assertEqual(client.calls, [])

    def test_a_marker_that_belongs_to_another_word_does_not_stop_the_question(self):
        plan, _ = nl.parse("Nguyên Vingroup có ai là chủ tịch?", self.index, self.ontology, FakeClient(dict(self.ok)), mode="llm")
        self.assertEqual(plan.filters[0]["value"], "chủ tịch")

    def test_plain_question_passes_the_guard(self):
        plan, _ = nl.parse("Ai là chủ tịch của Vingroup?", self.index, self.ontology, FakeClient(dict(self.ok)), mode="llm")
        self.assertEqual(plan.chain, ["^works_for"])


class ReconcileFiltersTest(Mockb):
    """LLM chọn thực thể và chuỗi; bộ lọc lấy theo cụm chức vụ có trong câu hỏi và trong dữ liệu (nl.reconcile_filters)."""

    def parse(self, question, data, mode="llm"):
        return nl.parse(question, self.index, self.ontology, FakeClient(data), mode=mode)[0]

    works = {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"], "explanation": "x"}
    plays = {"intent": "relation", "entity": "Hà Nội FC", "entity_type": "Organization", "chain": ["^plays_for"], "explanation": "x"}

    def values(self, plan):
        return [(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in plan.filters]

    def test_a_filter_the_llm_left_out_is_added(self):
        plan = self.parse("Ai là hậu vệ của Hà Nội FC?", self.plays)
        self.assertEqual(self.values(plan), [(0, "position", "hau ve")])
        self.assertTrue(any("LLM bỏ sót" in n for n in plan.notes))

    def test_a_wrong_value_is_replaced_by_the_phrase_in_the_question(self):
        data = {**self.works, "filter": {"attribute": "role", "value": "phó tổng giám đốc"}}
        plan = self.parse("Ai là phó chủ tịch của Vingroup?", data)
        self.assertEqual(self.values(plan), [(0, "role", "pho chu tich")])
        self.assertTrue(any('LLM đề xuất "phó tổng giám đốc"' in n for n in plan.notes))

    def test_the_longer_value_in_the_question_wins_over_the_llms_shorter_one(self):
        data = {**self.works, "filter": {"attribute": "role", "value": "chủ tịch"}}
        plan = self.parse("Ai là chủ tịch hội đồng quản trị của Vingroup?", data)
        self.assertEqual(self.values(plan), [(0, "role", "chu tich hoi dong quan tri")])

    def test_a_correct_filter_is_left_alone_with_no_note(self):
        data = {**self.works, "filter": {"attribute": "role", "value": "Chủ tịch"}}
        plan = self.parse("Ai là chủ tịch của Vingroup?", data)
        self.assertEqual((self.values(plan), plan.notes), ([(0, "role", "chu tich")], []))

    def test_a_question_without_a_role_phrase_keeps_the_llm_plan(self):
        self.assertEqual(self.parse("Ai thi đấu cho Hà Nội FC?", self.plays).filters, [])

    def test_a_phrase_whose_relation_is_not_on_the_chain_adds_nothing(self):
        # "hậu vệ" là vị trí trên plays_for; chuỗi works_for không có bước nào mang nó: không gán bừa.
        self.assertEqual(self.parse("Ai là hậu vệ của Vingroup?", self.works).filters, [])

    def test_the_former_marker_stops_even_when_the_llm_gave_no_filter(self):
        with self.assertRaises(nl.OutOfScope):
            self.parse("Ai là cựu chủ tịch của Vingroup?", dict(self.works))

    def test_pick_and_the_auto_fallback_go_through_the_same_step(self):
        step = next(v["id"] for v in pick.vocabulary(self.ontology) if v["step"] == "^plays_for")
        data = {"intent": "relation", "entity": "Hà Nội FC", "entity_type": "Organization", "reading": "x", "steps": [step],
                "answer_type": "Person", "explanation": "x"}
        plan = self.parse("Ai là hậu vệ của Hà Nội FC?", data, mode="pick")
        self.assertEqual((plan.parser, self.values(plan)), ("pick", [(0, "position", "hau ve")]))

    def test_attribute_and_overview_plans_are_not_touched(self):
        plan = self.parse("Phạm Nhật Vượng bao nhiêu tuổi?", {"intent": "attribute", "entity": "Phạm Nhật Vượng",
                          "entity_type": "Person", "chain": [], "attribute": "age", "explanation": "x"})
        self.assertEqual((plan.intent, plan.filters), ("attribute", []))


class PromptHintTest(Mockb):
    def test_hints_are_the_most_common_values_in_the_data(self):
        hints = nl.filter_hints(self.index)
        self.assertIn("chủ tịch", hints["works_for", "role"])
        self.assertIn("huấn luyện viên", hints["plays_for", "position"])
        self.assertIn("thủ môn", hints["plays_for", "position"])
        self.assertTrue(all(len(v) <= nl.HINT_VALUES for v in hints.values()))

    def test_llm_prompt_lists_the_values_under_the_relation_that_holds_them(self):
        text = nl.ontology_prompt(self.ontology, nl.filter_hints(self.index))
        line = next(l for l in text.splitlines() if l.startswith("- plays_for"))
        self.assertIn("giá trị thường gặp", line)
        self.assertIn("huấn luyện viên", line)
        self.assertNotIn("giá trị thường gặp", nl.ontology_prompt(self.ontology))  # không có index thì không có gợi ý

    def test_pick_prompt_has_the_same_hints(self):
        text = pick.vocabulary_prompt(self.ontology, nl.filter_hints(self.index))
        self.assertIn("giá trị thường gặp: tiền vệ", text)

    def test_the_llm_receives_the_hints_when_parsing(self):
        client = FakeClient({"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"],
                             "explanation": "x"})
        nl.parse("Ai làm việc ở Vingroup?", self.index, self.ontology, client, mode="llm")
        self.assertIn("giá trị thường gặp", client.calls[0])


class PickFilterTest(Mockb):

    def test_filter_on_a_relation_without_that_attribute_is_an_error(self):
        data, error = nl.filters_field({"filter": {"attribute": "position", "value": "thủ môn"}}, ["^works_for"], self.ontology)
        self.assertEqual(data, [])
        self.assertIn("position", error)

    def test_filter_needs_a_chain(self):
        _, error = nl.filters_field({"filter": {"attribute": "role", "value": "chủ tịch"}}, [], self.ontology)
        self.assertIn("chain", error)

    def test_extra_words_copied_into_the_entity_are_dropped(self):
        plan, _ = self.parse({**self.base, "entity": "tập đoàn Vingroup", "filter": {"attribute": "role", "value": "chủ tịch"}})
        self.assertEqual(plan.entity, "Vingroup")

    def test_prompt_tells_the_llm_which_relations_can_be_filtered(self):
        _, client = self.parse({**self.base, "filter": None})
        self.assertIn("lọc được theo", client.calls[0])


class PickFilterTest(Mockb):
    def test_pick_prompt_marks_filterable_steps_and_teaches_the_field(self):
        text = pick.vocabulary_prompt(self.ontology)
        self.assertIn("lọc theo role (chức vụ)", text)
        self.assertIn("lọc theo position (vị trí)", text)
        self.assertIn('"filter"', pick.SYSTEM)

    def test_pick_plan_carries_the_filter(self):
        step = next(v["id"] for v in pick.vocabulary(self.ontology) if v["step"] == "^works_for")
        client = FakeClient({"intent": "relation", "entity": "tập đoàn Vingroup", "entity_type": "Company", "reading": "x",
                             "steps": [step], "answer_type": "Person", "explanation": "x",
                             "filter": {"attribute": "role", "value": "chủ tịch"}})
        plan = pick.pick_parse("Ai là chủ tịch tập đoàn Vingroup?", client, self.ontology, self.index)
        self.assertEqual((plan.entity, plan.chain, plan.parser), ("Vingroup", ["^works_for"], "pick"))
        self.assertEqual(plan.filters, [{"step": 0, "attribute": "role", "value": "chủ tịch"}])

    def test_pick_plan_without_filter_has_none(self):
        step = next(v["id"] for v in pick.vocabulary(self.ontology) if v["step"] == "^works_for")
        client = FakeClient({"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "reading": "x",
                             "steps": [step], "answer_type": "Person", "explanation": "x"})
        plan = pick.pick_parse("Ai làm việc ở Vingroup?", client, self.ontology, self.index)
        self.assertEqual(plan.filters, [])


class VocabularyCacheTest(unittest.TestCase):
    """Neo4jStore nhớ bảng giá trị lọc một lúc để không quét mọi cạnh ở mỗi câu hỏi (không cần database: giả _run)."""

    def make(self):
        db = store.Neo4jStore.__new__(store.Neo4jStore)
        db.calls = 0

        def run(query, **params):
            db.calls += 1
            if "RETURN type(r) AS relation" in query:
                return [{"relation": "works_for", "key": "chu tich", "count": 2, "value": "Chủ tịch"}] if "key_role" in query else []
            return []
        db._run = run
        return db

    def test_second_call_reads_the_memory_and_returns_a_copy(self):
        db = self.make()
        first = db.filter_values()
        used = db.calls
        second = db.filter_values()
        self.assertEqual(db.calls, used)
        self.assertEqual(first, second)
        second[0]["value"] = "đã sửa"
        self.assertEqual(db.filter_values()[0]["value"], "Chủ tịch")

    def test_clean_key_check_is_remembered_but_a_stale_one_is_not(self):
        db = self.make()
        db._run = lambda query, **params: [{"n": 0}]
        self.assertEqual(db.missing_filter_keys(), 0)
        db._run = lambda query, **params: self.fail("kết quả sạch phải được nhớ")
        self.assertEqual(db.missing_filter_keys(), 0)
        db.query = store.Neo4jStore.query.__get__(db)  # một lần ghi bỏ kết quả đã nhớ
        db._run = lambda query, **params: [{"n": 4}]
        db.query("MATCH (n) SET n.x = 1")
        self.assertEqual(db.missing_filter_keys(), 8)  # hai thuộc tính, mỗi thuộc tính 4 cạnh
        db._run = lambda query, **params: [{"n": 0}]  # nạp lại xong: dùng được ngay, không đợi hết hạn
        self.assertEqual(db.missing_filter_keys(), 0)

    def test_a_write_or_reset_or_expiry_forces_a_fresh_read(self):
        db = self.make()
        db.filter_values()
        used = db.calls
        db.query("MATCH (n) SET n.x = 1")
        db.filter_values()
        self.assertGreater(db.calls, used)
        used = db.calls
        db.FILTER_TTL = 0
        db.filter_values()
        self.assertGreater(db.calls, used)


class ShownAttributeTest(Mockb):
    """"Tuổi của chủ tịch Vingroup": chuỗi + bộ lọc tìm ra người, thuộc tính hiện trên từng người (không bỏ rơi chữ "tuổi")."""

    def parse(self, question):
        return nl.rule_parse(question, self.index, self.ontology)

    def test_rules_keep_the_attribute_next_to_the_chain_and_the_filter(self):
        for question in ("Tuổi của chủ tịch tập đoàn Vingroup", "Chủ tịch Vingroup bao nhiêu tuổi?", "Tuổi của chủ tịch Vingroup là bao nhiêu"):
            with self.subTest(question):
                plan = self.parse(question)
                self.assertEqual((plan.intent, plan.chain, plan.attribute), ("relation", ["^works_for"], "age"))
                self.assertEqual([edgefilter.key(f["value"]) for f in plan.filters], ["chu tich"])
                self.assertIn("hiển thị tuổi của kết quả", plan.explanation)

    def test_attribute_of_the_people_found_through_a_chain_without_a_filter(self):
        plan = self.parse("Năm sinh của những người làm việc ở Vingroup")
        self.assertEqual((plan.chain, plan.attribute, plan.filters), (["^works_for"], "birth", []))

    def test_no_attribute_when_the_question_does_not_ask_for_one(self):
        for question in ("Ai là chủ tịch Vingroup?", "Ai làm việc ở Vingroup?", "Phạm Nhật Vượng làm việc ở đâu?"):
            with self.subTest(question):
                self.assertIsNone(self.parse(question).attribute)

    def test_a_word_inside_the_entity_name_is_not_an_attribute(self):
        # "Cải lương" chứa "lương"; "Lương Duy Cương" là tên người.
        self.assertIsNone(self.parse("Ai làm việc ở Nhà hát Cải lương Việt Nam?").attribute)
        plan = self.parse("Tuổi của chủ tịch Nhà hát Cải lương Việt Nam")
        self.assertEqual(plan.attribute, "age")
        self.assertEqual(self.parse("Lương Duy Cương sinh năm nào?").attribute, "birth")

    def test_a_question_that_only_names_the_entity_and_an_attribute_is_unchanged(self):
        plan = self.parse("Phạm Nhật Vượng bao nhiêu tuổi?")
        self.assertEqual((plan.intent, plan.chain, plan.attribute), ("attribute", [], "age"))

    def test_path_cypher_returns_the_attributes_only_when_asked(self):
        params = {query.NODE_ID_PARAM: "x"}
        plain = query.chain_to_path_cypher(["^works_for"], params, self.ontology)
        with_attributes = query.chain_to_path_cypher(["^works_for"], params, self.ontology, with_attributes=True)
        self.assertNotIn("attributes_json", plain)
        self.assertIn("coalesce(t.profile_json, t.attributes_json) AS attributes_json", with_attributes)

    def run_plan(self, plan, records):
        out = {"plan": plan.as_dict(), "start": {"node_type": "Company", "node_id": "c1", "name": "Công ty"}, "notes": []}
        fake = type("S", (), {"read": lambda s, c, p=None: records, "missing_filter_keys": lambda s: 0})()
        engine._run_plan(out, plan, fake, self.ontology, "c1", 50, 3)
        return out

    @staticmethod
    def record(node_id, name, attributes):
        return {"node_id": node_id, "name": name, "node_type": "Person", "support": 1, "confidence": 1.0, "paths": [], "role_0_values": ["Chủ tịch"],
                "attributes_json": json.dumps(attributes)}

    def plan(self, attribute="age"):
        return nl.Plan("Công ty", ["^works_for"], "rules", attribute=attribute,
                       filters=[{"step": 0, "attribute": "role", "value": "chủ tịch"}])

    def test_each_row_shows_the_attribute_and_nodes_without_it_show_none(self):
        today = datetime.date.today().year
        out = self.run_plan(self.plan(), [self.record("a", "A", {"birth_year": 1968}), self.record("b", "B", {})])
        rows = {r["name"]: r["attribute"] for r in out["result"]["rows"]}
        self.assertEqual(rows, {"A": today - 1968, "B": None})
        self.assertEqual(out["result"]["shown"], {"key": "age", "label": "tuổi", "found": 1, "derived": True, "as_of_year": today})
        self.assertTrue(any("chưa tính theo ngày sinh" in n for n in out["notes"]))
        self.assertIn("attributes_json", out["result"]["cypher"])

    def test_birth_year_is_shown_as_stored_without_a_derivation_note(self):
        out = self.run_plan(self.plan("birth"), [self.record("a", "A", {"birth_year": 1968})])
        self.assertEqual(out["result"]["rows"][0]["attribute"], 1968)
        self.assertEqual(out["notes"], [])

    def test_no_node_has_the_attribute_says_so_instead_of_leaving_blanks_unexplained(self):
        out = self.run_plan(self.plan(), [self.record("a", "A", {}), self.record("b", "B", {"revenue": 1})])
        self.assertTrue(any("graph không có tuổi của các node kết quả" in n for n in out["notes"]), out["notes"])

    def test_plan_without_attribute_has_no_attribute_column_or_note(self):
        out = self.run_plan(self.plan(attribute=None), [self.record("a", "A", {"birth_year": 1968})])
        self.assertNotIn("attribute", out["result"]["rows"][0])
        self.assertIsNone(out["result"]["shown"])
        self.assertNotIn("attributes_json", out["result"]["cypher"])

    def test_llm_relation_plan_can_carry_the_attribute(self):
        data = {"intent": "relation", "entity": "Vingroup", "entity_type": "Company", "chain": ["^works_for"], "attribute": "age",
                "filter": {"attribute": "role", "value": "chủ tịch"}, "explanation": "x"}
        plan, _ = nl.parse("Tuổi của chủ tịch Vingroup?", self.index, self.ontology, FakeClient(data), mode="llm")
        self.assertEqual((plan.intent, plan.chain, plan.attribute), ("relation", ["^works_for"], "age"))
        plan, _ = nl.parse("Ai là chủ tịch Vingroup?", self.index, self.ontology, FakeClient({**data, "attribute": None}), mode="llm")
        self.assertIsNone(plan.attribute)

    def test_pick_prompt_teaches_the_field(self):
        self.assertIn('"attribute": "age"', pick.vocabulary_prompt(self.ontology))


class EngineFilterTest(Mockb):
    """Phần của engine không cần database: so khớp phương án khác dạng cũ và dạng mới."""

    def test_alternative_forms(self):
        self.assertEqual(engine._alternative(["works_for"]), (["works_for"], [], []))
        filters = [{"step": 0, "attribute": "role", "value": "x"}]
        self.assertEqual(engine._alternative({"chain": ["^works_for"], "filters": filters}), (["^works_for"], filters, []))
        genders = [{"step": 0, "attribute": "gender", "value": "nữ"}]
        self.assertEqual(engine._alternative({"chain": ["spouse_of"], "node_filters": genders}), (["spouse_of"], [], genders))

    def run_plan(self, responder, plan, stale=0):
        calls = []

        class Fake:
            def read(self_, cypher, params=None):
                calls.append((cypher, params))
                return responder(cypher, params)

            def missing_filter_keys(self_):
                return stale
        out = {"plan": plan.as_dict(), "start": {"node_type": "Company", "node_id": "c1", "name": "Công ty"}, "notes": []}
        engine._run_plan(out, plan, Fake(), self.ontology, "c1", 50, 3)
        return out, calls

    def plan(self, chain=("^works_for",), filters=None, alternatives=()):
        return nl.Plan("Công ty", list(chain), "rules", filters=filters if filters is not None else
                       [{"step": 0, "attribute": "role", "value": "chủ tịch"}], alternatives=list(alternatives))

    @staticmethod
    def record(node_id, name, values):
        return {"node_id": node_id, "name": name, "node_type": "Person", "support": 1, "confidence": 1.0, "paths": [], "role_0_values": values}

    def test_rows_carry_the_real_value_and_the_filter_goes_in_the_parameters(self):
        out, calls = self.run_plan(lambda c, p: [self.record("p1", "A", ["Chủ tịch Hội đồng quản trị"])], self.plan())
        result = out["result"]
        self.assertEqual(result["rows"][0]["filter_values"], {"role": ["Chủ tịch Hội đồng quản trị"]})
        self.assertEqual(result["params"]["role_0"], "chu tich")
        self.assertEqual(calls[0][1]["role_0"], "chu tich")
        self.assertEqual(result["answer_params"], {"node_id": "c1", "role_0": "chu tich"})
        self.assertIn("key_role", result["answer_cypher"])
        self.assertEqual(result["filters"], self.plan().filters)

    def test_inlined_text_of_the_result_fills_the_filter_value(self):
        out, _ = self.run_plan(lambda c, p: [self.record("p1", "A", ["Chủ tịch"])], self.plan())
        text = query.inline_params(out["result"]["cypher"], out["result"]["params"])
        self.assertIn("key_role = 'chu tich'", text)
        self.assertNotIn("$", text)

    def test_plan_without_filters_has_no_filter_columns(self):
        out, calls = self.run_plan(lambda c, p: [{"node_id": "p1", "name": "A", "node_type": "Person", "support": 1, "confidence": 1.0,
                                                  "paths": []}], self.plan(filters=[]))
        self.assertNotIn("filter_values", out["result"]["rows"][0])
        self.assertNotIn("key_", calls[0][0])

    def test_old_database_stops_a_filtered_query_before_running_it(self):
        with self.assertRaises(engine.StaleDatabase):
            self.run_plan(lambda c, p: self.fail("không được chạy truy vấn"), self.plan(), stale=5)
        # câu không lọc không cần khóa lọc nên vẫn chạy được trên database cũ
        out, _ = self.run_plan(lambda c, p: [], self.plan(filters=[]), stale=5)
        self.assertEqual(out["result"]["rows"], [])

    def test_empty_filtered_result_lists_what_the_node_does_have(self):
        def responder(cypher, params):
            if "RETURN r.attr_role AS value" in cypher:
                return [{"value": "Phó Chủ tịch", "n": 3}, {"value": None, "n": 2}, {"value": "Giám đốc", "n": 1}]
            return []
        out, _ = self.run_plan(responder, self.plan())
        note = " ".join(out["notes"])
        self.assertIn('chức vụ "chủ tịch"', note)
        self.assertIn("Phó Chủ tịch (3)", note)
        self.assertIn("Giám đốc (1)", note)
        self.assertIn("2 cạnh không ghi chức vụ", note)

    def test_empty_filtered_result_when_the_node_has_no_such_edge_says_so(self):
        out, _ = self.run_plan(lambda c, p: [], self.plan())
        self.assertTrue(any("không có cạnh works_for nào" in n for n in out["notes"]), out["notes"])

    def test_achievement_label_on_participates_in(self):
        plan = self.plan(chain=("^participates_in",), filters=[{"step": 0, "attribute": "role", "value": "huy chương vàng"}])
        out, _ = self.run_plan(lambda c, p: [{"value": "huy chương bạc", "n": 2}] if "RETURN r.attr_role" in c else [], plan)
        self.assertIn('thành tích "huy chương vàng"', " ".join(out["notes"]))

    def test_alternative_with_its_own_filter_is_tried_when_the_first_reading_is_empty(self):
        other = {"chain": ["^participates_in"], "filters": [{"step": 0, "attribute": "role", "value": "huy chương vàng"}]}

        def responder(cypher, params):
            if "participates_in" in cypher:
                return [{"node_id": "p2", "name": "B", "node_type": "Person", "support": 1, "confidence": 1.0, "paths": [],
                         "role_0_values": ["huy chương vàng"]}]
            return []
        plan = self.plan(alternatives=[other])
        out = {"plan": plan.as_dict(), "start": {"node_type": "Event", "node_id": "c1", "name": "x"}, "notes": []}
        fake = type("S", (), {"read": lambda s, c, p=None: responder(c, p), "missing_filter_keys": lambda s: 0})()
        engine._run_plan(out, plan, fake, self.ontology, "c1", 50, 3)
        self.assertEqual([r["name"] for r in out["result"]["rows"]], ["B"])
        self.assertEqual(out["plan"]["chain"], ["^participates_in"])
        self.assertEqual(out["plan"]["filters"], other["filters"])
        self.assertTrue(any("cách hiểu khác" in n for n in out["notes"]))

    def test_old_database_is_reported_with_the_way_to_fix_it(self):
        class Old(store.MemoryStore):
            def missing_filter_keys(self):
                return 12
        with self.assertRaises(engine.StaleDatabase) as raised:
            engine.check_filter_columns(Old())
        self.assertIn("12", str(raised.exception))
        self.assertIn("load", str(raised.exception))

    def test_a_current_database_passes_the_check(self):
        engine.check_filter_columns(store.MemoryStore())


if __name__ == "__main__":
    unittest.main()


class EmptyResultContextTest(unittest.TestCase):
    """Chuỗi không có kết quả: engine kèm các quan hệ đang có quanh node xuất phát (để vẽ), không tính là đáp án."""

    @classmethod
    def setUpClass(cls):
        cls.ontology = load_ontology(Path(__file__).resolve().parents[3] / "ontology")

    def run_plan(self, neighbours):
        plan = nl.Plan(intent="relation", entity="A", chain=["spouse_of"], parser="rules")

        class Store:
            def read(self, cypher, params=None):
                if "hidden" in cypher:
                    return [{"hidden": 0}]
                if "spouse_of" in cypher:
                    return []
                if "RETURN n" in cypher:
                    return []
                return neighbours

        out = {"plan": plan.as_dict(), "start": {"node_type": "Person", "node_id": "a", "name": "A"}, "notes": []}
        engine._run_plan(out, plan, Store(), self.ontology, "a", 50, 3)
        return out["result"]

    def test_empty_chain_result_carries_the_neighbourhood(self):
        neighbour = {"node_id": "o", "name": "Công ty O", "node_type": "Organization", "relation": "works_for",
                     "outgoing": True, "confidence": 0.9, "paths": []}
        result = self.run_plan([neighbour])
        self.assertEqual(result["rows"], [])
        self.assertEqual([r["name"] for r in result["context"]["rows"]], ["Công ty O"])

    def test_no_context_when_the_node_has_no_relation(self):
        self.assertNotIn("context", self.run_plan([]))
