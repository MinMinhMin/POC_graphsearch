"""Test khung bộ gold. Không cần data/branch_B.jsonl."""
import json
import tempfile
import unittest
from pathlib import Path

from contract import ids
from src.graph import gold

PERSON = {"id": "r-1", "canonical_name": "Nguyễn Văn A (cầu thủ)", "aliases": [],
          "description": "Nguyễn Văn A là tiền vệ. Anh thi đấu cho câu lạc bộ Hoàng Anh Gia Lai từ năm 2015.",
          "attrs": {"path": f"B › {gold.PERSON_L1} › Vận động viên & huấn luyện viên thể thao"}}


class GoldTest(unittest.TestCase):
    def test_record_type_from_path_and_flags(self):
        self.assertEqual(gold.record_type(PERSON, None), "Person")
        school = {"attrs": {"path": "B › Học tập & Giáo dục › Trường phổ thông › THPT"}}
        self.assertEqual(gold.record_type(school, None), "School")
        self.assertIsNone(gold.record_type(PERSON, {"flags": "", "node_type": "Event"}))
        self.assertEqual(gold.record_type(school, {"flags": "composite_name", "node_type": ""}), "Person")

    def test_mention_sentence_is_verbatim(self):
        targets = gold.CLUSTERS["football"]["targets"]
        (field, evidence, name, node_type), = gold.find_mentions(PERSON, targets)
        self.assertEqual((field, name, node_type), ("description", "Hoàng Anh Gia Lai", "Organization"))
        self.assertIn(evidence, PERSON["description"])
        self.assertTrue(evidence.startswith("Anh thi đấu"))

    def test_alias_needs_word_boundary(self):
        record = dict(PERSON, description="Anh làm ở HAGLX.")
        self.assertEqual(gold.find_mentions(record, gold.CLUSTERS["football"]["targets"]), [])

    def test_proposals(self):
        self.assertEqual(gold.propose("football", "Person", "Anh thi đấu cho HAGL", "Hoàng Anh Gia Lai")[0],
                         "plays_for")
        self.assertEqual(gold.propose("vingroup", "Person", "Bà là Phó Chủ tịch Vingroup", "Vingroup")[:2],
                         ("works_for", "Phó Chủ tịch"))
        self.assertEqual(gold.propose("music", "Person", "Anh tốt nghiệp Nhạc viện Hà Nội", "x")[0], "studied_at")
        self.assertEqual(gold.propose("vingroup", "School", "Trường thuộc hệ thống Vinschool", "Vinschool")[0],
                         "part_of")
        self.assertIsNone(gold.propose("vingroup", "Person", "Ảnh chụp tại Vinhomes", "Vinhomes")[0])

    def test_draft_becomes_contract_edge(self):
        relations = {r["name"]: r for r in gold.ontology()[2]}
        draft = {"relation_type": "plays_for", "role": None, "position": "tiền vệ", "start_date": "2015",
                 "end_date": None, "source": {"record_id": "r-1"},
                 "target": {"name": "Hoàng Anh Gia Lai", "node_type": "Organization"},
                 "record_id": "r-1", "field": "description", "evidence": "Anh thi đấu cho câu lạc bộ"}
        edge = gold.draft_to_edge(draft, relations, "2026-12-03")
        self.assertEqual(edge["target"]["mention_id"], ids.mention_id("Organization", "Hoàng Anh Gia Lai"))
        self.assertEqual(edge["attributes"], {"position": "tiền vệ", "start_date": "2015", "end_date": None})
        self.assertEqual(edge["provenance"]["method"], "manual")

    def test_promote_rejects_unknown_relation_and_keeps_manual_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            gold.write_yaml(out / "relation_types.yaml", gold.ontology()[2], "")
            manual = {"relation_type": "spouse_of", "source": {"record_id": "a"}, "target": {"record_id": "b"},
                      "attributes": {}, "provenance": {}}
            gold.write_jsonl(out / "edges.manual.jsonl", [manual])
            draft = {"draft_id": "d0001", "accept": True, "relation_type": None}
            gold.write_jsonl(out / "drafts.jsonl", [draft])
            self.assertEqual(gold.main(["promote", "--out", tmp]), 1)
            self.assertFalse((out / "edges.jsonl").exists())
            gold.write_jsonl(out / "drafts.jsonl", [dict(draft, accept=False)])
            self.assertEqual(gold.main(["promote", "--out", tmp]), 0)
            rows = [json.loads(line) for line in (out / "edges.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(rows, [manual])

    def test_skeleton_does_not_overwrite_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "drafts.jsonl").write_text("{}\n", encoding="utf-8")
            self.assertEqual(gold.main(["skeleton", "--out", tmp, "--data", "không-có-file"]), 1)
            self.assertEqual((Path(tmp) / "drafts.jsonl").read_text(encoding="utf-8"), "{}\n")


if __name__ == "__main__":
    unittest.main()
