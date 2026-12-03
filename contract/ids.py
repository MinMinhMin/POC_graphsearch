"""Quy tắc ID dùng chung cho 3 nhánh (TASK_SPLIT.md mục 2.9)."""
import hashlib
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


def mention_id(node_type, name, record_id=None):
    """Hash của node_type và tên chuẩn hóa; người thì thêm record_id nguồn."""
    parts = [node_type, normalize_name(name)]
    if node_type == "Person":
        if not record_id:
            raise ValueError("mention của người cần record_id nguồn")
        parts.append(record_id)
    return "m:" + hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def resolve_endpoint(endpoint, id_map=None, mention_map=None):
    """ID cuối của một đầu quan hệ sau khi áp id_map và mention_map."""
    id_map = id_map or {}
    mention_map = mention_map or {}
    if "record_id" in endpoint:
        return id_map.get(endpoint["record_id"], endpoint["record_id"])
    current = endpoint["mention_id"]
    seen = {current}
    while current in mention_map:
        current = mention_map[current]
        if current in seen:
            raise ValueError(f"mention_map bị vòng tại {current}")
        seen.add(current)
    return id_map.get(current, current)


def relation_key(relation_type, source_id, target_id, start_date, symmetric=False):
    """Khóa quan hệ; quan hệ đối xứng thì sắp xếp hai đầu."""
    if symmetric:
        source_id, target_id = sorted((source_id, target_id))
    return (relation_type, source_id, target_id, start_date or None)
