"""Sinh contract/path_groups.csv từ toàn bộ file dữ liệu.

Chạy từ gốc repo:  python3 -m contract.make_path_groups
Chạy lại giữ nguyên cột node_type mà team đã điền.
"""
import argparse
import csv
import json
from pathlib import Path

COLUMNS = ["level1", "level2", "record_count", "with_description", "node_type"]


def path_levels(path):
    """('cấp1', 'cấp2') của attrs.path dạng 'B › cấp1 › cấp2 › cấp3'; thiếu thì rỗng."""
    parts = (path or "").split(" › ")
    return (parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else "")


def build_path_groups(records, node_types=None):
    node_types = node_types or {}
    counts = {}
    for record in records:
        attrs = record.get("attrs") or {}
        group = counts.setdefault(path_levels(attrs.get("path")), [0, 0])
        group[0] += 1
        group[1] += bool(record.get("description") or attrs.get("description"))
    return [
        {"level1": l1, "level2": l2, "record_count": total, "with_description": described,
         "node_type": node_types.get((l1, l2), "unknown")}
        for (l1, l2), (total, described) in sorted(counts.items())
    ]


def read_path_groups(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def main(data_path, out_path):
    existing = {}
    if Path(out_path).exists():
        existing = {(r["level1"], r["level2"]): r["node_type"] for r in read_path_groups(out_path)}
    rows = build_path_groups(read_jsonl(data_path), existing)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/branch_B.jsonl")
    parser.add_argument("--out", default="contract/path_groups.csv")
    args = parser.parse_args()
    result = main(args.data, args.out)
    print(f"{len(result)} nhóm, {sum(r['record_count'] for r in result)} bản ghi -> {args.out}")
