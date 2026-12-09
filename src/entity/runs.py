"""Một lần chạy là một thư mục kết quả tạo từ một file raw. Thư mục giữ bản dữ liệu đầu vào (input.jsonl), danh mục
loại riêng và chỗ lấy mô hình gom, nên các bước sau chỉ cần biết thư mục."""
import json
import os
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

from src.entity import files, kinds

RUN_FILE = "run.json"
INPUT_FILE = "input.jsonl"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
RESERVED = frozenset({"entity", "models", "relation", "reports", "ontology", "eval", "logs", "review", "spike"})


class RunError(Exception):
    pass


def suggest_name(filename):
    """Tên thư mục gợi ý từ tên file: bỏ dấu, bỏ phần mở rộng, chỉ giữ chữ, số, gạch."""
    stem = Path(filename).stem.replace("đ", "d").replace("Đ", "D")
    plain = unicodedata.normalize("NFD", stem).encode("ascii", "ignore").decode()
    found = re.sub(r"[^A-Za-z0-9_]+", "-", plain).strip("-_")[:40]
    return (found.lower() if found != stem else found) or "lan-chay"


def name_problem(root, name):
    """Lý do chưa dùng được tên này; rỗng nghĩa là dùng được."""
    if not name:
        return "Nhập tên thư mục kết quả."
    if not NAME.fullmatch(name):
        return "Chỉ dùng chữ không dấu, số, gạch ngang và gạch dưới (tối đa 40 ký tự), ví dụ: thu-10-dong."
    if name.lower() in RESERVED:
        return f"“{name}” là tên giữ riêng cho giao diện: chọn tên khác."
    if (Path(root) / name).exists():
        return f"Thư mục “{name}” đã có: chọn tên khác, hoặc mở nó ở ô “Lần chạy” bên trái."
    return ""


def _complete(record):
    """Bản ghi đủ năm trường mà các bước sau đọc (docs/contract.md 2.1); trường đã có giữ nguyên."""
    return {**record, "description": record.get("description"), "attrs": record.get("attrs") or {},
            "aliases": record.get("aliases") or []}


def create(root, name, records, source, ontology, models=None):
    """Tạo thư mục root/name. Không bao giờ ghi vào thư mục đã có."""
    problem = name_problem(root, name)
    if problem:
        raise RunError(problem)
    folder = Path(root) / name
    folder.mkdir(parents=True)
    shutil.copytree(ontology, folder / "ontology")
    note = {"source": source, "records": len(records), "created": datetime.now().astimezone().isoformat("T", "seconds"),
            "models": os.path.relpath(Path(models).resolve(), folder.resolve()) if models else "."}
    files.write_files({folder / INPUT_FILE: files.jsonl([_complete(record) for record in records]),
                       folder / RUN_FILE: json.dumps(note, ensure_ascii=False, indent=1) + "\n"})
    return folder


def read(folder):
    """Ghi chú của lần chạy; None khi thư mục không được tạo theo cách này."""
    try:
        return json.loads((Path(folder) / RUN_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def models_folder(folder):
    """Thư mục chứa mô hình gom mà lần chạy này dùng."""
    found = read(folder)
    if not found or found.get("models", ".") == ".":
        return Path(folder)
    return (Path(folder) / found["models"]).resolve()


def _trained(folder):
    """(số loại đã có mô hình, lúc đo gần nhất)."""
    count, latest = 0, 0.0
    for kind in kinds.ORDER:
        if not (kinds.model_dir(folder, kind) / "train.json").is_file():
            continue
        count += 1
        report = kinds.eval_report(folder, kind)
        latest = max(latest, report.stat().st_mtime if report.is_file() else 0.0)
    return count, latest


def model_sources(root):
    """Các thư mục dưới root có mô hình gom, nhiều loại nhất rồi đo mới nhất đứng trước."""
    root = Path(root)
    near = [root, *(path for path in root.iterdir() if path.is_dir())] if root.is_dir() else []
    found = {path: _trained(path) for path in near if read(path) is None}
    return sorted((path for path in found if found[path][0]), key=lambda path: found[path], reverse=True)
