"""Phần dùng chung của các trang."""
from collections import deque
from pathlib import Path

import streamlit as st

from src.entity import build, explore, extract, files, kinds, models
from src.entity.grouping import browse, run
from src.relation import browse as relation_browse
from src.relation import pipeline as relation_pipeline

MAIN, COMPARE, LABELS = "Tìm node", "So sánh hai model", "Gán nhãn"
GROUP, GRADE = "Gom node", "Chấm cặp"
RELATION = "Quan hệ"
DEVICES = {"auto": "tự chọn", "cuda": "GPU", "cpu": "CPU"}
LOG_LINES = 15


def paths():
    return explore.Paths.from_env()


def choose_folder(found):
    """Ô chọn thư mục kết quả ở thanh bên; mọi trang đọc và ghi thư mục được chọn. -> đường dẫn đang dùng."""
    folders = [str(path) for path in explore.output_folders(found)]
    chosen = st.sidebar.selectbox("Thư mục kết quả", folders, index=folders.index(str(found.out)),
                                  format_func=_short, key="folder")
    if st.session_state.get("folder_seen") != chosen:          # đổi thư mục: ô chọn loại theo thư mục mới
        st.session_state["folder_seen"] = chosen
        for kind in kinds.ORDER:
            st.session_state.pop(f"write_kind_{kind}", None)
    paths = explore.switched(found, chosen)
    st.sidebar.caption(f"Đang đọc và ghi: {paths.out}")
    st.sidebar.caption(f"Danh mục loại: {_short(str(paths.ontology))}. Chữ “out/” trên các trang là thư mục đang chọn.")
    return paths


def ontology_options(paths):
    """Cờ ghi số đếm vào danh mục loại, chỉ khi danh mục nằm trong chính thư mục kết quả (out/<tên>/ontology): số đếm
    trong đó là của thư mục ấy. Danh mục chung ontology/ nằm trong git thì giao diện không ghi."""
    return ("--update-ontology",) if Path(paths.ontology).resolve().parent == Path(paths.out).resolve() else ()


def _short(path):
    """Đường dẫn gọn so với gốc repo."""
    path = Path(path)
    return str(path.relative_to(explore.ROOT)) if path.is_relative_to(explore.ROOT) else str(path)


def model_title(name):
    return build.title(name)


def problem(choice):
    """Lý do một lựa chọn chưa chạy được; rỗng nghĩa là chạy được."""
    return next((reason for reason in map(models.problem, build.needed(choice)) if reason), "")


def device_choice(key):
    return st.selectbox("Chạy model trên", list(DEVICES), format_func=DEVICES.get, key=key)


def kind_choice(model, prefix, help_for="", ticked=(kinds.PERSON,)):
    """Ô chọn loại node cần tách (mỗi loại một ô, khóa <prefix>_<loại>); ticked là các loại tick sẵn. Loại mà model
    không tách được bị tắt kèm lời giải thích. -> các loại được chọn, theo thứ tự người, tổ chức, địa điểm."""
    chosen, off = [], []
    for column, kind in zip(st.columns(len(kinds.ORDER)), kinds.ORDER):
        key = f"{prefix}_{kind}"
        found = models.supports(model, kind)
        if not found:
            st.session_state[key] = False
            off.append(kinds.KINDS[kind].local_entity)
        else:
            st.session_state.setdefault(key, kind in ticked)
        if column.checkbox(kinds.KINDS[kind].title, key=key, disabled=not found, help=help_for or None):
            chosen.append(kind)
    if off:
        st.caption(f"{explore.SHORT[model]} chỉ tách được người, không tách được {', '.join(off)}; muốn tách thêm thì "
                   f"chọn {explore.SHORT[models.DEFAULT]}.")
    return tuple(chosen)


def log_box():
    """(chỗ hiển thị, hàm nhận từng dòng) cho log của tiến trình con."""
    box, lines = st.empty(), deque(maxlen=LOG_LINES)

    def add(line):
        lines.append(line)
        box.code("\n".join(lines))
    return box, add


def run_command(argv, waiting, module="src.entity"):
    """Chạy một lệnh (mặc định của entity) trong tiến trình riêng, hiện log; trả về mã thoát."""
    _, add = log_box()
    with st.spinner(waiting):
        code = extract.spawn(argv, add, module=module)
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


@st.cache_resource(max_entries=3, show_spinner="Đang đọc node…")
def _nodes(out, kind, marked):
    return browse.load_nodes(out, kind)


def nodes_of(out, kind=kinds.PERSON):
    """Node của một loại trong out/ (browse.Nodes); không có node nào của loại đó thì items rỗng."""
    return _nodes(str(out), kind, tuple(stamp(Path(out) / name) for name in ("nodes.jsonl", "id_map.jsonl")))


def people(out):
    """Node người trong out/ (browse.Nodes)."""
    return nodes_of(out, kinds.PERSON)


@st.cache_resource(max_entries=4, show_spinner="Đang đọc kết quả gom…")
def _grouping(directory, kind, marked):
    return browse.load_result(directory, kind)


def grouping(directory, kind=kinds.PERSON):
    """Kết quả gom của một loại trong directory (browse.Result), None khi chưa đủ file."""
    return _grouping(str(directory), kind, tuple(stamp(Path(directory) / name) for name in run.files_of(kind)))


@st.cache_resource(max_entries=1, show_spinner="Đang đọc kết quả quan hệ…")
def _relation(out, marked):
    return relation_browse.load(out)


def relation(out):
    """Kết quả tìm quan hệ trong out/ (relation browse.Result), None khi chưa chạy."""
    base = relation_pipeline.folder(out)
    found = (base / "pairs.jsonl", base / "summary.json", *(Path(out) / kinds.group_files(kind)[0] for kind in kinds.ORDER))
    return _relation(str(out), tuple(map(stamp, found)))


@st.cache_resource(max_entries=1)
def _flags(path, marked):
    return extract.read_flags(path)


def flags(found):
    return _flags(str(found.record_flags), stamp(found.record_flags))


def model_outputs(found):
    """lựa chọn -> nodes trong out/models/<lựa chọn>/, chỉ những cái đã build."""
    outputs = {name: rows(build.model_directory(found.out, name) / "nodes.jsonl") for name in build.CHOICES}
    return {name: nodes for name, nodes in outputs.items() if nodes}


@st.cache_resource(max_entries=1, show_spinner="Đang so hai model…")
def _comparison(data, first, second, stamps):
    return explore.comparison(rows(first), rows(second), records_by_id(data))


def model_comparison(found):
    first, second = (build.model_directory(found.out, name) / "nodes.jsonl" for name in models.MODELS)
    return _comparison(str(found.data), str(first), str(second), (stamp(found.data), stamp(first), stamp(second)))


@st.cache_resource(max_entries=1, show_spinner="Đang dựng bản xem trước…")
def _without_roles(data, record_flags, out, stamps):
    records = extract.load_records(data)
    marked = extract.read_flags(record_flags)
    results = {name: extract.load_results(out, name, records, marked) for name in models.MODELS}
    if any(value is None for value in results.values()):
        raise build.BuildError("kết quả model không còn khớp data: chạy lại hai model")
    nodes, id_map, summary = build.assemble(records, marked, results, build.COMBINED, True)
    return (nodes, id_map), summary["roles_dropped"]


def combined_without_roles(found):
    """((nodes, id_map), số cụm đã bỏ) của bản kết hợp khi bỏ cụm vai trò chỉ GLiNER thấy."""
    directory = extract.person_directory(found.out)
    stamps = (stamp(found.data), stamp(found.record_flags),
              *(stamp(directory / f"{name}.jsonl") for name in models.MODELS))
    return _without_roles(str(found.data), str(found.record_flags), str(found.out), stamps)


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
