"""Đọc kết quả tìm quan hệ để xem trên giao diện."""
import json
import math
from dataclasses import dataclass
from pathlib import Path

from contract import ids
from src.entity import files, kinds
from src.relation import pipeline, relations

# điểm của bước đã dừng cặp (hoặc của bước cuối nó đi qua, khi đang chờ)
STEP_SCORE = {"local_low": lambda row: row["local"]["score"], "gate_low": lambda row: row["gate"],
              "type_low": lambda row: row["type"]["relation_sum"], "no_evidence": lambda row: row["type"]["probability"],
              "waiting_gate": lambda row: row["local"]["score"], "waiting_type": lambda row: row["gate"]}


@dataclass(frozen=True)
class Result:
    summary: dict
    rows: list              # dòng của out/relation/pairs.jsonl
    names: dict             # id nhóm -> tên của thực thể đã gom (người, tổ chức, địa điểm)


_OLDER = {"person_a": "end_a", "person_b": "end_b", "source_person": "source_end", "target_person": "target_end"}


def _row(row):
    """Dòng kết quả chạy từ trước khi có nhiều loại (khóa person_*) đọc như dòng người – người."""
    if "end_a" in row:
        return row
    found = {_OLDER.get(key, key): value for key, value in row.items()}
    return {**found, "kind_a": kinds.PERSON, "kind_b": kinds.PERSON, "profile": relations.PERSON_PERSON.key}


def _summary(summary):
    found = {"kinds": [kinds.PERSON], "by_profile": {}, **summary}
    found.setdefault("entities_with_relation", summary.get("people_with_relation", 0))
    return found


def load(out):
    """Kết quả của lần chạy đầy đủ gần nhất trong out/relation/; chưa chạy thì None."""
    base = pipeline.folder(out)
    if not ((base / "pairs.jsonl").is_file() and (base / "summary.json").is_file()):
        return None
    summary = _summary(json.loads((base / "summary.json").read_text("utf-8")))
    names = {}
    for kind in summary["kinds"]:
        path = Path(out) / kinds.group_files(kind)[0]
        if path.is_file():
            names.update({row[kinds.KINDS[kind].id_key]: row["name"] for row in files.read_rows(path)})
    return Result(summary, [_row(row) for row in files.read_rows(base / "pairs.jsonl")], names)


def membership_files(out, result):
    """File gom của các loại mà kết quả dựa vào, để đọc rồi đưa cho stale."""
    return [Path(out) / kinds.group_files(kind)[1] for kind in result.summary["kinds"]]


def stale(result, membership):
    """Kết quả được tạo từ một lần gom khác lần đang có. membership: dòng của mọi file trong membership_files."""
    return result.summary["membership"] != pipeline.membership_mark(membership)


def name(result, row, side):
    """Tên của thực thể ở phía "a" hoặc "b" của cặp."""
    return result.names.get(row[f"end_{side}"]) or row[f"name_{side}"]


def ends(result, row):
    """(tên đầu nguồn, tên đầu đích) của một cạnh."""
    source, target = ("a", "b") if row["source_end"] == row["end_a"] else ("b", "a")
    return name(result, row, source), name(result, row, target)


def end_kinds(row):
    """(tên loại của đầu nguồn, tên loại của đầu đích) của một cạnh, ví dụ ("Người", "Tổ chức")."""
    first, second = ("kind_a", "kind_b") if row["source_end"] == row["end_a"] else ("kind_b", "kind_a")
    return kinds.KINDS[row[first]].title, kinds.KINDS[row[second]].title


def statement(result, row):
    source, target = ends(result, row)
    return f"{source} — {relations.KINDS[row['type']['kind']].says} — {target}"


def _matching(result, rows, query):
    wanted = ids.normalize_name(query)
    return [row for row in rows if not wanted or any(
        wanted in ids.normalize_name(found)
        for found in (name(result, row, "a"), name(result, row, "b"), row["name_a"], row["name_b"]))]


def edges(result, kind=None, query="", profile=""):
    """Các cặp đã thành cạnh, lọc theo loại quan hệ, theo cặp loại node (khóa hồ sơ, ví dụ "Person-Organization") và
    theo tên một trong hai đầu; chắc đúng loại nhất trước."""
    found = [row for row in result.rows if row["status"] == "edge" and (not kind or row["type"]["kind"] == kind)
             and (not profile or row["profile"] == profile)]
    return sorted(_matching(result, found, query), key=lambda row: (-row["type"]["probability"], row["pair_id"]))


def shown_score(value):
    """Điểm cắt (không làm tròn lên) còn ba chữ số lẻ: điểm sát dưới ngưỡng không hiện thành bằng ngưỡng."""
    return math.floor(round(value * 1000, 4)) / 1000


def dropped_score(row):
    return STEP_SCORE[row["status"]](row)


def stopped(result, status, query="", profile=""):
    """Các cặp dừng ở status (và thuộc hồ sơ, nếu nêu); gần được giữ lại nhất trước."""
    found = [row for row in result.rows if row["status"] == status and (not profile or row["profile"] == profile)]
    return sorted(_matching(result, found, query), key=lambda row: (-dropped_score(row), row["pair_id"]))
