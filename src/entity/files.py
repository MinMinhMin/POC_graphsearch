"""Đọc ghi file dùng chung."""
import json
import os
from pathlib import Path

from contract.make_path_groups import read_jsonl


def read_rows(path):
    """Các dòng JSONL; thiếu file thì rỗng."""
    path = Path(path)
    return list(read_jsonl(path)) if path.is_file() else []


def jsonl(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def write_files(files):
    """{đường dẫn: nội dung}: ghi file tạm hết rồi mới đổi tên, lỗi giữa chừng không để output dở."""
    pending = []
    for path, text in files.items():
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        pending.append((temporary, path))
    for temporary, path in pending:
        os.replace(temporary, path)
