"""Vẽ đồ thị đường đi (engine.paths_to_graph) bằng pyvis, nhúng thẳng thư viện vis-network để chạy không cần mạng."""
from pyvis.network import Network

from src.graph import nl

INK = "#1E2B3A"
LACQUER = "#A8322D"
TURMERIC = "#D99A1E"
EDGE = "#8A99A6"

TYPE_COLORS = {
    "Person": "#3B5B92",
    "Company": "#1F7A6B",
    "Organization": "#7B4F8E",
    "School": "#B7791F",
    "Event": "#B5523B",
    "Project": "#4F7F3A",
}
OTHER = "#6B7785"


def type_color(node_type):
    return TYPE_COLORS.get(node_type, OTHER)


def _short(text, width=28):
    return text if len(text) <= width else text[:width - 1] + "…"


def _edge_title(edge):
    lines = [f"{edge['relation_type']}: {nl.step_label(edge['relation_type'])}"]
    attributes = {k: v for k, v in edge["attributes"].items() if v and k != "conflicts"}
    if attributes:
        lines.append(", ".join(f"{k} = {v}" for k, v in attributes.items()))
    for p in edge["provenance"][:3]:
        lines.append(f"“{_short(p['evidence'], 160)}” ({p['field']}, {p['record_id'][:8]})")
    if len(edge["provenance"]) > 3:
        lines.append(f"và {len(edge['provenance']) - 3} bằng chứng khác")
    return "\n".join(lines)


def render(graph, start_id=None, answer_ids=(), height=560):
    """HTML của đồ thị. Node xuất phát viền son, node kết quả viền nghệ, node chỉ được nhắc tới viền đứt."""
    answers = set(answer_ids)
    net = Network(height=f"{height}px", width="100%", directed=True, cdn_resources="in_line",
                  bgcolor="#FFFFFF", font_color=INK)
    for node in graph["nodes"]:
        node_id = node["node_id"]
        is_start, is_answer = node_id == start_id, node_id in answers
        border = LACQUER if is_start else TURMERIC if is_answer else type_color(node["node_type"])
        title = f"{node['name']}\n{node['node_type']}{' (chỉ được nhắc tới, không có bản ghi)' if node['external'] else ''}" \
                f"\n{node_id}"
        net.add_node(
            node_id, label=_short(node["name"]), title=title, shape="dot",
            size=30 if is_start else 22 if is_answer else 14,
            color={"background": type_color(node["node_type"]), "border": border,
                   "highlight": {"background": type_color(node["node_type"]), "border": INK}},
            borderWidth=5 if is_start or is_answer else 2,
            shapeProperties={"borderDashes": [5, 4] if node["external"] else False},
            font={"size": 15 if is_start or is_answer else 12, "color": INK,
                  "face": "Be Vietnam Pro, Segoe UI, sans-serif", "strokeWidth": 4, "strokeColor": "#FFFFFF"})
    for edge in graph["edges"]:
        net.add_edge(edge["source_id"], edge["target_id"], label=edge["relation_type"], title=_edge_title(edge),
                     color=EDGE, width=1 + min(len(edge["provenance"]), 5) * 0.5, arrows="to")
    net.set_options("""{
      "edges": {"font": {"size": 10, "color": "#5B6873", "strokeWidth": 3, "strokeColor": "#FFFFFF",
                         "align": "middle"},
                "smooth": {"type": "continuous"}, "arrows": {"to": {"scaleFactor": 0.6}}},
      "physics": {"solver": "forceAtlas2Based",
                  "forceAtlas2Based": {"gravitationalConstant": -60, "springLength": 120, "springConstant": 0.06},
                  "stabilization": {"iterations": 200}},
      "interaction": {"hover": true, "tooltipDelay": 120, "navigationButtons": false, "keyboard": true}
    }""")
    return net.generate_html()
