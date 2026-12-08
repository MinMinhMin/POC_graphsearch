"""UI thử việc tách, gom node (người, tổ chức, địa điểm) và xem quan hệ giữa chúng. Chạy từ gốc repo: .venv/bin/streamlit run src/entity/ui/app.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.entity.ui import (common, compare_page, find_page, grade_page, group_page, label_page,  # noqa: E402
                           relation_page)

PAGES = {common.MAIN: find_page.render, common.COMPARE: compare_page.render, common.LABELS: label_page.render,
         common.GROUP: group_page.render, common.GRADE: grade_page.render, common.RELATION: relation_page.render}

st.set_page_config(page_title="Trích node", layout="wide")
st.sidebar.markdown("**Trích node**")
page = st.sidebar.radio("Trang", list(PAGES), key="page")
PAGES[page](common.choose_folder(common.paths()))
