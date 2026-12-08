"""Component Streamlit: danh sách, sơ đồ quan hệ và bằng chứng cùng một khung. Chọn qua lại chạy hoàn toàn trên trình duyệt;
chỉ nút "Xem quan hệ quanh node này" gửi về Python."""
import hashlib
import json
from pathlib import Path

import streamlit as st

STATIC = Path(__file__).with_name("static")

_component = st.components.v2.component(
    "graph_workspace", html='<div class="ws"></div>',
    css=(STATIC / "workspace.css").read_text(encoding="utf-8"), js=(STATIC / "workspace.js").read_text(encoding="utf-8"))


def show(view, key, on_open):
    """Hiện một view (src/ui/data.py). on_open(node_id) được gọi trước lần chạy lại khi người dùng muốn đi tới một node."""
    signature = hashlib.sha1(json.dumps(view, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()

    def opened():
        node_id = st.session_state[key].open
        if node_id:
            on_open(node_id)

    _component(data={"view": view, "signature": signature}, key=key, on_open_change=opened)
