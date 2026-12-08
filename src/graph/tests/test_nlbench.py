"""Test bộ câu hỏi tiếng Việt (eval/graph/bench) và bộ chấm nlbench.

Phần không cần database: cấu trúc và độ phủ của bộ câu hỏi, đáp án còn khớp graph silver, gán nhãn lỗi.
Phần hồi quy trên Neo4j thật (chế độ rules, so với baseline đã lưu) chỉ chạy khi đặt NEO4J_TEST=1; test này
không xóa database, mỗi bộ (silver, mockb) chỉ chạy khi database đang chứa đúng dataset của bộ đó.
"""
import importlib.util
import json
import os
import sys
import unicodedata
import unittest
from collections import defaultdict
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import nlbench, query

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "eval" / "graph" / "bench"
SILVER = ROOT / "eval" / "graph" / "silver"


def load_make_bench():
    spec = importlib.util.spec_from_file_location("make_bench", BENCH / "make_bench.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QUESTIONS = yaml.safe_load((BENCH / "questions.yaml").read_text(encoding="utf-8"))
MOCKB = ROOT / "eval" / "graph" / "mockb"
MOCKB_QUESTIONS = yaml.safe_load((BENCH / "mockb" / "questions.yaml").read_text(encoding="utf-8"))


class QuestionSetTest(unittest.TestCase):
    def test_size_is_first_batch(self):
        self.assertTrue(40 <= len(QUESTIONS) <= 60, len(QUESTIONS))
        self.assertEqual(len({q["id"] for q in QUESTIONS}), len(QUESTIONS))
        self.assertEqual(len({q["question"] for q in QUESTIONS}), len(QUESTIONS))

    def test_variants_of_a_group_share_split_and_answer(self):
        groups = defaultdict(list)
        for q in QUESTIONS:
            groups[q["group"]].append(q)
        for group, items in groups.items():
            with self.subTest(group):
                for field in ("split", "kind", "chain", "start", "expected"):
                    self.assertEqual(len({json.dumps(q[field]) for q in items}), 1, field)

    def test_both_splits_cover_every_kind(self):
        seen = {(q["kind"], q["split"]) for q in QUESTIONS}
        for kind in ("answer", "empty", "ambiguous", "out_of_scope"):
            for split in ("dev", "test"):
                self.assertIn((kind, split), seen)

    def test_coverage(self):
        answerable = [q for q in QUESTIONS if q["kind"] in ("answer", "empty")]
        self.assertEqual({q["hops"] for q in answerable}, {1, 2, 3})
        self.assertEqual({q["direction"] for q in answerable}, {"forward", "reverse", "mixed"})
        self.assertGreaterEqual({q["variant"] for q in QUESTIONS}, {"dau", "khong_dau", "alias"})
        self.assertTrue(any(q["kind"] == "empty" and q["chain"] for q in QUESTIONS))
        self.assertTrue(all(len(q["start"]) >= 2 for q in QUESTIONS if q["kind"] == "ambiguous"))
        self.assertTrue(all(not q["start"] and not q["chain"] for q in QUESTIONS if q["kind"] == "out_of_scope"))
        self.assertTrue(all(q["expected"] for q in QUESTIONS if q["kind"] == "answer"))
        self.assertTrue(all(not q["expected"] for q in QUESTIONS if q["kind"] != "answer"))

    def test_unaccented_variant_has_no_diacritics(self):
        from src.graph import resolve
        for q in QUESTIONS:
            if q["variant"] == "khong_dau":
                self.assertEqual(q["question"], resolve.fold(q["question"]), q["id"])

    def test_answers_match_silver(self):
        """Đáp án đã ghi là kết quả của make_bench trên graph silver hiện tại (đổi silver thì phải dựng lại)."""
        module = load_make_bench()
        self.assertEqual((BENCH / "questions.yaml").read_text(encoding="utf-8"),
                         module.render(module.build_questions()))

    def test_answers_agree_with_repo_oracle(self):
        """Duyệt độc lập (make_bench) và query.traverse cho cùng đáp án trên mọi câu có chuỗi."""
        module = load_make_bench()
        graph, ontology = module.load_graph(), load_ontology(SILVER)
        index = query.adjacency(graph)
        for q in QUESTIONS:
            if q["kind"] not in ("answer", "empty"):
                continue
            with self.subTest(q["id"]):
                rows = query.traverse(graph, q["chain"], {"node_id": q["start"][0]}, ontology, index)
                self.assertEqual(sorted(r["node_id"] for r in rows), q["expected"])


def answer(q, status="answered", chain=None, start=None, rows=(), candidates=(), homonyms=(), error=None, filters=None):
    """Kết quả engine.answer giả, đủ trường mà classify đọc."""
    return {
        "status": status, "error": error,
        "plan": None if chain is None else {"chain": chain, "entity": "x", "parser": "rules", "filters": filters or []},
        "start": None if start is None else {"node_id": start},
        "candidates": [{"node_id": c} for c in candidates], "homonyms": [{"node_id": h} for h in homonyms],
        "result": {"rows": [{"node_id": r, "name": r.upper()} for r in rows]} if status == "answered" else None,
    }


def question(**kw):
    base = {"kind": "answer", "start": ["s"], "chain": ["works_for"], "expected": ["a", "b"],
            "expected_names": ["A", "B"]}
    return {**base, **kw}


class ClassifyTest(unittest.TestCase):
    def labels(self, q, out):
        return nlbench.classify(q, out)["labels"]

    def test_exact_answer_passes(self):
        out = answer(None, chain=["works_for"], start="s", rows=["b", "a"])
        self.assertEqual(nlbench.classify(question(), out), {"passed": True, "labels": [], "primary": None,
                                                              "detail": {"diff": {"extra": [], "missing": []}}})

    def test_extra_and_missing_are_separate(self):
        out = answer(None, chain=["works_for"], start="s", rows=["a", "z"])
        self.assertEqual(self.labels(question(), out), ["extra_results", "missing_results"])
        self.assertEqual(self.labels(question(), answer(None, chain=["works_for"], start="s", rows=["a", "b", "z"])),
                         ["extra_results"])
        self.assertEqual(self.labels(question(), answer(None, chain=["works_for"], start="s", rows=["a"])),
                         ["missing_results"])

    def test_wrong_node_hides_result_diff_labels(self):
        out = answer(None, chain=["works_for"], start="other", rows=["x"])
        verdict = nlbench.classify(question(), out)
        self.assertEqual(verdict["labels"], ["wrong_node"])
        self.assertEqual(verdict["detail"]["diff"]["extra"], ["X"])  # chênh lệch vẫn ghi, không thành nhãn

    def test_wrong_chain_hides_result_diff_labels(self):
        out = answer(None, chain=["^works_for"], start="s", rows=["x"])
        self.assertEqual(self.labels(question(), out), ["wrong_chain"])

    def test_filter_must_match_the_gold_filter(self):
        gold = [{"step": 0, "attribute": "role", "value": "chủ tịch"}]
        q = question(filters=gold)
        good = answer(None, chain=["works_for"], start="s", rows=["a", "b"], filters=[{"step": 0, "attribute": "role", "value": "Chủ Tịch"}])
        self.assertTrue(nlbench.classify(q, good)["passed"])  # hoa thường, dấu không quan trọng
        for name, filters in (("thiếu", []), ("sai giá trị", [{"step": 0, "attribute": "role", "value": "phó chủ tịch"}]),
                              ("sai bước", [{"step": 1, "attribute": "role", "value": "chủ tịch"}]),
                              ("sai thuộc tính", [{"step": 0, "attribute": "position", "value": "chủ tịch"}])):
            with self.subTest(name):
                out = answer(None, chain=["works_for"], start="s", rows=["a", "b"], filters=filters)
                self.assertEqual(self.labels(q, out), ["wrong_filter"])

    def test_a_filter_the_question_does_not_call_for_is_wrong(self):
        spurious = answer(None, chain=["works_for"], start="s", rows=["a", "b"],
                          filters=[{"step": 0, "attribute": "role", "value": "chủ tịch"}])
        verdict = nlbench.classify(question(), spurious)  # câu cũ không ghi filters: hiểu là không có bộ lọc
        self.assertEqual(verdict["labels"], ["wrong_filter"])
        self.assertEqual(verdict["detail"]["wrong_filter"]["want"], [])

    def test_wrong_filter_hides_result_diff_labels_and_wrong_chain_wins(self):
        gold = [{"step": 0, "attribute": "role", "value": "chủ tịch"}]
        out = answer(None, chain=["works_for"], start="s", rows=["x"], filters=[])
        self.assertEqual(self.labels(question(filters=gold), out), ["wrong_filter"])  # kết quả lệch là hệ quả, không tính lần nữa
        out = answer(None, chain=["^works_for"], start="s", rows=["x"], filters=[])
        self.assertEqual(self.labels(question(filters=gold), out), ["wrong_chain"])  # chuỗi sai thì bước của bộ lọc vô nghĩa

    def test_empty_answer_with_rows_is_extra(self):
        q = question(kind="empty", expected=[], expected_names=[])
        self.assertEqual(self.labels(q, answer(None, chain=["works_for"], start="s", rows=["x"])), ["extra_results"])
        self.assertTrue(nlbench.classify(q, answer(None, chain=["works_for"], start="s"))["passed"])

    def test_wrong_node_with_accidentally_equal_empty_result(self):
        q = question(kind="empty", expected=[], expected_names=[])
        self.assertEqual(self.labels(q, answer(None, chain=["works_for"], start="other")), ["wrong_node"])

    def test_parse_failure_and_not_found(self):
        self.assertEqual(self.labels(question(), answer(None, status="error", error="x")), ["no_plan"])
        self.assertEqual(self.labels(question(), answer(None, status="not_found", chain=["works_for"])), ["wrong_node"])

    def test_false_ask_on_unique_name(self):
        out = answer(None, status="choose", chain=["works_for"], candidates=["s", "t"])
        verdict = nlbench.classify(question(), out)
        self.assertEqual(verdict["labels"], ["ambiguity"])
        self.assertEqual(verdict["detail"]["ambiguity"]["kind"], "false_ask")

    def test_ambiguous_question_handling(self):
        q = question(kind="ambiguous", start=["s", "t", "u"], expected=[], expected_names=[])

        def kind(out):
            verdict = nlbench.classify(q, out)
            return verdict["detail"].get("ambiguity", {}).get("kind") if verdict["labels"] else "pass"

        chain = ["works_for"]
        self.assertEqual(kind(answer(None, status="choose", chain=chain, candidates=["s", "t", "u"])), "pass")
        self.assertEqual(kind(answer(None, status="choose", chain=chain, candidates=["s", "t"])), "wrong_candidates")
        self.assertEqual(kind(answer(None, chain=chain, start="s", homonyms=["t", "u"])), "flagged_only")
        self.assertEqual(kind(answer(None, chain=chain, start="s", homonyms=["t"])), "silent_pick")
        self.assertEqual(kind(answer(None, chain=chain, start="s")), "silent_pick")
        self.assertEqual(self.labels(q, answer(None, chain=chain, start="zzz")), ["wrong_node"])

    def test_out_of_scope_must_be_refused(self):
        q = question(kind="out_of_scope", start=[], chain=[], expected=[], expected_names=[])
        self.assertTrue(nlbench.classify(q, answer(None, status="error", error="x"))["passed"])
        self.assertTrue(nlbench.classify(q, answer(None, status="not_found", chain=[]))["passed"])
        self.assertEqual(self.labels(q, answer(None, chain=[], start="s", rows=["a"])), ["scope"])
        self.assertEqual(self.labels(q, answer(None, status="choose", chain=[], candidates=["s", "t"])), ["scope"])

    def test_attribute_answered_only_with_the_stored_value(self):
        q = question(kind="attribute", chain=[], expected=[], expected_names=[], attribute="birth_year",
                     expected_value=1973)

        def attr(status, value=None):
            out = answer(None, status=status, chain=[], start="s")
            if status == "answered":
                out["result"]["attribute"] = {"key": "birth_year", "value": value}
            return out

        self.assertTrue(nlbench.classify(q, attr("answered", 1973))["passed"])
        self.assertEqual(self.labels(q, attr("answered", 1999)), ["attribute"])
        self.assertEqual(self.labels(q, attr("no_info")), ["attribute"])  # graph có mà không trả

    def test_attribute_the_graph_lacks_must_be_refused_not_guessed(self):
        q = question(kind="attribute", chain=[], expected=[], expected_names=[], attribute="birth_year",
                     expected_value=None)
        self.assertTrue(nlbench.classify(q, answer(None, status="no_info", chain=[], start="s"))["passed"])
        guessed = answer(None, chain=[], start="s")
        guessed["result"]["attribute"] = {"key": "birth_year", "value": 1980}
        self.assertEqual(self.labels(q, guessed), ["scope"])
        self.assertEqual(self.labels(q, answer(None, status="error", error="x")), ["no_plan"])

    def test_overview_needs_the_overview_intent(self):
        q = question(kind="overview", chain=[], expected=[], expected_names=[])
        ok = answer(None, chain=[], start="s", rows=["x"])
        ok["plan"]["intent"] = "overview"
        self.assertTrue(nlbench.classify(q, ok)["passed"])
        picked = answer(None, chain=[], start="s", rows=["x"])
        picked["plan"]["intent"] = "attribute"
        self.assertEqual(self.labels(q, picked), ["wrong_chain"])

    def test_truncated_list_is_accepted_only_when_flagged(self):
        expected = [f"n{i}" for i in range(60)]
        q = question(expected=expected, expected_names=[e.upper() for e in expected])
        rows = expected[:50]
        flagged = answer(None, chain=["works_for"], start="s", rows=rows)
        flagged["result"].update(truncated=True, params={"limit": 50})
        self.assertTrue(nlbench.classify(q, flagged)["passed"])
        silent = answer(None, chain=["works_for"], start="s", rows=rows)
        silent["result"].update(truncated=False, params={"limit": 50})
        self.assertEqual(self.labels(q, silent), ["missing_results"])
        wrong = answer(None, chain=["works_for"], start="s", rows=rows[:49] + ["zzz"])
        wrong["result"].update(truncated=True, params={"limit": 50})
        self.assertEqual(self.labels(q, wrong), ["extra_results"])

    def test_primary_label_follows_fixed_order(self):
        out = answer(None, status="choose", chain=["^works_for"], candidates=["s", "t"])
        verdict = nlbench.classify(question(), out)
        self.assertEqual(verdict["labels"], ["ambiguity", "wrong_chain"])
        self.assertEqual(verdict["primary"], "wrong_chain")


class MockbQuestionSetTest(unittest.TestCase):
    """Bộ câu hỏi trên dataset mockb (eval/graph/mockb): cấu trúc, đáp án còn khớp graph, độ phủ."""

    def test_ids_unique_and_dataset_field(self):
        self.assertEqual(len({q["id"] for q in MOCKB_QUESTIONS}), len(MOCKB_QUESTIONS))
        self.assertEqual({q["dataset"] for q in MOCKB_QUESTIONS}, {"mockb"})
        self.assertEqual({q["dataset"] for q in QUESTIONS}, {"silver"})

    def test_variants_of_a_group_share_split_and_answer(self):
        groups = defaultdict(list)
        for q in MOCKB_QUESTIONS:
            groups[q["group"]].append(q)
        for group, items in groups.items():
            with self.subTest(group):
                for field in ("split", "kind", "chain", "start", "expected"):
                    self.assertEqual(len({json.dumps(q[field]) for q in items}), 1, field)

    def test_splits_and_kinds(self):
        seen = {(q["kind"], q["split"]) for q in MOCKB_QUESTIONS}
        for kind in ("answer", "empty", "ambiguous", "out_of_scope"):
            for split in ("dev", "test"):
                self.assertIn((kind, split), seen)
        for kind in ("attribute", "overview"):
            self.assertIn(kind, {k for k, _ in seen})
        self.assertEqual({q["split"] for q in MOCKB_QUESTIONS}, {"dev", "test", "fresh"})
        self.assertGreaterEqual(len({q["group"] for q in MOCKB_QUESTIONS if q["split"] == "fresh"}), 20)

    def test_fresh_groups_are_never_split_by_md5(self):
        """Nhóm fresh khai sẵn tập; chia dev/test của các nhóm còn lại không đổi khi thêm hay bớt nhóm fresh."""
        module = load_make_bench()
        spec = module.spec_of("mockb")
        by_kind = defaultdict(list)
        for s in spec:
            if "split" not in s:
                by_kind[s["kind"]].append(s["group"])
        expected = module.split_of(by_kind)
        for q in MOCKB_QUESTIONS:
            if q["split"] != "fresh":
                self.assertEqual(q["split"], expected[q["group"]], q["id"])

    def test_coverage(self):
        answerable = [q for q in MOCKB_QUESTIONS if q["kind"] in ("answer", "empty")]
        self.assertEqual({q["hops"] for q in answerable}, {1, 2, 3})
        self.assertEqual({q["direction"] for q in answerable}, {"forward", "reverse", "mixed"})
        self.assertGreaterEqual({q["variant"] for q in MOCKB_QUESTIONS}, {"dau", "khong_dau", "alias", "dien_dat"})
        # nhiều nút trùng hẳn tên trong dataset thật: nhóm trùng tên khai theo tên gốc nên có nhiều hơn 2 ứng viên
        self.assertTrue(any(len(q["start"]) > 4 for q in MOCKB_QUESTIONS if q["kind"] == "ambiguous"))
        # có kết quả dài hơn giới hạn mặc định của engine (phải được báo là bị cắt)
        self.assertTrue(any(len(q["expected"]) > (q.get("limit") or 50) for q in answerable))

    def test_answers_match_mockb(self):
        module = load_make_bench()
        self.assertEqual((BENCH / "mockb" / "questions.yaml").read_text(encoding="utf-8"),
                         module.render(module.build_questions("mockb"), "mockb"))

    def test_answers_agree_with_repo_oracle(self):
        module = load_make_bench()
        graph, ontology = module.load_graph(MOCKB), load_ontology(MOCKB)
        index = query.adjacency(graph)
        for q in MOCKB_QUESTIONS:
            if q["kind"] not in ("answer", "empty"):
                continue
            with self.subTest(q["id"]):
                rows = query.traverse(graph, q["chain"], {"node_id": q["start"][0]}, ontology, index)
                self.assertEqual(sorted(r["node_id"] for r in rows), q["expected"])

    def test_attribute_answers_are_what_the_graph_stores(self):
        module = load_make_bench()
        nodes = {n["node_id"]: n for n in module.load_graph(MOCKB)["nodes"]}
        attribute = [q for q in MOCKB_QUESTIONS if q["kind"] == "attribute"]
        self.assertTrue(any(q["expected_value"] is None for q in attribute))  # có câu graph không có thông tin
        self.assertTrue(any(q["expected_value"] is not None for q in attribute))
        for q in attribute:
            self.assertEqual(nodes[q["start"][0]]["attributes"].get(q["attribute"]), q["expected_value"], q["id"])

    def test_mockb_dataset_passes_contract_check(self):
        from contract import check
        self.assertEqual(check.main(["--dir", str(MOCKB)]), 0)

    def test_review_page_builds_for_mockb(self):
        spec = importlib.util.spec_from_file_location("make_review", BENCH / "make_review.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        data = module.build_data("mockb")
        self.assertEqual({g["group"] for g in data["groups"]}, {q["group"] for q in MOCKB_QUESTIONS})
        attribute = [g for g in data["groups"] if g["kind"] == "attribute"]
        self.assertTrue(all("attribute" in g for g in attribute))


ROLES = BENCH / "mockb" / "roles"
ROLES_QUESTIONS = yaml.safe_load((ROLES / "questions.yaml").read_text(encoding="utf-8"))


def load_make_roles():
    spec = importlib.util.spec_from_file_location("make_roles", BENCH / "make_roles.py")
    module = importlib.util.module_from_spec(spec)
    sys.path[:0] = [str(BENCH), str(ROOT)]  # make_roles dùng lại make_generated, make_bench cùng thư mục
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.path[:2]
    return module


class RolesQuestionSetTest(unittest.TestCase):
    """Bộ câu hỏi lọc theo chức vụ / thành tích / vị trí (make_roles.py)."""

    @classmethod
    def setUpClass(cls):
        module = load_make_bench()
        cls.graph, cls.ontology = module.load_graph(MOCKB), load_ontology(MOCKB)

    def test_file_is_what_the_generator_writes_from_the_graph(self):
        module = load_make_roles()
        nodes, groups = module.generate()
        self.assertEqual((ROLES / "questions.yaml").read_text(encoding="utf-8"),
                         module.render(module.to_questions(nodes, groups)))

    def test_ids_unique_and_variants_share_split_and_answer(self):
        self.assertEqual(len({q["id"] for q in ROLES_QUESTIONS}), len(ROLES_QUESTIONS))
        groups = defaultdict(list)
        for q in ROLES_QUESTIONS:
            groups[q["group"]].append(q)
        for group, items in groups.items():
            with self.subTest(group):
                for field in ("split", "kind", "chain", "start", "expected", "filters"):
                    self.assertEqual(len({json.dumps(q[field]) for q in items}), 1, field)

    def test_answers_agree_with_the_repo_oracle_with_filters(self):
        """Đáp án tính bằng so khớp chữ riêng của make_roles; ở đây đối chiếu với query.traverse có bộ lọc."""
        index = query.adjacency(self.graph)
        checked = 0
        for q in ROLES_QUESTIONS:
            if q["kind"] not in ("answer", "empty"):
                continue
            with self.subTest(q["id"]):
                rows = query.traverse(self.graph, q["chain"], {"node_id": q["start"][0]}, self.ontology, index,
                                      filters=q["filters"])
                self.assertEqual(sorted(r["node_id"] for r in rows), q["expected"])
                checked += 1
        self.assertGreater(checked, 100)

    def test_coverage(self):
        answerable = [q for q in ROLES_QUESTIONS if q["kind"] in ("answer", "empty")]
        with_filter = [q for q in answerable if q["filters"]]
        self.assertEqual({(q["chain"][0].lstrip("^"), q["filters"][0]["attribute"]) for q in with_filter},
                         {("works_for", "role"), ("plays_for", "position"), ("participates_in", "role")})
        self.assertEqual({q["direction"] for q in with_filter}, {"forward", "reverse"})
        self.assertTrue([q for q in answerable if not q["filters"]], "thiếu câu đối chứng không có bộ lọc")
        self.assertTrue([q for q in ROLES_QUESTIONS if q["kind"] == "empty"])
        self.assertTrue([q for q in ROLES_QUESTIONS if q["kind"] == "out_of_scope"])
        for split in ("dev", "test"):
            self.assertTrue([q for q in ROLES_QUESTIONS if q["split"] == split and q["kind"] == "answer" and q["filters"]])

    def test_chairman_is_kept_apart_from_vice_chairman_and_director(self):
        values = {q["filters"][0]["value"] for q in ROLES_QUESTIONS if q["filters"]}
        self.assertTrue({"chủ tịch", "phó chủ tịch", "giám đốc", "tổng giám đốc"} <= values)

    def test_the_reported_questions_are_in_dev_only(self):
        reported = [q for q in ROLES_QUESTIONS if q["question"] in ("Ai là chủ tịch tập đoàn Vingroup?", "Chủ tịch Vingroup là ai")]
        self.assertEqual(len(reported), 2)
        self.assertEqual({q["split"] for q in reported}, {"dev"})

    def test_no_entity_and_value_pair_appears_in_both_splits(self):
        seen = defaultdict(set)
        for q in ROLES_QUESTIONS:
            if q["start"]:  # câu ngoài phạm vi không có thực thể xuất phát
                seen[(tuple(q["start"]), json.dumps(q["filters"]))].add(q["split"])
        self.assertTrue(all(len(v) == 1 for v in seen.values()))

    def test_unaccented_variant_has_no_diacritics(self):
        for q in ROLES_QUESTIONS:
            if q["variant"] == "khong_dau":
                self.assertEqual(q["question"], q["question"].lower())
                self.assertEqual(q["question"], "".join(c for c in unicodedata.normalize("NFD", q["question"].replace("đ", "d"))
                                                        if unicodedata.category(c) != "Mn"))

    def test_rules_do_not_add_a_filter_to_any_non_filter_question_in_this_set_or_the_older_ones(self):
        from src.graph import nl, resolve
        index = resolve.NameIndex(self.graph)
        older = yaml.safe_load((BENCH / "mockb" / "generated" / "questions.yaml").read_text(encoding="utf-8")) + MOCKB_QUESTIONS
        for q in older + [q for q in ROLES_QUESTIONS if q["kind"] in ("answer", "empty") and not q["filters"]]:
            if q["kind"] not in ("answer", "empty"):
                continue
            try:
                plan = nl.rule_parse(q["question"], index, self.ontology)
            except nl.ParseError:
                continue
            with self.subTest(q["id"]):
                self.assertEqual(plan.filters, [])


class ReviewTest(unittest.TestCase):
    def test_review_label(self):
        module = load_make_bench()
        reviews = {"reviewer": "An", "groups": {"G1": {"verdict": "dung"}, "G2": {"verdict": "sai"},
                                                "G3": {"verdict": "nghi"}, "G4": {"verdict": ""}}}
        labels = {g: module.review_label(reviews, g) for g in ("G1", "G2", "G3", "G4", "G5")}
        self.assertEqual(labels, {"G1": "An", "G2": "rejected", "G3": "doubt", "G4": "claude-mock", "G5": "claude-mock"})

    def test_rejected_groups_are_dropped_from_scoring(self):
        import tempfile
        rows = [{"id": "a", "split": "dev", "review": "rejected"}, {"id": "b", "split": "dev", "review": "claude-mock"},
                {"id": "c", "split": "test", "review": "An"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.yaml"
            path.write_text(yaml.safe_dump(rows), encoding="utf-8")
            self.assertEqual([q["id"] for q in nlbench.load_questions(path)], ["b", "c"])
            self.assertEqual([q["id"] for q in nlbench.load_questions(path, "dev")], ["b"])
            self.assertEqual(len(nlbench.load_questions(path, include_rejected=True)), 3)

    def test_review_page_covers_every_group_and_evidence_matches_answers(self):
        spec = importlib.util.spec_from_file_location("make_review", BENCH / "make_review.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        data = module.build_data()  # tự kiểm: tập node cuối của các đường đi trùng đáp án của từng nhóm
        self.assertEqual({g["group"] for g in data["groups"]}, {q["group"] for q in QUESTIONS})
        for g in data["groups"]:
            if g["kind"] == "answer":
                self.assertTrue(all(x["paths"] and x["paths"][0]["evidence"] for x in g["expected"]), g["group"])
        html = module.render(data)
        self.assertNotIn("</script><", html.split("<script>")[1].rsplit("</script>", 1)[0])


class CheckDatasetTest(unittest.TestCase):
    class Store:
        def __init__(self, dataset, ids=(), stale=0):
            self.dataset, self.ids, self.stale = dataset, ids, stale

        def missing_filter_keys(self):
            return self.stale

        def read(self, cypher, params=None):
            if "_Meta" in cypher:
                return [{"dataset": self.dataset}]
            return [{"id": i} for i in self.ids]

    def test_wrong_dataset_is_refused_with_the_command_to_fix_it(self):
        questions = [{"dataset": "silver", "start": ["a"], "expected": []}]
        with self.assertRaisesRegex(SystemExit, "đang chứa mockb.*--in eval/graph/silver"):
            nlbench.check_dataset(self.Store("eval/graph/mockb", ["a"]), questions)

    def test_questions_with_filters_need_a_database_loaded_with_the_filter_keys(self):
        questions = [{"dataset": "mockb", "start": ["a"], "expected": [], "filters": [{"step": 0, "attribute": "role", "value": "x"}]}]
        nlbench.check_dataset(self.Store("eval/graph/mockb", ["a"]), questions)
        with self.assertRaisesRegex(SystemExit, "lọc theo chức vụ.*12 cạnh.*load"):
            nlbench.check_dataset(self.Store("eval/graph/mockb", ["a"], stale=12), questions)
        # câu hỏi không lọc thì database cũ vẫn dùng được
        nlbench.check_dataset(self.Store("eval/graph/mockb", ["a"], stale=12),
                              [{"dataset": "mockb", "start": ["a"], "expected": []}])

    def test_right_dataset_passes_and_missing_nodes_are_reported(self):
        questions = [{"dataset": "silver", "start": ["a"], "expected": ["b"]}]
        nlbench.check_dataset(self.Store("eval/graph/silver", ["a", "b"]), questions)
        with self.assertRaisesRegex(SystemExit, "thiếu 1/2"):
            nlbench.check_dataset(self.Store("eval/graph/silver", ["a"]), questions)


class CachedClientTest(unittest.TestCase):
    def test_second_call_is_a_hit_and_returns_a_copy(self):
        class Fake:
            calls = 0

            def complete_json(self, system, user):
                self.calls += 1
                return {"chain": ["a"]}

        fake = Fake()
        client = nlbench.CachedClient(fake)
        first = client.complete_json("s", "u")
        first["chain"].append("mutated")
        self.assertEqual(client.complete_json("s", "u"), {"chain": ["a"]})
        self.assertEqual((fake.calls, client.calls, client.hits), (1, 1, 1))


class SummaryTest(unittest.TestCase):
    def result(self, rid, group, passed, labels=(), cached=False):
        return {"id": rid, "group": group, "split": "dev", "kind": "answer", "variant": "dau", "hops": 1,
                "direction": "forward", "passed": passed, "labels": list(labels), "primary": labels[0] if labels else None,
                "parse_errors": [], "total_ms": 5.0, "llm_ms": 0, "llm_cached": cached, "llm_used": cached,
                "question": rid}

    def test_group_consistency_and_latency_skips_cached(self):
        results = [self.result("a-1", "A", True), self.result("a-2", "A", False, ["wrong_chain"], cached=True),
                   self.result("b-1", "B", True)]
        summary = nlbench.summarize(results, "rank")
        self.assertEqual(summary["groups"], {"n": 2, "all_pass": 1, "inconsistent": ["A"]})
        self.assertEqual(summary["latency_ms"]["total"]["n"], 2)
        self.assertEqual(summary["labels"]["wrong_chain"], 1)
        self.assertEqual(summary["llm_asked"], 1)

    def test_regressions_only_list_previously_passing(self):
        old = {"modes": {"rules": {"results": [{"id": "a", "passed": True}, {"id": "b", "passed": False}]}}}
        new = {"modes": {"rules": {"results": [{"id": "a", "passed": False, "question": "qa", "labels": ["wrong_node"]},
                                               {"id": "b", "passed": False, "question": "qb", "labels": []}]}}}
        self.assertEqual(nlbench.regressions(new, old), {"rules": [{"id": "a", "question": "qa", "labels": ["wrong_node"]}]})


@unittest.skipUnless(os.environ.get("NEO4J_TEST") == "1", "đặt NEO4J_TEST=1 để chạy với Neo4j thật")
class RulesRegressionTest(unittest.TestCase):
    """Chế độ rules trên Neo4j thật, so với baseline đã lưu. Mỗi bộ chỉ chạy khi database đang chứa đúng dataset của nó."""

    SETS = [("silver", QUESTIONS, BENCH / "baseline" / "nlbench.json", SILVER),
            ("mockb", MOCKB_QUESTIONS, BENCH / "mockb" / "baseline" / "nlbench.json", MOCKB)]

    def test_no_question_regresses_against_saved_baseline(self):
        from src.graph.store import Neo4jStore
        store = Neo4jStore()
        try:
            for name, questions, baseline_path, dataset in self.SETS:
                with self.subTest(name):
                    if not baseline_path.exists():
                        self.skipTest(f"chưa có {baseline_path.relative_to(ROOT)}")
                    try:
                        nlbench.check_dataset(store, questions)
                    except SystemExit as error:
                        self.skipTest(str(error))
                    report = nlbench.run(questions, store, load_ontology(dataset), None, ["rules"])
                    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
                    self.assertEqual(nlbench.regressions(report, baseline)["rules"], [])
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
