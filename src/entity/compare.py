"""So kết quả hai model theo từng bản ghi, và cách coi hai chuỗi tên là một (dùng cả khi chấm nhãn)."""
import re

from contract import ids
from src.entity import names, text

_KINSHIP = re.compile(r"^(?:bà|ông|cụ|anh|chị|cô|chú|bác|em|bé|vua|hoàng đế)\s+(?=\S)", re.IGNORECASE)


def match_key(name):
    """Tên đã bỏ phần trong ngoặc, chức danh, danh xưng và chữ hoa."""
    base = names.split_qualifier(text.clean(name))[0] or text.clean(name)
    while True:
        shorter = _KINSHIP.sub("", names.strip_honorific(base))
        if shorter == base or not shorter:
            break
        base = shorter
    return ids.normalize_name(base)


def is_variant(longer, shorter):
    """longer là shorter thêm chức danh hoặc danh xưng đằng trước, ví dụ "NSND Mỹ Uyên" và "Mỹ Uyên"."""
    long_, short = ids.normalize_name(longer), ids.normalize_name(shorter)
    return long_ != short and long_.endswith(" " + short) and match_key(longer) == match_key(shorter)


def by_record(nodes):
    """record_id -> các node Person tách từ bản ghi đó."""
    found = {}
    for node in nodes:
        if node["node_type"] == "Person":
            found.setdefault(node["source_ids"][0], []).append(node)
    return found


def _overlap(first, second):
    return any(a["field"] == b["field"] and a["text"] == b["text"] and a["start"] < b["end"] and b["start"] < a["end"]
               for a in first["attributes"]["mentions"] for b in second["attributes"]["mentions"])


def compare_record(first, second):
    """Node Person của một bản ghi theo hai model. -> {kind, both, only_a, only_b}.

    kind: none (không model nào thấy người), same, wording (cùng người, viết khác), different.
    """
    left, both, only_a, reworded = list(second), [], [], False
    for node in first:
        match = next((o for o in left if o["name"] == node["name"]), None) or next(
            (o for o in left if _overlap(node, o) or match_key(o["name"]) == match_key(node["name"])), None)
        if match is None:
            only_a.append(node["name"])
            continue
        left.remove(match)
        same = ids.normalize_name(match["name"]) == ids.normalize_name(node["name"])
        reworded |= not same
        both.append(node["name"] if same else f"{node['name']} ↔ {match['name']}")
    only_b = [node["name"] for node in left]
    if not first and not second:
        kind = "none"
    elif only_a or only_b:
        kind = "different"
    else:
        kind = "wording" if reworded else "same"
    return {"kind": kind, "both": both, "only_a": only_a, "only_b": only_b}


def differences(nodes_a, nodes_b, record_ids):
    """record_id -> kind của compare_record."""
    first, second = by_record(nodes_a), by_record(nodes_b)
    return {key: compare_record(first.get(key, []), second.get(key, []))["kind"] for key in record_ids}
