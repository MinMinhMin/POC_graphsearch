"""Dựng dataset mock `mockb` từ data/branch_B.jsonl: bản ghi người thật, cạnh trích bằng luật có bằng chứng nguyên văn.

  python eval/graph/mockb/make_mockb.py            # ghi eval/graph/mockb/*.jsonl, *.yaml
  python -m contract.check --dir eval/graph/mockb
  python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb --reset

Gồm hai phần:
  1. Nền: toàn bộ bộ silver (123 bản ghi, cạnh do Claude duyệt từng câu, method manual, confidence 1.0).
  2. Phần mở rộng: thêm người từ branch_B, chọn theo số tổ chức khác nhau được nhắc tới (người nối được nhiều hub
     đứng trước), mỗi tổ chức tối đa HUB_CAP người; thêm các cặp vợ chồng có bản ghi của cả hai, và người trùng tên
     với người đã chọn. Cạnh do luật dưới đây trích từ câu trong mô tả: method metadata, confidence 0.7. Hợp đồng
     (contract/schemas/edge.schema.json) chỉ cho metadata, llm, manual; metadata là giá trị gần nhất cho
     "trích bằng luật, không phải LLM, không phải người". Mọi cạnh đều có evidence nguyên văn từ bản ghi.

Mục đích: dữ liệu có hình dạng giống dữ liệu thật (hub, người nối nhiều hub, trùng tên, cạnh song song) để đo tầng
truy vấn và xem graph trên Neo4j. Luật trích có thể sai: đáp án của bộ câu hỏi (eval/graph/bench/mockb) tính
trên chính graph này ("graph đúng thì phải trả gì"), không đo chất lượng trích quan hệ.
"""
import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract import ids  # noqa: E402
from src.graph import gold  # noqa: E402

DATA = ROOT / "data/branch_B.jsonl"
FLAGS = ROOT / "contract/record_flags.csv"
SILVER = ROOT / "eval/graph/silver"
OUT = ROOT / "eval/graph/mockb"
TODAY = "2026-12-05"
CONFIDENCE = 0.7
HUB_CAP = 28        # số người tối đa cho mỗi tổ chức
MAX_PEOPLE = 640    # số người mở rộng tối đa (chưa tính cặp vợ chồng và người trùng tên)
MAX_SPOUSE_PAIRS = 36
MAX_HOMONYMS = 30

CLUB_PREFIX = r"(?:CLB|[Cc]âu lạc bộ|[Đđ]ội)\s+(?:bóng đá\s+)?"

# (tên chuẩn, loại, là câu lạc bộ, [mẫu regex]). Tên chuẩn trùng với silver để hai phần nối với nhau.
GAZETTEER = [
    # Trường, học viện
    ("Học viện Âm nhạc Quốc gia Việt Nam", "School", False, ["Học viện Âm nhạc Quốc gia Việt Nam", "Nhạc viện Hà Nội"]),
    ("Nhạc viện Thành phố Hồ Chí Minh", "School", False,
     ["Nhạc viện Thành phố Hồ Chí Minh", "Nhạc viện TP\\.? ?HCM", "Nhạc viện TP\\. Hồ Chí Minh"]),
    ("Đại học Quốc gia Hà Nội", "School", False, ["Đại học Quốc gia Hà Nội", "ĐHQGHN"]),
    ("Đại học Bách khoa Hà Nội", "School", False, ["Đại học Bách [Kk]hoa Hà Nội"]),
    ("Đại học Kinh tế Quốc dân", "School", False, ["Đại học Kinh tế Quốc dân"]),
    ("Đại học Ngoại thương", "School", False, ["Đại học Ngoại thương"]),
    ("Đại học Y Hà Nội", "School", False, ["Đại học Y Hà Nội"]),
    ("Đại học Sư phạm Hà Nội", "School", False, ["Đại học Sư phạm Hà Nội"]),
    ("Đại học Luật Hà Nội", "School", False, ["Đại học Luật Hà Nội"]),
    ("Đại học Văn hóa Hà Nội", "School", False, ["Đại học Văn h[oó]a Hà Nội"]),
    ("Đại học Sân khấu Điện ảnh Hà Nội", "School", False,
     ["Đại học Sân khấu(?: -|,)? ?Điện ảnh(?: Hà Nội)?", "Đại học Sân khấu Điện ảnh"]),
    ("Đại học Khoa học Tự nhiên", "School", False, ["Đại học Khoa học Tự nhiên"]),
    ("Đại học Khoa học Xã hội và Nhân văn", "School", False, ["Đại học Khoa học Xã hội và Nhân văn"]),
    ("Đại học Công nghệ", "School", False, ["Đại học Công nghệ(?! thông tin)"]),
    ("Đại học FPT", "School", False, ["Đại học FPT"]),
    ("Đại học VinUni", "School", False, ["VinUni"]),
    ("Đại học Cần Thơ", "School", False, ["Đại học Cần Thơ"]),
    ("Đại học Huế", "School", False, ["Đại học Huế"]),
    ("Học viện Quân y", "School", False, ["Học viện Quân y"]),
    ("Học viện Kỹ thuật Quân sự", "School", False, ["Học viện Kỹ thuật Quân sự"]),
    ("Học viện Cảnh sát nhân dân", "School", False, ["Học viện Cảnh sát nhân dân"]),
    ("Học viện Báo chí và Tuyên truyền", "School", False, ["Học viện Báo chí và Tuyên truyền"]),
    ("Học viện Ngoại giao", "School", False, ["Học viện Ngoại giao"]),
    ("Học viện Tài chính", "School", False, ["Học viện Tài chính"]),
    ("Đại học Harvard", "School", False, ["Đại học Harvard", "Harvard"]),
    ("Đại học Sorbonne", "School", False, ["Đại học Sorbonne", "Sorbonne"]),
    ("Đại học Yale", "School", False, ["Đại học Yale"]),
    ("Nhạc viện Tchaikovsky", "School", False, ["Nhạc viện Tchaikovsky"]),
    # Công ty, tập đoàn
    ("Vingroup", "Company", False, ["Vingroup"]),
    ("Vinhomes", "Company", False, ["Vinhomes"]),
    ("VinFast", "Company", False, ["VinFast"]),
    ("Vinmec", "Company", False, ["Vinmec"]),
    ("FPT", "Company", False, ["Tập đoàn FPT", "FPT(?! Play| Telecom)"]),
    ("Hòa Phát", "Company", False, ["Hòa Phát"]),
    ("Vinamilk", "Company", False, ["Vinamilk"]),
    ("T&T Group", "Company", False, ["T&T Group", "Tập đoàn T&T"]),
    ("NextTech", "Company", False, ["NextTech"]),
    ("Techcombank", "Company", False, ["Techcombank"]),
    ("Vietcombank", "Company", False, ["Vietcombank"]),
    ("BIDV", "Company", False, ["BIDV"]),
    ("VPBank", "Company", False, ["VPBank"]),
    ("Thaco", "Company", False, ["THACO", "Thaco"]),
    ("Sunhouse", "Company", False, ["Sunhouse"]),
    ("VNG", "Company", False, ["VNG"]),
    ("Google", "Company", False, ["Google"]),
    ("Microsoft", "Company", False, ["Microsoft"]),
    ("Đài Truyền hình Việt Nam", "Company", False, ["Đài Truyền hình Việt Nam", "VTV"]),
    ("Đài Tiếng nói Việt Nam", "Company", False, ["Đài Tiếng nói Việt Nam", "VOV"]),
    ("Tập đoàn Dầu khí Việt Nam", "Company", False, ["Tập đoàn Dầu khí(?: Việt Nam)?", "Petrovietnam"]),
    ("Tập đoàn Điện lực Việt Nam", "Company", False, ["Tập đoàn Điện lực(?: Việt Nam)?", "EVN"]),
    ("Vietnam Airlines", "Company", False, ["Vietnam Airlines"]),
    ("Công ty Cổ phần Nông nghiệp Quốc tế Hoàng Anh Gia Lai", "Company", False,
     ["Công ty Cổ phần Nông nghiệp Quốc tế Hoàng Anh Gia Lai", "HAGL Agrico"]),
    # Câu lạc bộ, đội tuyển
    ("Hoàng Anh Gia Lai", "Organization", True, ["Hoàng Anh Gia Lai(?! Group)", "HAGL(?! Agrico)"]),
    ("Công an Hà Nội", "Organization", True, ["Công an Hà Nội", "CAHN"]),
    ("Thể Công – Viettel", "Organization", True, ["Thể Công", "Viettel FC", CLUB_PREFIX + "Viettel"]),
    ("Hà Nội FC", "Organization", True, ["Hà Nội FC", "Hà Nội T&T", CLUB_PREFIX + "Hà Nội(?! T&T)"]),
    ("Sông Lam Nghệ An", "Organization", True, ["Sông Lam Nghệ An", "SLNA"]),
    ("Becamex Bình Dương", "Organization", True, ["Becamex Bình Dương", CLUB_PREFIX + "Bình Dương"]),
    ("Hồng Lĩnh Hà Tĩnh", "Organization", True, ["Hồng Lĩnh Hà Tĩnh"]),
    ("SHB Đà Nẵng", "Organization", True, ["SHB Đà Nẵng", CLUB_PREFIX + "Đà Nẵng"]),
    ("Quảng Nam FC", "Organization", True, ["Quảng Nam FC", CLUB_PREFIX + "Quảng Nam"]),
    ("Khánh Hòa FC", "Organization", True, ["Khánh Hòa FC", CLUB_PREFIX + "Khánh Hòa"]),
    ("Nam Định FC", "Organization", True, ["Thép Nam Định", CLUB_PREFIX + "Nam Định"]),
    ("Thanh Hóa FC", "Organization", True, ["Đông Á Thanh Hóa", CLUB_PREFIX + "Thanh Hóa"]),
    ("Hải Phòng FC", "Organization", True, [CLUB_PREFIX + "Hải Phòng", "Hải Phòng FC"]),
    ("Than Quảng Ninh", "Organization", True, ["Than Quảng Ninh"]),
    ("Đội tuyển bóng đá quốc gia Việt Nam", "Organization", True,
     ["[Đđ]ội tuyển (?:bóng đá )?(?:quốc gia )?Việt Nam"]),
    ("Đội tuyển U23 Việt Nam", "Organization", True, ["U23 Việt Nam"]),
    # Nhà hát, hội, viện, bệnh viện
    ("Nhà hát Ca múa nhạc Việt Nam", "Organization", False, ["Nhà hát Ca múa nhạc (?:Việt Nam|Trung ương)"]),
    ("Nhà hát Nhạc Vũ Kịch Việt Nam", "Organization", False, ["Nhà hát Nhạc Vũ Kịch"]),
    ("Nhà hát Cải lương Việt Nam", "Organization", False, ["Nhà hát Cải lương"]),
    ("Nhà hát Tuổi Trẻ", "Organization", False, ["Nhà hát Tuổi [Tt]rẻ"]),
    ("Nhà hát Kịch Việt Nam", "Organization", False, ["Nhà hát Kịch Việt Nam"]),
    ("Nhà hát Chèo Việt Nam", "Organization", False, ["Nhà hát Chèo Việt Nam"]),
    ("Hội Nhà văn Việt Nam", "Organization", False, ["Hội Nhà văn Việt Nam"]),
    ("Hội Nhạc sĩ Việt Nam", "Organization", False, ["Hội Nhạc sĩ Việt Nam"]),
    ("Hội Nhà báo Việt Nam", "Organization", False, ["Hội Nhà báo Việt Nam"]),
    ("Viện Toán học", "Organization", False, ["Viện Toán học"]),
    ("Viện Hàn lâm Khoa học và Công nghệ Việt Nam", "Organization", False, ["Viện Hàn lâm Khoa học và Công nghệ"]),
    ("Bệnh viện Bạch Mai", "Organization", False, ["Bệnh viện Bạch Mai"]),
    ("Bệnh viện Chợ Rẫy", "Organization", False, ["Bệnh viện Chợ Rẫy"]),
    ("Liên đoàn Bóng đá Việt Nam", "Organization", False, ["Liên đoàn Bóng đá Việt Nam", "VFF"]),
]
ORGS = {name: (kind, club, re.compile("(?<!\\w)(?:" + "|".join(patterns) + ")(?!\\w)"))
        for name, kind, club, patterns in GAZETTEER}

EVENT_PATTERNS = [
    r"SEA Games \d+", r"Asian Games \d+", r"AFF Cup \d{4}", r"Sao Mai(?: \d{4})", r"Giọng hát Việt(?: nhí)?(?: \d{4})",
    r"Hoa hậu (?:Việt Nam|Hoàn vũ Việt Nam|Thế giới Việt Nam) \d{4}", r"Vietnam Idol(?: \d{4})?",
    r"Olympic (?:Tokyo|Paris|Rio|London|Bắc Kinh) \d{4}", r"Cánh diều vàng \d{4}", r"Liên hoan phim Việt Nam lần thứ \d+",
]
EVENT = re.compile("(?<!\\w)(" + "|".join(EVENT_PATTERNS) + ")(?!\\w)")
EVENT_CUE = re.compile(r"tham gia|tham dự|dự thi|giành|đoạt|đạt|vô địch|huy chương|góp mặt|thi đấu|quán quân|á quân",
                       re.I)
EVENT_ROLE = re.compile(r"huy chương (?:vàng|bạc|đồng)|quán quân|á quân|giải nhất|giải nhì|giải ba|vô địch", re.I)

POSITION = re.compile(r"thủ môn|trung vệ|hậu vệ cánh (?:trái|phải)|hậu vệ|tiền vệ|tiền đạo|trợ lý huấn luyện viên|"
                      r"huấn luyện viên trưởng|huấn luyện viên", re.I)
YEAR_FROM = re.compile(r"từ (?:năm )?(\d{4})")
YEAR_TO = re.compile(r"(?:đến|tới) (?:năm )?(\d{4})")
YEAR_RANGE = re.compile(r"(\d{4})\s*[–\-—]\s*(\d{4})")
TITLES = r"(?:(?:ông|bà|nghệ sĩ|ca sĩ|diễn viên|doanh nhân|cầu thủ|nhạc sĩ|NSND|NSƯT|TS|GS|PGS|nhà báo|đạo diễn|MC|" \
         r"người mẫu|hoa hậu|á hậu|nhà thiết kế)\s+)*"
CAP = r"[A-ZÀ-ỸĐ][a-zà-ỹđ]+"
SPOUSE = re.compile(r"(?:kết hôn với|lấy chồng là|lấy vợ là|lấy chồng|lấy vợ|cưới|là vợ của|là chồng của|vợ là|chồng là|"
                    r"vợ chồng với)\s+" + TITLES + rf"({CAP}(?:\s+{CAP}){{1,3}})")


BIRTH = re.compile(r"\((?:[^()]*?\b)?sinh\s+(?:ngày\s+[\d/ ]*(?:tháng\s+\d+\s+)?)?(?:năm\s+)?(\d{4})", re.I)
BIRTH_RANGE = re.compile(r"\(\s*(?:sinh\s+)?(?:ngày\s+)?(?:\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+|\d{1,2}/\d{1,2}/)?"
                         r"(\d{4})\s*[–\-—]\s*(?:\d{4}|nay)?", re.I)


def birth_year(record, flag_row):
    """Năm sinh trong ngoặc ở đầu mô tả ("(sinh ngày 2 tháng 4 năm 1981)", "(1938–2008)"), hoặc None.

    Bỏ qua bản ghi bị cờ name_description_mismatch (mô tả của người khác) và bản ghi có tên chứa một năm khác.
    Chỉ node có năm sinh trong bản ghi mới mang thuộc tính; còn lại để trống để câu "sinh năm nào" trả no_info.
    """
    if "name_description_mismatch" in ((flag_row or {}).get("flags") or ""):
        return None
    text = ((record.get("description") or "") + " " + ((record.get("attrs") or {}).get("description") or ""))[:260]
    found = BIRTH.search(text) or BIRTH_RANGE.search(text)
    if not found:
        return None
    year = int(found.group(1))
    in_name = {int(y) for y in re.findall(r"\b(1[89]\d{2}|20[01]\d)\b", record["canonical_name"])}
    if not 1800 <= year <= 2015 or (in_name and year not in in_name):
        return None
    return year


def clean_dates(sentence):
    start = end = None
    if m := YEAR_RANGE.search(sentence):
        start, end = m.group(1), m.group(2)
    else:
        if m := YEAR_FROM.search(sentence):
            start = m.group(1)
        if m := YEAR_TO.search(sentence):
            end = m.group(1)
    return start, end


def sentences(record):
    for field, text in gold._text_fields(record):
        if field == "canonical_name":
            continue
        for m in gold.SENTENCE.finditer(text):
            sentence = m.group().strip()
            if len(sentence) > 25:
                yield field, sentence


def relation_for(kind, club, sentence):
    """(relation_type, thuộc tính) cho một câu nhắc tới một tổ chức, hoặc None."""
    role = gold.ROLE.search(sentence)
    role = role.group() if role else None
    if kind == "School":
        if gold.STUDY.search(sentence):
            return "studied_at", {}
        if role or gold.WORK.search(sentence):
            return "works_for", {"role": role}
    elif club and gold.PLAYER.search(sentence):
        position = POSITION.search(sentence)
        return "plays_for", {"position": position.group() if position else None}
    elif role or gold.WORK.search(sentence):
        return "works_for", {"role": role}
    return None


def edge(record, relation, source, target, attributes, field, evidence, relations):
    declared = relations[relation]
    attrs = {k: attributes.get(k) for k in declared}
    return {"relation_type": relation, "source": source, "target": target, "attributes": attrs,
            "provenance": {"record_id": record["id"], "field": field, "evidence": evidence, "method": "metadata",
                           "confidence": CONFIDENCE, "extracted_at": TODAY}}


def extract(record, relations):
    """(cạnh tới tổ chức và sự kiện, tên người được nhắc là vợ/chồng). Mỗi (tổ chức, quan hệ) lấy câu đầu tiên."""
    edges, seen, spouses = [], set(), []
    for field, sentence in sentences(record):
        for name, (kind, club, pattern) in ORGS.items():
            if not pattern.search(sentence):
                continue
            found = relation_for(kind, club, sentence)
            if not found or (name, found[0]) in seen:
                continue
            seen.add((name, found[0]))
            attrs = {**found[1]}
            attrs["start_date"], attrs["end_date"] = clean_dates(sentence)
            target = {"mention_id": ids.mention_id(kind, name), "name": name, "node_type": kind}
            edges.append(edge(record, found[0], {"record_id": record["id"]}, target, attrs, field, sentence,
                              relations))
        for m in EVENT.finditer(sentence):
            name = m.group(1)
            if ("event", name) in seen or not EVENT_CUE.search(sentence):
                continue
            seen.add(("event", name))
            role = EVENT_ROLE.search(sentence)
            target = {"mention_id": ids.mention_id("Event", name), "name": name, "node_type": "Event"}
            edges.append(edge(record, "participates_in", {"record_id": record["id"]}, target,
                              {"role": role.group() if role else None}, field, sentence, relations))
        for m in SPOUSE.finditer(sentence):
            spouses.append((m.group(1).strip(), field, sentence))
    return edges, spouses


def main():
    import yaml
    records = gold.read_jsonl(DATA)
    flags = gold.read_flags(FLAGS)
    relations = {r["name"]: r["attributes"] for r in yaml.safe_load((SILVER / "relation_types.yaml").read_text("utf-8"))}
    base_records = gold.read_jsonl(SILVER / "records.jsonl")
    base_ids = {r["id"] for r in base_records}

    people = []
    for record in records:
        row = flags.get(record["id"])
        if gold.record_type(record, row) != "Person" or record["id"] in base_ids:
            continue
        if "name_description_mismatch" in ((row or {}).get("flags") or ""):
            continue
        people.append(record)
    by_name = defaultdict(list)
    for record in people:
        by_name[record["canonical_name"].strip()].append(record)

    # 1. Người có cạnh tới tổ chức hoặc sự kiện; người nối nhiều tổ chức khác nhau đứng trước.
    candidates = []
    for record in people:
        edges, spouses = extract(record, relations)
        if edges:
            orgs = {e["target"]["name"] for e in edges}
            candidates.append((-len(orgs), record["id"], record, edges, spouses))
    candidates.sort(key=lambda c: c[:2])
    chosen, extracted, load = {}, {}, defaultdict(int)
    for _, _, record, edges, spouses in candidates:
        if len(chosen) >= MAX_PEOPLE:
            break
        orgs = {e["target"]["name"] for e in edges}
        if all(load[o] >= HUB_CAP for o in orgs):
            continue
        chosen[record["id"]] = record
        extracted[record["id"]] = (edges, spouses)
        for o in orgs:
            load[o] += 1

    # 2. Cặp vợ chồng mà cả hai đều có bản ghi (tên khớp đúng, không trùng tên với ai khác).
    spouse_edges, pairs = [], set()
    for record in people:
        if len(pairs) >= MAX_SPOUSE_PAIRS:
            break
        _, spouses = extract(record, relations) if record["id"] not in extracted else extracted[record["id"]]
        for name, field, sentence in spouses:
            other = by_name.get(name, [])
            if len(other) != 1 or other[0]["id"] == record["id"]:
                continue
            key = tuple(sorted((record["id"], other[0]["id"])))
            if key in pairs or name == record["canonical_name"].strip():
                continue
            pairs.add(key)
            for r in (record, other[0]):
                if r["id"] not in chosen:
                    chosen[r["id"]] = r
                    extracted.setdefault(r["id"], extract(r, relations))
            start, end = clean_dates(sentence)
            spouse_edges.append(edge(record, "spouse_of", {"record_id": record["id"]},
                                     {"record_id": other[0]["id"]}, {"start_date": start, "end_date": end},
                                     field, sentence, relations))
            break

    # 3. Người trùng tên gốc với người đã chọn (để thử tìm node xuất phát); không thêm cạnh.
    by_base = defaultdict(list)
    for record in people:
        by_base[gold._base_name(record["canonical_name"])].append(record)
    homonyms = {}
    for record_id in sorted(chosen):
        for other in sorted(by_base[gold._base_name(chosen[record_id]["canonical_name"])], key=lambda r: r["id"]):
            if len(homonyms) < MAX_HOMONYMS and other["id"] not in chosen and other["id"] not in homonyms:
                homonyms[other["id"]] = other

    new_records = {**chosen, **homonyms}
    out_edges = []
    for record_id in sorted(chosen):
        out_edges += extracted[record_id][0]
    out_edges += spouse_edges

    # Ghi: nền silver cộng phần mở rộng.
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("node_types.yaml", "mention_types.yaml", "relation_types.yaml"):
        shutil.copy(SILVER / name, OUT / name)
    base = {name: gold.read_jsonl(SILVER / name) for name in ("nodes.jsonl", "id_map.jsonl", "mention_map.jsonl",
                                                               "edges.jsonl")}
    by_id = {r["id"]: r for r in base_records}
    nodes, id_map = [], list(base["id_map.jsonl"])
    for node in base["nodes.jsonl"]:
        record = by_id.get(node["node_id"])
        year = birth_year(record, flags.get(node["node_id"])) if record and node["node_type"] == "Person" else None
        nodes.append({**node, "attributes": {"birth_year": year} if year else dict(node["attributes"])})
    for record_id in sorted(new_records):
        record = new_records[record_id]
        row_flags = [f for f in ((flags.get(record_id) or {}).get("flags") or "").split("|") if f]
        nodes.append({"node_id": record_id, "node_type": "Person", "name": record["canonical_name"],
                      "aliases": sorted(set(record.get("aliases") or [])),
                      "attributes": {"birth_year": year} if (year := birth_year(record, flags.get(record_id))) else {},
                      "source_ids": [record_id]})
        id_map.append({"record_id": record_id, "node_id": record_id, "method": "identity", "confidence": 1.0,
                       "reason": "mockb: mỗi bản ghi một node, chưa gộp", "flags": row_flags})
    gold.write_jsonl(OUT / "records.jsonl", base_records + [new_records[r] for r in sorted(new_records)])
    gold.write_jsonl(OUT / "nodes.jsonl", nodes)
    gold.write_jsonl(OUT / "id_map.jsonl", id_map)
    gold.write_jsonl(OUT / "mention_map.jsonl", base["mention_map.jsonl"])
    gold.write_jsonl(OUT / "edges.jsonl", base["edges.jsonl"] + out_edges)

    by_rel = defaultdict(int)
    for e in out_edges:
        by_rel[e["relation_type"]] += 1
    with_year = sum(1 for n in nodes if n["attributes"].get("birth_year"))
    print(f"{with_year}/{sum(n['node_type'] == 'Person' for n in nodes)} người có birth_year")
    print(f"đã ghi {OUT.relative_to(ROOT)}: {len(nodes)} node ({len(base['nodes.jsonl'])} từ silver, "
          f"{len(new_records)} mới gồm {len(homonyms)} người trùng tên), "
          f"{len(base['edges.jsonl']) + len(out_edges)} cạnh ({len(out_edges)} mới: {dict(by_rel)})")
    top = sorted(load.items(), key=lambda kv: -kv[1])[:8]
    print("hub (số người):", ", ".join(f"{n} {c}" for n, c in top))


if __name__ == "__main__":
    main()
