"""Trang chính: từ data raw đến node, đi thẳng một chiều (thiết kế bổ sung mục 5.5)."""
from collections import Counter

import streamlit as st

from src.entity import build, cache, explore, files, llm, models
from src.entity.ui import common

FROM_FILE, FROM_UPLOAD, FROM_PASTE = "data/branch_B.jsonl", "Tải file lên", "Dán JSON"
ALL = "(tất cả)"
RUN = "run_state"
CALLS = 10                 # trần mặc định khi thử trên tập con


def render(paths):
    st.title(common.MAIN)
    st.caption("① Dữ liệu raw → ② Chạy trích node → ③ Theo từng chặng → ④ Node đầu ra. Chỉ chạy trên tập đang "
               "chọn; không ghi kết quả vào out/, chỉ ghi cache của model và LLM.")
    records = _choose(paths)
    if records:
        _run(paths, records)
    state = st.session_state.get(RUN)
    if state:
        _stages(state)
        _nodes(paths, state)


# ---- ① ----

def _pool(paths):
    """Bản ghi raw của nguồn đang chọn; None nếu người dùng chưa đưa dữ liệu."""
    source = st.radio("Nguồn", (FROM_FILE, FROM_UPLOAD, FROM_PASTE), horizontal=True, key="source")
    if source == FROM_FILE:
        if not paths.data.is_file():
            st.error(f"không thấy {paths.data}; chép data vào đó hoặc chọn nguồn khác")
            return None
        st.caption(str(paths.data))
        return common.raw_records(paths.data)
    if source == FROM_UPLOAD:
        uploaded = st.file_uploader("File .jsonl hoặc .json", type=["jsonl", "json"], key="upload")
        return explore.load_raw(uploaded.getvalue().decode("utf-8-sig").splitlines()) if uploaded else None
    text = st.text_area("Dán bản ghi: một object, một mảng, hoặc mỗi dòng một object", height=200, key="pasted",
                        placeholder='{"id": "x1", "canonical_name": "…", "description": "…", '
                                    '"attrs": {"path": "B › nhóm cấp 1 › nhóm cấp 2"}}')
    return explore.load_raw(text.splitlines()) if text.strip() else None


def _choose(paths):
    st.header("① Dữ liệu raw")
    try:
        pool = _pool(paths)
    except (explore.RawDataError, OSError, UnicodeDecodeError) as error:
        st.error(str(error))
        return None
    if pool is None:
        return None
    found = explore.groups(pool)
    first, second, third = st.columns(3)
    level1 = first.selectbox("Nhóm path cấp 1", [ALL, *(name for name in found if name)], key="level1")
    level2 = second.selectbox("Nhóm path cấp 2", [ALL, *(name for name in found.get(level1, []) if name)],
                              key="level2")
    query = third.text_input("Tên chứa", key="query")
    size = first.number_input("Số bản ghi tối đa", 1, 5000, 200, key="size")
    seed = second.number_input("Seed lấy ngẫu nhiên", 0, 1_000_000, 1, key="seed")
    subset = explore.select(pool, "" if level1 == ALL else level1, "" if level2 == ALL else level2, query,
                            int(size), int(seed))
    st.markdown(f"**{len(subset)}** bản ghi được chọn trong {len(pool)} bản ghi của nguồn.")
    if not subset:
        st.warning("Không bản ghi nào khớp; đổi bộ lọc.")
        return None
    st.dataframe(common.raw_table(subset), hide_index=True)
    with st.expander("Xem một bản ghi gốc"):
        by_id = {record["id"]: record for record in subset}
        chosen = st.selectbox("Bản ghi", list(by_id), key="raw_record",
                              format_func=lambda i: f"{by_id[i]['canonical_name']} · {i}")
        st.json(by_id[chosen])
    return subset


# ---- ② ----

def _execute(paths, records, options):
    bar = st.progress(0.0, text="Đang chạy các chặng…")

    def progress(task, done, total):
        bar.progress(min(done / total, 1.0), text=f"model {task}: {done}/{total}")

    runner = None
    if options.use_model:
        store = cache.JsonlCache(paths.out / "entity" / "model_cache.jsonl")
        runner = models.Runner(common.predictor(options.device), store)
    adjudicator, keys = build.adjudicator_for(options.llm, paths.out / "entity" / "llm_cache.jsonl",
                                              options.max_calls)
    try:
        result = explore.extract(records, paths, runner, adjudicator, keys, progress)
    finally:
        bar.empty()
    peak = None
    if runner:
        peak = getattr(runner.predictor, "peak_memory_mb", lambda: None)()
        runner.predictor = None          # kết quả giữ trong phiên không được giữ model trên GPU
    return result, peak


def _run(paths, records):
    st.header("② Chạy trích node")
    options = common.run_options("", min(CALLS, llm.MAX_CALLS))
    if st.button("Chạy trích node", type="primary", key="run"):
        st.session_state.pop(RUN, None)
        try:
            result, peak = _execute(paths, records, options)
        except (build.BuildError, models.ModelError, OSError, RuntimeError) as error:
            st.error(str(error))
        else:
            st.session_state[RUN] = {"records": records, "options": options, "result": result, "peak": peak}
    state = st.session_state.get(RUN)
    if state and (state["records"], state["options"]) != (records, options):
        st.warning("Lựa chọn đã đổi; kết quả bên dưới là của lần chạy trước. Bấm Chạy trích node để cập nhật.")


# ---- ③ ----

def _table(rows, key):
    changed = [row for row in rows if row["changed"]]
    only = st.toggle("Chỉ hiện bản ghi có thay đổi", value=True, key=f"only_{key}")
    shown = changed if only else rows
    if shown:
        st.dataframe(shown, hide_index=True)
    else:
        st.caption("Không có dòng nào.")


def _names(state):
    rows = explore.stage_rows(state["result"], "name")
    st.metric("Tên bị đổi", f"{sum(row['changed'] for row in rows)}/{len(rows)}")
    _table(rows, "name")


def _cheap(state):
    rows = explore.stage_rows(state["result"], "cheap")
    st.caption("Tín hiệu từ nhóm path, dang, tên và câu đầu mô tả. E1, E2 dừng ở đây; E4 và C đi tiếp.")
    counts = Counter((row["node_type"], row["level"]) for row in rows)
    st.dataframe([{"loại": t, "mức": level, "số bản ghi": n} for (t, level), n in sorted(counts.items())],
                 hide_index=True)
    st.dataframe(rows, hide_index=True)


def _model(state):
    result = state["result"]
    if not result.model:
        st.info("Model cục bộ không chạy trong lần này.")
        return
    rows = explore.stage_rows(result, "model")
    first, second = st.columns(2)
    first.metric("Bản ghi đưa cho model", len(rows))
    second.metric("Đổi loại hoặc mức", sum(row["changed"] for row in rows))
    stats = result.model.stats
    st.caption(f"{stats['predicted']} văn bản mới, {stats['cached']} lấy từ cache, {stats['seconds']:.1f} giây"
               + (f", đỉnh GPU {state['peak']} MB" if state["peak"] else ""))
    _table(rows, "model")


def _llm(state):
    result = state["result"]
    if not result.adjudicator:
        st.info("LLM tắt trong lần này; bản ghi mức C giữ nguyên.")
        return
    rows = explore.stage_rows(result, "llm")
    first, second = st.columns(2)
    first.metric("Bản ghi mức C", len(rows))
    second.metric("Gỡ được thành mức L", sum(row["after"].endswith("/L") for row in rows))
    stats = result.adjudicator.stats
    st.caption(f"{stats['calls']} lượt gọi, {stats['answered']} câu trả lời mới, {stats['cached']} lấy từ cache, "
               f"{stats['failed']} hỏng, {stats['over_budget']} chưa hỏi vì hết trần hoặc ngừng gọi "
               "(tính cả câu hỏi về cặp trùng)")
    if result.adjudicator.last_error:
        st.warning(f"LLM lỗi gần nhất: {result.adjudicator.last_error}")
    _table(rows, "llm")


def _merge(state):
    rows = explore.stage_rows(state["result"], "merge")
    st.caption("Chỉ luật đã được chứng nhận mới gộp; cặp còn lại vào hàng chờ xét.")
    first, second, third = st.columns(3)
    first.metric("Cặp nghi trùng", len(rows))
    second.metric("Bị luật chặn", sum(bool(row["blocked"]) for row in rows))
    third.metric("Đã gộp", sum(row["merged"] for row in rows))
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.caption("Không có cặp nghi trùng trong tập này.")


def _stages(state):
    st.header("③ Theo từng chặng")
    views = {"Chuẩn hóa tên": _names, "Tín hiệu rẻ": _cheap, "Model cục bộ": _model, "LLM (mức C)": _llm,
             "Gộp trùng": _merge}
    for tab, view in zip(st.tabs([f"{n}. {title}" for n, title in enumerate(views, 1)]), views.values()):
        with tab:
            view(state)


# ---- ④ ----

def _trace(result, node_id):
    for entry in explore.trace(result, node_id):
        st.subheader("Bản ghi nguồn")
        st.text(f"{entry['record']['id']} · {entry['clean_name']}")
        left, right = st.columns(2)
        left.markdown("Bản raw")
        left.json(entry["record"])
        right.markdown("Kết quả sau từng chặng")
        right.dataframe(entry["stages"], hide_index=True)
        if entry["llm"]:
            right.markdown("LLM trả lời")
            right.json(entry["llm"])
        right.markdown("Dòng id_map")
        right.json(entry["id_map"])


def _nodes(paths, state):
    result, records = state["result"], state["records"]
    st.header("④ Node đầu ra")
    nodes = result.output.nodes
    counts = Counter(node["node_type"] for node in nodes)
    chosen = st.multiselect("Loại node", sorted(counts), default=["Person"] if "Person" in counts else sorted(counts),
                            format_func=lambda t: f"{t} ({counts[t]})", key="node_types")
    shown = [node for node in nodes if node["node_type"] in chosen]
    st.markdown(f"**{len(shown)}** node đang hiện, trên {len(nodes)} node từ {len(records)} bản ghi.")
    st.dataframe(common.node_table(shown), hide_index=True)
    first, second, third = st.columns(3)
    first.download_button("Tải nodes.jsonl", files.jsonl(nodes), "nodes.jsonl", key="download_nodes")
    second.download_button("Tải id_map.jsonl", files.jsonl(result.output.id_map), "id_map.jsonl", key="download_map")
    if third.button("Chạy contract.check trên tập con", key="check"):
        common.show_check(explore.check_subset(result, records, paths.ontology, paths.record_flags))
    if shown:
        by_id = {node["node_id"]: node for node in shown}
        node_id = st.selectbox("Xem một node", list(by_id), key="node",
                               format_func=lambda i: f"{by_id[i]['name']} · {i}")
        st.json(by_id[node_id])
        _trace(result, node_id)
