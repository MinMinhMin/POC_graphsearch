"""src/ui/data.py: dữ liệu cho khung xem kết quả, sơ đồ và bằng chứng (không cần Streamlit hay Neo4j)."""
import json
import unittest
from pathlib import Path

from contract.validate import load_ontology
from src.ui import data

ONTOLOGY = load_ontology(Path(__file__).resolve().parents[3] / "ontology")


def node(node_id, name, node_type="Person", aliases=()):
    return {"node_id": node_id, "name": name, "node_type": node_type, "aliases": list(aliases)}


def provenance(sentence, record="r1", field="description", confidence=0.9):
    return {"record_id": record, "field": field, "evidence": sentence, "method": "model", "confidence": confidence}


def edge(edge_id, relation, source, target, sentence="câu", **attributes):
    return {"id": edge_id, "relation_type": relation, "source_id": source, "target_id": target,
            "attributes": attributes, "provenance": [provenance(sentence)]}


def record(edge_id, relation, outgoing, other, name, node_type="Person", sentence="câu", **attributes):
    return {"edge_id": edge_id, "relation": relation, "outgoing": outgoing, "node_id": other, "name": name,
            "node_type": node_type, "aliases": [], "attributes_json": json.dumps(attributes),
            "provenance_json": json.dumps([provenance(sentence)]), "confidence": 0.9}


def marked(parts, kind):
    return [text for text, found in parts if found == kind]


class SegmentsTest(unittest.TestCase):
    def test_names_asked_word_and_text_are_kept_apart(self):
        sentence = "Ông A là người sáng lập và Chủ tịch Tập đoàn Vin."
        parts = data.segments(sentence, ["Ông A"], ["Vin"], asked=["chủ tịch"])
        self.assertEqual("".join(text for text, _ in parts), sentence)
        self.assertEqual((marked(parts, "s"), marked(parts, "t"), marked(parts, "q")), (["Ông A"], ["Vin"], ["Chủ tịch"]))

    def test_only_whole_words_and_name_without_brackets(self):
        parts = data.segments("Việt Nam và Nam Định.", ["Nam (quê)"], [])
        self.assertEqual(marked(parts, "s"), ["Nam", "Nam"])
        self.assertEqual(marked(data.segments("Vinschool", ["Vin"]), "s"), [])


class PathViewTest(unittest.TestCase):
    def result(self, nodes, edges, rows):
        return {"graph": {"nodes": nodes, "edges": edges}, "rows": [{"node_id": i, "confidence": 0.9} for i in rows]}

    def test_two_steps_keep_only_paths_that_reach_a_result(self):
        start = node("o", "Công ty mẹ", "Organization")
        nodes = [start, node("c", "Công ty con", "Organization"), node("d", "Công ty cụt", "Organization"), node("p", "Người A")]
        edges = [edge("e1", "subsidiary_of", "c", "o"), edge("e2", "subsidiary_of", "d", "o"),
                 edge("e3", "works_for", "p", "c")]
        view = data.path_view(self.result(nodes, edges, ["p"]), start, ["^subsidiary_of", "^works_for"], ONTOLOGY)
        slots = [[s["node"] for s in column["groups"][0]["slots"]] for column in view["columns"]]
        self.assertEqual(slots, [["o"], ["c"], ["p"]])
        self.assertEqual(view["items"][0]["edges"], ["e1", "e3"])
        self.assertEqual({link["forward"] for link in view["links"]}, {False})  # cạnh thật đi ngược chiều đọc
        self.assertEqual(set(view["edges"]), {"e1", "e3"})

    def test_symmetric_relation_is_followed_in_either_direction(self):
        start = node("a", "A")
        view = data.path_view(self.result([start, node("b", "B")], [edge("e", "spouse_of", "b", "a")], ["b"]),
                              start, ["spouse_of"], ONTOLOGY)
        self.assertEqual(view["items"][0]["edges"], ["e"])

    def test_filter_value_is_marked_and_shown_on_the_row(self):
        start = node("o", "Vin", "Organization")
        result = self.result([start, node("p", "Người A")],
                             [edge("e", "works_for", "p", "o", "Người A là Phó Chủ tịch Vin.", role="Phó Chủ tịch")], ["p"])
        result["rows"][0]["filter_values"] = {"role": ["Phó Chủ tịch"]}
        view = data.path_view(result, start, ["^works_for"], ONTOLOGY,
                              [{"step": 0, "attribute": "role", "value": "phó chủ tịch"}])
        self.assertEqual(view["items"][0]["meta"], ["Phó Chủ tịch"])
        self.assertEqual(marked(view["edges"]["e"]["evidence"][0]["segments"], "q"), ["Phó Chủ tịch"])
        self.assertEqual(view["edges"]["e"]["facts"], [["Chức vụ", "Phó Chủ tịch"]])


class StarViewTest(unittest.TestCase):
    records = [record("e1", "subsidiary_of", False, "c1", "Con 1", "Organization"),
               record("e2", "subsidiary_of", False, "c2", "Con 2", "Organization"),
               record("e3", "works_for", False, "p1", "Người 1", role="Giám đốc"),
               record("e4", "works_for", False, "p2", "Người 2"),
               record("e5", "owns", False, "p3", "Người 3", sentence="Người 3 là Chủ tịch."),
               record("e6", "located_in", True, "l", "Hà Nội", "Location")]
    start = node("o", "Vin", "Organization")

    def test_incoming_left_outgoing_right(self):
        view = data.star_view(self.start, self.records)
        self.assertEqual([c["head"] for c in view["columns"]], ["Đi vào node này", None, "Đi ra từ node này"])
        self.assertEqual(view["edges"]["e6"]["source"], "o")
        self.assertEqual(view["edges"]["e3"]["target"], "o")
        self.assertEqual(len(view["items"]), 6)

    def test_wanted_type_first_and_asked_relation_after_others(self):
        view = data.star_view(self.start, self.records, first_types=["Person"], last_relations={"works_for"})
        order = list(dict.fromkeys(view["edges"][item["edges"][0]]["relation"] for item in view["items"]))
        self.assertEqual(order[:2], ["owns", "works_for"])

    def test_mentions_counts_relations_whose_sentence_has_the_word(self):
        self.assertEqual(data.mentions(self.records, "chủ tịch"), 1)
        self.assertEqual(data.mentions(self.records, "chủ"), 1)
        self.assertEqual(data.mentions(self.records, "tị"), 0)


class InferredViewTest(unittest.TestCase):
    def test_columns_groups_and_evidence_trail(self):
        start = node("b", "Bình")
        inferred = {
            "direction": "down",
            "graph": {"nodes": [start, node("fpt", "FPT", "Organization"), node("n", "Nam"), node("d", "Dũng")],
                      "edges": [edge("e1", "works_for", "b", "fpt", role="Chủ tịch HĐQT"),
                                edge("e2", "works_for", "n", "fpt", role="Tổng Giám đốc"),
                                edge("e3", "works_for", "d", "fpt")]},
            "rows": [{"node_id": "n", "name": "Nam", "label": "chức vụ thấp hơn", "confidence": 0.6,
                      "via": [{"org_id": "fpt", "org": "FPT", "start_role": "Chủ tịch HĐQT", "role": "Tổng Giám đốc"}]},
                     {"node_id": "d", "name": "Dũng", "label": "cùng tổ chức, chưa rõ chức vụ hiện tại", "confidence": 0.6,
                      "via": [{"org_id": "fpt", "org": "FPT", "start_role": "Chủ tịch HĐQT", "role": None}]}]}
        view = data.inferred_view(inferred, start)
        self.assertEqual([c["head"] for c in view["columns"]], [None, "Tổ chức", "cấp dưới (suy ra)"])
        self.assertEqual([g["head"] for g in view["columns"][2]["groups"]],
                         ["chức vụ thấp hơn", "cùng tổ chức, chưa rõ chức vụ hiện tại"])
        nam, dung = view["items"]
        self.assertEqual((nam["edges"], nam["meta"]), (["e1", "e2"], ["Tổng Giám đốc · FPT"]))
        self.assertEqual(dung["meta"], ["chưa rõ chức vụ · FPT"])
        self.assertEqual({(l["from"], l["to"], l["forward"]) for l in view["links"]},
                         {("0:b", "1:fpt", True), ("1:fpt", "2:n", False), ("1:fpt", "2:d", False)})
        self.assertTrue(view["grouped"])


if __name__ == "__main__":
    unittest.main()
