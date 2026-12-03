"""Luật gộp M1-M4 và luật chặn (thiết kế mục 6.6, bổ sung 5.2). Thà để trùng còn hơn gộp nhầm."""
import re
from itertools import combinations

from contract import ids
from contract.make_path_groups import path_levels
from src.entity import names, signals

RULES = ("M1", "M2", "M3", "M4")
EVIDENCE = {
    "M1": "cặp g500k_hold, mô tả giống hệt",
    "M2": "cùng tên, cùng path, mô tả giống hệt",
    "M3": "cùng tên gốc, cùng nhóm lá, ghi chú trong tên có trong mô tả bản kia",
    "M4": "LLM cho là cùng đối tượng",
}
TEST_FLAG = "test_record"
ALL_PAIRS_LIMIT = 30      # nhóm trùng lớn hơn thì chỉ ghép với bản ghi đầu
LLM_GROUP_LIMIT = 10      # số bản ghi tối đa một nhóm trùng tên đưa cho LLM

_YEAR = r"((?:1\d|20)\d\d)"
_BIRTH = (
    re.compile(r"(?<!\w)(?<!học )sinh(?: ra)?(?: ngày \d{1,2}(?: tháng \d{1,2})?| tháng \d{1,2})?"
               r"[ ,]*(?:năm )?" + _YEAR + r"(?!\w)", re.IGNORECASE),
    re.compile(r"(?<!\w)(?<!học )sinh(?: ngày)? \d{1,2}[/.\-]\d{1,2}[/.\-]" + _YEAR + r"(?!\w)", re.IGNORECASE),
    re.compile(r"\(\s*(?:\d{1,2}[/.]\d{1,2}[/.])?" + _YEAR + r"\s*[-–]"),
)


def birth_year(text):
    """Năm sinh nêu đầu tiên trong mô tả; None nếu không thấy."""
    text = names.collapse(text)
    found = [match for pattern in _BIRTH if (match := pattern.search(text))]
    return int(min(found, key=lambda m: m.start()).group(1)) if found else None


def _flags(flags, record_id):
    return flags[record_id].flags if record_id in flags else frozenset()


def description(record, flags):
    """Mô tả dùng làm bằng chứng; bản ghi bị cờ lệch tên thì không có."""
    if signals.MISMATCH_FLAG in _flags(flags, record["id"]):
        return ""
    return names.collapse(signals.description(record))


def match_name(name):
    """Tên so khớp: bỏ phần ngoặc và chức danh."""
    return ids.normalize_name(names.strip_honorific(names.split_qualifier(name)[0]))


def _path(record):
    return (record.get("attrs") or {}).get("path") or ""


def _mentions(text, phrase):
    return re.search(rf"(?<!\w){re.escape(ids.normalize_name(phrase))}(?!\w)", ids.normalize_name(text)) is not None


def _pairs(members):
    members = sorted(members)
    if len(members) <= ALL_PAIRS_LIMIT:
        return combinations(members, 2)
    return ((members[0], other) for other in members[1:])


def candidate_pairs(records, name_of, flags):
    """records: id -> bản ghi; name_of: id -> tên đã chuẩn hóa. -> {M1, M2, M3: [cặp đã sắp]}."""
    texts = {key: description(record, flags) for key, record in records.items()}
    held, same, base = set(), {}, {}
    for key, record in records.items():
        source = ((record.get("attrs") or {}).get("g500k_hold") or {}).get("source_entity_id")
        if source in records and source != key and texts[key] and texts[key] == texts[source]:
            held.add(tuple(sorted((key, source))))
        if texts[key]:
            same_key = (ids.normalize_name(names.strip_honorific(name_of[key])), _path(record), texts[key])
            same.setdefault(same_key, []).append(key)
        base.setdefault((match_name(name_of[key]), _path(record)), []).append(key)
    identical = {pair for members in same.values() for pair in _pairs(members)}
    noted = set()
    for members in base.values():
        if len(members) < 2:
            continue
        described = [key for key in members if texts[key]]
        for key in members:
            notes = [note for note in names.split_qualifier(name_of[key])[1] if len(note) >= 3]
            noted.update(tuple(sorted((key, other))) for other in described
                         if other != key and any(_mentions(texts[other], note) for note in notes))
    return {"M1": sorted(held), "M2": sorted(identical), "M3": sorted(noted)}


def llm_candidates(records, name_of, flags, decisions, taken):
    """Cặp đưa cho LLM xét (M4): cùng tên so khớp, loại, nhóm cấp 2; mô tả khác nhau; qua luật chặn."""
    buckets = {}
    for key, record in records.items():
        if description(record, flags):
            bucket = (match_name(name_of[key]), decisions[key].node_type, path_levels(_path(record)))
            buckets.setdefault(bucket, []).append(key)
    found = []
    for members in buckets.values():
        for pair in combinations(sorted(members)[:LLM_GROUP_LIMIT], 2):
            if (pair not in taken
                    and description(records[pair[0]], flags) != description(records[pair[1]], flags)
                    and not blockers(list(pair), records, name_of, flags, decisions)):
                found.append(pair)
    return sorted(found)


def blockers(group, records, name_of, flags, decisions):
    """Lý do cả nhóm không được gộp; rỗng nghĩa là không bị chặn."""
    if len(group) < 2:
        return []
    reasons = []
    types = sorted({decisions[key].node_type for key in group})
    if len(types) > 1:
        reasons.append(f"khác loại node: {', '.join(types)}")
    years = sorted({year for key in group if (year := birth_year(description(records[key], flags)))})
    if len(years) > 1:
        reasons.append(f"khác năm sinh: {', '.join(map(str, years))}")
    for key in group:
        if signals.MISMATCH_FLAG not in _flags(flags, key):
            own = birth_year(records[key].get("description"))
            other = birth_year((records[key].get("attrs") or {}).get("description"))
            if own and other and own != other:
                reasons.append(f"bản ghi {key} có hai năm sinh khác nhau ({own}, {other})")
    if "School" in types:
        places = sorted({ids.normalize_name("; ".join(notes)) for key in group
                         if (notes := names.split_qualifier(name_of[key])[1])})
        if len(places) > 1:
            reasons.append(f"trường khác địa điểm trong tên: {' / '.join(places)}")
    if any(TEST_FLAG in _flags(flags, key) for key in group):
        reasons.append("có bản ghi thử (test_record)")
    return reasons


def candidate_entry(rule, pair, reason):
    return {"kind": "merge_candidate", "rule": rule, "record_ids": list(pair), "reason": reason}


def merge_groups(pairs, certified, records, name_of, flags, decisions, notes=None):
    """Gộp theo luật đã chứng nhận (certified: luật -> cận dưới), kiểm luật chặn trên cả nhóm sau bắc cầu.

    -> (nhóm gộp, mục chờ xét). notes: (luật, cặp) -> bằng chứng thêm.
    """
    notes = notes or {}
    root, members, joined, review = {}, {}, {}, []

    def find(key):
        while root.get(key, key) != key:
            key = root[key]
        return key

    for rule in RULES:
        for pair in pairs.get(rule, ()):
            first, second = find(pair[0]), find(pair[1])
            if rule in certified and first == second:
                continue
            union = sorted(members.get(first, {pair[0]}) | members.get(second, {pair[1]}))
            problems = blockers(union if rule in certified else list(pair), records, name_of, flags, decisions)
            if problems or rule not in certified:
                reason = f"bị chặn: {'; '.join(problems)}" if problems else "luật chưa được chứng nhận"
                note = notes.get((rule, pair))
                review.append(candidate_entry(rule, pair, f"{reason}; {note}" if note else reason))
                continue
            keep, drop = sorted((first, second))
            root[drop] = keep
            members[keep] = set(union)
            members.pop(drop, None)
            for key, other in (pair, pair[::-1]):
                joined.setdefault(key, (rule, other, notes.get((rule, pair))))
    groups = []
    for found in members.values():
        group = sorted(found)
        details = {}
        for key in group[1:]:
            rule, other, note = joined[key]
            reason = f"{rule}: {EVIDENCE[rule]} (với {other})" + (f"; {note}" if note else "")
            details[key] = {"rule": rule, "confidence": certified[rule], "reason": reason}
        groups.append({"record_ids": group, "members": details})
    return sorted(groups, key=lambda g: g["record_ids"]), review
