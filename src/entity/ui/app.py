"""UI Streamlit thử việc trích node. Chạy từ gốc repo: .venv/bin/streamlit run src/entity/ui/app.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.entity.ui import common, extract_page, full_page, labels_page  # noqa: E402

PAGES = {common.MAIN: extract_page.render, common.FULL: full_page.render, common.LABELS: labels_page.render}

st.set_page_config(page_title="Trích node", layout="wide")
page = st.sidebar.radio("Trang", list(PAGES), key="page")
PAGES[page](common.paths())
