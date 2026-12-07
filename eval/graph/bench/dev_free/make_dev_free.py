"""Sinh tập dev tự do riêng cho việc tinh chỉnh ngưỡng định tuyến & kiểm tra hướng B/D/E (KHÔNG đụng tập giữ kín multitype/).

Đọc trực tiếp out/converted/nodes.jsonl và out/converted/relationships.jsonl (không cần gọi LLM hay Neo4j), loại toàn bộ node
xuất phát đã dùng ở eval/graph/bench/multitype/questions.yaml, kiểm tra không trùng khung câu với ví dụ few-shot (vir2.DEFAULT_BANK),
và chủ đích phủ đủ 5 nhóm kiểm thử trọng yếu của báo cáo:
  - empty           câu đáp án rỗng trên node CÓ cạnh loại khác (đo độ thiên lệch trả nhầm kết quả)
  - direction_pair  cặp câu Người-Người bất đối xứng chỉ khác trật tự tham số (đo lỗi đảo chiều)
  - coworker        câu "đồng nghiệp" hai nghĩa (chỉ có works_for->^works_for vs chỉ có collaborates_with)
  - org_variant     tổ chức nhiều dạng tên (Công ty, Tập đoàn, Trường, Đài...) & câu hỏi đa loại
  - multihop        chuỗi 2 bước đa loại (works_for->located_in, spouse_of->born_in, born_in->^born_in, member_of->^member_of)
  - ambiguous       trùng tên mà chỉ một ứng viên có cạnh của quan hệ được hỏi (đo xếp hạng ứng viên theo bằng chứng đồ thị)
  - out_of_scope    phủ định quan hệ, quan hệ ngoài ontology, câu ngoài phạm vi graph

Chạy: .venv/bin/python eval/graph/bench/dev_free/make_dev_free.py
"""
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from src.graph import resolve, vir2  # noqa: E402

NODES_PATH = ROOT / "out" / "converted" / "nodes.jsonl"
EDGES_PATH = ROOT / "out" / "converted" / "relationships.jsonl"
MULTITYPE_PATH = ROOT / "eval" / "graph" / "bench" / "multitype" / "questions.yaml"
OUT = Path(__file__).with_name("questions.yaml")

SEED = 202612071
MIN_CONFIDENCE = 0.5
MAX_ANSWERS = 25
SYMMETRIC = {
    "spouse_of", "collaborates_with", "same_group_as", "confronts",
    "relative_of", "friend_of", "partner_of", "business_partner_of", "co_involved_with", "sibling_of",
}


def load_graph_data():
    nodes = {}
    by_key = defaultdict(list)
    with NODES_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            node = json.loads(line)
            nid = node["node_id"]
            nodes[nid] = node
            for level in resolve.LEVELS:
                for key in resolve.keys(node["name"], level):
                    by_key[(level, key)].append(nid)
            for alias in node.get("aliases") or []:
                for level in resolve.LEVELS:
                    for key in resolve.keys(alias, level):
                        by_key[(level, key)].append(nid)

    out_e = defaultdict(lambda: defaultdict(set))
    in_e = defaultdict(lambda: defaultdict(set))
    with EDGES_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            edge = json.loads(line)
            conf = max((p.get("confidence", 1.0) for p in edge.get("provenance") or []), default=1.0)
            if conf < MIN_CONFIDENCE:
                continue
            rt, s, t = edge["relation_type"], edge["source_id"], edge["target_id"]
            out_e[s][rt].add(t)
            in_e[t][rt].add(s)
            if rt in SYMMETRIC:
                out_e[t][rt].add(s)
                in_e[s][rt].add(t)
    return nodes, by_key, out_e, in_e


def traverse_chain(start_id, chain, out_e, in_e):
    frontier = {start_id}
    for step in chain:
        rev, rel = step.startswith("^"), step.lstrip("^")
        nxt = set()
        for cur in frontier:
            nxt |= (in_e[cur].get(rel, set()) if rev else out_e[cur].get(rel, set()))
        frontier = nxt
        if not frontier:
            break
    frontier.discard(start_id)
    return sorted(frontier)


def is_unique_name(nid, nodes, by_key):
    node = nodes[nid]
    name = node["name"]
    if "(" in name or len(name) < 4 or "/" in name or '"' in name:
        return False
    for level in resolve.LEVELS:
        for key in resolve.keys(name, level):
            hits = set(by_key.get((level, key), ()))
            if hits != {nid}:
                return False
    return True


def bank_masked_frames():
    frames = set()
    for ex in vir2.DEFAULT_BANK:
        frames.add(resolve.fold(ex.masked_question.lower().strip()))
    return frames


def direction_label(chain):
    if not chain:
        return None
    dirs = {s.startswith("^") for s in chain}
    if len(dirs) > 1:
        return "mixed"
    return "reverse" if chain[0].startswith("^") else "forward"


def build():
    nodes, by_key, out_e, in_e = load_graph_data()
    mt = yaml.safe_load(MULTITYPE_PATH.read_text(encoding="utf-8")) or []
    forbidden = {i for q in mt for i in q.get("start", [])}
    frames = bank_masked_frames()
    rng = random.Random(SEED)

    used_nodes = set(forbidden)
    out = []
    group_no = 0

    def add_group(category, kind, start_ids, chain, template, extra_variant=None):
        nonlocal group_no
        assert template.count("{X}") == 1 or kind == "out_of_scope", template
        masked = resolve.fold(template.replace("{X}", "[ENTITY]").lower().strip())
        if masked in frames:
            raise ValueError(f"trùng khung câu với kho ví dụ few-shot: {template!r}")
        group_no += 1
        gid = f"D{group_no:03d}"
        start_names = [nodes[i]["name"] for i in start_ids]
        if kind == "answer":
            expected = traverse_chain(start_ids[0], chain, out_e, in_e)
            assert expected, f"{gid}: expected rỗng cho kind=answer"
        elif kind == "empty":
            expected = traverse_chain(start_ids[0], chain, out_e, in_e)
            assert not expected, f"{gid}: expected khác rỗng cho kind=empty"
        else:
            expected = []
        expected_names = [nodes[i]["name"] for i in expected]
        base_q = template.replace("{X}", start_names[0]) if start_names else template
        variants = [("dau", base_q), ("khong_dau", resolve.fold(base_q).lower())]
        if extra_variant:
            variants.append(("dien_dat", extra_variant.replace("{X}", start_names[0]) if start_names else extra_variant))
        for idx, (variant, text) in enumerate(variants, 1):
            out.append({
                "id": f"{gid}-{idx}",
                "dataset": "data",
                "group": gid,
                "split": "dev",
                "category": category,
                "kind": kind,
                "variant": variant,
                "question": text,
                "hops": len(chain),
                "direction": direction_label(chain),
                "start": list(start_ids),
                "start_names": start_names,
                "chain": list(chain),
                "expected": expected,
                "expected_names": expected_names,
                "review": "dev-free-verified",
            })
        used_nodes.update(start_ids)

    def pick_nodes(predicate, limit):
        pool = [nid for nid in sorted(nodes) if nid not in used_nodes and predicate(nid)]
        rng.shuffle(pool)
        return pool[:limit]

    # 1. CÂU ĐÁP ÁN RỖNG (empty): node CÓ cạnh loại khác, hỏi một quan hệ hợp kiểu nhưng 0 cạnh
    empty_specs = [
        ("Person", ["works_for"], lambda n: bool(out_e[n].get("born_in")) and not out_e[n].get("works_for"),
         "{X} hiện công tác tại đơn vị nào?"),
        ("Person", ["works_for"], lambda n: bool(out_e[n].get("spouse_of")) and not out_e[n].get("works_for"),
         "Đơn vị mà {X} đang đầu quân là gì?"),
        ("Person", ["owns"], lambda n: bool(out_e[n].get("works_for")) and not out_e[n].get("owns"),
         "{X} là chủ sở hữu của tổ chức nào?"),
        ("Person", ["member_of"], lambda n: bool(out_e[n].get("born_in")) and not out_e[n].get("member_of"),
         "{X} gia nhập hội nhóm hay tổ chức nào?"),
        ("Person", ["lives_in"], lambda n: bool(out_e[n].get("born_in")) and not out_e[n].get("lives_in"),
         "Hiện giờ {X} định cư ở tỉnh thành nào?"),
        ("Person", ["superior_of"], lambda n: bool(in_e[n].get("superior_of")) and not out_e[n].get("superior_of"),
         "Ai đang làm việc dưới quyền chỉ đạo của {X}?"),
        ("Person", ["mentor_of"], lambda n: bool(in_e[n].get("mentor_of")) and not out_e[n].get("mentor_of"),
         "Những học trò nào từng được {X} dìu dắt?"),
        ("Person", ["collaborates_with"],
         lambda n: bool(out_e[n].get("born_in")) and not out_e[n].get("collaborates_with")
         and not traverse_chain(n, ["works_for", "^works_for"], out_e, in_e),
         "Những ai từng cộng tác cùng {X}?"),
        ("Person", ["works_for", "^works_for"],
         lambda n: bool(out_e[n].get("spouse_of")) and not out_e[n].get("collaborates_with")
         and not traverse_chain(n, ["works_for", "^works_for"], out_e, in_e),
         "Ai là người làm chung cơ quan với {X}?"),
        ("Organization", ["^owns"], lambda n: bool(out_e[n].get("located_in")) and not in_e[n].get("owns"),
         "Ai đang đứng tên sở hữu {X}?"),
    ]
    for ntype, chain, pred, tmpl in empty_specs:
        chosen = pick_nodes(lambda i, t=ntype, p=pred: nodes[i]["node_type"] == t and is_unique_name(i, nodes, by_key) and p(i), 1)
        if chosen:
            add_group("empty", "empty", chosen, chain, tmpl)

    # 2. CẶP ĐẢO CHIỀU NGƯỜI-NGƯỜI (direction_pair): khác trật tự tham số / chủ-bị động
    pair_specs = [
        (["superior_of"], "Ai hoạt động dưới quyền điều hành của {X}?"),
        (["^superior_of"], "{X} hoạt động dưới quyền điều hành của ai?"),
        (["superior_of"], "Những thuộc cấp của {X} là ai?"),
        (["^superior_of"], "Ai đứng đầu trực tiếp quản lý {X}?"),
        (["mentor_of"], "{X} từng truyền nghề cho những ai?"),
        (["^mentor_of"], "Ai đã truyền nghề cho {X}?"),
        (["successor_of"], "{X} lên nắm vị trí thay cho người tiền nhiệm nào?"),
        (["^successor_of"], "Ai lên nắm vị trí kế tiếp sau {X}?"),
        (["portrays"], "Diễn viên {X} từng hóa thân thành nhân vật nào?"),
        (["^portrays"], "Những diễn viên nào từng hóa thân thành nhân vật {X}?"),
        (["performs_work_of"], "Nghệ sĩ {X} từng trình bày sáng tác của tác giả nào?"),
        (["^performs_work_of"], "Những nghệ sĩ nào từng trình bày sáng tác của {X}?"),
    ]
    for chain, tmpl in pair_specs:
        chosen = pick_nodes(
            lambda i, ch=chain: nodes[i]["node_type"] == "Person" and is_unique_name(i, nodes, by_key)
            and 1 <= len(traverse_chain(i, ch, out_e, in_e)) <= MAX_ANSWERS, 1)
        if chosen:
            add_group("direction_pair", "answer", chosen, chain, tmpl)

    # 3. CÂU "ĐỒNG NGHIỆP" HAI NGHĨA (coworker): chỉ một trong hai chuỗi có cạnh thật
    wf_templates = [
        "Ai là đồng nghiệp làm chung đơn vị với {X}?",
        "Những đồng nghiệp của {X} gồm những ai?",
        "Đồng nghiệp cùng chỗ làm của {X} là ai?",
        "Ai đang làm đồng nghiệp với {X}?",
    ]
    wf_nodes = pick_nodes(
        lambda i: nodes[i]["node_type"] == "Person" and is_unique_name(i, nodes, by_key)
        and 1 <= len(traverse_chain(i, ["works_for", "^works_for"], out_e, in_e)) <= MAX_ANSWERS
        and not out_e[i].get("collaborates_with"), len(wf_templates))
    for nid, tmpl in zip(wf_nodes, wf_templates):
        add_group("coworker", "answer", [nid], ["works_for", "^works_for"], tmpl)

    collab_templates = [
        "Những đồng nghiệp từng phối hợp với {X} là ai?",
        "Ai là đồng nghiệp cộng tác với {X}?",
        "Đồng nghiệp cùng làm dự án với {X} là những ai?",
        "{X} từng bắt tay hợp tác với những ai?",
    ]
    collab_nodes = pick_nodes(
        lambda i: nodes[i]["node_type"] == "Person" and is_unique_name(i, nodes, by_key)
        and 1 <= len(out_e[i].get("collaborates_with", set()) - {i}) <= MAX_ANSWERS
        and not traverse_chain(i, ["works_for", "^works_for"], out_e, in_e), len(collab_templates))
    for nid, tmpl in zip(collab_nodes, collab_templates):
        add_group("coworker", "answer", [nid], ["collaborates_with"], tmpl)

    # 4. TỔ CHỨC NHIỀU DẠNG TÊN & ĐA LOẠI (org_variant)
    org_prefixes = ("công ty", "tập đoàn", "trường ", "đài ", "ngân hàng", "hãng ")
    org_specs = [
        (["^works_for"], "Organization",
         lambda i: nodes[i]["name"].lower().startswith(org_prefixes) and 1 <= len(in_e[i].get("works_for", ())) <= MAX_ANSWERS,
         "Những nhân sự nào đang công tác ở {X}?", "Ai từng làm tại {X}?"),
        (["^works_for"], "Organization",
         lambda i: nodes[i]["name"].lower().startswith(org_prefixes) and 1 <= len(in_e[i].get("works_for", ())) <= MAX_ANSWERS,
         "Danh sách cán bộ làm việc cho {X} gồm ai?", None),
        (["^member_of"], "Organization",
         lambda i: nodes[i]["name"].lower().startswith(org_prefixes) and 1 <= len(in_e[i].get("member_of", ())) <= MAX_ANSWERS,
         "Ai là hội viên trực thuộc {X}?", None),
        (["located_in"], "Organization",
         lambda i: nodes[i]["name"].lower().startswith(org_prefixes) and 1 <= len(out_e[i].get("located_in", ())) <= MAX_ANSWERS,
         "Trụ sở của {X} tọa lạc ở địa phương nào?", "{X} nằm tại vùng nào?"),
        (["located_in"], "Organization",
         lambda i: nodes[i]["name"].lower().startswith(org_prefixes) and 1 <= len(out_e[i].get("located_in", ())) <= MAX_ANSWERS,
         "{X} đóng quân ở đâu?", None),
        (["works_for"], "Person",
         lambda i: 1 <= len(out_e[i].get("works_for", ())) <= MAX_ANSWERS,
         "Cơ quan công tác của {X} là đơn vị nào?", None),
        (["member_of"], "Person",
         lambda i: 1 <= len(out_e[i].get("member_of", ())) <= MAX_ANSWERS,
         "{X} tham gia với tư cách hội viên ở tổ chức nào?", None),
        (["owns"], "Person",
         lambda i: 1 <= len(out_e[i].get("owns", ())) <= MAX_ANSWERS,
         "Doanh nghiệp nào do {X} làm chủ sở hữu?", None),
    ]
    for chain, ntype, pred, tmpl, extra in org_specs:
        chosen = pick_nodes(lambda i, t=ntype, p=pred: nodes[i]["node_type"] == t and is_unique_name(i, nodes, by_key) and p(i), 1)
        if chosen:
            add_group("org_variant", "answer", chosen, chain, tmpl, extra_variant=extra)

    # 5. ĐA BƯỚC 2-HOP (multihop)
    hop2_specs = [
        (["works_for", "located_in"], "Person", "Đơn vị mà {X} đang công tác tọa lạc ở địa phương nào?"),
        (["spouse_of", "born_in"], "Person", "Người kết hôn với {X} xuất thân từ quê quán nào?"),
        (["born_in", "^born_in"], "Person", "Những nhân vật nào có cùng quê sinh với {X}?"),
        (["member_of", "^member_of"], "Person", "Ai sinh hoạt chung tổ chức hội nhóm với {X}?"),
        (["works_for", "^works_for"], "Person", "Những người làm chung một cơ quan với {X} là ai?"),
        (["located_in", "^located_in"], "Organization", "Có những đơn vị nào nằm cùng địa bàn với {X}?"),
    ]
    for chain, ntype, tmpl in hop2_specs:
        chosen = pick_nodes(
            lambda i, t=ntype, ch=chain: nodes[i]["node_type"] == t and is_unique_name(i, nodes, by_key)
            and 1 <= len(traverse_chain(i, ch, out_e, in_e)) <= MAX_ANSWERS, 1)
        if chosen:
            add_group("multihop", "answer", chosen, chain, tmpl)

    # 6. TRÙNG TÊN CÓ ĐÚNG 1 ỨNG VIÊN CÓ CẠNH (ambiguous): kiểm chứng xếp hạng ứng viên có cạnh lên đầu
    ambig_by_name = defaultdict(list)
    for nid, n in nodes.items():
        if n["node_type"] == "Person" and "(" not in n["name"] and len(n["name"]) >= 5 and nid not in used_nodes:
            ambig_by_name[resolve.fold(n["name"].lower().strip())].append(nid)
    ambig_specs = [
        (["born_in"], "Quê hương nơi {X} chào đời ở đâu?"),
        (["works_for"], "{X} đầu quân cho cơ quan nào?"),
    ]
    for chain, tmpl in ambig_specs:
        rel = chain[0]
        picked_ids = None
        for _, nids in sorted(ambig_by_name.items()):
            if not (2 <= len(nids) <= 4):
                continue
            if any(i in used_nodes for i in nids):
                continue
            if len({nodes[i]["name"] for i in nids}) != 1:
                continue
            # Đảm bảo tất cả ứng viên cùng key đều thuộc tập này
            sample_name = nodes[nids[0]]["name"]
            all_clean = {nid for k in resolve.keys(sample_name, "clean") for nid in by_key.get(("clean", k), ())}
            if not all_clean or any(nodes[i]["node_type"] != "Person" for i in all_clean):
                continue
            with_edge = [i for i in all_clean if out_e[i].get(rel)]
            if len(with_edge) == 1 and len(all_clean) <= 5:
                picked_ids = sorted(all_clean)
                break
        if picked_ids:
            add_group("ambiguous", "ambiguous", picked_ids, chain, tmpl)

    # 7. NGOÀI PHẠM VI & PHỦ ĐỊNH (out_of_scope)
    person_for_oos = pick_nodes(lambda i: nodes[i]["node_type"] == "Person" and is_unique_name(i, nodes, by_key)
                                and bool(out_e[i].get("collaborates_with") or out_e[i].get("spouse_of")), 3)
    oos_specs = [
        (person_for_oos[0:1], "Những ai chưa bao giờ hợp tác cùng {X}?"),
        (person_for_oos[1:2], "Ai không phải vợ hoặc chồng của {X}?"),
        (person_for_oos[2:3], "Tài sản ròng hiện tại của {X} đạt bao nhiêu tỉ đồng?"),
        ([], "Dự báo thời tiết miền Bắc ngày mai thế nào?"),
    ]
    for sids, tmpl in oos_specs:
        if sids or "{X}" not in tmpl:
            # Với out_of_scope, start luôn rỗng theo chuẩn nlbench
            text = tmpl.replace("{X}", nodes[sids[0]]["name"]) if sids else tmpl
            add_group("out_of_scope", "out_of_scope", [], [], text)

    header = (
        "# [graph-query] Tập dev tự do (Bước 0), sinh bằng eval/graph/bench/dev_free/make_dev_free.py.\n"
        "# Tách hoàn toàn khỏi tập giữ kín eval/graph/bench/multitype/questions.yaml; dùng để chỉnh ngưỡng B/D/E.\n"
    )
    OUT.write_text(header + yaml.safe_dump(out, allow_unicode=True, sort_keys=False), encoding="utf-8")
    cats = defaultdict(int)
    for item in out:
        cats[item["category"]] += 1
    print(f"Đã ghi {len(out)} câu ({group_no} nhóm) -> {OUT}")
    for cat, count in sorted(cats.items()):
        print(f"  {cat}: {count}")


if __name__ == "__main__":
    build()
