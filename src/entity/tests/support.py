"""Thư mục dữ liệu nhỏ dùng chung cho test của feat/entity."""
import contextlib
import csv
import io
import json
from pathlib import Path

import yaml

from src.entity.__main__ import main

TYPES = ("Person", "PeopleGroup", "School", "Organization", "Company", "Event", "Activity", "Artifact", "Work", "Place")
SINGER = ("Người nổi tiếng & nhân vật công chúng", "Ca sĩ & nhạc sĩ")
SCHOOL = ("Học tập & Giáo dục", "Trường phổ thông")
HOME = ("Sinh hoạt & gia đình", "Sinh hoạt")
GROUPS = {SINGER: "Person", SCHOOL: "School", HOME: "Activity"}


def record(record_id, name, group=SINGER, description="", aliases=(), **attrs):
    attrs.setdefault("path", f"B › {group[0]} › {group[1]}")
    return {"id": record_id, "canonical_name": name, "description": description, "aliases": list(aliases),
            "attrs": attrs}


RECORDS = (
    record("a1", "Nguyễn Văn An", dang="Danh nhân"),
    record("b2", "Trường THPT Ví Dụ (An Giang)", SCHOOL),
    record("c3", "Ban nhạc Ví Dụ"),
    record("d4", "Phơi đồ ngoài ban công", HOME),
    record("e5", "Công ty Ví Dụ - Trần Thị Bích"),
    record("f6", "Trần Văn Cường (giữ)", aliases=["Cường Trần"], aka=["C. Trần"]),
)
FLAGS = {"e5": ("composite_name", ""), "f6": ("name_noise", "")}


class Workspace:
    def __init__(self, root, records=RECORDS, groups=GROUPS, flags=FLAGS, types=TYPES):
        self.root = Path(root)
        self.out = self.root / "out"
        self.ontology = self.root / "ontology"
        self.data = self.root / "data.jsonl"
        self.path_groups = self.root / "path_groups.csv"
        self.record_flags = self.root / "record_flags.csv"
        self.certified = self.root / "certified.yaml"
        self.eval = self.root / "eval" / "entity"
        self.ontology.mkdir(parents=True, exist_ok=True)
        self.write_records(records)
        self.write_groups(groups)
        with open(self.record_flags, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["record_id", "flags", "node_type", "reason"])
            for record_id, (found, node_type) in sorted(flags.items()):
                writer.writerow([record_id, found, node_type, "test"])
        items = [{"name": name, "origin": "data", "domain": None, "meaning": "", "attributes": [],
                  "path_groups": [], "record_count": 0, "example_record_ids": []} for name in types]
        (self.ontology / "node_types.yaml").write_text(
            "# chú thích đầu file\n" + yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (self.ontology / "mention_types.yaml").write_text("[]\n", encoding="utf-8")
        (self.ontology / "relation_types.yaml").write_text("[]\n", encoding="utf-8")

    def write_records(self, records):
        self.data.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")

    def write_groups(self, groups):
        with open(self.path_groups, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["level1", "level2", "record_count", "with_description", "node_type"])
            for (level1, level2), node_type in sorted(groups.items()):
                writer.writerow([level1, level2, 1, 0, node_type])

    def options(self):
        return ["--data", str(self.data), "--path-groups", str(self.path_groups),
                "--record-flags", str(self.record_flags), "--ontology", str(self.ontology), "--out", str(self.out),
                "--certified", str(self.certified)]

    def run(self, command, *extra):
        """(mã thoát, stdout + stderr)."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main([command, *self.options(), *extra])
        return code, output.getvalue()

    def build(self, *extra):
        return self.run("build", "--no-model", "--llm", "off", *extra)

    def rows(self, relative):
        path = self.root / relative
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def by(self, relative, key):
        return {row[key]: row for row in self.rows(relative)}
