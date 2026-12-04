"""Trang chính: chọn data raw, chọn MỘT model, xem những người nó tách được."""
import csv
import io

import streamlit as st

from src.entity import build, explore
from src.entity.ui import common

FROM_FILE, FROM_UPLOAD, FROM_PASTE = "data/branch_B.jsonl", "Tải file lên", "Dán JSON"
ALL = "(tất cả)"
RUN = "run_state"
ROWS_SHOWN = 2000


def _pool(paths):
    """Bản ghi raw của nguồn đang chọn; None nếu người dùng chưa đưa dữ liệu."""
    source = st.radio("Nguồn", (FROM_FILE, FROM_UPLOAD, FROM_PASTE), horizontal=True, key="source")
    if source == FROM_FILE:
        if not paths.data.is_file():
            st.error(f"Không thấy {paths.data}; chép data vào đó hoặc chọn nguồn khác.")
            return None
        return common.raw_records(paths.data)
    if source == FROM_UPLOAD:
        uploaded = st.file_uploader("File .jsonl hoặc .json", type=["jsonl", "json"], key="upload")
        return explore.load_raw(uploaded.getvalue().decode("utf-8-sig").splitlines()) if uploaded else None
    pasted = st.text_area("Dán bản ghi: một object, một mảng, hoặc mỗi dòng một object", height=180, key="pasted",
                          placeholder='{"id": "x1", "canonical_name": "…", "description": "…"}')
    return explore.load_raw(pasted.splitlines()) if pasted.strip() else None


def _choose(paths):
    st.header("① Chọn dữ liệu")
    try:
        pool = _pool(paths)
    except (explore.RawDataError, OSError, UnicodeDecodeError) as error:
        st.error(str(error))
        return None
    if pool is None:
        return None
    found = explore.groups(pool)
    first, second, third = st.columns(3)
    level1 = first.selectbox("Nhóm dữ liệu", [ALL, *(name for name in found if name)], key="level1")
    level2 = second.selectbox("Nhóm con", [ALL, *(name for name in found.get(level1, []) if name)], key="level2")
    query = third.text_input("Tên chứa", key="query")
    size = first.number_input("Số bản ghi tối đa", 1, 5000, 200, key="size")
    seed = second.number_input("Số để lấy ngẫu nhiên (đổi để lấy tập khác)", 0, 1_000_000, 1, key="seed")
    subset = explore.select(pool, "" if level1 == ALL else level1, "" if level2 == ALL else level2, query,
                            int(size), int(seed))
    st.markdown(f"**{len(subset)}** bản ghi được chọn, trong {len(pool)} bản ghi của nguồn.")
    if not subset:
        st.warning("Không bản ghi nào khớp; đổi bộ lọc.")
        return None
    st.dataframe(explore.preview(subset), hide_index=True)
    return subset


def _run(paths, records):
    st.header("② Chạy model")
    name = st.radio("Chọn cách tách", list(build.CHOICES), format_func=common.model_title, horizontal=True,
                    key="model")
    drop = False
    if name == build.COMBINED:
        st.caption("Chạy lần lượt hai model rồi gộp những tên chỉ cùng một người trong một bản ghi.")
        drop = st.checkbox("Bỏ cụm vai trò chung mà chỉ GLiNER thấy (ví dụ “Người vô gia cư”)", key="drop_roles")
    problem = common.problem(name)
    if problem:
        st.warning(problem)
    device = common.device_choice("device")
    if st.button("Chạy model", type="primary", key="run", disabled=bool(problem)):
        st.session_state.pop(RUN, None)
        box, add = common.log_box()
        with st.spinner("Đang chạy model trong tiến trình riêng…"):
            found, failure = explore.run_model(records, name, paths, device, add, drop)
        box.empty()
        if failure:
            st.error(failure)
        else:
            st.session_state[RUN] = {"records": records, "model": name, "drop": drop, **found}
    state = st.session_state.get(RUN)
    if state and (state["records"], state["model"], state["drop"]) != (records, name, drop):
        st.warning("Dữ liệu hoặc model đã đổi; kết quả bên dưới là của lần chạy trước. Bấm Chạy model để cập nhật.")


def _results(state):
    nodes, summary = state["nodes"], state["summary"]
    st.header(f"③ Người mà {explore.SHORT[state['model']]} tách được")
    first, second, third = st.columns(3)
    first.metric("Node người", str(summary["person_nodes"]))
    second.metric("Node khác", str(summary["other_nodes"]))
    third.metric("Bản ghi có người", f"{summary['records_with_person']}/{summary['total_records']}")
    for model, stats in state["stats"].items():
        st.caption(common.stats_line(model, stats))
    if "found_by" in summary:
        seen = summary["found_by"]
        st.caption(f"Cả hai model thấy {seen['both']} node người, chỉ NlpHUST {seen['nlphust']}, chỉ GLiNER "
                   f"{seen['gliner']}; đã bỏ {summary['roles_dropped']} cụm vai trò.")
    people = explore.person_rows(nodes)
    if people:
        st.dataframe(people[:ROWS_SHOWN], hide_index=True)
    else:
        st.info("Model không tách được người nào trong tập này.")
    with st.expander("Bản ghi mà tên không có người (node khác)"):
        st.dataframe(explore.other_rows(nodes)[:ROWS_SHOWN], hide_index=True)
    by_id = {record["id"]: record for record in state["records"]}
    key = st.selectbox("Xem một bản ghi (phần tô là tên người)", list(by_id), key="record",
                       format_func=lambda i: f"{by_id[i]['canonical_name']} · {i}")
    common.show_view(by_id[key], state["flags"].get(key, frozenset()), nodes)
    with st.expander("Bản ghi gốc và node của nó"):
        st.json(by_id[key])
        st.json([node for node in nodes if node["source_ids"][0] == key])
    st.header("④ Tải danh sách người")
    output = io.StringIO()
    writer = csv.DictWriter(output, ["node_id", "Tên người", "Model thấy", "Tìm thấy ở", "Bản ghi", "Câu", "Độ chắc"],
                            lineterminator="\n")
    writer.writeheader()
    writer.writerows(people)
    st.download_button("Tải danh sách người (CSV)", output.getvalue().encode("utf-8-sig"), "nguoi.csv", "text/csv",
                       key="download")


def render(paths):
    st.title(common.MAIN)
    st.caption("① Chọn dữ liệu → ② Chạy model → ③ Xem từng người tách được → ④ Tải danh sách. Người được tìm trong "
               "tên bản ghi và trong mô tả. Chưa gộp người trùng giữa các bản ghi, chưa dùng luật hay LLM.")
    records = _choose(paths)
    if records is not None:
        _run(paths, records)
    state = st.session_state.get(RUN)
    if state:
        _results(state)
