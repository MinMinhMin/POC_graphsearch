"""Cặp ứng viên cho bước tìm quan hệ.

Hai thực thể đã gom (người, tổ chức hoặc địa điểm) khác nhóm cùng có node trên một dòng là một cặp. Cặp thấy ở nhiều
dòng chỉ được xét một lần, từ dòng nêu họ gần nhau nhất. Đoạn văn đưa model gồm tên dòng và tối đa ba câu mô tả có tên.
"""
import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from contract.check import field_texts
from contract.validate import DESCRIPTION_FIELDS, MISMATCH_FLAG
from src.entity import kinds as node_kinds
from src.entity.kinds import PERSON
from src.relation import relations

NAME_FIELD = "canonical_name"
TEST_FLAG = "test_record"
SENTENCES = 3                                   # số câu mô tả tối đa trong đoạn văn
SHARED = ("sentence", "subject", "title", "apart")      # chung câu; có người của dòng; cùng trong tên dòng; khác câu
SIDES = ("A", "B")


class PairError(Exception):
    """Không sinh được cặp; thông báo nêu cách sửa."""


@dataclass(frozen=True)
class Part:
    """Một câu của đoạn văn và vị trí tên hai người trong câu."""
    field: str
    text: str
    a: tuple
    b: tuple


@dataclass(frozen=True)
class Pair:
    end_a: str              # id nhóm của đầu A: loại đứng trước; cùng loại thì đầu của dòng nếu có, không thì id nhỏ hơn
    end_b: str
    kind_a: str
    kind_b: str
    profile: str            # khóa của hồ sơ quan hệ, ví dụ "Person-Organization"
    node_a: tuple           # node của mỗi đầu trên dòng được chọn
    node_b: tuple
    record_id: str
    records: int            # số dòng có cả hai đầu
    shared: str             # một trong SHARED, của dòng được chọn
    title: str
    parts: tuple            # Part theo thứ tự trong đoạn văn
    text: str               # các câu nối lại, đúng dạng đưa model trên máy
    spans: dict             # "A"/"B" -> ((đầu, cuối), ...) trong text
    name_a: str             # cách viết dài nhất trong đoạn văn
    name_b: str

    @property
    def pair_id(self):
        return "|".join(sorted((self.end_a, self.end_b)))


def passage(pair):
    """Đoạn văn gửi ra ngoài: bỏ dấu nối câu thừa."""
    return re.sub(r"\.?\s+\.(\s+|$)", ". ", pair.text).strip()


def _mentions(members):
    for node, row in members:
        mismatched = MISMATCH_FLAG in (row.get("flags") or ())
        for mention in node["attributes"].get("mentions") or []:
            if not (mismatched and mention["field"] in DESCRIPTION_FIELDS):
                yield mention


def _shared(first, second):
    """Hai người gần nhau tới đâu trên một dòng, theo thứ tự SHARED."""
    sides = [list(_mentions(members)) for members in (first, second)]
    described = [{m["text"] for m in side if m["field"] != NAME_FIELD} for side in sides]
    if described[0] & described[1]:
        return "sentence"
    if all(any(m["field"] == NAME_FIELD for m in side) for side in sides):
        return "title"
    return "subject" if _has_subject(first) or _has_subject(second) else "apart"


def _has_subject(members):
    return any(row.get("role", "subject") == "subject" for _, row in members)


def _locate(record, field, sentence):
    """(đoạn trích nguyên văn của câu trong trường nguồn, vị trí); None khi không có. Câu của node đã gộp khoảng
    trắng nên khớp lại với khoảng trắng bất kỳ."""
    pattern = r"\s+".join(map(re.escape, sentence.split()))
    for raw in field_texts(record, field) or []:
        found = re.search(pattern, raw) if pattern else None
        if found:
            return found.group(), found.start()
    return None


def _entries(first, second):
    """{(trường, câu): (vị trí của A, vị trí của B)} theo thứ tự gặp."""
    found = {}
    for side, members in enumerate((first, second)):
        for mention in _mentions(members):
            spans = found.setdefault((mention["field"], mention["text"]), (set(), set()))
            spans[side].add((mention["start"], mention["end"]))
    return found


def _chosen(record, entries):
    """Khóa của các câu vào đoạn văn: tên dòng, rồi câu mô tả ưu tiên câu có cả hai, xếp lại theo thứ tự mô tả."""
    def position(key):
        found = _locate(record, *key)
        return found[1] if found else len(entries)

    titles = [key for key in entries if key[0] == NAME_FIELD]
    ranked = sorted((key for key in entries if key[0] != NAME_FIELD),
                    key=lambda key: (not all(entries[key]), not entries[key][1], position(key)))
    body = ranked[:SENTENCES]
    for side in (0, 1):
        if not any(entries[key][side] for key in [*titles[:1], *body]):
            extra = next((key for key in [*ranked, *titles] if entries[key][side]), None)
            if extra is None:
                return None
            body = [*body[:SENTENCES - 1], extra]
    return [*titles[:1], *sorted(body, key=lambda key: (key[0] != NAME_FIELD, position(key)))]


def _assemble(entries, keys):
    """(parts, text, spans); tên chồng lên tên đứng trước thì bỏ."""
    parts, text, spans = [], "", ([], [])
    for key in keys:
        field, sentence = key
        kept, last = ([], []), 0
        for start, end, side in sorted((s, e, side) for side in (0, 1) for s, e in entries[key][side]):
            if start >= last:
                kept[side].append((start, end))
                spans[side].append((len(text) + start, len(text) + end))
                last = end
        parts.append(Part(field, sentence, tuple(kept[0]), tuple(kept[1])))
        text += sentence.rstrip() + " . "
    return tuple(parts), text, {name: tuple(found) for name, found in zip(SIDES, spans)}


def _order(entity):
    """Khóa sắp thực thể (loại, id nhóm): loại theo node_kinds.ORDER, rồi id nhóm."""
    return node_kinds.ORDER.index(entity[0]), entity[1]


def _pair(record, people, found):
    """Pair từ dòng gần nhất trong found: [(hạng, record_id, thực thể x, thực thể y)]; x đứng trước y theo _order."""
    rank, record_id, x, y = min(found)
    if x[0] == y[0] and _has_subject(people[record_id][y]) and not _has_subject(people[record_id][x]):
        x, y = y, x
    first, second = people[record_id][x], people[record_id][y]
    entries = _entries(first, second)
    keys = _chosen(record, entries)
    if keys is None:
        return None
    parts, text, spans = _assemble(entries, keys)
    names = [[text[start:end] for start, end in spans[side]] for side in SIDES]
    if not all(names):
        return None
    return Pair(x[1], y[1], x[0], y[0], relations.profile_for(x[0], y[0]).key,
                tuple(node["node_id"] for node, _ in first), tuple(node["node_id"] for node, _ in second),
                record_id, len(found), SHARED[rank], record.get(NAME_FIELD) or "", parts, text, spans,
                *(min(side, key=lambda name: -len(name)) for side in names))


def candidates(records, nodes, membership, id_rows, kinds=(PERSON,)):
    """([Pair] sắp theo hai đầu, số đếm). records: record_id -> bản ghi.

    membership: dòng của file gom mọi loại được chọn; mỗi dòng có node_id và khóa nhóm của loại (person_id,
    organization_id, location_id). Node của loại không được chọn bị bỏ qua và không cần có trong membership.
    """
    chosen = set(kinds)
    group_of = {row["node_id"]: row for row in membership}
    rows = {row["node_id"]: row for row in id_rows}
    people, skipped = defaultdict(lambda: defaultdict(list)), set()
    for node in nodes:
        kind = node["node_type"]
        if kind not in chosen:
            continue
        node_id, record_id = node["node_id"], node["source_ids"][0]
        group = group_of.get(node_id, {}).get(node_kinds.KINDS[kind].id_key)
        if group is None:
            raise PairError(f"node {node_id} chưa có trong kết quả gom {kind}: chạy lại bước tách node rồi "
                            f"group --type {kind}")
        if node_id not in rows or record_id not in records:
            raise PairError(f"node {node_id} không khớp id_map.jsonl hoặc data: chạy lại bước tách node và gom")
        if TEST_FLAG in (rows[node_id].get("flags") or ()):
            skipped.add(record_id)
            continue
        people[record_id][(kind, group)].append((node, rows[node_id]))
    seen = defaultdict(list)
    for record_id, found in people.items():
        for x, y in combinations(sorted(found, key=_order), 2):
            seen[(x, y)].append((SHARED.index(_shared(found[x], found[y])), record_id, x, y))
    made = [_pair(records[min(found)[1]], people, found)
            for _, found in sorted(seen.items(), key=lambda item: tuple(map(_order, item[0])))]
    kept = [pair for pair in made if pair is not None]
    counts = {"rows_with_two_entities": sum(len(found) > 1 for found in people.values()),
              "rows_skipped": len(skipped), "pairs": len(kept),
              "pairs_in_several_rows": sum(pair.records > 1 for pair in kept),
              "pairs_without_text": len(made) - len(kept)}
    return kept, counts


def evidence(pair, record):
    """(trường, đoạn trích nguyên văn) làm bằng chứng cho cặp; None khi dòng không còn câu nào của đoạn văn.

    Ưu tiên câu mô tả có cả hai, rồi tên dòng có cả hai, câu có người còn lại, câu có người của dòng, tên dòng.
    """
    body = [part for part in pair.parts if part.field != NAME_FIELD]
    titles = [part for part in pair.parts if part.field == NAME_FIELD]
    ordered = [*(p for p in body if p.a and p.b), *(p for p in titles if p.a and p.b), *(p for p in body if p.b),
               *body, *titles]
    for part in ordered:
        found = _locate(record, part.field, part.text)
        if found:
            return part.field, found[0]
    return None
