"""Gán nhãn: người gán liệt kê tên người. Màn này không hiện model nói gì và không điền sẵn câu trả lời."""
import streamlit as st

from src.entity import explore, gold, models, text
from src.entity.ui import common


def _draw(paths):
    st.info("Chưa có bộ bản ghi để gán. Rút bộ cần cả hai model đã chạy trên toàn bộ data (trang so sánh).")
    if st.button("Rút bộ bản ghi để gán", type="primary", key="sample"):
        argv = ["sample-labels", *paths.common_options(), "--eval", str(paths.eval)]
        if not common.run_command(argv, "Đang rút…"):
            st.rerun()


def _show(record, flags):
    for source, value in text.segments(record, flags):
        st.caption(explore.FIELD_TITLES[source])
        st.text(value)
    others = " · ".join(record.get("aliases") or [])
    if others:
        st.caption(f"Tên khác trong data: {others}")
    st.caption(f"Nhóm dữ liệu: {(record.get('attrs') or {}).get('path') or '—'}")
    with st.expander("Bản ghi gốc"):
        st.json(record)


def _save(paths, key, persons, labeler):
    try:
        gold.save_answer(paths.eval, key, persons, labeler)
    except gold.GoldError as error:
        st.error(str(error).capitalize() + ".")
    else:
        st.rerun()


def _ask(paths, manifest):
    wanted = sorted(set(manifest["random"]) | set(manifest["disagreement"]))
    known = gold.answers(paths.eval)
    done = sum(key in known for key in wanted)
    st.progress(done / len(wanted))
    st.caption(f"đã gán {done}/{len(wanted)} bản ghi")
    labeler = st.text_input("Tên người gán", key="labeler")
    if st.toggle("Chọn bản ghi theo số (xem lại, sửa)", key="revisit"):
        index = int(st.number_input("Số", 1, len(wanted), 1, key="position")) - 1
    else:
        index = next((i for i, key in enumerate(wanted) if key not in known), None)
        if index is None:
            st.success(f"Đã gán hết. Xem độ đúng ở trang “{common.COMPARE}”.")
            return
    key = wanted[index]
    record = common.records_by_id(paths.data).get(key)
    if record is None:
        st.error(f"Bản ghi {key} không còn trong data.")
        return
    st.subheader(f"Bản ghi {index + 1}/{len(wanted)}")
    _show(record, common.flags(paths).get(key, frozenset()))
    if key in known:
        said = "không chắc" if known[key] is None else ", ".join(known[key]) or "không có người"
        st.info(f"Đã trả lời: {said}. Lưu lại để sửa.")
    typed = st.text_area("Tên người trong bản ghi này, mỗi dòng một tên, gõ đúng như viết trong câu",
                         key=f"names-{key}")
    first, second, third = st.columns(3)
    if first.button("Lưu danh sách tên", type="primary", key="save", use_container_width=True):
        persons = gold.parse_names(typed)
        if persons:
            _save(paths, key, persons, labeler)
        else:
            st.error("Gõ ít nhất một tên, hoặc bấm “Không có người”.")
    if second.button("Không có người", key="nobody", use_container_width=True):
        _save(paths, key, [], labeler)
    if third.button("Không chắc", key="unsure", use_container_width=True):
        _save(paths, key, None, labeler)


def render(paths):
    st.title(common.LABELS)
    st.caption("Bạn đọc bản ghi rồi gõ tên từng người cụ thể được nhắc, ở tên bản ghi và ở mô tả. Cộng đồng, vai "
               "trò chung, tên trường, tên địa danh mang tên người thì không tính.")
    try:
        manifest = gold.read_manifest(paths.eval)
        if manifest:
            _ask(paths, manifest)
        else:
            _draw(paths)
    except (OSError, ValueError, KeyError, gold.GoldError) as error:
        st.error(str(error))
