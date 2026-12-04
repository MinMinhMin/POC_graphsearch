"""Thư mục dữ liệu nhỏ và model giả dùng chung cho test của feat/entity."""
import contextlib
import csv
import io
import json
from pathlib import Path
from unittest import mock

import yaml

from src.entity import extract, models
from src.entity.__main__ import main


def record(record_id, name, description="", aliases=(), path="B › Nhóm › Con", **attrs):
    return {"id": record_id, "canonical_name": name, "description": description, "aliases": list(aliases),
            "attrs": {"path": path, **attrs}}


RECORDS = (
    record("a1", "Nguyễn Văn An", "Nguyễn Văn An là một ca sĩ."),
    record("b2", "Trường THPT Ví Dụ", "Trường THPT Ví Dụ là một trường học."),
    record("c3", "Phơi đồ ngoài ban công"),
    record("d4", "Cụ Lan", "Cụ Lan tập yoga mỗi sáng."),
    record("e5", "Trần Thị Bích (Vingroup)", "Mô tả của người khác.", aliases=["Bích Trần"], aka=["T. Bích"]),
    record("f6", "Lê Bá Cường", ""),
)
FLAGS = {"e5": "name_description_mismatch", "f6": "test_record"}
# ai được mỗi model giả coi là người: ba ý kiến khác nhau ở d4 và c3
PEOPLE = {
    "nlphust": ("Nguyễn Văn An", "Cụ Lan", "Trần Thị Bích", "Lê Bá Cường"),
    "gliner": ("Nguyễn Văn An", "Trần Thị Bích", "Lê Bá Cường"),
    "nli": ("Nguyễn Văn An", "Cụ Lan", "Trần Thị Bích", "Lê Bá Cường", "Phơi đồ"),
}


class FakeBackend:
    """Thay models.load: nhận người theo đầu văn bản, ghi lại văn bản đã được hỏi."""
    seen = []
    loads = []
    device = "cpu"

    def __init__(self, name, device="auto", batch_size=None):
        self.name = name
        FakeBackend.loads.append(name)

    def __call__(self, texts):
        FakeBackend.seen.extend(texts)
        found = []
        for text in texts:
            hit = next((p for p in PEOPLE[self.name] if text.startswith(p)), None)
            if models.MODELS[self.name].kind == "nli":
                found.append({"score": 0.9 if hit else 0.1})
            else:
                found.append({"spans": [[0, len(hit), 0.9]] if hit else []})
        return found

    def peak_mb(self):
        return None


def in_process(argv, on_line=None):
    """Thay extract.spawn: chạy lệnh trong tiến trình này để model giả có hiệu lực."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = main(argv)
    for line in output.getvalue().splitlines():
        (on_line or print)(line)
    return code


def fake_models(test):
    """Thay model thật bằng model giả trong suốt một test."""
    FakeBackend.seen, FakeBackend.loads = [], []
    for target, name, value in ((models, "load", FakeBackend), (models, "problem", lambda name: ""),
                                (extract, "spawn", in_process), (extract, "gpu_used_mb", lambda: 12)):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        test.addCleanup(patcher.stop)


class Workspace:
    def __init__(self, root, records=RECORDS, flags=FLAGS):
        self.root = Path(root)
        self.out = self.root / "out"
        self.eval = self.root / "eval" / "entity"
        self.ontology = self.root / "ontology"
        self.data = self.root / "data.jsonl"
        self.record_flags = self.root / "record_flags.csv"
        self.path_groups = self.root / "path_groups.csv"
        self.ontology.mkdir(parents=True, exist_ok=True)
        self.write_records(records)
        with open(self.record_flags, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["record_id", "flags", "node_type", "reason"])
            for record_id, found in sorted(flags.items()):
                writer.writerow([record_id, found, "", "test"])
        self.path_groups.write_text("level1,level2,record_count,with_description,node_type\n", encoding="utf-8")
        items = [{"name": name, "origin": "data", "domain": None, "meaning": "", "attributes": [],
                  "path_groups": [], "record_count": 0, "example_record_ids": []} for name in ("Person", "Other")]
        (self.ontology / "node_types.yaml").write_text(
            "# chú thích đầu file\n" + yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (self.ontology / "mention_types.yaml").write_text("[]\n", encoding="utf-8")
        (self.ontology / "relation_types.yaml").write_text("[]\n", encoding="utf-8")

    def write_records(self, records):
        self.data.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")

    def options(self, command):
        found = ["--data", str(self.data), "--record-flags", str(self.record_flags), "--out", str(self.out)]
        if command == "build":
            found += ["--ontology", str(self.ontology), "--path-groups", str(self.path_groups)]
        if command in ("sample-labels", "score"):
            found += ["--eval", str(self.eval)]
        return found

    def run(self, command, *extra):
        """(mã thoát, stdout + stderr)."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main([command, *self.options(command), *extra])
        return code, output.getvalue()

    def rows(self, relative):
        path = self.root / relative
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def by(self, relative, key):
        return {row[key]: row for row in self.rows(relative)}
