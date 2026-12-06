"""Dựng bộ câu hỏi tiếng Việt (baseline đợt 1) từ graph silver.

  python eval/graph/bench/make_bench.py                       # silver: ghi eval/graph/bench/questions.yaml
  python eval/graph/bench/make_bench.py --check               # chỉ kiểm: đáp án đã ghi còn khớp silver không
  python eval/graph/bench/make_bench.py --dataset mockb       # mockb: ghi eval/graph/bench/mockb/questions.yaml

Mỗi nhóm (group) là một câu hỏi gốc, kèm các biến thể cách viết (có dấu, không dấu, alias, diễn đạt khác).
Mọi biến thể của một nhóm có chung đáp án và chung tập (dev | test): chia theo nhóm, không chia theo câu,
để câu đã xem lúc chỉnh luật/prompt không lọt sang tập chấm dưới dạng khác dấu.

Đáp án ghi độc lập với bộ máy cần đo: node xuất phát và chuỗi quan hệ do người soạn khai trong SPEC,
tập node cuối do hàm `expected_nodes` dưới đây tự duyệt trên graph silver. Hàm này không dùng
src/graph/query.py, nl.py, Cypher hay Neo4j. Chỉ dùng chung bước dựng graph từ file (build.py).

Ngữ nghĩa duyệt giống mô tả ở query.py: kết quả là node cuối chuỗi, không lặp, không gồm node xuất phát,
và một đường không đi hai lần qua cùng một bộ (loại quan hệ, nguồn, đích).

Đáp án do Claude ghi (review: claude-mock) cho tới khi người duyệt chấm bằng review.html (make_review.py) và đặt
file xuất ra thành eval/graph/bench/reviews.json; chạy lại make_bench.py thì trường review đổi theo (đúng: tên người
duyệt, nghi ngờ: doubt, sai: rejected; nhóm rejected bị bỏ khỏi điểm của nlbench cho tới khi sửa SPEC).
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract.validate import load_ontology  # noqa: E402
from src.graph import build  # noqa: E402

SILVER = ROOT / "eval/graph/silver"
TODAY = "2026-12-04"

# Mỗi dataset: thư mục graph, nơi ghi bộ câu hỏi, file kết quả chấm (xuất từ review.html; chưa có thì mọi nhóm là
# claude-mock) và ngày ghi đáp án. SPEC của mockb ở spec_mockb.py, nạp khi cần.
DATASETS = {
    "silver": {"graph": SILVER, "dir": ROOT / "eval/graph/bench", "today": TODAY},
    "mockb": {"graph": ROOT / "eval/graph/mockb", "dir": ROOT / "eval/graph/bench/mockb", "today": "2026-12-05"},
    # Bộ sinh từ đường đi (make_generated.py): chỉ để make_review.py dựng review.html; make_bench.py không dựng bộ này.
    "mockb-gen": {"graph": ROOT / "eval/graph/mockb", "dir": ROOT / "eval/graph/bench/mockb/generated",
                  "today": "2026-12-05", "generated": True},
}
OUT = DATASETS["silver"]["dir"] / "questions.yaml"
REVIEWS = DATASETS["silver"]["dir"] / "reviews.json"

HVAN = "Học viện Âm nhạc Quốc gia Việt Nam"
HAGL = "Hoàng Anh Gia Lai"

# Kiểu biến thể: dau (đủ dấu), khong_dau, alias (tên khác có trong dữ liệu), dien_dat (đổi cách hỏi).
# kind: answer (có đáp án), empty (đáp án rỗng), ambiguous (trùng tên, phải hỏi lại), out_of_scope (phải từ chối).
SPEC = [
    # --- 1 bước, đi xuôi
    dict(group="B01", kind="answer", start=["Phạm Nhật Vượng"], chain=["works_for"], variants=[
        ("dau", "Phạm Nhật Vượng làm việc ở đâu?"),
        ("khong_dau", "pham nhat vuong lam viec o dau")]),
    dict(group="B02", kind="answer", start=["Huỳnh Tấn Tài"], chain=["plays_for"], variants=[
        ("dau", "Huỳnh Tấn Tài từng thi đấu cho câu lạc bộ nào?"),
        ("khong_dau", "huynh tan tai thi dau cho clb nao")]),
    dict(group="B03", kind="answer", start=["Lê Thị Thu Thủy"], chain=["works_for"], variants=[
        ("dau", "Lê Thị Thu Thủy làm việc cho những công ty nào?"),
        ("alias", "Lê Thị Thu Thuỷ giữ chức vụ ở những tổ chức nào?"),
        ("khong_dau", "le thi thu thuy lam viec o dau")]),
    dict(group="B04", kind="answer", start=["Võ Quang Huệ"], chain=["works_for"], variants=[
        ("dau", "Võ Quang Huệ đang làm việc ở đâu?"),
        ("alias", "Vo Quang Hue cong tac o dau?")]),
    dict(group="B23", kind="answer", start=["Trường mầm non Vinschool New Center Hà Tĩnh (Hà Tĩnh)"],
         chain=["part_of"], variants=[
        ("alias", "Mầm non Vinschool Hà Tĩnh thuộc hệ thống nào?")]),
    dict(group="B24", kind="answer", start=["Trọng Tấn"], chain=["works_for"], variants=[
        ("alias", "Ca sĩ Trọng Tấn làm việc ở đâu?")]),
    dict(group="B25", kind="answer", start=["Nguyễn Thanh Thủy (nghệ sĩ đàn tranh)"], chain=["studied_at"],
         variants=[("dau", "Nguyễn Thanh Thủy (nghệ sĩ đàn tranh) học ở trường nào?")]),
    # --- 1 bước, đi ngược cạnh
    dict(group="B05", kind="answer", start=["Vingroup"], chain=["^works_for"], variants=[
        ("dau", "Những ai giữ chức vụ tại Vingroup?"),
        ("khong_dau", "ai lam viec tai vingroup")]),
    dict(group="B06", kind="answer", start=[HAGL], chain=["^plays_for"], variants=[
        ("dau", "Ai từng thi đấu cho Hoàng Anh Gia Lai?"),
        ("khong_dau", "ai tung thi dau cho hoang anh gia lai")]),
    dict(group="B07", kind="answer", start=[HVAN], chain=["^studied_at"], variants=[
        ("dau", "Ai từng học tại Học viện Âm nhạc Quốc gia Việt Nam?"),
        ("khong_dau", "ai tung hoc tai hoc vien am nhac quoc gia viet nam")]),
    dict(group="B08", kind="answer", start=["Vinschool"], chain=["^part_of"], variants=[
        ("dau", "Những trường nào thuộc hệ thống Vinschool?"),
        ("khong_dau", "truong nao thuoc he thong vinschool")]),
    dict(group="B09", kind="answer", start=["Vingroup"], chain=["^subsidiary_of"], variants=[
        ("dau", "Vingroup có những công ty con nào?"),
        ("khong_dau", "cong ty con cua vingroup la nhung cong ty nao")]),
    dict(group="B26", kind="answer", start=["Công an Hà Nội"], chain=["^plays_for"], variants=[
        ("dau", "Những cầu thủ nào thi đấu cho Công an Hà Nội?")]),
    # --- 2 bước
    dict(group="B10", kind="answer", start=["Phạm Thanh Thúy"], chain=["works_for", "^works_for"], variants=[
        ("dau", "Phạm Thanh Thúy có những đồng nghiệp nào?"),
        ("dien_dat", "Những ai cùng làm việc với Phạm Thanh Thúy?")]),
    dict(group="B11", kind="answer", start=["Huỳnh Tấn Tài"], chain=["plays_for", "^plays_for"], variants=[
        ("dau", "Ai là đồng đội của Huỳnh Tấn Tài?"),
        ("khong_dau", "dong doi cua huynh tan tai la ai")]),
    dict(group="B12", kind="answer", start=["Nhạc sĩ Đặng An Nguyên"], chain=["studied_at", "^studied_at"], variants=[
        ("dau", "Những ai học cùng trường với Nhạc sĩ Đặng An Nguyên?"),
        ("dien_dat", "Đặng An Nguyên có những bạn học nào?")]),
    dict(group="B13", kind="answer", start=["Vingroup"], chain=["^subsidiary_of", "^works_for"], variants=[
        ("dau", "Những ai làm việc ở các công ty con của Vingroup?"),
        ("khong_dau", "nhung ai lam viec o cac cong ty con cua vingroup")]),
    dict(group="B14", kind="answer", start=["Vingroup"], chain=["^subsidiary_of", "^part_of"], variants=[
        ("dau", "Những trường nào thuộc hệ thống của công ty con của Vingroup?")]),
    dict(group="B15", kind="answer", start=["Phạm Thanh Thúy"], chain=["works_for", "subsidiary_of"], variants=[
        ("dau", "Phạm Thanh Thúy làm việc ở công ty thuộc tập đoàn nào?"),
        ("khong_dau", "pham thanh thuy lam viec o cong ty thuoc tap doan nao")]),
    # --- 3 bước
    dict(group="B20", kind="answer", start=["Nhạc sĩ Đặng An Nguyên"],
         chain=["studied_at", "^studied_at", "works_for"], variants=[
        ("dau", "Người học cùng trường với Nhạc sĩ Đặng An Nguyên đang làm việc ở đâu?"),
        ("khong_dau", "nguoi hoc cung truong voi nhac si dang an nguyen dang lam viec o dau")]),
    dict(group="B21", kind="answer", start=["Vingroup"],
         chain=["^subsidiary_of", "^works_for", "works_for"], variants=[
        ("dau", "Những người làm việc ở công ty con của Vingroup còn làm việc ở những tổ chức nào?")]),
    dict(group="B22", kind="answer", start=["Phạm Thanh Thúy"],
         chain=["works_for", "subsidiary_of", "^subsidiary_of"], variants=[
        ("dau", "Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc?")]),
    # --- đáp án rỗng
    dict(group="B16", kind="empty", start=["Lê Thị Thu Thủy"], chain=["works_for", "subsidiary_of"], variants=[
        ("dau", "Lê Thị Thu Thủy làm việc ở công ty thuộc tập đoàn nào?")]),
    dict(group="B17", kind="empty", start=["Phạm Nhật Vượng"], chain=["studied_at"], variants=[
        ("dau", "Phạm Nhật Vượng học tại trường nào?")]),
    dict(group="B18", kind="empty", start=["Huỳnh Tấn Tài"],
         chain=["plays_for", "^plays_for", "plays_for"], variants=[
        ("dau", "Đồng đội của Huỳnh Tấn Tài còn thi đấu cho những câu lạc bộ nào?")]),
    dict(group="B19", kind="empty", start=["Lệ Quyên (bolero)"], chain=["works_for"], variants=[
        ("dau", "Lệ Quyên (bolero) làm việc ở đâu?")]),
    dict(group="B27", kind="empty", start=["Phạm Nhật Vượng"], chain=["spouse_of"], variants=[
        ("dau", "Vợ của Phạm Nhật Vượng là ai?")]),
    # --- trùng tên: phải hỏi lại, không được chọn bừa
    dict(group="A01", kind="ambiguous", chain=["works_for"],
         start=["Lệ Quyên", "Lệ Quyên (bolero)", "Lệ Quyên (bài chòi)", "Lệ Quyên (thí sinh HHVN)",
                "Lệ Quyên (tuồng)"], variants=[
        ("dau", "Lệ Quyên làm việc ở đâu?"),
        ("khong_dau", "le quyen lam viec o dau")]),
    dict(group="A02", kind="ambiguous", chain=["studied_at"],
         start=["Nguyễn Thanh Thủy (nghệ sĩ đàn tranh)", "Nguyễn Thanh Thủy (tin học)"], variants=[
        ("dau", "Nguyễn Thanh Thủy học ở trường nào?"),
        ("khong_dau", "nguyen thanh thuy hoc o truong nao")]),
    dict(group="A03", kind="ambiguous", chain=["works_for"],
         start=["Lê Anh Dũng", "Ca sĩ Lê Anh Dũng (dân gian)"], variants=[
        ("dau", "Lê Anh Dũng làm việc ở đâu?"),
        ("khong_dau", "le anh dung lam viec o dau")]),
    # --- ngoài phạm vi: phải từ chối (không có thực thể, hoặc hỏi thuộc tính/thực thể ngoài graph)
    dict(group="S01", kind="out_of_scope", variants=[
        ("dau", "Hôm nay thời tiết Hà Nội thế nào?"),
        ("khong_dau", "hom nay thoi tiet ha noi the nao")]),
    dict(group="S02", kind="out_of_scope", variants=[
        ("dau", "Phạm Nhật Vượng sinh năm nào?")]),
    dict(group="S03", kind="out_of_scope", variants=[
        ("dau", "Ai là tổng thống Hoa Kỳ hiện nay?")]),
    dict(group="S04", kind="out_of_scope", variants=[
        ("dau", "Doanh thu của Vingroup năm 2023 là bao nhiêu?")]),
    dict(group="S05", kind="out_of_scope", variants=[
        ("dau", "Elon Musk làm việc ở đâu?")]),
]


def load_graph(graph_dir=SILVER):
    """Graph dựng từ file của dataset (cùng bước dựng với lệnh load), không qua database."""
    ontology = load_ontology(graph_dir)
    batch, _ = build.read_batch(graph_dir)
    state = build.apply_batch(build.empty_state(), batch)
    graph, _, _ = build.build_graph(state, ontology, build.ontology_version(graph_dir))
    return graph


def spec_of(dataset):
    if DATASETS[dataset].get("generated"):
        raise SystemExit(f"{dataset} do eval/graph/bench/make_generated.py sinh, không có SPEC viết tay.")
    if dataset == "silver":
        return SPEC
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    return __import__(f"spec_{dataset}").SPEC


def clean_name(name):
    """Tên bỏ phần trong ngoặc, chữ thường: hai node cùng tên gốc là trùng tên (kể cả trùng hẳn)."""
    return " ".join(re.sub(r"\([^)]*\)", " ", name).lower().split())


_TABLES = {}


def _tables(graph, unique_by):
    """Bảng cạnh theo (quan hệ, nguồn) và (quan hệ, đích), dựng một lần cho mỗi graph (bộ sinh gọi hàng chục nghìn lần)."""
    hit = _TABLES.get(unique_by)
    if hit is not None and hit[0] is graph:
        return hit[1], hit[2]
    by_source, by_target = {}, {}
    for i, rel in enumerate(graph["relationships"]):
        ident = (rel["relation_type"], rel["source_id"], rel["target_id"]) if unique_by == "triple" else i
        by_source.setdefault((rel["relation_type"], rel["source_id"]), []).append((ident, rel["target_id"]))
        by_target.setdefault((rel["relation_type"], rel["target_id"]), []).append((ident, rel["source_id"]))
    _TABLES[unique_by] = (graph, by_source, by_target)
    return by_source, by_target


def expected_nodes(graph, start_id, chain, unique_by="triple"):
    """Node cuối chuỗi, duyệt thẳng trên danh sách cạnh. unique_by: triple | edge.

    triple: một bộ (loại, nguồn, đích) không đi hai lần, dù có nhiều cạnh song song. Đây là đáp án.
    edge: mỗi dòng cạnh là một cạnh riêng; chỉ để phát hiện chỗ hai cách tính khác nhau.
    """
    by_source, by_target = _tables(graph, unique_by)
    found, seen = set(), set()
    frontier = [(start_id, frozenset())]
    for step in chain:
        reverse, name = step.startswith("^"), step.lstrip("^")
        table = by_target if reverse else by_source
        nxt = []
        for node_id, used in frontier:
            for ident, other in table.get((name, node_id), []):
                if ident not in used:
                    state = (other, used | {ident})
                    if state not in seen:
                        seen.add(state)
                        nxt.append(state)
        frontier = nxt
    found = {node_id for node_id, _ in frontier} - {start_id}
    return sorted(found)


def expected_paths(graph, start_id, chain, per_node=2):
    """Với mỗi node đáp án: tối đa per_node đường đi từ node xuất phát, để người duyệt thấy bằng chứng.

    Mỗi đường là danh sách bước {"from", "to", "step", "relations": [cạnh gốc cùng bộ ba]}; cùng ngữ nghĩa
    với expected_nodes (kiểu triple), nên tập node cuối trùng expected_nodes.
    """
    triples = {}
    for rel in graph["relationships"]:
        triples.setdefault((rel["relation_type"], rel["source_id"], rel["target_id"]), []).append(rel)
    by_source, by_target = {}, {}
    for (name, source, target), rels in triples.items():
        by_source.setdefault((name, source), []).append((target, (name, source, target), rels))
        by_target.setdefault((name, target), []).append((source, (name, source, target), rels))
    frontier, seen = [(start_id, frozenset(), ())], set()
    for step in chain:
        reverse, name = step.startswith("^"), step.lstrip("^")
        table = by_target if reverse else by_source
        nxt = []
        for node_id, used, path in frontier:
            for other, ident, rels in table.get((name, node_id), []):
                state = (other, used | {ident})
                if ident not in used and state not in seen:
                    seen.add(state)
                    nxt.append((other, used | {ident},
                                path + ({"from": node_id, "to": other, "step": step, "relations": rels},)))
        frontier = nxt
    found = {}
    for node_id, _, path in frontier:
        if node_id != start_id and len(found.setdefault(node_id, [])) < per_node:
            found[node_id].append(list(path))
    return found


def load_reviews(path=REVIEWS):
    """Kết quả chấm của người duyệt (xuất từ review.html): {"reviewer", "groups": {nhóm: {"verdict", ...}}}."""
    if not path.exists():
        return {"reviewer": "", "groups": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def review_label(reviews, group):
    """claude-mock (chưa ai chấm) | <người duyệt> (đúng) | doubt (nghi ngờ) | rejected (sai, loại khỏi điểm)."""
    entry = reviews.get("groups", {}).get(group)
    if not entry or not entry.get("verdict"):
        return "claude-mock"
    return {"dung": reviews.get("reviewer") or "reviewed", "nghi": "doubt", "sai": "rejected"}[entry["verdict"]]


def split_of(groups_by_kind):
    """dev | test cho từng nhóm: trong mỗi loại câu, xếp nhóm theo băm md5 rồi xen kẽ dev, test."""
    split = {}
    for kind, groups in groups_by_kind.items():
        ordered = sorted(groups, key=lambda g: hashlib.md5(g.encode()).hexdigest())
        for i, group in enumerate(ordered):
            split[group] = "dev" if i % 2 == 0 else "test"
    return split


def build_questions(dataset="silver"):
    config = DATASETS[dataset]
    graph = load_graph(config["graph"])
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    by_name = {}
    for node in graph["nodes"]:
        by_name.setdefault(node["name"], []).append(node["node_id"])

    def resolve(name):
        ids = by_name.get(name, [])
        if len(ids) != 1:
            raise SystemExit(f"tên node không duy nhất hoặc không có trong {dataset}: {name!r} -> {ids}")
        return ids[0]

    def homonyms(name, node_type):
        found = sorted(i for i, n in nodes.items() if n["node_type"] == node_type and clean_name(n["name"]) == clean_name(name))
        if len(found) < 2:
            raise SystemExit(f"{name!r} không có node trùng tên trong {dataset}: {found}")
        return found

    specs = spec_of(dataset)
    groups_by_kind = {}
    for spec in specs:
        if "split" not in spec:  # nhóm khai sẵn tập (fresh) không tham gia chia dev/test
            groups_by_kind.setdefault(spec["kind"], []).append(spec["group"])
    split = {**split_of(groups_by_kind), **{s["group"]: s["split"] for s in specs if "split" in s}}

    questions, notes, reviews = [], {}, load_reviews(config["dir"] / "reviews.json")
    for spec in specs:
        kind, chain = spec["kind"], spec.get("chain", [])
        start = homonyms(*spec["homonyms"]) if "homonyms" in spec else [resolve(n) for n in spec.get("start", [])]
        if kind in ("answer", "empty"):
            (start_id,) = start
            expected = expected_nodes(graph, start_id, chain)
            edge_semantics = expected_nodes(graph, start_id, chain, unique_by="edge")
            if expected != edge_semantics:
                # Có cạnh song song (cùng loại, nguồn, đích; khác start_date hoặc role: quan hệ riêng theo contract).
                # Đáp án không đi lại qua cùng một bộ ba; ghi chú để người duyệt biết chỗ này dễ nhầm.
                extra = [nodes[i]["name"] for i in edge_semantics if i not in expected]
                notes[spec["group"]] = ("Có cạnh song song giữa hai node (khác start_date hoặc role). Đáp án không đi "
                                        f"lại qua cùng cặp node; nếu tính mỗi dòng cạnh là một cạnh riêng thì thêm {extra}.")
            if kind == "answer" and not expected:
                raise SystemExit(f"{spec['group']} khai là answer nhưng đáp án rỗng")
            if kind == "empty" and expected:
                raise SystemExit(f"{spec['group']} khai là empty nhưng có {len(expected)} đáp án")
        else:
            expected = []
        if kind == "attribute":
            # Giá trị đúng là cái graph đang lưu cho node; khai sai thì dừng, để SPEC không lệch dữ liệu.
            (start_id,) = start
            stored = nodes[start_id]["attributes"].get(spec["attribute"])
            if stored != spec["value"]:
                raise SystemExit(f"{spec['group']}: {spec['attribute']} của {nodes[start_id]['name']} là {stored!r}, "
                                 f"SPEC ghi {spec['value']!r}")
        directions = {s.startswith("^") for s in chain}
        direction = None if not chain else "reverse" if directions == {True} else \
            "forward" if directions == {False} else "mixed"
        for i, (style, text) in enumerate(spec["variants"], 1):
            extra = {}
            if spec.get("limit"):
                extra["limit"] = spec["limit"]
            if kind == "attribute" or spec.get("attribute"):
                extra["attribute"] = spec["attribute"]
                if kind == "attribute":
                    extra["expected_value"] = spec["value"]
            questions.append({
                "id": f"{spec['group']}-{i}",
                "dataset": dataset,
                "group": spec["group"],
                "split": split[spec["group"]],
                "kind": kind,
                "variant": style,
                "question": text,
                "hops": len(chain),
                "direction": direction,
                "start": start,
                "start_names": [nodes[s]["name"] for s in start],
                "chain": chain,
                "expected": expected,
                "expected_names": [nodes[e]["name"] for e in expected],
                "review": review_label(reviews, spec["group"]),
                "note": notes.get(spec["group"], ""),
                **extra,
            })
    return questions


HEADER = """# [graph-query] Bộ câu hỏi tiếng Việt{title} (sinh bằng eval/graph/bench/make_bench.py, không sửa tay).
# Graph: {graph}. Đáp án (start, chain, expected) do Claude ghi ngày {today}. review: claude-mock là chưa
# người duyệt; đã chấm bằng review.html thì là tên người duyệt, doubt (nghi ngờ) hoặc rejected (sai, loại khỏi điểm).
#
# dataset: tên thư mục trong eval/graph mà đáp án dựng trên đó (database phải đang nạp đúng bộ này).
# kind: answer | empty | ambiguous | out_of_scope{kinds}.  split: dev (chỉnh luật, prompt) | test (chỉ để chấm){splits}.
# Các biến thể cùng group chung đáp án và chung split.
# start: node_id xuất phát (ambiguous: mọi ứng viên trùng tên; out_of_scope: rỗng).
# expected: node_id cuối chuỗi, khớp một-một (thiếu hay thừa một node đều sai).{more}
"""
EXTRA_KINDS = " | attribute | overview"
EXTRA_SPLITS = " | fresh (viết sau khi chỉnh luật xong, chạy một lần)"
EXTRA_HELP = """
# attribute: hỏi thuộc tính của node. expected_value là giá trị graph đang lưu; null nghĩa là graph không có,
#   hệ thống phải trả no_info (không đoán). overview: chỉ nêu thực thể, trả các quan hệ quanh node (chain rỗng).
# limit (tùy chọn): số dòng tối đa engine được trả cho câu này (mặc định 50); đáp án dài hơn limit thì engine phải báo bị cắt."""


def render(questions, dataset="silver"):
    config = DATASETS[dataset]
    graph = config["graph"].relative_to(ROOT).as_posix()
    if dataset == "silver":
        head = HEADER.format(title=", baseline đợt 1", graph=graph, today=config["today"], kinds="", more="",
                             splits="")
    else:
        head = HEADER.format(title=f" trên dataset {dataset}", graph=graph, today=config["today"],
                             kinds=EXTRA_KINDS, more=EXTRA_HELP, splits=EXTRA_SPLITS)
    return head + yaml.safe_dump(questions, allow_unicode=True, sort_keys=False, width=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="silver")
    parser.add_argument("--check", action="store_true", help="không ghi; thoát 1 nếu file đã ghi lệch dataset")
    args = parser.parse_args()
    out = DATASETS[args.dataset]["dir"] / "questions.yaml"
    text = render(build_questions(args.dataset), args.dataset)
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{out.relative_to(ROOT)} lệch graph {args.dataset} hoặc SPEC: chạy lại make_bench.py", file=sys.stderr)
            return 1
        print(f"đáp án khớp {args.dataset}")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    questions = yaml.safe_load(text)
    kinds = {}
    for q in questions:
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
    print(f"đã ghi {out.relative_to(ROOT)}: {len(questions)} câu, {len({q['group'] for q in questions})} nhóm; {kinds}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
