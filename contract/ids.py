"""Quy tắc ID dùng chung cho 3 nhánh (docs/contract.md mục 2.9)."""
import hashlib
import re
import unicodedata


def normalize_name(name):
    """Unicode NFC, chữ thường, gộp khoảng trắng, giữ dấu."""
    return " ".join(unicodedata.normalize("NFC", name).lower().split())


def node_id(record_ids):
    """record_id nhỏ nhất (theo thứ tự chuỗi) trong nhóm gộp."""
    group = list(record_ids)
    if not group:
        raise ValueError("nhóm gộp rỗng")
    return min(group)


ENTITY_SHORTS = "pol"               # p: người, o: tổ chức, l: địa điểm (src/entity/kinds.py giữ bảng đầy đủ)
_ENTITY_SUFFIX = re.compile(r"~[" + ENTITY_SHORTS + r"][1-9]\d*$")


def person_node_id(record_id, number):
    """Node của người thứ number tách ra từ một bản ghi (docs/contract.md mục 2.4)."""
    return entity_node_id(record_id, "p", number)


def entity_node_id(record_id, short, number):
    """Node thứ number của loại có mã short (p, o, l) tách ra từ một bản ghi."""
    return f"{record_id}~{short}{number}"


def record_of_node(node_id_):
    """record_id của một node tách ra từ bản ghi; node không có đuôi thì giữ nguyên."""
    return _ENTITY_SUFFIX.sub("", node_id_)


def is_node_id_of(value, record_ids):
    """node_id hợp lệ của nhóm: record_id nhỏ nhất, hoặc node tách ra từ bản ghi đó (người, tổ chức, địa điểm)."""
    first = node_id(record_ids)
    return value == first or (value.startswith(first) and _ENTITY_SUFFIX.fullmatch(value[len(first):]) is not None)


def record_map(id_rows):
    """record_id -> node mà đầu quan hệ {"record_id": …} trỏ tới.

    Đó là dòng subject (dòng không ghi role cũng là subject) hoặc dòng duy nhất của bản ghi; None khi bản ghi
    có nhiều node mà không node nào là subject.
    """
    rows = {}
    for row in id_rows:
        rows.setdefault(row["record_id"], []).append(row)
    found = {}
    for record_id, mine in rows.items():
        subjects = [row for row in mine if row.get("role", "subject") == "subject"]
        chosen = subjects if len(subjects) == 1 else mine if len(mine) == 1 else []
        found[record_id] = chosen[0]["node_id"] if chosen else None
    return found


def _node_of(key, id_map):
    found = id_map.get(key, key)
    if found is None:
        raise ValueError(f"bản ghi {key} ứng với nhiều node người: đầu quan hệ phải ghi node_id")
    return found


def mention_id(node_type, name, record_id=None):
    """Hash của node_type và tên chuẩn hóa; người thì thêm record_id nguồn."""
    parts = [node_type, normalize_name(name)]
    if node_type == "Person":
        if not record_id:
            raise ValueError("mention của người cần record_id nguồn")
        parts.append(record_id)
    return "m:" + hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def resolve_endpoint(endpoint, id_map=None, mention_map=None):
    """ID cuối của một đầu quan hệ sau khi áp id_map và mention_map; đầu ghi node_id thì giữ nguyên."""
    if "node_id" in endpoint:
        return endpoint["node_id"]
    id_map = id_map or {}
    mention_map = mention_map or {}
    if "record_id" in endpoint:
        return _node_of(endpoint["record_id"], id_map)
    current = endpoint["mention_id"]
    seen = {current}
    while current in mention_map:
        current = mention_map[current]
        if current in seen:
            raise ValueError(f"mention_map bị vòng tại {current}")
        seen.add(current)
    return _node_of(current, id_map)


def relation_key(relation_type, source_id, target_id, start_date, symmetric=False):
    """Khóa quan hệ; quan hệ đối xứng thì sắp xếp hai đầu."""
    if symmetric:
        source_id, target_id = sorted((source_id, target_id))
    return (relation_type, source_id, target_id, start_date or None)
