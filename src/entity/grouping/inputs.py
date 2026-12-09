"""Đầu vào của bộ mã hóa (thiết kế gom node người, mục 8.1 và 8.5; mọi loại node theo thiết kế nhiều loại)."""
from collections import defaultdict
from dataclasses import dataclass

from contract import ids
from src.entity import text

OPEN, CLOSE = "[M]", "[/M]"
NAME_FIELD = "canonical_name"
PERSON = "Person"


@dataclass(frozen=True)
class Item:
    """Một node người, đủ để viết thành đoạn văn đưa vào bộ mã hóa."""
    node_id: str
    record_id: str
    name: str
    title: str
    others: tuple          # tên các người khác cùng dòng, đã sắp, không lặp
    sentences: tuple       # (câu, ((đầu, cuối), ...)) theo thứ tự xuất hiện
    status: str            # "" đem so; "name_only" hoặc "test_record" thì không


def spans_without_overlap(spans):
    """Các vị trí đã sắp; vị trí chồng lên vị trí đứng trước thì bỏ."""
    kept = []
    for start, end in sorted(set(spans)):
        if not kept or start >= kept[-1][1]:
            kept.append((start, end))
    return tuple(kept)


def marked(sentence, spans):
    """Câu với mỗi vị trí tên được bọc [M] … [/M]."""
    pieces, last = [], 0
    for start, end in spans:
        pieces += [sentence[last:start], f"{OPEN} {sentence[start:end]} {CLOSE}"]
        last = end
    return "".join(pieces) + sentence[last:]


def render(item):
    parts = [f"{OPEN} {item.name} {CLOSE}", f"Tiêu đề: {item.title}"]
    if item.others:
        parts.append("Cùng dòng: " + ", ".join(item.others))
    if item.sentences:
        parts.append(" ".join(marked(sentence, spans) for sentence, spans in item.sentences))
    return " | ".join(parts)


def _sentences(node):
    found = defaultdict(list)
    for mention in node["attributes"].get("mentions") or []:
        if mention["field"] != NAME_FIELD:
            found[mention["text"]].append((mention["start"], mention["end"]))
    return tuple((sentence, spans_without_overlap(spans)) for sentence, spans in found.items())


def status(name, title, others, sentences, flags):
    """Rỗng: đem so; "name_only" hoặc "test_record" thì không (thiết kế mục 8.5)."""
    if "test_record" in flags:
        return "test_record"
    bare = not sentences and not others and ids.normalize_name(title) == ids.normalize_name(name)
    return "name_only" if bare else ""


def items(nodes, id_rows, kind=PERSON):
    """Item của mọi node thuộc một loại, sắp theo node_id. "Cùng dòng" chỉ kể node cùng loại."""
    flags = {row["node_id"]: row.get("flags") or () for row in id_rows}
    people = sorted((node for node in nodes if node["node_type"] == kind), key=lambda node: node["node_id"])
    by_record = defaultdict(list)
    for node in people:
        by_record[node["source_ids"][0]].append(node)
    found = []
    for node in people:
        record_id = node["source_ids"][0]
        title = text.clean((node["attributes"].get("record") or {}).get(NAME_FIELD)) or node["name"]
        others = tuple(sorted({other["name"] for other in by_record[record_id] if other is not node}))
        sentences = _sentences(node)
        found_status = status(node["name"], title, others, sentences, flags.get(node["node_id"], ()))
        found.append(Item(node["node_id"], record_id, node["name"], title, others, sentences, found_status))
    return found
