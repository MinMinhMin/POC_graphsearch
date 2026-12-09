"""Giao diện dựng graph từ một file raw: nạp dữ liệu, tách node, gom, tìm quan hệ, xuất graph.json, kèm các công cụ
kiểm tra. Chạy từ gốc repo: .venv/bin/streamlit run src/entity/ui/app.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from src.entity.ui import (common, compare_page, data_page, export_page, extract_page, find_page,  # noqa: E402
                           grade_page, group_page, label_page, relation_page)

PAGES = {common.DATA: data_page.render, common.EXTRACT: extract_page.render, common.GROUP: group_page.render,
         common.RELATION: relation_page.render, common.EXPORT: export_page.render, common.MAIN: find_page.render,
         common.COMPARE: compare_page.render, common.LABELS: label_page.render, common.GRADE: grade_page.render}

st.set_page_config(page_title="Dựng knowledge graph", layout="wide")
common.apply_navigation()
st.sidebar.markdown("**Dựng knowledge graph**")
paths = common.choose_folder(common.paths())
PAGES[common.choose_page(paths, list(PAGES))](paths)
