"""Chạy ba model trên toàn data, so tốc độ, bộ nhớ, số người và độ đúng theo nhãn; ghi nodes.jsonl."""
import json

import streamlit as st

from contract.check import check_directory
from src.entity import build, explore, extract, gold
from src.entity.ui import common

ERRORS_SHOWN = 50
WILL_WRITE, WRITTEN = "Sẽ ghi", "File đang có trong out/"
JUST_WRITTEN = "just_written"


def _scores(paths, records, flags, results):
    st.subheader("Độ đúng theo nhãn của người")
    manifest = gold.read_manifest(paths.eval)
    if not manifest:
        st.info(f"Chưa có bộ bản ghi để gán nhãn: sang trang “{common.LABELS}”. Chưa có nhãn thì chưa biết "
                "model nào đúng hơn.")
        return
    wanted = set(manifest["random"]) | set(manifest["disagreement"])
    known = gold.answers(paths.eval)
    done = sum(key in known for key in wanted)
    if not done:
        st.info(f"Chưa gán bản ghi nào trong bộ {len(wanted)} bản ghi: sang trang “{common.LABELS}”. Có nhãn rồi "
                "mới biết model nào đúng hơn.")
        return
    st.caption(f"Đã gán {done}/{len(wanted)} bản ghi.")
    ballots = build.votes([r for r in records if r["id"] in wanted], flags, results)
    for row in gold.score(manifest, known, ballots):
        st.markdown(f"**{explore.DECISION_TITLES[row['decision']]}**")
        st.markdown("\n".join(f"- {sentence}" for sentence in gold.sentences(row)))


def _preview(paths, planned):
    """Cho xem node sẽ được ghi (hoặc đang có trong out/) trước khi bấm ghi."""
    nodes = planned[0]
    persons = sum(node["node_type"] == build.PERSON for node in nodes)
    first, second = st.columns(2)
    first.metric("Sẽ ghi: Người", str(persons))
    second.metric("Sẽ ghi: Khác", str(len(nodes) - persons))
    current = (common.output_rows(paths.out / "nodes.jsonl"), common.output_rows(paths.out / "id_map.jsonl"))
    source = WILL_WRITE
    if current[0]:
        to_person, to_other = explore.differences(nodes, current[0])
        st.caption(f"So với file đang có trong out/: {to_person} bản ghi từ Khác thành Người, {to_other} bản ghi "
                   "từ Người thành Khác." if to_person or to_other else "Phân loại giống với file đang có trong out/.")
        source = st.radio("Xem ví dụ của", (WILL_WRITE, WRITTEN), horizontal=True, key="preview_source")
    shown, shown_map = planned if source == WILL_WRITE else current
    kind = st.radio("Loại", (explore.PEOPLE_ONLY, explore.OTHERS_ONLY, explore.DISAGREED), horizontal=True,
                    key="preview_kind")
    left, right = st.columns([2, 1])
    query = left.text_input("Tên chứa", key="preview_query")
    seed = right.number_input("Đổi số để xem ví dụ khác", 0, 1_000_000, 1, key="preview_seed")
    found, total = explore.examples(shown, kind, query, seed=int(seed))
    if not found:
        st.info("Không có node nào khớp.")
        return
    st.caption(f"{total} node khớp; đang hiện {len(found)} ví dụ lấy ngẫu nhiên.")
    st.dataframe(explore.node_rows(found, common.records_by_id(paths.data)), hide_index=True)
    by_id = {node["node_id"]: node for node in found}
    with st.expander("Xem đúng nội dung ghi vào file"):
        key = st.selectbox("Node", list(by_id), format_func=lambda i: f"{by_id[i]['name']} · {i}", key="preview_node")
        st.markdown("Dòng trong `nodes.jsonl`")
        st.code(json.dumps(by_id[key], ensure_ascii=False, indent=1), language="json")
        row = next((r for r in shown_map if r["record_id"] == key), None)
        if row:
            st.markdown("Dòng trong `id_map.jsonl`")
            st.code(json.dumps(row, ensure_ascii=False, indent=1), language="json")


def _write(paths, results, device):
    st.subheader("Xem trước rồi ghi ra out/")
    if st.session_state.pop(JUST_WRITTEN, False):
        st.success("Đã ghi vào out/.")
    decision = st.selectbox("Cách kết luận dùng cho nodes.jsonl", explore.decisions(results),
                            format_func=explore.DECISION_TITLES.get, key="full_decision")
    _preview(paths, common.planned_output(paths, decision))
    if st.button("Ghi nodes.jsonl và id_map.jsonl", type="primary", key="build"):
        if not common.run_command(["build", *paths.build_options(), "--decision", decision, "--device", device],
                                  "Đang ghi…"):
            st.session_state[JUST_WRITTEN] = True
            st.rerun()                      # để phần xem trước đọc lại file vừa ghi
    summary = paths.out / "entity" / "summary.json"
    if not summary.is_file():
        return
    found = json.loads(summary.read_text(encoding="utf-8"))
    first, second = st.columns(2)
    first.metric("Người trong out/", str(found["persons"]))
    second.metric("Khác trong out/", str(found["others"]))
    st.caption(f"Ghi theo cách: {explore.DECISION_TITLES.get(found['decision'], found['decision'])}.")
    if st.button("Chạy contract.check trên out/", key="check"):
        with st.spinner("Đang kiểm…"):
            errors = check_directory(paths.out, paths.ontology, paths.data, paths.record_flags).errors
        if errors:
            st.error(f"contract.check: {len(errors)} lỗi")
            st.code("\n".join(errors[:ERRORS_SHOWN]))
        else:
            st.success("contract.check: đạt (0 lỗi)")


def render(paths):
    st.title(common.COMPARE)
    st.caption(f"Chạy cả ba model trên toàn bộ {paths.data}. Mỗi model một tiến trình, xong mới đến model sau.")
    device = common.device_choice("full_device")
    if st.button("Chạy cả 3 model trên toàn bộ data", type="primary", key="run_all"):
        if not common.run_command(["extract", "--model", "all", *paths.common_options(), "--device", device],
                                  "Đang chạy lần lượt ba model…"):
            st.success("Đã chạy xong cả ba model.")
    if not paths.data.is_file():
        st.error(f"Không thấy {paths.data}.")
        return
    try:
        records, flags, results = common.full_results(paths)
    except extract.InputError as error:
        st.error(str(error))
        return
    if not results:
        st.info("Chưa có kết quả trên toàn bộ data: bấm nút phía trên. Lần đầu mất vài chục phút.")
        return
    st.subheader("Mỗi model tìm được bao nhiêu người, tốn gì")
    st.dataframe(explore.model_table(paths.out, records, flags, results), hide_index=True)
    if len(results) > 1:
        st.subheader("Các model đồng ý với nhau đến đâu")
        st.dataframe([{"Số model nói là người": f"{number}/{len(results)}", "Số bản ghi": count}
                      for number, count in explore.agreement(records, flags, results).items()], hide_index=True)
    _scores(paths, records, flags, results)
    _write(paths, results, device)
