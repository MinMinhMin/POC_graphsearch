"""Quy tắc dựng graph từ các cạnh được chấp nhận (docs/contract.md mục 2.10)."""

CONFLICTS = "conflicts"
_EMPTY = (None, "")


def provenance_key(provenance):
    """Hai quan sát trùng nhau khi trùng cả bốn trường này."""
    return tuple(provenance[k] for k in ("record_id", "field", "evidence", "method"))


def _strength(provenance):
    return (provenance["confidence"], provenance["extracted_at"])


def merge_provenance(items):
    """Bỏ quan sát trùng, giữ bản confidence cao hơn (bằng nhau thì mới hơn); giữ thứ tự xuất hiện."""
    merged = {}
    for item in items:
        key = provenance_key(item)
        if key not in merged or _strength(item) > _strength(merged[key]):
            merged[key] = item
    return list(merged.values())


def merge_attributes(edges):
    """Thuộc tính của quan hệ gộp từ các cạnh cùng khóa; giá trị thua nằm trong attributes.conflicts."""
    ranked = sorted(edges, key=lambda e: _strength(e["provenance"]), reverse=True)
    values = {}
    for edge in ranked:
        for name, value in edge["attributes"].items():
            found = values.setdefault(name, [])
            if value not in _EMPTY and value not in found:
                found.append(value)
    merged = {name: found[0] if found else None for name, found in values.items()}
    conflicts = {name: found[1:] for name, found in values.items() if len(found) > 1}
    if conflicts:
        merged[CONFLICTS] = conflicts
    return merged


def external_node(node_id, observations):
    """Node ngoài data.

    observations: (đầu mention, provenance) của mọi cạnh trong edges.jsonl có mention trỏ về node_id
    sau khi áp mention_map. Quan sát trùng chỉ tính một lần nên nạp lại không đổi kết quả.
    """
    own = [(m, p) for m, p in observations if m["mention_id"] == node_id]
    if not own:
        raise ValueError(f"không có mention nào mang ID đại diện {node_id}")
    spellings = {}
    for mention, provenance in own:
        spellings.setdefault(mention["name"], set()).add(provenance_key(provenance))
    name = min(spellings, key=lambda n: (-len(spellings[n]), n))
    return {
        "node_id": node_id, "node_type": own[0][0]["node_type"], "name": name,
        "aliases": sorted({m["name"] for m, _ in observations} - {name}),
        "attributes": {}, "source_ids": [], "external": True,
    }
