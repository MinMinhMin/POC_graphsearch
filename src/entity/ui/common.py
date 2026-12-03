"""Phần dùng chung của các trang."""
import gc
import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from src.entity import explore, files, models, signals

MAIN, FULL, LABELS = "Trích node từ data raw", "Chạy toàn bộ và kết quả", "Gán nhãn và chứng nhận"
LLM_MODES = {"tắt": "off", "chỉ cache": "cache", "gọi thật": "on"}
LLM_NOTICE = ("Gọi thật: tên, path, dang và đoạn đầu mô tả của bản ghi mức C và của cặp trùng tên được gửi tới "
              "9router rồi tới Codex. Record id không được gửi.")
ERRORS_SHOWN = 50


@dataclass(frozen=True)
class RunOptions:
    use_model: bool
    device: str
    llm: str          # off, cache, on
    max_calls: int


def paths():
    return explore.Paths.from_env()


def model_problem():
    """Lý do không chạy được model cục bộ; rỗng nghĩa là chạy được."""
    if any(importlib.util.find_spec(name) is None for name in ("torch", "gliner")):
        return "thiếu thư viện model: pip install -r src/entity/requirements-model.txt"
    if not (models.model_directory() / "model.safetensors").exists():
        return "chưa có model: chạy python -m src.entity fetch-models"
    return ""


def run_options(prefix, default_calls):
    left, right = st.columns(2)
    problem = model_problem()
    use_model = left.checkbox("Dùng model cục bộ GLiNER", value=not problem, disabled=bool(problem),
                              key=f"{prefix}use_model")
    if problem:
        left.caption(f"Model cục bộ tắt: {problem}")
    device = left.selectbox("Thiết bị chạy model", ["auto", "cuda", "cpu"], disabled=not use_model,
                            key=f"{prefix}device")
    mode = right.radio("LLM (Codex qua 9router)", list(LLM_MODES), index=1, horizontal=True, key=f"{prefix}llm")
    max_calls = right.number_input("Trần lượt gọi LLM", 1, 1000, default_calls, disabled=mode != "gọi thật",
                                   key=f"{prefix}max_calls")
    if mode == "gọi thật":
        st.warning(LLM_NOTICE)
    return RunOptions(use_model and not problem, device, LLM_MODES[mode], int(max_calls))


@st.cache_resource(show_spinner=False)
def predictor(device):
    """Model chỉ nạp một lần cho cả phiên chạy streamlit."""
    return models.GlinerPredictor(device)


def release_gpu():
    """Trả bộ nhớ GPU trước khi chạy build ở tiến trình khác (6 GB không đủ cho hai bản model)."""
    predictor.clear()
    gc.collect()
    torch = sys.modules.get("torch")
    if torch is not None and torch.cuda.is_available():
        torch.cuda.empty_cache()


def _stamp(path):
    found = Path(path).stat()
    return found.st_mtime_ns, found.st_size


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _raw(path, stamp):
    with open(path, encoding="utf-8-sig") as f:
        return explore.load_raw(f)


@st.cache_resource(max_entries=1, show_spinner="Đang đọc data…")
def _index(path, stamp):
    return {record["id"]: record for record in _raw(path, stamp)}


@st.cache_resource(max_entries=4, show_spinner="Đang đọc output…")
def _rows(path, stamp):
    return files.read_rows(path)


def raw_records(path):
    return _raw(str(path), _stamp(path))


def records_by_id(path):
    return _index(str(path), _stamp(path))


def output_rows(path):
    return _rows(str(path), _stamp(path)) if Path(path).is_file() else []


def raw_table(records):
    """Tên và mô tả đứng trước; ID dài để cuối."""
    return [{"canonical_name": r.get("canonical_name") or "", "description": signals.description(r)[:200],
             "path": (r.get("attrs") or {}).get("path") or "", "dang": str((r.get("attrs") or {}).get("dang") or ""),
             "id": r["id"]} for r in records]


def node_table(nodes):
    return [{"name": n["name"], "node_type": n["node_type"], "type_level": n["attributes"].get("type_level", ""),
             "type_status": n["attributes"].get("type_status", ""), "field": n["attributes"].get("field", ""),
             "birth_year": n["attributes"].get("birth_year"), "aliases": ", ".join(n["aliases"]),
             "sources": len(n["source_ids"]), "node_id": n["node_id"]} for n in nodes]


def show_check(errors):
    if not errors:
        st.success("contract.check: đạt (0 lỗi)")
        return
    st.error(f"contract.check: {len(errors)} lỗi")
    st.code("\n".join(errors[:ERRORS_SHOWN]))
