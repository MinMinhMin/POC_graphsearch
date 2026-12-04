"""Gán nhãn. Nhãn do người ghi: màn này không hiện model nói gì và không điền sẵn câu trả lời."""
import streamlit as st

from src.entity import gold, text
from src.entity.ui import common

CHOICES = (("yes", "Người", "Person"), ("no", "Không phải người", "Other"), ("unsure", "Không chắc", None))


def _draw(paths):
    st.info("Chưa có bộ bản ghi để gán. Rút bộ cần cả ba model đã chạy trên toàn bộ data (trang “So sánh model”).")
    if st.button("Rút bộ bản ghi để gán", type="primary", key="sample"):
        argv = ["sample-labels", *paths.common_options(), "--eval", str(paths.eval)]
        if not common.run_command(argv, "Đang rút…"):
            st.rerun()


def _show(record):
    st.text(text.node_name(record))
    others = " · ".join(record.get("aliases") or [])
    if others:
        st.caption(f"Tên khác trong data: {others}")
    st.caption(f"Nhóm dữ liệu: {(record.get('attrs') or {}).get('path') or '—'}")
    st.text(text.description(record) or "(không có mô tả)")
    with st.expander("Bản ghi gốc"):
        st.json(record)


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
    _show(record)
    if key in known:
        said = next(title for _, title, value in CHOICES if value == known[key])
        st.info(f"Đã trả lời: {said}. Bấm nút khác để sửa.")
    st.markdown("**Bản ghi này có nói về đúng một người cụ thể không?**")
    for column, (button, title, value) in zip(st.columns(len(CHOICES)), CHOICES):
        if column.button(title, key=button, use_container_width=True):
            try:
                gold.save_label(paths.eval, key, value, labeler)
            except gold.GoldError as error:
                st.error(str(error).capitalize())
            else:
                st.rerun()


def render(paths):
    st.title(common.LABELS)
    st.caption("Bạn đọc bản ghi rồi tự trả lời. “Người” là bản ghi nói về đúng một người cụ thể có tên, kể cả chú "
               "thích ảnh. Cộng đồng, cảnh nhiều người, vai trò chung không phải người.")
    try:
        manifest = gold.read_manifest(paths.eval)
        if manifest:
            _ask(paths, manifest)
        else:
            _draw(paths)
    except (OSError, ValueError, gold.GoldError) as error:
        st.error(str(error))
