"""Chuyển bộ câu hỏi realb sang dữ liệu contract (data/ + ontology/), giữ nguyên câu hỏi, chỉ đổi id và tính lại đáp án.

  python eval/graph/bench/realb/to_contract.py          # ghi eval/graph/bench/contract/*.yaml và báo mọi chỗ đổi
  python eval/graph/bench/realb/to_contract.py --check  # kiểm file đã ghi còn khớp dữ liệu hiện tại

Vì sao cần: realb là bản chuyển đổi tạm (eval/graph/realb/make_realb.py) mà node người mang id = bản ghi nhỏ nhất; dữ liệu contract
dùng person_id (persons.jsonl) và thêm 2.552 người chỉ được nhắc tên cùng 61.127 node Other. Câu hỏi giữ nguyên chữ; phần vàng được
tính LẠI trên graph mới bằng đúng luật của bộ sinh, không theo kết quả của hệ thống:
  - id: realb node -> person_id (cùng tập bản ghi chủ thể); node ngoài `m:` -> person_id của người đó;
  - expected: rawgraph.RawGraph.from_contract (độc lập với src/graph trừ derive.py, là luật dữ liệu), ngưỡng 0,5;
  - expected_value (câu thuộc tính): thuộc tính suy ra của người xuất phát;
  - trùng tên: luật CHỌN CÂU của make_kin.py (unique: không node nào khác trùng tên kể cả bí danh, bỏ dấu, bỏ một từ đầu;
    homonym_group cho câu ambiguous), xét node Person với câu có chuỗi quan hệ (engine chỉ giữ ứng viên đúng loại bước đầu) và mọi
    node với câu tổng quan / thuộc tính. Câu không còn qua luật chọn trên graph mới thì ghi `excluded` kèm lý do (nlbench bỏ qua),
    KHÔNG tự gán nhãn mới: luật này dè dặt để chọn câu chắc chắn, không phải luật engine phải hỏi lại ("Nguyễn Phúc Vĩnh Trinh" có bí
    danh "Nguyệt Đình" trùng một node khác, nhưng câu gõ "Nguyễn Phúc Vĩnh Trinh" thì chỉ có một người).
Tập (dev, test, fresh) giữ nguyên nên số lần đã chạy của từng tập vẫn đúng như eval/graph/bench/README.md ghi.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from contract import ids  # noqa: E402
from make_kin import THRESHOLD, clean, fold, head, strip_titles  # noqa: E402
from rawgraph import RawGraph, read_jsonl  # noqa: E402
from src.graph import derive  # noqa: E402

DATA, ONTOLOGY = ROOT / "data", ROOT / "ontology"
OUT = ROOT / "eval/graph/bench/contract"
DATASET = "data"   # tên thư mục nạp (cli load --in data): nlbench so với _Meta.dataset
SOURCES = {  # file realb -> file contract
    HERE / "questions.yaml": "questions.yaml",                    # dev + test (test đã chạy một lần)
    HERE / "fresh/questions.yaml": "fresh_round2.yaml",           # fresh vòng 2, đã chạy một lần
    HERE / "fresh_questions.yaml": "fresh_round3.yaml",           # fresh vòng 3 (make_fresh.py)
}
HEADER = """# [graph-query] {name}: câu hỏi của {source} chuyển sang dữ liệu contract (data/, ontology/) bằng
# eval/graph/bench/realb/to_contract.py, không sửa tay. Câu hỏi và tập giữ nguyên; id đổi sang person_id; đáp án, giá trị thuộc
# tính và trùng tên tính LẠI trên graph contract (rawgraph.from_contract, ngưỡng {threshold}). Chỗ đổi so với bản realb ghi ở note.
"""


def realb_to_person():
    """id node realb -> person_id. Cùng luật make_realb.py: người có bản ghi chủ thể -> ids.node_id(các bản ghi đó); người chỉ
    được nhắc -> mention_id nhỏ nhất của các lần nhắc ở đầu cạnh."""
    nodes = {n["node_id"]: n for n in read_jsonl(DATA / "nodes.jsonl")}
    id_rows = read_jsonl(DATA / "id_map.jsonl")
    persons = read_jsonl(DATA / "persons.jsonl")
    person_of = {m["node_id"]: m["person_id"] for m in read_jsonl(DATA / "membership.jsonl")}
    records = {line.split('"id": "', 1)[1].split('"', 1)[0] for line in
               (DATA / "branch_B.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    subject = {r["node_id"]: r["record_id"] for r in id_rows if r["role"] == "subject"}
    out, own = {}, set()
    for p in persons:
        recs = sorted({subject[n] for n in p["node_ids"] if n in subject and subject[n] in records})
        if recs:
            out[ids.node_id(recs)] = p["person_id"]
            own.add(p["person_id"])
    mentions = defaultdict(set)
    for e in read_jsonl(DATA / "edges.jsonl"):
        for side in ("source", "target"):
            n = e[side]["node_id"]
            mentions[person_of[n]].add(ids.mention_id("Person", nodes[n]["name"], e["provenance"]["record_id"]))
    for person_id, mids in mentions.items():
        if person_id not in own:
            out[min(mids)] = person_id
    if len(set(out.values())) != len(out):
        sys.exit("bảng đổi id không một-một")
    return out


class Names:
    """Khóa tên như make_kin.Maker, trên graph contract; tách theo phạm vi (chỉ Person, hoặc mọi node)."""

    def __init__(self, graph, person_only):
        self.own, self.loose, self.keys = defaultdict(set), defaultdict(set), {}
        for node_id, node in graph.nodes.items():
            if person_only and node["node_type"] != "Person":
                continue
            texts = [node["name"], *node["aliases"]]
            own = {fold(clean(text)) for text in texts}
            loose = own | {strip_titles(fold(clean(part))) for text in texts for part in (text, head(text))}
            self.keys[node_id] = own, loose
            for k in own:
                self.own[k].add(node_id)
            for k in loose:
                self.loose[k].add(node_id)

    def others(self, node_id):
        own, loose = self.keys[node_id]
        return ({n for k in own for n in self.loose[k]} | {n for k in loose for n in self.own[k]}) - {node_id}

    def homonym_group(self, key):
        found = self.own[key]
        return found if len(found) >= 2 and self.loose[key] == found else None


def convert(questions, mapping, graph, names_person, names_all, log):
    out = []
    for q in questions:
        q = json.loads(json.dumps(q))
        notes = []
        q["dataset"] = DATASET
        q["start"] = [mapping[i] for i in q["start"]]
        q["expected"] = [mapping[i] for i in q["expected"]]
        names = names_person if q.get("chain") else names_all
        if q["kind"] == "ambiguous":
            # khóa là tên câu hỏi thật sự gõ (dài nhất trong các tên/bí danh của ứng viên có mặt trong câu), không phải tên bất kỳ
            # của ứng viên: "NSƯT Thanh Loan" có bí danh "Thanh Loan", câu gõ "Thanh Loan" thì nhóm là mọi "Thanh Loan"
            text = fold(clean(q["question"]))
            keys = sorted({k for i in q["start"] for k in names.keys[i][0] if k in text}, key=lambda k: (-len(k), k))
            group = next((g for k in keys if (g := names.homonym_group(k))), None)
            if group is None:
                q["excluded"] = "contract: nhóm trùng tên không còn gọn (có node chỉ khớp lỏng), bộ sinh sẽ không chọn câu này"
                log["excluded_ambiguous"] += 1
            elif set(group) != set(q["start"]):
                notes.append(f"contract: ứng viên trùng tên {len(q['start'])} -> {len(group)}")
                q["start"] = sorted(group)
                q["start_names"] = [graph.nodes[i]["name"] for i in q["start"]]
                log["ambiguous_candidates_changed"] += 1
        elif q["kind"] == "out_of_scope" or not q["start"]:
            pass  # chỉ đổi id: phải bị từ chối dù có hay không có thực thể
        else:
            start = q["start"][0]
            others = names.others(start)
            if others:
                q["excluded"] = (f"contract: {graph.nodes[start]['name']!r} (tên hoặc bí danh, so không dấu) nay trùng với "
                                 f"{len(others)} node khác: " + ", ".join(sorted(f"{graph.nodes[o]['name']} ({graph.nodes[o]['node_type']})"
                                                                               for o in others))[:300])
                log[f"excluded_not_unique_{'person' if q.get('chain') else 'any'}"] += 1
            elif q["kind"] in ("answer", "empty"):
                filters = [(f["step"], f["value"]) for f in q.get("node_filters") or []]
                got = graph.answer(start, q["chain"], filters, THRESHOLD)
                if got != set(q["expected"]):
                    notes.append(f"contract: đáp án {len(q['expected'])} -> {len(got)}")
                    q["expected"] = sorted(got)
                    q["expected_names"] = [graph.nodes[i]["name"] for i in q["expected"]]
                    q["kind"] = "answer" if got else "empty"
                    log["expected_changed"] += 1
            elif q["kind"] == "attribute":
                attrs = graph.nodes[start]["attributes"]
                value = attrs.get(q["attribute"])  # khóa thuộc tính trong node, ví dụ birth_year
                if value != q.get("expected_value"):
                    notes.append(f"contract: giá trị {q.get('expected_value')} -> {value}")
                    q["expected_value"] = value
                    log["attribute_changed"] += 1
        if notes:
            q["note"] = "; ".join(filter(None, [q.get("note"), *notes]))
        log["questions"] += 1
        out.append(q)
    return out


def build_all():
    mapping = realb_to_person()
    state = {"id_map": {f"{r['record_id']}|{r['node_id']}": r for r in read_jsonl(DATA / "id_map.jsonl")},
             "persons": {p["person_id"]: p for p in read_jsonl(DATA / "persons.jsonl")}}
    derived = derive.derive_all(state, read_jsonl(DATA / "branch_B.jsonl"))
    graph = RawGraph.from_contract(DATA, ONTOLOGY, derived)
    names_person, names_all = Names(graph, True), Names(graph, False)
    files, logs = {}, {}
    for source, name in SOURCES.items():
        log = Counter()
        questions = convert(yaml.safe_load(source.read_text(encoding="utf-8")), mapping, graph, names_person, names_all, log)
        text = HEADER.format(name=name, source=source.relative_to(ROOT), threshold=THRESHOLD) + yaml.safe_dump(
            questions, allow_unicode=True, sort_keys=False, width=140)
        files[name], logs[name] = text, log
    return files, logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    files, logs = build_all()
    for name, text in files.items():
        path = OUT / name
        if args.check:
            ok = path.exists() and path.read_text(encoding="utf-8") == text
            print(f"{name}: {'khớp' if ok else 'KHÔNG khớp'}")
            if not ok:
                return 1
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"đã ghi {path.relative_to(ROOT)}: {dict(logs[name])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
