"""Bước 2: tách node từ dữ liệu của thư mục đang chọn và ghi nodes.jsonl, id_map.jsonl vào đó."""
import streamlit as st

from src.entity import explore, kinds, models
from src.entity.ui import common

SHOWN = 500
FLASH = "extract_flash"
ALL = "Tất cả"


def _run(paths):
    written = (paths.out / "nodes.jsonl").is_file()
    problem = common.problem(models.DEFAULT)
    if problem:
        st.warning(problem)
    st.markdown("**Loại node cần tách**")
    types = common.kind_choice(models.DEFAULT, "extract_kind",
                               ticked=tuple(common.kinds_with_nodes(paths.out)) or kinds.ORDER)
    if not types:
        st.warning("Chọn ít nhất một loại node.")
    device = common.device_choice("extract_device")
    agreed = True
    if written:
        agreed = st.checkbox("Tách lại và thay nodes.jsonl đang có (sau đó phải gom và tìm quan hệ lại)",
                             key="extract_again")
    if st.button("Tách node", key="extract", type="secondary" if written else "primary",
                 disabled=bool(problem) or not types or not agreed):
        if not common.run_command(["build", *paths.build_options(), "--model", models.DEFAULT, "--device", device,
                                   "--types", *types, *common.ontology_options(paths)], "Đang tách node…"):
            st.session_state[FLASH] = f"Đã ghi nodes.jsonl và id_map.jsonl vào {common.short(paths.out)}/."
            st.session_state.pop("extract_again", None)
            st.rerun()


def _results(paths):
    nodes = common.rows(paths.out / "nodes.jsonl")
    st.subheader("Node đã tách")
    titles = {kind: kinds.KINDS[kind].title for kind in common.kinds_with_nodes(paths.out)} | {"Other": "Khác"}
    counts = (common.node_summary(paths.out) or {}).get("nodes_by_type") or {}
    for column, (kind, title) in zip(st.columns(len(titles)), titles.items()):
        column.metric(f"Node {title.lower()}", str(counts.get(kind, 0)),
                      help="Bản ghi mà tên không phải người, tổ chức hay địa điểm." if kind == "Other" else None)
    first, second = st.columns([1, 2])
    kind = first.selectbox("Loại", [ALL, *titles], format_func=lambda name: titles.get(name, name), key="extract_view")
    query = second.text_input("Tên node chứa", key="extract_query").strip().lower()
    found = [node for node in nodes
             if (kind == ALL or node["node_type"] == kind) and query in node["name"].lower()]
    if not found:
        st.info("Không node nào khớp.")
        return
    shown = found[:SHOWN]
    st.caption(f"{len(found)} node khớp; hiện {len(shown)}.")
    st.dataframe([{"Tên": node["name"], "Loại": titles.get(node["node_type"], node["node_type"]),
                   "Bản ghi gốc": node["attributes"]["record"].get("canonical_name") or "",
                   "Tên khác": " · ".join(node["aliases"])} for node in shown], hide_index=True)
    names = {node["source_ids"][0]: node["attributes"]["record"].get("canonical_name") or "" for node in shown}
    key = st.selectbox("Xem một bản ghi (phần tô là các tên đã tách)", list(names), format_func=names.get,
                       key="extract_record")
    record = common.records_by_id(paths.data).get(key)
    if record:
        common.show_view(record, common.flags(paths).get(key, frozenset()),
                         [node for node in nodes if node["source_ids"][0] == key])


def render(paths):
    st.title(common.EXTRACT)
    common.step_note(common.EXTRACT, common.short(paths.data), f"nodes.jsonl, id_map.jsonl trong {common.short(paths.out)}/")
    if not paths.data.is_file():
        st.info(f"Chưa có dữ liệu: tạo lần chạy ở bước “{common.DATA}”.")
        return
    if FLASH in st.session_state:
        st.success(st.session_state.pop(FLASH))
    if (paths.out / "nodes.jsonl").is_file():
        common.next_step(common.EXTRACT)
        with st.expander("Tách lại với lựa chọn khác"):
            _run(paths)
        _results(paths)
    else:
        _run(paths)
