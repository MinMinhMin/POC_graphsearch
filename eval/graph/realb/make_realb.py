"""Dựng dataset `realb` từ data thật (data/edges.jsonl, nodes, id_map, persons, membership, branch_B đã dọn trùng).

  python eval/graph/realb/make_realb.py              # ghi eval/graph/realb/*.jsonl, *.yaml
  python -m contract.check --dir eval/graph/realb    # 0 lỗi
  python -m src.graph load --in eval/graph/realb --ontology eval/graph/realb --reset

Khác mock (mockb): cạnh là cạnh THẬT do nhóm relation trích (người nối người, `method: model`, độ tin cậy 0,2 đến 1,0), node là NGƯỜI
(`persons.jsonl` của nhóm entity gộp các lần nhắc `record~pN` cùng một người), không có cạnh nào do luật của nhánh này trích.
Chuyển sang định dạng contract hiện hành mà không sửa contract/:
  - người có bản ghi riêng (là chủ thể của ít nhất một bản ghi, role subject): node_id = record_id nhỏ nhất trong các bản ghi đó,
    source_ids = các bản ghi đó, id_map một dòng mỗi bản ghi; `role` bị schema cấm nên bỏ;
  - người chỉ được nhắc tới (không có bản ghi riêng): không có node, thành node ngoài (`external`) qua mention_map như tổ chức ở mockb;
  - đầu cạnh `{"node_id": record~pN}` -> `{"mention_id", "name", "node_type"}` + dòng mention_map trỏ về node của người đó;
  - `method: model` -> `llm` (giá trị gần nhất contract cho phép); độ tin cậy, bằng chứng giữ nguyên.
Thuộc tính node suy từ mô tả của chính bản ghi của người đó (bản ghi bị cờ name_description_mismatch thì bỏ): birth_year, gender
(src/graph/gender.py, thiếu bằng chứng thì không có khóa), description (một hai câu đầu). Cạnh không bị lọc ở đây.
Hợp đồng với nhóm khác: các điểm lệch contract xem docs/query-scope/real-data-audit-and-plan.md mục 3.4.
"""
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract import ids  # noqa: E402
from src.graph import gender, profile  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "eval/graph/realb"
TODAY = "2026-12-06"

# (tên, đối xứng, nghĩa). Chiều của quan hệ có hướng theo cạnh thật: nguồn là chủ thể của câu nói trong bằng chứng.
RELATIONS = [
    ("parent_of", False, "Là cha hoặc mẹ của (nguồn là cha mẹ, đích là con)"),
    ("spouse_of", True, "Là vợ hoặc chồng của"),
    ("sibling_of", True, "Là anh, chị, em ruột của"),
    ("relative_of", True, "Là họ hàng của (ngoài cha mẹ, con, vợ chồng, anh chị em)"),
    ("superior_of", False, "Là cấp trên, người đứng đầu của (nguồn là cấp trên, đích là cấp dưới)"),
    ("successor_of", False, "Kế nhiệm, thay thế (nguồn là người kế nhiệm, đích là người tiền nhiệm)"),
    ("mentor_of", False, "Là thầy, người dìu dắt của (nguồn là thầy, đích là học trò)"),
    ("friend_of", True, "Là bạn của"),
    ("partner_of", True, "Là người yêu, bạn đời của (không phải vợ chồng)"),
    ("business_partner_of", True, "Là đối tác kinh doanh của"),
    ("collaborates_with", True, "Hợp tác, làm việc cùng"),
    ("same_group_as", True, "Cùng nhóm, ban nhạc, tổ chức với"),
    ("co_involved_with", True, "Cùng tham gia một sự kiện, vụ việc với"),
    ("confronts", True, "Đối đầu, giao chiến với"),
    ("portrays", False, "Đóng vai, thủ vai (nguồn là diễn viên, đích là nhân vật)"),
    ("performs_work_of", False, "Thể hiện tác phẩm của (nguồn là người biểu diễn, đích là tác giả)"),
]


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_yaml(path, data, header):
    Path(path).write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
                          encoding="utf-8", newline="\n")


def ontology_files():
    relations = [{"name": name, "origin": "data", "group": "Social", "meaning": meaning,
                  "source": {"types": ["Person"], "domain": None}, "target": {"types": ["Person"], "domain": None},
                  "inverse": "", "symmetric": symmetric, "constraints": [], "attributes": [],
                  "extracted_by_team": True, "evidence_count": 0, "example_record_ids": []}
                 for name, symmetric, meaning in RELATIONS]
    person = [{"name": "Person", "origin": "poc", "domain": "People & Lifestyle", "meaning": "", "attributes": [],
               "path_groups": [], "record_count": 0, "example_record_ids": []}]
    return relations, person


def main():
    branch_b = {r["id"]: r for r in read_jsonl(DATA / "branch_B.jsonl")}
    nodes_in = {n["node_id"]: n for n in read_jsonl(DATA / "nodes.jsonl")}
    id_map_in = read_jsonl(DATA / "id_map.jsonl")
    persons = {p["person_id"]: p for p in read_jsonl(DATA / "persons.jsonl")}
    membership = {m["node_id"]: m for m in read_jsonl(DATA / "membership.jsonl")}
    edges_in = read_jsonl(DATA / "edges.jsonl")

    subject_record = {r["node_id"]: r for r in id_map_in if r["role"] == "subject"}
    flags_of = {r["record_id"]: r["flags"] for r in id_map_in if r["flags"]}
    mismatch = {rid for rid, f in flags_of.items() if "name_description_mismatch" in f}

    nodes, id_map = [], []
    stats = Counter()
    node_of_person = {}
    for person_id in sorted(persons):
        p = persons[person_id]
        records = []   # (bản ghi, điểm khớp, dòng id_map gốc) của các bản ghi mà người này là chủ thể
        for node_id in p["node_ids"]:
            row = subject_record.get(node_id)
            if row and row["record_id"] in branch_b:
                records.append((branch_b[row["record_id"]], membership[node_id].get("score"), row))
        if not records:
            stats["mention_only"] += 1
            continue
        usable = [r for r, _, _ in records if r["id"] not in mismatch]
        described = [r for r in usable if r.get("description")]
        attributes = {}
        year = next((y for r in described if (y := profile.birth_year(r["canonical_name"], r["description"]))), None)
        if year:
            attributes["birth_year"] = year
        sex, why = gender.infer([(r["canonical_name"], r.get("description")) for r in usable])
        if sex:
            attributes["gender"], attributes["gender_evidence"] = sex, why
        if described:
            best = max(described, key=lambda r: len(r["description"]))
            attributes["description"] = profile.summary(best["description"])
        source_ids = sorted({r["id"] for r, _, _ in records})
        node_id = ids.node_id(source_ids)
        node_of_person[person_id] = node_id
        nodes.append({"node_id": node_id, "node_type": "Person", "name": p["name"], "aliases": sorted(p["aliases"]),
                      "attributes": attributes, "source_ids": source_ids})
        for record, score, row in sorted(records, key=lambda t: t[0]["id"]):
            id_map.append({"record_id": record["id"], "node_id": node_id, "method": "rule",
                           "confidence": score if score is not None else 1.0,
                           "reason": "realb: persons.jsonl của nhóm entity (chủ thể của bản ghi)", "flags": row["flags"]})
        stats["person"] += 1
        stats["birth_year"] += bool(year)
        stats["gender"] += bool(sex)
        stats["description"] += "description" in attributes

    # Người chỉ được nhắc tới: các lần nhắc của cùng một người trỏ về lần nhắc nhỏ nhất (node ngoài, như tổ chức ở mockb).
    mention_id_of = {}
    for e in edges_in:
        for side in ("source", "target"):
            mention = e[side]["node_id"]
            mention_id_of[mention] = ids.mention_id("Person", nodes_in[mention]["name"], e["provenance"]["record_id"])
    representative = {}
    for mention, mid in mention_id_of.items():
        person_id = membership[mention]["person_id"]
        if person_id not in node_of_person:
            representative[person_id] = min(representative.get(person_id, mid), mid)

    edges, mention_map, seen = [], {}, set()
    for e in edges_in:
        record_id = e["provenance"]["record_id"]
        ends = {}
        for side in ("source", "target"):
            mention = e[side]["node_id"]
            person_id = membership[mention]["person_id"]
            name, mid = nodes_in[mention]["name"], mention_id_of[mention]
            ends[side] = {"mention_id": mid, "name": name, "node_type": "Person"}
            target = node_of_person.get(person_id) or representative[person_id]
            if target != mid:
                mention_map[mid] = {"mention_id": mid, "target_id": target, "method": "rule",
                                    "confidence": membership[mention].get("score") or 1.0,
                                    "reason": f"realb: {mention} thuộc người {person_id} (persons.jsonl)"}
        provenance = {k: e["provenance"][k] for k in ("record_id", "field", "evidence", "confidence")}
        provenance["method"] = "llm"      # contract chỉ nhận metadata | llm | manual; dữ liệu gốc ghi "model"
        provenance["extracted_at"] = e["provenance"]["extracted_at"][:10]
        edge = {"relation_type": e["relation_type"], "source": ends["source"], "target": ends["target"],
                "attributes": {}, "provenance": provenance}
        key = json.dumps(edge, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            edges.append(edge)

    # Không ghi records.jsonl: các bản ghi chứa bằng chứng gồm cả bản ghi mà chủ thể không phải người (ảnh, chú thích), contract đòi id_map
    # phủ đủ chúng, mà đưa chúng thành node sẽ làm tên người trùng với chú thích ảnh. Thay vào đó kiểm tại đây: bằng chứng của
    # mọi cạnh phải có nguyên văn trong trường nguồn của bản ghi trong branch_B.
    for edge in edges:
        record = branch_b[edge["provenance"]["record_id"]]
        field = edge["provenance"]["field"]
        text = record["canonical_name"] if field == "canonical_name" else \
            record.get("description") if field == "description" else (record.get("attrs") or {}).get(field.split(".", 1)[-1])
        assert edge["provenance"]["evidence"] in (text or ""), f"bằng chứng không nguyên văn: {record['id']} {field}"

    OUT.mkdir(parents=True, exist_ok=True)
    relations, person_type = ontology_files()
    write_yaml(OUT / "relation_types.yaml", relations, "# [graph-query] 16 quan hệ của cạnh thật (eval/graph/realb/make_realb.py). "
               "Ontology do nhóm relation chốt; đây là bản đọc theo cạnh thật.\n")
    write_yaml(OUT / "node_types.yaml", person_type, "# [graph-query] realb chỉ có người (nhóm entity chưa gán loại khác).\n")
    write_yaml(OUT / "mention_types.yaml", [], "# [graph-query] realb: đầu cạnh luôn là người nên không có loại node chỉ được nhắc.\n")
    write_jsonl(OUT / "nodes.jsonl", nodes)
    write_jsonl(OUT / "id_map.jsonl", sorted(id_map, key=lambda r: r["record_id"]))
    write_jsonl(OUT / "mention_map.jsonl", sorted(mention_map.values(), key=lambda r: r["mention_id"]))
    write_jsonl(OUT / "edges.jsonl", edges)
    by_rel = Counter(e["relation_type"] for e in edges)
    print(f"đã ghi {OUT.relative_to(ROOT)}: {stats['person']} người có bản ghi riêng ({stats['birth_year']} có birth_year, "
          f"{stats['gender']} có gender, {stats['description']} có description; bỏ {stats['mention_only']} người chỉ được nhắc tới "
          f"mà không có cạnh), {len(edges)} cạnh, {len(representative)} người chỉ được nhắc tới thành node ngoài, "
          f"{len(mention_map)} dòng mention_map, {len(id_map)} dòng id_map")
    print(dict(by_rel))


if __name__ == "__main__":
    main()
