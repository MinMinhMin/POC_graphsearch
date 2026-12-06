"""Bỏ bản ghi chép trong data.

Hai bản ghi là bản chép khi giống nhau mọi thứ trừ id và dấu vết sao chép (g500k_hold, refresh); khoảng trắng,
mã HTML và trường rỗng không tính là khác. Bản gốc được giữ ở file riêng, nên chạy lại luôn cho cùng kết quả.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from src.entity import files, text

BOOKKEEPING = ("g500k_hold", "refresh")
EMPTY = (None, "", [], {})


class DedupError(Exception):
    """Không lọc được an toàn; không ghi gì."""


def _canonical(value):
    if isinstance(value, str):
        return text.clean(value)
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    if isinstance(value, dict):
        cleaned = ((key, _canonical(item)) for key, item in value.items())
        return {key: item for key, item in cleaned if item not in EMPTY}
    return value


def content_key(record):
    """Mọi thứ trong bản ghi trừ id và dấu vết sao chép."""
    attrs = {key: value for key, value in (record.get("attrs") or {}).items() if key not in BOOKKEEPING}
    body = {key: value for key, value in record.items() if key != "id"}
    return json.dumps(_canonical({**body, "attrs": attrs}), ensure_ascii=False, sort_keys=True)


def find_copies(records, protected=frozenset()):
    """{id bị bỏ: id được giữ}.

    Mỗi nhóm bản chép giữ: bản có id phải giữ, rồi bản không mang g500k_hold (bản gốc), rồi id nhỏ nhất.
    """
    groups = defaultdict(list)
    for record in records:
        groups[content_key(record)].append(record)
    found = {}
    for group in groups.values():
        kept = min(group, key=lambda r: (r["id"] not in protected, "g500k_hold" in (r.get("attrs") or {}), r["id"]))
        found.update({r["id"]: kept["id"] for r in group if r is not kept and r["id"] not in protected})
    return found


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def run(args):
    data, original = Path(args.data), Path(args.original)
    content = _read(original if original.is_file() else data)
    lines = content.split("\n")
    records = [json.loads(line) for line in lines if line.strip()]
    copies = find_copies(records, {row["id"] for row in files.read_rows(args.keep)})
    if not copies:
        print("không có bản ghi chép; không ghi gì")
        return
    filtered = "\n".join(line for line in lines if not line.strip() or json.loads(line)["id"] not in copies)
    wanted = {}
    if not original.is_file():
        wanted[original] = content
    elif data.is_file() and _read(data) not in (content, filtered):
        raise DedupError(f"{data} khác cả bản gốc {original} lẫn bản đã lọc; đổi tên bản gốc cũ rồi chạy lại")
    wanted[data] = filtered
    wanted[Path(args.map)] = "removed_id,kept_id\n" + "".join(f"{a},{b}\n" for a, b in sorted(copies.items()))
    files.write_files(wanted)
    described = sum(bool(text.description(r)) for r in records if r["id"] in copies)
    print(f"{len(records)} bản ghi: bỏ {len(copies)} bản chép ({described} có mô tả, {len(copies) - described} "
          f"không), còn {len(records) - len(copies)} -> {data}; bản gốc ở {original}; danh sách ở {args.map}")


def main(args):
    try:
        run(args)
    except (DedupError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0
