"""Trang chính: từ data raw đến danh sách người, đi một chiều."""
import csv
import io

import streamlit as st

from src.entity import explore, extract, models, text
from src.entity.ui import common

FROM_FILE, FROM_UPLOAD, FROM_PASTE = "data/branch_B.jsonl", "Tải file lên", "Dán JSON"
ALL = "(tất cả)"
RUN = "run_state"
EVERY, ONLY_PERSON, ONLY_OTHER, DIFFER = "Tất cả", "Chỉ người", "Chỉ khác", "Các model bất đồng"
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
    st.caption("Mỗi model chạy trong một tiến trình riêng, xong là trả hết bộ nhớ GPU rồi mới đến model sau.")
    names = common.model_choice()
    device = common.device_choice("device")
    if st.button("Chạy model", type="primary", key="run"):
        st.session_state.pop(RUN, None)
        if not names:
            st.error("Hãy chọn ít nhất một model.")
        else:
            box, add = common.log_box()
            with st.spinner("Đang chạy lần lượt từng model…"):
                results, stats, problems = explore.run_subset(records, names, paths, device, add)
            box.empty()
            for problem in problems:
                st.error(problem)
            if results:
                st.session_state[RUN] = {"records": records, "results": results, "stats": stats,
                                         "flags": extract.read_flags(paths.record_flags)}
    state = st.session_state.get(RUN)
    if state and state["records"] != records:
        st.warning("Dữ liệu đã đổi; kết quả bên dưới là của lần chạy trước. Bấm Chạy model để cập nhật.")


def _one_record(state, rows):
    by_id = {record["id"]: record for record in state["records"]}
    names = {row["id"]: row["Tên"] for row in rows}
    key = st.selectbox("Xem một bản ghi", list(names), format_func=lambda i: f"{names[i]} · {i}", key="record")
    record = by_id[key]
    value = text.model_input(record, state["flags"].get(key, frozenset()))[1]
    st.markdown("**Đoạn model đã đọc** (phần tô là chỗ model nhận ra tên người)")
    for name, results in state["results"].items():
        raw = results[key]
        said = models.is_person(name, text.node_name(record), raw)
        verdict = "nói là người" if said else "không nói là người"
        st.markdown(f"{explore.SHORT[name]}: **{verdict}**")
        if models.MODELS[name].kind == "nli":
            st.caption(f"Độ đồng ý với câu “{models.HYPOTHESIS}”: {raw['score']:.0%}")
        else:
            st.html(f"<div>{explore.highlight(value, models.spans(name, raw))}</div>")
    with st.expander("Bản ghi gốc"):
        st.json(record)


def _results(state):
    st.header("③ Ai là người?")
    options = explore.decisions(state["results"])
    decision = st.selectbox("Cách kết luận", options, format_func=explore.DECISION_TITLES.get, key="decision")
    rows = explore.rows(state["records"], state["flags"], state["results"], decision)
    persons = [row for row in rows if row["Kết luận"] == "Người"]
    first, second = st.columns(2)
    first.metric("Người", str(len(persons)))
    second.metric("Khác", str(len(rows) - len(persons)))
    for name, stats in state["stats"].items():
        st.caption(common.model_line(name, stats))
    wanted = st.radio("Hiện", (EVERY, ONLY_PERSON, ONLY_OTHER, DIFFER), horizontal=True, key="filter")
    keep = {EVERY: lambda r: True, ONLY_PERSON: lambda r: r["Kết luận"] == "Người",
            ONLY_OTHER: lambda r: r["Kết luận"] == "Khác", DIFFER: lambda r: r["Bất đồng"]}[wanted]
    shown = [row for row in rows if keep(row)]
    st.caption("✓: model đó nói là người. ✗: model đó không nói là người.")
    if shown:
        st.dataframe(shown[:ROWS_SHOWN], hide_index=True)
        _one_record(state, shown[:ROWS_SHOWN])
    else:
        st.info("Không có bản ghi nào trong mục này.")
    st.header("④ Tải danh sách người")
    output = io.StringIO()
    writer = csv.DictWriter(output, ["id", "Tên", "Đoạn nhận ra"], extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(persons)
    st.download_button("Tải danh sách người (CSV)", output.getvalue().encode("utf-8-sig"), "nguoi.csv", "text/csv",
                       key="download")


def render(paths):
    st.title(common.MAIN)
    st.caption("① Chọn dữ liệu → ② Chạy model → ③ Xem ai là người → ④ Tải danh sách. "
               "Hiện chỉ dùng model chạy trên máy này, chưa thêm luật hay LLM.")
    records = _choose(paths)
    if records is not None:
        _run(paths, records)
    state = st.session_state.get(RUN)
    if state:
        _results(state)
