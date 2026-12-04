"""Chạy ba model trên toàn data, so tốc độ, bộ nhớ, số người và độ đúng theo nhãn; ghi nodes.jsonl."""
import json

import streamlit as st

from contract.check import check_directory
from src.entity import build, explore, extract, gold
from src.entity.ui import common

ERRORS_SHOWN = 50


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


def _write(paths, results, device):
    st.subheader("Ghi kết quả ra out/")
    decision = st.selectbox("Cách kết luận dùng cho nodes.jsonl", explore.decisions(results),
                            format_func=explore.DECISION_TITLES.get, key="full_decision")
    if st.button("Ghi nodes.jsonl và id_map.jsonl", key="build"):
        if not common.run_command(["build", *paths.build_options(), "--decision", decision, "--device", device],
                                  "Đang ghi…"):
            st.success("Đã ghi.")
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
