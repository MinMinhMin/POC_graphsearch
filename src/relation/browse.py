"""Đọc kết quả tìm quan hệ để xem trên giao diện."""
import json
import math
from dataclasses import dataclass
from pathlib import Path

from contract import ids
from src.entity import files
from src.relation import pipeline, relations

# điểm của bước đã dừng cặp (hoặc của bước cuối nó đi qua, khi đang chờ)
STEP_SCORE = {"local_low": lambda row: row["local"]["score"], "gate_low": lambda row: row["gate"],
              "type_low": lambda row: row["type"]["relation_sum"], "no_evidence": lambda row: row["type"]["probability"],
              "waiting_gate": lambda row: row["local"]["score"], "waiting_type": lambda row: row["gate"]}


@dataclass(frozen=True)
class Result:
    summary: dict
    rows: list              # dòng của out/relation/pairs.jsonl
    names: dict             # person_id -> tên của người đã gom


def load(out):
    """Kết quả của lần chạy đầy đủ gần nhất trong out/relation/; chưa chạy thì None."""
    base = pipeline.folder(out)
    if not ((base / "pairs.jsonl").is_file() and (base / "summary.json").is_file()):
        return None
    names = {row["person_id"]: row["name"] for row in files.read_rows(Path(out) / "persons.jsonl")}
    return Result(json.loads((base / "summary.json").read_text("utf-8")), files.read_rows(base / "pairs.jsonl"), names)


def stale(result, membership):
    """Kết quả được tạo từ một lần gom người khác lần đang có."""
    return result.summary["membership"] != pipeline.membership_mark(membership)


def name(result, row, side):
    """Tên của người ở phía "a" hoặc "b" của cặp."""
    return result.names.get(row[f"person_{side}"]) or row[f"name_{side}"]


def ends(result, row):
    """(tên người nguồn, tên người đích) của một cạnh."""
    source, target = ("a", "b") if row["source_person"] == row["person_a"] else ("b", "a")
    return name(result, row, source), name(result, row, target)


def statement(result, row):
    source, target = ends(result, row)
    return f"{source} — {relations.KINDS[row['type']['kind']].says} — {target}"


def _matching(result, rows, query):
    wanted = ids.normalize_name(query)
    return [row for row in rows if not wanted or any(
        wanted in ids.normalize_name(found)
        for found in (name(result, row, "a"), name(result, row, "b"), row["name_a"], row["name_b"]))]


def edges(result, kind=None, query=""):
    """Các cặp đã thành cạnh, lọc theo loại và theo tên một trong hai người; chắc đúng loại nhất trước."""
    found = [row for row in result.rows if row["status"] == "edge" and (not kind or row["type"]["kind"] == kind)]
    return sorted(_matching(result, found, query), key=lambda row: (-row["type"]["probability"], row["pair_id"]))


def shown_score(value):
    """Điểm cắt (không làm tròn lên) còn ba chữ số lẻ: điểm sát dưới ngưỡng không hiện thành bằng ngưỡng."""
    return math.floor(round(value * 1000, 4)) / 1000


def dropped_score(row):
    return STEP_SCORE[row["status"]](row)


def stopped(result, status, query=""):
    """Các cặp dừng ở status; gần được giữ lại nhất trước."""
    found = [row for row in result.rows if row["status"] == status]
    return sorted(_matching(result, found, query), key=lambda row: (-dropped_score(row), row["pair_id"]))
