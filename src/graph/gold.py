"""Dựng khung bộ gold cho truy vấn nhiều bước (eval/graph/gold) và chuyển ứng viên đã duyệt thành edges.jsonl.

  python -m src.graph.gold skeleton [--data data/branch_B.jsonl] [--out eval/graph/gold] [--force]
  python -m src.graph.gold promote  [--out eval/graph/gold]

skeleton chọn bản ghi theo cụm (CLUSTERS), ghi records/nodes/id_map đúng định dạng docs/contract.md mục 2,
ontology riêng của bộ, drafts.jsonl (ứng viên cạnh do luật đề xuất, chưa phải nhãn) và scenarios.yaml khung.
promote ghi edges.jsonl từ các dòng drafts.jsonl có "accept": true cộng mọi dòng của edges.manual.jsonl.
Đáp án và cạnh do người đọc bản ghi quyết định; luật ở đây chỉ để đỡ công tìm câu.
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

from contract import ids

PERSON_L1 = "Người nổi tiếng & nhân vật công chúng"
SCHOOL_L2 = {"Trường phổ thông", "Cơ sở giáo dục nghề nghiệp"}
RECORD_TYPES = {"Person", "School"}

# Cụm: đối tượng được nhắc đến (tên chuẩn, loại, cách viết để tìm) và số bản ghi tối đa theo loại.
CLUSTERS = {
    "vingroup": {
        "caps": {"Person": 25, "School": 8},
        "targets": [("Vingroup", "Company", ["vingroup"]), ("Vinschool", "Company", ["vinschool"]),
                    ("Vinhomes", "Company", ["vinhomes"]), ("VinFast", "Company", ["vinfast"]),
                    ("Vinmec", "Company", ["vinmec"])],
    },
    "football": {
        "caps": {"Person": 40},
        "targets": [("Hoàng Anh Gia Lai", "Organization", ["hoàng anh gia lai", "hagl"]),
                    ("Công an Hà Nội", "Organization", ["công an hà nội"]),
                    ("Thể Công – Viettel", "Organization", ["thể công", "câu lạc bộ viettel", "clb viettel"])],
    },
    "music": {
        "caps": {"Person": 25},
        "targets": [("Học viện Âm nhạc Quốc gia Việt Nam", "School", ["học viện âm nhạc quốc gia", "nhạc viện hà nội"]),
                    ("Nhạc viện Thành phố Hồ Chí Minh", "School",
                     ["nhạc viện thành phố hồ chí minh", "nhạc viện tp. hồ chí minh", "nhạc viện tp hồ chí minh",
                      "nhạc viện tp.hcm"])],
    },
}
HOMONYM_CAP = 25

ROLE = re.compile(r"phó chủ tịch hội đồng quản trị|chủ tịch hội đồng quản trị|phó chủ tịch|chủ tịch|"
                  r"phó tổng giám đốc|tổng giám đốc|giám đốc điều hành|giám đốc|\bceo\b|đồng sáng lập|nhà sáng lập|"
                  r"sáng lập|thành viên hội đồng quản trị|hiệu trưởng|giảng viên|huấn luyện viên trưởng|"
                  r"trợ lý huấn luyện viên|huấn luyện viên", re.I)
PLAYER = re.compile(r"thi đấu|khoác áo|cầu thủ|thủ môn|tiền vệ|hậu vệ|tiền đạo|trung vệ|ra sân|chơi cho", re.I)
STUDY = re.compile(r"tốt nghiệp|theo học|học tại|sinh viên|học viên|thủ khoa|du học|đào tạo tại|được đào tạo", re.I)
WORK = re.compile(r"làm việc|công tác|giảng dạy|gia nhập", re.I)
SENTENCE = re.compile(r"[^.!?;\n]+[.!?;]?")


def _text_fields(record):
    yield "canonical_name", record["canonical_name"]
    if record.get("description"):
        yield "description", record["description"]
    if (record.get("attrs") or {}).get("description"):
        yield "attrs.description", record["attrs"]["description"]


def _levels(record):
    parts = ((record.get("attrs") or {}).get("path") or "").split(" › ")
    return [p.strip() for p in parts[1:]]


def _base_name(name):
    return ids.normalize_name(re.sub(r"\([^)]*\)", " ", name))


def read_flags(path):
    with open(path, encoding="utf-8", newline="") as f:
        return {row["record_id"]: row for row in csv.DictReader(f)}


def record_type(record, flag_row):
    """Person hoặc School theo record_flags rồi path; None nếu không thuộc hai loại này."""
    flags = (flag_row or {}).get("flags") or ""
    override = (flag_row or {}).get("node_type") or ("Person" if "composite_name" in flags else "")
    if override:
        return override if override in RECORD_TYPES else None
    levels = _levels(record)
    if levels and levels[0] == PERSON_L1:
        return "Person"
    if len(levels) > 1 and levels[1] in SCHOOL_L2:
        return "School"
    return None


def _alias_pattern(aliases):
    return re.compile("|".join(rf"(?<!\w){re.escape(a)}(?!\w)" for a in aliases), re.I)


def find_mentions(record, targets):
    """[(field, câu chứa tên, tên chuẩn, loại)] — mỗi (field, đối tượng) lấy câu đầu tiên."""
    found = []
    for name, node_type, aliases in targets:
        pattern = _alias_pattern(aliases)
        for field, text in _text_fields(record):
            if field == "canonical_name":
                if pattern.search(text):
                    found.append((field, text, name, node_type))
                continue
            for sentence in SENTENCE.finditer(text):
                if pattern.search(sentence.group()):
                    found.append((field, sentence.group().strip(), name, node_type))
                    break
    return found


def propose(cluster, rtype, sentence, target_name):
    """(relation_type, role, source) đề xuất cho một câu; relation_type None nghĩa là để người duyệt quyết."""
    role = ROLE.search(sentence)
    role = role.group() if role else None
    if rtype == "School":
        if target_name == "Vinschool":
            return "part_of", None, None
        if target_name == "Vingroup" and re.search(r"vinschool", sentence, re.I):
            return "subsidiary_of", None, {"name": "Vinschool", "node_type": "Company"}
        return None, None, None
    if cluster == "football":
        if PLAYER.search(sentence):
            return "plays_for", None, None
        return ("works_for", role, None) if role else (None, None, None)
    if cluster == "music":
        if STUDY.search(sentence):
            return "studied_at", None, None
        return ("works_for", role, None) if role or WORK.search(sentence) else (None, None, None)
    return ("works_for", role, None) if role or WORK.search(sentence) else (None, None, None)


def select(records, flags):
    """Bản ghi chọn theo cụm: ưu tiên bản ghi nhắc nhiều đối tượng của cụm, có mô tả, rồi theo id."""
    chosen, cluster_of = {}, {}
    for cluster, spec in CLUSTERS.items():
        scored = []
        for record in records:
            rtype = record_type(record, flags.get(record["id"]))
            if rtype not in spec["caps"]:
                continue
            hits = {m[2] for m in find_mentions(record, spec["targets"])}
            if hits:
                has_desc = any(f != "canonical_name" for f, _ in _text_fields(record))
                scored.append((-len(hits), not has_desc, record["id"], record, rtype))
        taken = defaultdict(int)
        for *_, record, rtype in sorted(scored, key=lambda s: s[:3]):
            if taken[rtype] < spec["caps"][rtype] and record["id"] not in chosen:
                taken[rtype] += 1
                chosen[record["id"]] = (record, rtype)
                cluster_of[record["id"]] = cluster
    # Người trùng tên với người đã chọn: để test tìm node xuất phát.
    by_base = defaultdict(list)
    for record in records:
        if record_type(record, flags.get(record["id"])) == "Person":
            by_base[_base_name(record["canonical_name"])].append(record)
    added = 0
    for record_id in sorted(r for r, (_, t) in chosen.items() if t == "Person"):
        for other in sorted(by_base[_base_name(chosen[record_id][0]["canonical_name"])], key=lambda r: r["id"]):
            if added < HOMONYM_CAP and other["id"] not in chosen:
                chosen[other["id"]] = (other, "Person")
                cluster_of[other["id"]] = "homonym"
                added += 1
    return chosen, cluster_of


def drafts_for(chosen, cluster_of):
    rows = []
    for record_id in sorted(chosen):
        record, rtype = chosen[record_id]
        cluster = cluster_of[record_id]
        clusters = CLUSTERS if cluster == "homonym" else {cluster: CLUSTERS[cluster]}
        for name, spec in clusters.items():
            for field, evidence, target, target_type in find_mentions(record, spec["targets"]):
                relation, role, source = propose(name, rtype, evidence, target)
                if source and source["name"] == target:
                    continue
                rows.append({
                    "draft_id": "", "accept": None, "relation_type": relation, "role": role,
                    "start_date": None, "end_date": None,
                    "source": source or {"record_id": record_id}, "source_label": record["canonical_name"],
                    "target": {"name": target, "node_type": target_type},
                    "record_id": record_id, "field": field, "evidence": evidence,
                    "rule": f"{name}:{relation or 'unknown'}", "note": "",
                })
    for i, row in enumerate(rows, 1):
        row["draft_id"] = f"d{i:04d}"
    return rows


def _relation(name, source, target, attributes, origin="data", group=None, symmetric=False, meaning=""):
    return {"name": name, "origin": origin, "group": group, "meaning": meaning,
            "source": {"types": source, "domain": None}, "target": {"types": target, "domain": None},
            "inverse": "", "symmetric": symmetric, "constraints": [], "attributes": attributes,
            "extracted_by_team": True, "evidence_count": 0, "example_record_ids": []}


def _node_type(name, origin="data", meaning=""):
    return {"name": name, "origin": origin, "domain": "People & Lifestyle", "meaning": meaning,
            "attributes": [], "path_groups": [], "record_count": 0, "example_record_ids": []}


def ontology():
    time = ["start_date", "end_date"]
    relations = [
        _relation("works_for", ["Person"], ["Company", "Organization", "School"], ["role", *time], "poc",
                  "Organizational", meaning="Làm việc hoặc giữ chức vụ tại tổ chức (gold: thêm Organization, School)"),
        _relation("owns", ["Person"], ["Company", "Organization"], [], "poc", "Ownership"),
        _relation("participates_in", ["Person"], ["Event"], ["role"], "poc", "Event"),
        _relation("subsidiary_of", ["Company"], ["Company"], [], "poc", "Business"),
        _relation("develops", ["Company"], ["Project"], [], "poc", "Production"),
        _relation("organizes", ["Company", "Organization"], ["Event"], [], "poc", "Event"),
        _relation("hosts", ["Project"], ["Event"], [], "poc", "Event"),
        _relation("spouse_of", ["Person"], ["Person"], time, group="Social", symmetric=True),
        _relation("plays_for", ["Person"], ["Organization"], ["position", *time], group="Organizational",
                  meaning="Thi đấu cho câu lạc bộ, đội tuyển (đề xuất cho feat/relation)"),
        _relation("studied_at", ["Person"], ["School"], time, group="Social",
                  meaning="Học tại cơ sở giáo dục (đề xuất cho feat/relation)"),
        _relation("part_of", ["School"], ["Company", "Organization"], [], group="Organizational",
                  meaning="Cơ sở giáo dục thuộc hệ thống, tổ chức (đề xuất cho feat/relation)"),
    ]
    node_types = [_node_type("Person", "poc"), _node_type("School")]
    mention_types = [_node_type(n, "poc" if n != "Organization" else "data")
                     for n in ("Company", "Organization", "Event", "Project")]
    return node_types, mention_types, relations


def scenarios(chosen, cluster_of, drafts):
    """Kịch bản khung: unsupported cho tới khi người gán ghi expected."""
    def anchor(cluster, relation):
        """Người có nhiều đối tượng khác nhau nhất qua quan hệ này: chuỗi nhiều bước mới có đường đi."""
        targets = defaultdict(set)
        for d in drafts:
            rid = d["source"].get("record_id")
            if rid and cluster_of.get(rid) == cluster and d["relation_type"] == relation:
                targets[rid].add(d["target"]["name"])
        if not targets:
            return None, None
        rid = min(targets, key=lambda r: (-len(targets[r]), r))
        return rid, chosen[rid][0]["canonical_name"]

    todo = "TODO: chưa gán đáp án. Duyệt drafts.jsonl, chạy promote, ghi expected rồi đổi status thành supported."
    items = []

    def add(sid, group, question, chain, params):
        items.append({"id": sid, "group": group, "question": question, "relation_chain": chain,
                      "params": params, "query": "", "expected": [], "status": "unsupported", "reason": todo})

    rid, name = anchor("vingroup", "works_for")
    add("G-V01", "công việc, chức vụ", "Những ai giữ chức vụ tại Vingroup?", ["^works_for"], {"company": "Vingroup"})
    if rid:
        add("G-V02", "quan hệ cá nhân", f"{name} có những đồng nghiệp nào cùng làm tại một công ty?",
            ["works_for", "^works_for"], {"node_id": rid})
    add("G-V03", "tổ chức", "Những trường nào thuộc hệ thống của công ty con của Vingroup?",
        ["^subsidiary_of", "^part_of"], {"company": "Vingroup"})
    rid, name = anchor("football", "plays_for")
    add("G-F01", "thể thao", "Ai từng thi đấu cho Hoàng Anh Gia Lai?", ["^plays_for"], {"club": "Hoàng Anh Gia Lai"})
    if rid:
        add("G-F02", "thể thao", f"{name} từng thi đấu cho những câu lạc bộ nào?", ["plays_for"], {"node_id": rid})
        add("G-F03", "thể thao", f"Ai từng là đồng đội của {name} ở câu lạc bộ?",
            ["plays_for", "^plays_for"], {"node_id": rid})
        add("G-F04", "thể thao", f"Đồng đội của {name} còn thi đấu cho những câu lạc bộ nào?",
            ["plays_for", "^plays_for", "plays_for"], {"node_id": rid})
    add("G-M01", "học vấn", "Ai từng học tại Học viện Âm nhạc Quốc gia Việt Nam?", ["^studied_at"],
        {"school": "Học viện Âm nhạc Quốc gia Việt Nam"})
    rid, name = anchor("music", "studied_at")
    if rid:
        add("G-M02", "học vấn", f"Những ai học cùng trường với {name}?", ["studied_at", "^studied_at"],
            {"node_id": rid})
        add("G-M03", "học vấn", f"Người học cùng trường với {name} đang làm việc ở đâu?",
            ["studied_at", "^studied_at", "works_for"], {"node_id": rid})
    homonym = next((chosen[r][0]["canonical_name"] for r in sorted(chosen) if cluster_of[r] == "homonym"), None)
    if homonym:
        items.append({"id": "G-H01", "group": "đồng tên", "question": f"{_base_name(homonym).title()} nào thi đấu, "
                      "làm việc hoặc học ở các tổ chức trong bộ này?", "relation_chain": [],
                      "params": {"person": homonym}, "query": "", "expected": [], "status": "unsupported",
                      "reason": "Định dạng kịch bản không biểu diễn được bước chọn ứng viên; kiểm bằng `python -m src.graph find` và `ask`."})
    return items


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_yaml(path, data, header):
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    Path(path).write_text(header + text, encoding="utf-8", newline="\n")


def cmd_skeleton(args):
    out = Path(args.out)
    protected = ["drafts.jsonl", "edges.jsonl", "edges.manual.jsonl", "scenarios.yaml", "nodes.jsonl", "id_map.jsonl"]
    existing = [p for p in protected if (out / p).exists()]
    if existing and not args.force:
        print(f"{out} đã có {', '.join(existing)} (có thể chứa nhãn đã gán); thêm --force để ghi đè", file=sys.stderr)
        return 1
    records = read_jsonl(args.data)
    flags = read_flags(args.record_flags)
    chosen, cluster_of = select(records, flags)
    drafts = drafts_for(chosen, cluster_of)
    out.mkdir(parents=True, exist_ok=True)

    write_jsonl(out / "records.jsonl", [chosen[r][0] for r in sorted(chosen)])
    nodes, id_map = [], []
    for record_id in sorted(chosen):
        record, rtype = chosen[record_id]
        row_flags = [f for f in ((flags.get(record_id) or {}).get("flags") or "").split("|") if f]
        nodes.append({"node_id": record_id, "node_type": rtype, "name": record["canonical_name"],
                      "aliases": sorted(set(record.get("aliases") or [])), "attributes": {},
                      "source_ids": [record_id]})
        id_map.append({"record_id": record_id, "node_id": record_id, "method": "identity", "confidence": 1.0,
                       "reason": "gold: mỗi bản ghi một node, chưa gộp", "flags": row_flags})
    write_jsonl(out / "nodes.jsonl", nodes)
    write_jsonl(out / "id_map.jsonl", id_map)
    write_jsonl(out / "drafts.jsonl", drafts)
    write_jsonl(out / "edges.jsonl", [])
    if not (out / "edges.manual.jsonl").exists():
        write_jsonl(out / "edges.manual.jsonl", [])
    node_types, mention_types, relations = ontology()
    head = "# [graph-query] Ontology riêng của bộ gold (src/graph/gold.py). Không phải ontology của dự án.\n"
    write_yaml(out / "node_types.yaml", node_types, head)
    write_yaml(out / "mention_types.yaml", mention_types, head)
    write_yaml(out / "relation_types.yaml", relations, head)
    write_yaml(out / "scenarios.yaml", scenarios(chosen, cluster_of, drafts),
               "# [graph-query] Kịch bản trên bộ gold. expected do người đọc bản ghi ghi; "
               "mục là node_id hoặc tên (trùng tên thì ghi node_id).\n")
    by_cluster = defaultdict(int)
    for c in cluster_of.values():
        by_cluster[c] += 1
    proposed = sum(d["relation_type"] is not None for d in drafts)
    print(f"đã ghi {out}: {len(chosen)} bản ghi ({dict(by_cluster)}), {len(drafts)} ứng viên cạnh "
          f"({proposed} có đề xuất quan hệ)")
    return 0


def draft_to_edge(draft, relations, today):
    relation = relations[draft["relation_type"]]
    endpoint = lambda e: e if "record_id" in e else {
        "mention_id": ids.mention_id(e["node_type"], e["name"], draft["record_id"]), "name": e["name"],
        "node_type": e["node_type"]}
    attributes = {k: draft.get(k) for k in relation["attributes"]}
    if "position" in attributes and draft.get("position") is None:
        attributes["position"] = draft.get("role")
    return {"relation_type": draft["relation_type"], "source": endpoint(draft["source"]),
            "target": endpoint(draft["target"]), "attributes": attributes,
            "provenance": {"record_id": draft["record_id"], "field": draft["field"], "evidence": draft["evidence"],
                           "method": "manual", "confidence": 1.0, "extracted_at": today}}


def cmd_promote(args):
    out = Path(args.out)
    relations = {r["name"]: r for r in yaml.safe_load((out / "relation_types.yaml").read_text(encoding="utf-8"))}
    drafts = read_jsonl(out / "drafts.jsonl")
    problems, edges = [], []
    for d in drafts:
        if d["accept"] is not True:
            continue
        if d["relation_type"] not in relations:
            problems.append(f"{d['draft_id']}: relation_type phải là một quan hệ trong relation_types.yaml")
            continue
        edges.append(draft_to_edge(d, relations, args.today))
    manual = out / "edges.manual.jsonl"
    if manual.exists():
        edges += read_jsonl(manual)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    write_jsonl(out / "edges.jsonl", edges)
    waiting = sum(d["accept"] is None for d in drafts)
    print(f"đã ghi {out / 'edges.jsonl'}: {len(edges)} cạnh; còn {waiting} ứng viên chưa duyệt")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m src.graph.gold", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sk = sub.add_parser("skeleton")
    sk.add_argument("--data", default="data/branch_B.jsonl")
    sk.add_argument("--record-flags", default="contract/record_flags.csv")
    sk.add_argument("--out", default="eval/graph/gold")
    sk.add_argument("--force", action="store_true", help="ghi đè cả file có thể chứa nhãn đã gán")
    sk.set_defaults(func=cmd_skeleton)
    pr = sub.add_parser("promote")
    pr.add_argument("--out", default="eval/graph/gold")
    pr.add_argument("--today", default=date.today().isoformat(), help="giá trị extracted_at của cạnh")
    pr.set_defaults(func=cmd_promote)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
