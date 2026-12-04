"""Phần dùng chung của các trang."""
from collections import deque
from pathlib import Path

import streamlit as st

from src.entity import build, explore, extract, files, models

MAIN, COMPARE, LABELS = "Tìm người", "So sánh model", "Gán nhãn"
DEVICES = {"auto": "tự chọn", "cuda": "GPU", "cpu": "CPU"}
LOG_LINES = 15


def paths():
    return explore.Paths.from_env()


def model_choice():
    """Các model được chọn; model chưa chạy được thì khóa lại và nói vì sao."""
    chosen = []
    for column, (name, spec) in zip(st.columns(len(models.MODELS)), models.MODELS.items()):
        reason = models.problem(name)
        ticked = column.checkbox(spec.title, value=not reason, disabled=bool(reason), key=f"use_{name}")
        column.caption(reason or f"Giấy phép: {spec.license}")
        if ticked and not reason:
            chosen.append(name)
    return chosen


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


def _stamp(path):
    path = Path(path)
    if not path.is_file():
        return None
    found = path.stat()
    return found.st_mtime_ns, found.st_size


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _raw(path, stamp):
    with open(path, encoding="utf-8-sig") as f:
        return explore.load_raw(f)


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _by_id(path, stamp):
    return {record["id"]: record for record in _raw(path, stamp)}


def raw_records(path):
    return _raw(str(path), _stamp(path))


def records_by_id(path):
    return _by_id(str(path), _stamp(path))


@st.cache_resource(max_entries=1, show_spinner="Đang đọc kết quả model…")
def _full(data, record_flags, out, stamps):
    records = extract.load_records(data)
    flags = extract.read_flags(record_flags)
    return records, flags, build.load_all(out, records, flags)


def _stamps(found):
    directory = extract.person_directory(found.out)
    return tuple(_stamp(p) for p in (found.data, found.record_flags,
                                     *(directory / f"{name}.{kind}" for name in models.MODELS
                                       for kind in ("jsonl", "stats.json"))))


def full_results(found):
    """(bản ghi, cờ, model -> kết quả thô) trên toàn data; model chưa chạy đủ thì không có."""
    return _full(str(found.data), str(found.record_flags), str(found.out), _stamps(found))


@st.cache_resource(max_entries=2, show_spinner="Đang dựng bản xem trước…")
def _planned(data, record_flags, out, stamps, decision):
    return explore.planned(*_full(data, record_flags, out, stamps), decision)


def planned_output(found, decision):
    """(nodes, id_map) sẽ được ghi theo cách kết luận này."""
    return _planned(str(found.data), str(found.record_flags), str(found.out), _stamps(found), decision)


@st.cache_resource(max_entries=2, show_spinner="Đang đọc out/…")
def _rows(path, stamp):
    return files.read_rows(path)


def output_rows(path):
    return _rows(str(path), _stamp(path)) if Path(path).is_file() else []


def model_line(name, stats):
    line = f"{explore.SHORT[name]}: {stats['records']} bản ghi"
    if stats.get("computed"):
        line += f", chạy {stats['seconds']} s"
    else:
        line += ", lấy từ lần chạy trước"
    if stats.get("vram_peak_mb"):
        line += f", VRAM đỉnh {stats['vram_peak_mb']} MB"
    if stats.get("vram_after_mb") is not None:
        line += f", sau khi thoát còn {stats['vram_after_mb']} MB"
    return line
