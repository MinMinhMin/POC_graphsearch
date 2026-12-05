"""Nhãn người chấm cho các cặp máy đã gom (thiết kế gom node người, mục 13.4). Chỉ người ghi file này."""
from pathlib import Path

from src.entity import files

LABELS = ("same", "different", "unsure")       # cùng người, khác người (chắc chắn), không đủ thông tin
ALL = "Tất cả"


class GradeError(Exception):
    """Không lưu được nhãn; thông báo nêu cách sửa."""


def key(first, second):
    return tuple(sorted((first, second)))


def read(path):
    """(node_id_a, node_id_b) đã xếp thứ tự -> dòng nhãn."""
    return {key(row["node_id_a"], row["node_id_b"]): row for row in files.read_rows(path)}


def save(path, first, second, label, labeler):
    """Ghi một câu trả lời; chấm lại một cặp thì thay câu trả lời cũ."""
    labeler = (labeler or "").strip()
    if label not in LABELS:
        raise GradeError(f"nhãn không hợp lệ: {label}")
    if not labeler:
        raise GradeError("cần tên người chấm")
    known = read(path)
    a, b = key(first, second)
    known[a, b] = {"node_id_a": a, "node_id_b": b, "label": label, "labeler": labeler}
    files.write_files({Path(path): files.jsonl([known[found] for found in sorted(known)])})


def _counted(found):
    said = [row["label"] for row in found if row]
    same, different = said.count("same"), said.count("different")
    return {"pairs": len(found), "graded": len(said), "same": same, "different": different,
            "unsure": said.count("unsure"), "precision": same / (same + different) if same + different else None}


def tally(pairs, known):
    """loại cặp -> số đếm và độ đúng (cặp cùng người trên số cặp quyết được), thêm dòng ALL cho cả mẫu.
    pairs là [(loại, item a, item b)] của mẫu đang chấm; known do read trả về."""
    kinds = {}
    for kind, a, b in pairs:
        kinds.setdefault(kind, []).append(known.get(key(a.node_id, b.node_id)))
    kinds[ALL] = [row for found in list(kinds.values()) for row in found]
    return {kind: _counted(found) for kind, found in kinds.items()}
