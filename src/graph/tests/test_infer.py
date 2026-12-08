"""Test suy cấp trên / cấp dưới qua tổ chức (src/graph/infer.py). Không cần database: dòng Cypher giả."""
import json
import unittest

from src.graph import infer


def edge(role=None, end_date=None):
    return json.dumps({"role": role, "end_date": end_date, "start_date": None}, ensure_ascii=False)


def row(person, org="FPT", start_role="Chủ tịch Hội đồng quản trị FPT", role=None, end_date=None, conf=0.9):
    return {"org_id": f"o:{org}", "org": org, "node_id": f"p:{person}", "name": person, "node_type": "Person",
            "start_attributes": edge(start_role), "other_attributes": edge(role, end_date),
            "start_confidence": 0.6, "other_confidence": conf}


class RoleRankTest(unittest.TestCase):
    def test_ranks_from_lexicon(self):
        cases = {"chủ tịch Hội đồng quản trị của FPT": 1, "Phó Chủ tịch HĐQT": 2, "Tổng Giám đốc FPT": 2,
                 "Phó Tổng Giám đốc FPT": 3, "Giám đốc Công nghệ (CTO": 3, "lãnh đạo cấp cao": 3, "Hiệu trưởng": 1,
                 "Trưởng khoa Quản trị Kinh doanh": None, "quản lý": None, "": None, None: None}
        for role, rank in cases.items():
            with self.subTest(role=role):
                self.assertEqual(infer.role_rank(role), rank)

    def test_former_roles_are_not_current(self):
        self.assertIsNone(infer.current_role(edge("Tổng Giám đốc FPT", end_date="2012")))
        self.assertIsNone(infer.current_role(edge("nguyên Chủ tịch FPT")))
        self.assertIsNone(infer.current_role(edge("cựu Tổng giám đốc")))
        self.assertEqual(infer.current_role(edge("Tổng Giám đốc FPT")), "Tổng Giám đốc FPT")
        self.assertEqual(infer.current_role({"role": "Chủ tịch"}), "Chủ tịch")

    def test_direction_only_for_one_superior_step(self):
        self.assertEqual(infer.direction(["superior_of"]), "down")
        self.assertEqual(infer.direction(["^superior_of"]), "up")
        self.assertIsNone(infer.direction(["superior_of", "superior_of"]))
        self.assertIsNone(infer.direction(["works_for"]))
        self.assertIn("works_for|member_of", infer.cypher("down").split("->")[0])
        self.assertIn("works_for|member_of", infer.cypher("up").split("<-")[1])


class ClassifyTest(unittest.TestCase):
    def names(self, rows):
        return [(r["name"], r["basis"]) for r in rows]

    def test_chairman_sees_lower_ranks_then_unknown_roles(self):
        records = [row("Nam", role="Tổng Giám đốc FPT"), row("Thành", role="Phó Tổng Giám đốc FPT"),
                   row("Dũng"), row("Anh", role="Tổng Giám đốc FPT", end_date="2012")]
        rows, kept = infer.classify(records, "down")
        self.assertEqual(self.names(rows), [("Nam", "lower_rank"), ("Thành", "lower_rank"),
                                            ("Anh", "unknown_role"), ("Dũng", "unknown_role")])
        self.assertEqual(kept, [0, 1, 2, 3])
        self.assertEqual(rows[0]["via"][0]["start_role"], "Chủ tịch Hội đồng quản trị FPT")

    def test_same_or_higher_rank_is_not_a_subordinate(self):
        records = [row("A", start_role="Tổng Giám đốc", role="Tổng giám đốc điều hành"),
                   row("B", start_role="Tổng Giám đốc", role="Chủ tịch HĐQT"),
                   row("C", start_role="Tổng Giám đốc", role="Giám đốc tài chính")]
        rows, _ = infer.classify(records, "down")
        self.assertEqual(self.names(rows), [("C", "lower_rank")])

    def test_unknown_roles_need_a_head_of_the_organisation(self):
        records = [row("X", start_role="Giám đốc khối"), row("Y", start_role="Giám đốc khối", role="Nhân viên")]
        rows, _ = infer.classify(records, "down")
        self.assertEqual(self.names(rows), [("Y", "lower_rank")])
        # người được hỏi không có chức vụ nào so được: không suy ai
        self.assertEqual(infer.classify([row("Z", start_role="Trưởng khoa", role="Nhân viên")], "down")[0], [])

    def test_superiors(self):
        records = [row("Chủ tịch", start_role="Phó Tổng Giám đốc", role="Chủ tịch HĐQT"),
                   row("TGĐ", start_role="Phó Tổng Giám đốc", role="Tổng Giám đốc"),
                   row("Đồng cấp", start_role="Phó Tổng Giám đốc", role="Phó Tổng Giám đốc"),
                   row("Không rõ", start_role="Phó Tổng Giám đốc")]
        rows, _ = infer.classify(records, "up")
        self.assertEqual(self.names(rows), [("Chủ tịch", "higher_rank"), ("TGĐ", "higher_rank")])
        # chưa rõ chức vụ của người được hỏi: chỉ người đứng đầu tổ chức
        rows, _ = infer.classify([row("Chủ tịch", start_role=None, role="Chủ tịch"),
                                  row("Giám đốc", start_role=None, role="Giám đốc")], "up")
        self.assertEqual(self.names(rows), [("Chủ tịch", "head_of_org")])

    def test_excluded_people_and_several_organisations(self):
        records = [row("Nam", role="Tổng Giám đốc"), row("Nam", org="FPT Software", start_role="Chủ tịch", role="Chủ tịch"),
                   row("Hoa", role="Giám đốc")]
        rows, kept = infer.classify(records, "down", exclude={"p:Hoa"})
        self.assertEqual(self.names(rows), [("Nam", "lower_rank")])
        self.assertEqual([v["org"] for v in rows[0]["via"]], ["FPT"])  # ở FPT Software cùng bậc: không tính
        self.assertEqual(kept, [0])

    def test_confidence_is_the_weaker_edge_of_the_best_path(self):
        rows, _ = infer.classify([row("Nam", role="Tổng Giám đốc", conf=0.99)], "down")
        self.assertEqual(rows[0]["confidence"], 0.6)


if __name__ == "__main__":
    unittest.main()
