"""Bước 1: một file raw và một tên thư mục kết quả. Các bước sau chỉ đọc từ thư mục đó."""
import streamlit as st

from src.entity import explore, runs
from src.entity.ui import common

FROM_UPLOAD, FROM_PASTE = "Tải file lên", "Dán JSON"
EXAMPLE = '''{"id": "x1",
 "canonical_name": "Nguyễn Văn A",
 "description": "Ông A làm việc tại …",
 "attrs": {}, "aliases": []}'''
PREVIEWED = 200


def _current(paths):
    run = runs.read(paths.out)
    if run:
        st.info(f"Đang mở lần chạy **{common.short(paths.out)}**: {run['records']} bản ghi từ {run['source']}. Muốn làm "
                f"tiếp thì chọn bước ở thanh bên; muốn chạy file khác thì tạo lần chạy mới bên dưới.")
    else:
        st.info(f"Đang mở **{common.short(paths.out)}** (dữ liệu {common.short(paths.data)}). Để chạy một file của bạn, "
                "tạo lần chạy mới bên dưới.")


def _records():
    """(bản ghi, tên nguồn) người dùng vừa đưa vào; bản ghi None khi chưa có hoặc có lỗi."""
    source = st.radio("Nguồn dữ liệu", (FROM_UPLOAD, FROM_PASTE), horizontal=True, key="new_source")
    if source == FROM_UPLOAD:
        uploaded = st.file_uploader("File raw (.json hoặc .jsonl)", type=["json", "jsonl"], key="new_upload")
        content, name = (uploaded.getvalue(), uploaded.name) if uploaded else (None, "")
    else:
        pasted = st.text_area("Dán bản ghi: một object, một mảng, hoặc mỗi dòng một object", height=180,
                              key="new_pasted")
        content, name = (pasted.encode("utf-8"), "dan-tay.json") if pasted.strip() else (None, "")
    if content is None:
        st.caption("Mỗi bản ghi cần `id` và `canonical_name`; có `description` thì tìm được nhiều node và quan hệ hơn. "
                   "Ví dụ một bản ghi:")
        st.code(EXAMPLE, language=None)
        return None, name
    try:
        return explore.load_raw(content.decode("utf-8-sig").splitlines()), name
    except (explore.RawDataError, UnicodeDecodeError) as error:
        st.error(f"Chưa đọc được dữ liệu, sửa file rồi nạp lại.\n\n{error}")
        return None, name


def _models(root):
    sources = runs.model_sources(root)
    if not sources:
        st.caption("Chưa thấy mô hình gom nào dưới thư mục kết quả: bước gom sẽ để mỗi node một nhóm.")
        return None
    with st.expander(f"Mô hình gom: lấy từ {common.short(sources[0])}"):
        return st.selectbox("Thư mục có mô hình gom", sources, format_func=common.short, key="new_models",
                            help="Mặc định là thư mục có mô hình cho nhiều loại nhất và được đo gần nhất.")


def render(paths):
    st.title(common.DATA)
    common.step_note(common.DATA, "một file raw của bạn", "input.jsonl trong thư mục bạn đặt tên")
    _current(paths)
    st.subheader("Tạo lần chạy mới")
    records, source = _records()
    if records:
        st.success(f"Đọc được {len(records)} bản ghi.")
        st.dataframe(explore.preview(records[:PREVIEWED]), hide_index=True)
    if source and st.session_state.get("new_name_from") != source:
        st.session_state["new_name_from"] = source
        st.session_state["new_name"] = runs.suggest_name(source)
    root = explore.output_root(common.paths())
    name = st.text_input("Tên thư mục kết quả", key="new_name", placeholder="ví dụ: thu-10-dong").strip()
    problem = runs.name_problem(root, name)
    if name and problem:
        st.error(problem)
    else:
        st.caption(f"Mọi kết quả sẽ nằm trong {common.short(root / (name or '<tên>'))}/")
    models = _models(root)
    if st.button("Tạo lần chạy", type="primary", key="create", disabled=not records or bool(problem)):
        try:
            folder = runs.create(root, name, records, source, common.paths().ontology, models)
        except (runs.RunError, OSError) as error:
            st.error(f"Chưa tạo được: {error}")
            return
        common.go(common.EXTRACT, folder)
