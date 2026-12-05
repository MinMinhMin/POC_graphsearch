"""Sinh bộ câu hỏi LỌC THEO THUỘC TÍNH CỦA CẠNH (chức vụ, thành tích, vị trí) trên graph mockb.

  python eval/graph/bench/make_roles.py            # ghi eval/graph/bench/mockb/roles/questions.yaml
  python eval/graph/bench/make_roles.py --check    # thoát 1 nếu file đã ghi lệch graph hoặc kịch bản này

Không gọi LLM, không dùng engine, edgefilter hay query của bộ máy đang đo. Đáp án là tập node lấy thẳng từ danh sách cạnh
thô của graph bằng một hàm so khớp chữ viết riêng ở file này (bỏ dấu, so từ đầu); câu hỏi ghép từ khung câu cố định. Các khung
câu do người viết ra, nên bộ này đo "hiểu câu hỏi có chức vụ" chứ không đo độ đa dạng cách hỏi của người dùng thật.

Mỗi câu ghi thêm `filters` (đáp án bộ lọc: bước, thuộc tính, cụm chức vụ) để nlbench chấm bộ lọc. Các câu đối chứng KHÔNG có bộ lọc
(`filters: []`) nằm trong cùng bộ để bắt lỗi lọc thừa; các câu ngoài phạm vi ("cựu chủ tịch", "chủ tịch nước") phải bị từ chối.
"""
import argparse
import hashlib
import random
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import make_generated  # noqa: E402  (dùng lại eligible_starts: node có tên gõ được, không trùng ai)
from contract.validate import load_ontology  # noqa: E402
from src.graph import build, resolve  # noqa: E402

GRAPH_DIR = ROOT / "eval/graph/mockb"
OUT = HERE / "mockb" / "roles" / "questions.yaml"
SEED = 20261206
TODAY = "2026-12-06"
MAX_ANSWERS = 40       # dưới giới hạn 50 của engine: bộ này đo hiểu câu hỏi chứ không đo cắt kết quả
MIN_VALUE_COUNT = 3    # chỉ hỏi cụm có ít nhất bấy nhiêu cạnh trong graph: cụm người dùng thật hay hỏi
MAX_NAME = 45
NOT_A_TITLE = {"sang lap"}   # "sáng lập" là cụm dữ liệu ghi dở (động từ, không phải danh xưng): "Ai là sáng lập của X?" không tự nhiên

# (quan hệ, chiều đi từ thực thể, thuộc tính, loại câu hỏi, số nhóm có đáp án, số nhóm rỗng)
SPECS = [
    {"relation": "works_for", "attribute": "role", "kind": "role", "answers": 14, "empty": 4, "persons": 5},
    {"relation": "plays_for", "attribute": "position", "kind": "position", "answers": 8, "empty": 2, "persons": 0},
    {"relation": "participates_in", "attribute": "role", "kind": "achievement", "answers": 8, "empty": 2, "persons": 0},
]
CONTROLS = {"works_for": 3, "plays_for": 2, "participates_in": 1}   # câu không có bộ lọc: số nhóm theo quan hệ
OUT_OF_SCOPE = [  # câu hỏi có dấu - bộ máy phải từ chối, không trả chủ tịch hiện tại hay chủ tịch của nơi khác
    "Ai là cựu chủ tịch của Vingroup?",
    "Ai là nguyên chủ tịch Vingroup?",
    "Ai là chủ tịch nước của Việt Nam?",
    "Ai là cựu thủ môn của Hà Nội FC?",
]


def plain(text):
    """Chữ thường, bỏ dấu, bỏ dấu câu, gộp khoảng trắng. Viết riêng ở đây, không dùng edgefilter.key."""
    text = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def holds(value, wanted):
    """Giá trị trên cạnh bằng cụm hỏi, hoặc bắt đầu bằng cụm hỏi rồi tới một từ nữa ("chủ tịch" ⊂ "chủ tịch hội đồng quản trị")."""
    value, wanted = plain(value), plain(wanted)
    return bool(value) and bool(wanted) and (value == wanted or value.startswith(wanted + " "))


def display(value):
    """Cụm viết trong câu hỏi: chữ thường, trừ từ viết tắt (CEO, CTO)."""
    return value if value.isupper() else value.lower()


def unaccent(text):
    return plain(text)


def load_graph():
    batch, _ = build.read_batch(GRAPH_DIR)
    state = build.apply_batch(build.empty_state(), batch)
    graph = build.build_graph(state, load_ontology(GRAPH_DIR))[0]
    return graph, {n["node_id"]: n for n in graph["nodes"]}


def frequent_values(graph, relation, attribute):
    """{khóa chuẩn: (cách viết thường gặp nhất, số cạnh)} của các giá trị có ít nhất MIN_VALUE_COUNT cạnh."""
    spelled = {}
    for rel in graph["relationships"]:
        value = rel["attributes"].get(attribute)
        if rel["relation_type"] == relation and plain(value):
            spelled.setdefault(plain(value), Counter())[value] += 1
    return {k: (c.most_common(1)[0][0], sum(c.values())) for k, c in sorted(spelled.items())
            if sum(c.values()) >= MIN_VALUE_COUNT and k not in NOT_A_TITLE}


def holders(graph, relation, attribute, wanted, anchor, side):
    """node_id ở đầu kia của các cạnh `relation` nối với `anchor` (side: 'target' = anchor là đích) mà giá trị khớp wanted.
    wanted None: không lọc."""
    other = "source_id" if side == "target" else "target_id"
    here = "target_id" if side == "target" else "source_id"
    return sorted({r[other] for r in graph["relationships"]
                   if r["relation_type"] == relation and r[here] == anchor
                   and (wanted is None or holds(r["attributes"].get(attribute), wanted))})


def texts(spec_kind, v, name, reverse=False):
    """Ba cách hỏi (dau, dien_dat, khong_dau) cho một (cụm, thực thể)."""
    if reverse:
        dau = f"{name} là {v} của đơn vị nào?"
        dien = f"Nêu các tổ chức mà {name} giữ chức {v}."
    elif spec_kind == "role":
        dau = f"Ai là {v} của {name}?"
        dien = f"Liệt kê những người làm {v} tại {name}."
    elif spec_kind == "position":
        dau = f"Ai là {v} của {name}?"
        dien = f"Các {v} của {name} gồm những ai?"
    else:
        dau = f"Ai có thành tích {v} tại {name}?"
        dien = f"Liệt kê những người đạt {v} tại {name}."
    return [("dau", dau), ("dien_dat", dien), ("khong_dau", unaccent(dau))]


def control_texts(relation, name):
    stem = {"works_for": ("Ai làm việc ở {n}?", "Liệt kê những người làm việc tại {n}."),
            "plays_for": ("Ai thi đấu cho {n}?", "Những cầu thủ nào thi đấu cho {n}?"),
            "participates_in": ("Ai tham gia {n}?", "Liệt kê những người tham gia {n}.")}[relation]
    dau, dien = (s.format(n=name) for s in stem)
    return [("dau", dau), ("dien_dat", dien), ("khong_dau", unaccent(dau))]


def generate():
    graph, nodes = load_graph()
    index = resolve.NameIndex(graph)
    # Tên có phần phân biệt trong ngoặc ("Lệ Quyên (bolero)") không phải cách người dùng gõ: bỏ khỏi bộ này.
    eligible = {n for n in make_generated.eligible_starts(graph, index) if "(" not in nodes[n]["name"]}
    ontology = load_ontology(GRAPH_DIR)
    rng = random.Random(SEED)
    groups = []

    def add(kind, relation, chain, start, expected, texts_, filters, note, hops=1):
        groups.append({"kind": kind, "relation": relation, "chain": chain, "start": start, "expected": sorted(expected),
                       "variants": texts_, "filters": filters, "note": note,
                       "direction": "reverse" if chain[0].startswith("^") else "forward"})

    for spec in SPECS:
        relation, attribute = spec["relation"], spec["attribute"]
        values = frequent_values(graph, relation, attribute)
        target_types = set(ontology.relations[relation]["target"]["types"])
        entities = [n for n in sorted(nodes) if n in eligible and nodes[n]["node_type"] in target_types
                    and len(nodes[n]["name"]) <= MAX_NAME]
        pool = []
        for entity in entities:
            for key, (spelling, _) in values.items():
                found = holders(graph, relation, attribute, spelling, entity, "target")
                if 1 <= len(found) <= MAX_ANSWERS:
                    pool.append((entity, key, spelling, found))
        # Mỗi thực thể và mỗi cụm xuất hiện nhiều nhất hai lần: câu hỏi không toàn về một công ty hay một chức vụ.
        rng.shuffle(pool)
        picked, per_entity, per_value = [], Counter(), Counter()
        for entity, key, spelling, found in pool:
            if per_entity[entity] >= 2 or per_value[key] >= 3:
                continue
            picked.append((entity, key, spelling, found))
            per_entity[entity] += 1
            per_value[key] += 1
            if len(picked) == spec["answers"]:
                break
        for entity, key, spelling, found in picked:
            v, name = display(spelling), nodes[entity]["name"]
            add("answer", relation, ["^" + relation], entity, found, texts(spec["kind"], v, name),
                [{"step": 0, "attribute": attribute, "value": v}],
                f"{name} <-[{relation}]- người có {attribute} khớp \"{v}\"")
        # Rỗng: thực thể có cạnh cùng quan hệ nhưng không ai mang cụm này (cụm vẫn là cụm có thật ở nơi khác).
        empties = []
        for entity in entities:
            if not holders(graph, relation, attribute, None, entity, "target"):
                continue
            for key, (spelling, _) in values.items():
                if not holders(graph, relation, attribute, spelling, entity, "target"):
                    empties.append((entity, key, spelling))
        rng.shuffle(empties)
        used = set()
        for entity, key, spelling in empties:
            if entity in used:
                continue
            used.add(entity)
            v, name = display(spelling), nodes[entity]["name"]
            add("empty", relation, ["^" + relation], entity, [], texts(spec["kind"], v, name),
                [{"step": 0, "attribute": attribute, "value": v}],
                f"{name} có cạnh {relation} nhưng không cạnh nào có {attribute} khớp \"{v}\"")
            if len(used) == spec["empty"]:
                break
        # Đi từ người: người đó giữ chức này ở những đâu (chỉ người có tên không trùng).
        if spec["persons"]:
            people = [n for n in sorted(eligible) if nodes[n]["node_type"] == "Person" and len(nodes[n]["name"]) <= MAX_NAME]
            rng.shuffle(people)
            count = 0
            for person in people:
                options = [(key, spelling) for key, (spelling, _) in values.items()
                           if holders(graph, relation, attribute, spelling, person, "source")]
                if not options:
                    continue
                key, spelling = rng.choice(options)
                found = holders(graph, relation, attribute, spelling, person, "source")
                v, name = display(spelling), nodes[person]["name"]
                add("answer", relation, [relation], person, found, texts(spec["kind"], v, name, reverse=True),
                    [{"step": 0, "attribute": attribute, "value": v}],
                    f"{name} -[{relation}]-> nơi có {attribute} khớp \"{v}\"")
                count += 1
                if count == spec["persons"]:
                    break

    for relation, n in CONTROLS.items():
        target_types = set(ontology.relations[relation]["target"]["types"])
        pool = [e for e in sorted(nodes) if e in eligible and nodes[e]["node_type"] in target_types
                and len(nodes[e]["name"]) <= MAX_NAME
                and 1 <= len(holders(graph, relation, None, None, e, "target")) <= MAX_ANSWERS]
        rng.shuffle(pool)
        for entity in pool[:n]:
            name = nodes[entity]["name"]
            add("answer", relation, ["^" + relation], entity, holders(graph, relation, None, None, entity, "target"),
                control_texts(relation, name), [], f"đối chứng, không có chức vụ trong câu: {name} <-[{relation}]-")

    # Hai câu người dùng đã báo là không trả lời được (có trước khi viết bộ lọc): luôn nằm ở dev, vì đã được nhìn khi thiết kế.
    vingroup = next(n for n in sorted(nodes) if nodes[n]["name"] == "Vingroup")
    for text, spelling in (("Ai là chủ tịch tập đoàn Vingroup?", "chủ tịch"), ("Chủ tịch Vingroup là ai", "chủ tịch")):
        add("answer", "works_for", ["^works_for"], vingroup, holders(graph, "works_for", "role", spelling, vingroup, "target"),
            [("dau", text), ("khong_dau", unaccent(text))], [{"step": 0, "attribute": "role", "value": spelling}],
            "câu người dùng đã báo: Vingroup <-[works_for]- người có role khớp \"chủ tịch\"")
        groups[-1]["split"] = "dev"
    for text in OUT_OF_SCOPE:
        groups.append({"kind": "out_of_scope", "relation": None, "chain": [], "start": None, "expected": [],
                       "variants": [("dau", text), ("khong_dau", unaccent(text))], "filters": [], "direction": "forward",
                       "note": "ngoài phạm vi: thuộc tính ngày chưa hỗ trợ, hoặc giá trị không có trong dữ liệu"})
    return nodes, groups


def to_questions(nodes, groups):
    keyed = {}
    for g in groups:
        keyed.setdefault((g["kind"], g["relation"]), []).append(g)
    for members in keyed.values():  # dev | test xen kẽ theo băm của khóa nhóm
        members.sort(key=lambda g: hashlib.md5(f"{g['start']}|{g['chain']}|{g['variants'][0][1]}".encode()).hexdigest())
        for i, g in enumerate(members):
            g["split"] = g.get("split") or ("dev" if i % 2 == 0 else "test")
    order = sorted(groups, key=lambda g: (g["kind"], g["relation"] or "", g["variants"][0][1]))
    questions = []
    for n, g in enumerate(order, 1):
        gid = f"R{n:03d}"
        for i, (style, text) in enumerate(g["variants"], 1):
            questions.append({
                "id": f"{gid}-{i}", "dataset": "mockb", "group": gid, "split": g["split"], "kind": g["kind"],
                "variant": style, "question": text, "hops": 1 if g["chain"] else 0, "direction": g["direction"],
                "start": [g["start"]] if g["start"] else [], "start_names": [nodes[g["start"]]["name"]] if g["start"] else [],
                "chain": g["chain"], "filters": g["filters"], "expected": g["expected"],
                "expected_names": [nodes[e]["name"] for e in g["expected"]],
                "review": "auto-generated", "note": g["note"]})
    return questions


HEADER = """# [graph-query] Bộ câu hỏi LỌC THEO CHỨC VỤ / THÀNH TÍCH / VỊ TRÍ trên graph mockb (eval/graph/bench/make_roles.py, không sửa tay).
# Đáp án là tập node lấy thẳng từ danh sách cạnh thô bằng so khớp chữ viết riêng (bỏ dấu, so từ đầu), không qua engine hay edgefilter.
# Câu hỏi ghép từ khung câu cố định (hạt giống {seed}, ngày {today}); chưa người nào đọc. Đo hiểu câu hỏi có chức vụ, không đo đa dạng cách hỏi.
#
# dataset: mockb (database phải đang nạp eval/graph/mockb VÀ đã nạp lại bằng bản có khóa key_role, key_position).
# kind: answer | empty | out_of_scope. split: dev (chỉnh luật, prompt) | test (chỉ để chấm).
# filters: bộ lọc đúng ({{step, attribute, value}}, step đếm từ 0); [] là câu không có chức vụ (đối chứng). chain, start, expected: như bộ mockb.
# variant: dau | dien_dat (khung khác) | khong_dau (bỏ dấu, chữ thường).
"""


class _NoAliases(yaml.SafeDumper):
    def ignore_aliases(self, data):  # các biến thể của một nhóm dùng chung danh sách: ghi lặp lại thay vì &anchor/*alias
        return True


def render(questions):
    return HEADER.format(seed=SEED, today=TODAY) + yaml.dump(questions, Dumper=_NoAliases, allow_unicode=True,
                                                             sort_keys=False, width=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="dựng lại, không ghi; thoát 1 nếu lệch file đã ghi")
    args = parser.parse_args()
    nodes, groups = generate()
    text = render(to_questions(nodes, groups))
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} lệch graph hoặc kịch bản: chạy lại make_roles.py", file=sys.stderr)
            return 1
        print("bộ câu hỏi chức vụ khớp graph mockb")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    questions = yaml.safe_load(text)
    by = Counter((q["kind"], q["split"]) for q in questions)
    print(f"đã ghi {OUT.relative_to(ROOT)}: {len(questions)} câu, {len({q['group'] for q in questions})} nhóm; "
          + ", ".join(f"{k}/{s}={n}" for (k, s), n in sorted(by.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
