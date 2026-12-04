"""Phần dùng chung của các trang."""
from collections import deque
from pathlib import Path

import streamlit as st

from src.entity import build, explore, extract, files, models

MAIN, COMPARE, LABELS = "Tìm người", "So sánh hai model", "Gán nhãn"
DEVICES = {"auto": "tự chọn", "cuda": "GPU", "cpu": "CPU"}
LOG_LINES = 15


def paths():
    return explore.Paths.from_env()


def model_title(name):
    return models.MODELS[name].title


def device_choice(key):
    return st.selectbox("Chạy model trên", list(DEVICES), format_func=DEVICES.get, key=key)


def log_box():
    """(chỗ hiển thị, hàm nhận từng dòng) cho log của tiến trình con."""
    box, lines = st.empty(), deque(maxlen=LOG_LINES)

    def add(line):
        lines.append(line)
        box.code("\n".join(lines))
    return box, add


def run_command(argv, waiting):
    """Chạy một lệnh entity trong tiến trình riêng, hiện log; trả về mã thoát."""
    _, add = log_box()
    with st.spinner(waiting):
        code = extract.spawn(argv, add)
    if code:
        st.error("Lệnh không chạy được; xem log phía trên.")
    return code


def stamp(path):
    path = Path(path)
    if not path.is_file():
        return None
    found = path.stat()
    return found.st_mtime_ns, found.st_size


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _raw(path, marked):
    with open(path, encoding="utf-8-sig") as f:
        return explore.load_raw(f)


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _by_id(path, marked):
    return {record["id"]: record for record in _raw(path, marked)}


def raw_records(path):
    return _raw(str(path), stamp(path))


def records_by_id(path):
    return _by_id(str(path), stamp(path))


@st.cache_resource(max_entries=4, show_spinner="Đang đọc output…")
def _rows(path, marked):
    return files.read_rows(path)


def rows(path):
    return _rows(str(path), stamp(path)) if Path(path).is_file() else []


@st.cache_resource(max_entries=1)
def _flags(path, marked):
    return extract.read_flags(path)


def flags(found):
    return _flags(str(found.record_flags), stamp(found.record_flags))


def model_outputs(found):
    """model -> nodes trong out/models/<model>/, chỉ những model đã build."""
    outputs = {name: rows(build.model_directory(found.out, name) / "nodes.jsonl") for name in models.MODELS}
    return {name: nodes for name, nodes in outputs.items() if nodes}


@st.cache_resource(max_entries=1, show_spinner="Đang so hai model…")
def _comparison(data, first, second, stamps):
    return explore.comparison(rows(first), rows(second), records_by_id(data))


def model_comparison(found):
    first, second = (build.model_directory(found.out, name) / "nodes.jsonl" for name in models.MODELS)
    return _comparison(str(found.data), str(first), str(second), (stamp(found.data), stamp(first), stamp(second)))


def stats_line(name, stats):
    line = f"{explore.SHORT[name]}: {stats['records']} bản ghi"
    line += f", chạy {stats['seconds']} s" if stats.get("computed") else ", lấy từ lần chạy trước"
    if stats.get("vram_peak_mb"):
        line += f", VRAM đỉnh {stats['vram_peak_mb']} MB"
    if stats.get("vram_after_mb") is not None:
        line += f", sau khi thoát còn {stats['vram_after_mb']} MB"
    return line


def show_view(record, flags, nodes):
    for title, content in explore.record_view(record, flags, nodes):
        st.caption(title)
        st.html(f"<div>{content}</div>")
