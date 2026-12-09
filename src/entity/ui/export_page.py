"""Bước 5: ghép node đã gom và quan hệ thành graph.json, cho xem và tải về."""
import json
from collections import Counter

import streamlit as st

from src.entity import kinds
from src.entity.ui import common
from src.relation import relations

SHOWN = 500
FLASH = "export_flash"
FILES = {"input.jsonl": "dữ liệu đầu vào", "nodes.jsonl": "node trước khi gom", "id_map.jsonl": "bản ghi nào sinh node nào",
         **{kinds.group_files(kind)[0]: f"{kinds.KINDS[kind].local_entity} sau khi gom" for kind in kinds.ORDER},
         "edges.jsonl": "quan hệ kèm câu bằng chứng", "graph.json": "graph hoàn chỉnh: node, quan hệ, thuộc tính",
         "rejected_edges.jsonl": "quan hệ không đưa vào graph, kèm lý do"}


@st.cache_resource(max_entries=1, show_spinner="Đang đọc graph.json…")
def _graph(path, marked):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ready(paths):
    """Nói trước graph sẽ gồm gì, để không ai tưởng bước bị bỏ đã chạy."""
    waiting = [kinds.KINDS[kind].local_entity for kind in common.kinds_with_nodes(paths.out)
               if not (paths.out / kinds.group_files(kind)[1]).is_file()]
    if waiting:
        st.warning(f"Chưa gom {', '.join(waiting)}: mỗi lần xuất hiện sẽ là một node riêng. Muốn gộp thì làm bước "
                   f"“{common.GROUP}” trước.")
    if not (paths.out / "edges.jsonl").is_file():
        st.warning(f"Chưa có quan hệ: graph.json sẽ chỉ có node. Muốn có quan hệ thì làm bước “{common.RELATION}” trước.")


def _result(paths):
    path = paths.out / "graph.json"
    graph = _graph(str(path), common.stamp(path))
    nodes, found = graph["nodes"], graph["relationships"]
    if common.graph_is_old(paths.out):
        st.warning("graph.json được tạo trước khi node, kết quả gom hoặc quan hệ thay đổi: bấm “Tạo graph.json” lại.")
    first, second, third = st.columns(3)
    first.metric("Node trong graph", str(len(nodes)))
    second.metric("Quan hệ", str(len(found)))
    third.metric("Quan hệ bị loại", str(len(common.rows(paths.out / "rejected_edges.jsonl"))),
                 help="Xem lý do từng cạnh trong rejected_edges.jsonl.")
    st.download_button("Tải graph.json", path.read_bytes(), f"{paths.out.name}-graph.json", "application/json",
                       key="download_graph", type="primary")
    titles = {kind: kinds.KINDS[kind].title for kind in kinds.ORDER} | {"Other": "Khác"}
    st.dataframe([{"Loại node": titles.get(kind, kind), "Số node": count}
                  for kind, count in Counter(node["node_type"] for node in nodes).most_common()], hide_index=True)
    if found:
        names = {node["node_id"]: node["name"] for node in nodes}
        st.subheader("Quan hệ trong graph")
        query = st.text_input("Tên một bên chứa", key="export_query").strip().lower()
        matched = [r for r in found
                   if query in names[r["source_id"]].lower() or query in names[r["target_id"]].lower()]
        st.caption(f"{len(matched)} quan hệ khớp; hiện {min(len(matched), SHOWN)}.")
        st.dataframe([{"Bên thứ nhất": names[r["source_id"]],
                       "Quan hệ": relations.KINDS[r["relation_type"]].says if r["relation_type"] in relations.KINDS
                       else r["relation_type"],
                       "Bên thứ hai": names[r["target_id"]],
                       "Chức vụ": r["attributes"].get("role") or "",
                       "Câu bằng chứng": r["provenance"][0]["evidence"]} for r in matched[:SHOWN]], hide_index=True)


def _files(paths):
    present = [{"File": name, "Nội dung": about, "Kích thước (KB)": round((paths.out / name).stat().st_size / 1024, 1)}
               for name, about in FILES.items() if (paths.out / name).is_file()]
    st.subheader("File trong thư mục kết quả")
    st.code(str(paths.out.resolve()), language=None)
    st.dataframe(present, hide_index=True)


def render(paths):
    st.title(common.EXPORT)
    common.step_note(common.EXPORT, "node, kết quả gom, quan hệ", f"graph.json trong {common.short(paths.out)}/")
    if not (paths.out / "nodes.jsonl").is_file():
        st.info(f"Chưa có node: làm bước “{common.EXTRACT}” trước.")
        return
    if FLASH in st.session_state:
        st.success(st.session_state.pop(FLASH))
    _ready(paths)
    built = (paths.out / "graph.json").is_file()
    if st.button("Tạo graph.json", key="export", type="secondary" if built else "primary"):
        if not common.run_command(["export", "--out", str(paths.out), "--ontology", str(paths.ontology)],
                                  "Đang ghép graph…", module="src.relation"):
            st.session_state[FLASH] = f"Đã ghi graph.json vào {common.short(paths.out)}/."
            st.rerun()
    if built:
        _result(paths)
    _files(paths)
