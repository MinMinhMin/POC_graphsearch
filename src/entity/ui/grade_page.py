"""Chấm cặp: người xem từng cặp node máy cho là cùng một người rồi trả lời. Điểm của máy không hiện."""
import html

import streamlit as st

from src.entity.grouping import browse, grades, sample
from src.entity.ui import common

SEED = 1                    # cùng mẫu với lệnh group-sample mặc định
NEEDED = "95%"
BUTTONS = (("grade_same", "same", "Cùng một người"), ("grade_different", "different", "Khác người"),
           ("grade_unsure", "unsure", "Không đủ thông tin"))
SAID = {label: title for _, label, title in BUTTONS}


@st.cache_resource(max_entries=1, show_spinner="Đang rút mẫu cặp…")
def _sample(out, marked, _nodes, _result):
    return sample.pairs(list(_nodes.items.values()), list(_result.member.values()), SEED)


def _description(paths, record_id):
    if not paths.data.is_file():
        return ""
    return sample.short_description(common.records_by_id(paths.data).get(record_id) or {})


def _node(paths, nodes, item, title):
    lines = [f"<b>{title}: {html.escape(item.name)}</b>", f"Tên dòng: {html.escape(item.title)}"]
    if nodes.paths.get(item.node_id):
        lines.append(f"Nhóm: {html.escape(nodes.paths[item.node_id])}")
    if item.others:
        lines.append(f"Người khác trên dòng: {html.escape(', '.join(item.others))}")
    description = _description(paths, item.record_id)
    if description:
        lines.append(f"Mô tả của dòng: {html.escape(description)}")
    lines += [f"“{browse.highlighted(value, spans)}”" for value, spans in item.sentences]
    if not item.sentences:
        lines.append("(không có câu nào nhắc tên trong mô tả)")
    st.html("<div>" + "<br><br>".join(lines) + "</div>")


def _table(found, known):
    rows = [{"Loại cặp": kind, "Số cặp": count["pairs"], "Đã chấm": count["graded"], "Cùng": count["same"],
             "Khác": count["different"], "Không rõ": count["unsure"],
             "Đúng": "—" if count["precision"] is None else f"{count['precision']:.1%}"}
            for kind, count in grades.tally(found, known).items()]
    st.subheader("Kết quả đã chấm")
    st.caption(f"“Đúng” là số cặp bạn trả lời cùng người trên số cặp trả lời được (bỏ cặp không đủ thông tin). Yêu cầu "
               f"từ {NEEDED} trở lên. Mẫu lấy theo từng loại cặp, không đều trên mọi cặp, nên đọc theo từng loại.")
    st.dataframe(rows, hide_index=True)


def _ask(paths, nodes, found):
    saved = paths.eval / "group_pairs.jsonl"
    known = grades.read(saved)
    keys = [grades.key(a.node_id, b.node_id) for _, a, b in found]
    done = sum(key in known for key in keys)
    st.progress(done / len(found))
    st.caption(f"đã chấm {done}/{len(found)} cặp; câu trả lời lưu ở {saved}")
    labeler = st.text_input("Tên người chấm", key="grader")
    if st.toggle("Chọn cặp theo số (xem lại, sửa)", key="grade_revisit"):
        index = int(st.number_input("Số", 1, len(found), 1, key="grade_position")) - 1
    else:
        index = next((i for i, key in enumerate(keys) if key not in known), None)
    if index is None:
        st.success("Đã chấm hết mẫu.")
    else:
        kind, a, b = found[index]
        st.subheader(f"Cặp {index + 1}/{len(found)}: {kind}")
        st.caption("Hai node này có chỉ cùng một người không? Vai diễn so với người thật thì tính là khác người.")
        for column, item, title in zip(st.columns(2), (a, b), ("A", "B")):
            with column:
                _node(paths, nodes, item, title)
        if keys[index] in known:
            st.info(f"Đã trả lời: {SAID[known[keys[index]]['label']]}. Bấm nút khác để sửa.")
        for column, (key, label, title) in zip(st.columns(len(BUTTONS)), BUTTONS):
            if column.button(title, key=key, use_container_width=True):
                try:
                    grades.save(saved, a.node_id, b.node_id, label, labeler)
                except grades.GradeError as error:
                    st.error(str(error).capitalize() + ".")
                else:
                    st.rerun()
    _table(found, known)


def render(paths):
    st.title(common.GRADE)
    st.caption("Bạn xem từng cặp node máy đã cho là cùng một người rồi tự trả lời, để biết máy gộp đúng bao nhiêu trên "
               "data của mình. Điểm của máy được giấu để bạn không bị dẫn theo.")
    try:
        result = common.grouping(paths.out) if (paths.out / "nodes.jsonl").is_file() else None
        if result is None:
            st.info(f"Chưa có kết quả gom trong {paths.out}. Sang trang “{common.GROUP}”, chạy gom rồi ghi vào out/.")
            return
        nodes = common.people(paths.out)
        if browse.stale(nodes, result):
            st.warning(f"Kết quả trong out/ được gom từ một bộ node khác bộ đang có: gom lại ở trang “{common.GROUP}”.")
            return
        marked = (common.stamp(paths.out / "nodes.jsonl"), common.stamp(paths.out / "membership.jsonl"))
        found = _sample(str(paths.out), marked, nodes, result)
        if found:
            _ask(paths, nodes, found)
        else:
            st.info("Chưa người nào có từ hai node nên không có cặp để chấm.")
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Không đọc được: {error!r}")
