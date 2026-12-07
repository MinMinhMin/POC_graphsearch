"""Giao diện hỏi đáp trên knowledge graph (Neo4j).

  streamlit run src/ui/app.py

Câu hỏi tiếng Việt -> thực thể và chuỗi quan hệ (LLM hoặc luật) -> Cypher sinh từ template -> chạy chỉ đọc
trên Neo4j -> kết quả, đồ thị đường đi và bằng chứng của từng cạnh. Graph nằm trong Neo4j; app chỉ giữ
kết nối và kết quả của câu hỏi đang xem.
"""
import html
import json
import os
import sys
from pathlib import Path

import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contract.validate import load_ontology  # noqa: E402
from src.graph import edgefilter, engine, latency, llm, nl, query, rerank, resolve  # noqa: E402
from src.graph.cli import load_dir  # noqa: E402
from src.graph.store import Neo4jStore  # noqa: E402
from src.ui import graph_view  # noqa: E402

DATASETS = {
    "Dữ liệu thật theo contract (data/, ontology chung): người đã gom, cạnh do model trích": ("data", "ontology"),
    "Bộ realb (bản chuyển đổi cũ của data thật)": ("eval/graph/realb", "eval/graph/realb"),
    "Bộ mockb (mock, để hồi quy): 705 node dựng từ branch_B, cạnh do luật trích": ("eval/graph/mockb", "eval/graph/mockb"),
    "Bộ silver: 123 bản ghi branch_B, nhãn do Claude gán": ("eval/graph/silver", "eval/graph/silver"),
    "Fixtures: ví dụ POC, 12 node": ("fixtures", "fixtures"),
    "Fixtures, lô cập nhật (nạp sau fixtures)": ("fixtures/update", "fixtures"),
    "Output pipeline (out/)": ("out", "ontology"),
}
MODES = {
    "Tự động (LLM, lỗi thì dùng luật)": "auto",
    "Xếp hạng + Reranker (rank)": "rank",
    "Chỉ LLM": "llm",
    "LLM chọn bước trong danh sách (pick)": "pick",
    "Chỉ luật": "rules",
}
PARSER_LABELS = {
    "llm": "LLM",
    "pick": "LLM (pick)",
    "rules": "luật",
    "ranker": "xếp hạng tầng 1 (ranker)",
    "ranker_rerank": "xếp hạng + reranker tầng 1.5",
    "ranker_e": "xếp hạng + hướng E (LLM chọn)",
}

st.set_page_config(page_title="Hỏi đồ thị quan hệ", page_icon=":material/hub:", layout="wide")

CSS = """
/* Cypher phải đọc đúng từng ký tự: tắt ligature (<- và <> không thành mũi tên, hình thoi) */
.stApp code, .stApp pre, .stApp pre * { font-variant-ligatures: none; font-feature-settings: "liga" 0, "calt" 0; }
h1.title { font-size: 2.1rem; font-weight: 700; letter-spacing: -0.02em; color: #1E2B3A; margin: 0 0 .15rem 0; }
p.subtitle { color: #4E5C68; margin: 0 0 1.1rem 0; max-width: 72ch; }

/* Tuyến quan hệ: ga = node, đoạn = quan hệ */
.route { display: flex; flex-wrap: wrap; align-items: center; row-gap: .9rem; margin: .4rem 0 1.2rem 0; }
.route .stop { display: flex; flex-direction: column; align-items: flex-start; gap: .15rem; max-width: 13rem; }
.route .stop .pin { width: 1.05rem; height: 1.05rem; border-radius: 50%; background: #FFFFFF;
                    border: .22rem solid #1F7A6B; }
.route .stop.start .pin { border-color: #A8322D; background: #A8322D; }
.route .stop.end .pin { border-color: #D99A1E; background: #D99A1E; }
.route .stop .name { font-weight: 600; color: #1E2B3A; font-size: .98rem; max-width: 16rem; line-height: 1.25; }
.route .stop .kind { color: #5B6873; font-size: .8rem; }
.route .leg { flex: 1 1 5rem; min-width: 5.5rem; max-width: 10rem; display: flex; flex-direction: column;
              align-items: center; margin: 0 .35rem; padding-bottom: 1.6rem; }
.route .leg .line { height: .3rem; width: 100%; background: #1F7A6B; border-radius: .15rem; }
.route .leg.back .line { background: repeating-linear-gradient(90deg, #1F7A6B 0 .7rem, transparent .7rem 1.05rem); }
.route .leg .say { font-size: .86rem; color: #1E2B3A; margin-top: .3rem; text-align: center; }
.route .leg code { font-size: .72rem; color: #1F7A6B; background: transparent; padding: 0; }
.route .leg .filter { font-size: .78rem; color: #7A4B00; background: #FBEFD2; border: 1px solid #E5C77A;
  border-radius: .7rem; padding: .05rem .5rem; margin-top: .3rem; text-align: center; }

.legend { display: flex; flex-wrap: wrap; gap: .9rem; font-size: .8rem; color: #4E5C68; margin: .2rem 0 .4rem 0; }
.legend span { display: inline-flex; align-items: center; gap: .35rem; }
.legend i { width: .7rem; height: .7rem; border-radius: 50%; display: inline-block; }
.quote { border-left: .2rem solid #1F7A6B; padding: .1rem 0 .1rem .7rem; margin: .1rem 0 .6rem 0; color: #26333F;
         max-width: 80ch; }
.quote small { color: #5B6873; display: block; margin-top: .15rem; }

/* Latency: một thanh chia theo tỉ lệ thời gian từng bước */
.timing { margin: .2rem 0 1rem 0; max-width: 46rem; }
.timing .head { font-size: .86rem; color: #4E5C68; margin-bottom: .3rem; }
.timing .head b { color: #1E2B3A; font-size: 1.05rem; font-variant-numeric: tabular-nums; }
.timing .bar { display: flex; height: .55rem; border-radius: .3rem; overflow: hidden; background: #DDE4E7; }
.timing .bar span { display: block; height: 100%; }
.timing .keys { display: flex; flex-wrap: wrap; gap: .25rem 1.1rem; font-size: .8rem; color: #4E5C68; margin-top: .35rem;
                font-variant-numeric: tabular-nums; }
.timing .keys i { display: inline-block; width: .6rem; height: .6rem; border-radius: .15rem; margin-right: .3rem; }
"""
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------------------------------
# Kết nối và dữ liệu

@st.cache_resource(show_spinner=False)
def get_store():
    """Một kết nối Neo4j cho cả app (chỉ là driver; graph không nằm ở đây)."""
    return Neo4jStore()


@st.cache_data(show_spinner=False)
def get_ontology(directory):
    return load_ontology(ROOT / directory)


def example_questions(dataset_dir, ontology_dir):
    for path in (ROOT / dataset_dir / "scenarios.yaml", ROOT / ontology_dir / "scenarios.yaml",
                 ROOT / "queries/scenarios.yaml"):
        if path.exists():
            items = yaml.safe_load(path.read_text(encoding="utf-8")) or []
            return [s["question"] for s in items if s.get("status") == "supported"]
    return []


# Thứ tự hiện: câu chưa bị chỉnh theo trước. gen-*: bộ sinh từ đường đi (make_generated.py), gen-test chỉ chấm một lần.
BENCH_SPLITS = {"gen-test": 0, "fresh": 1, "test": 2, "gen-dev": 3, "dev": 4}
BENCH_KINDS = {"answer": "có đáp án", "empty": "đáp án rỗng", "ambiguous": "trùng tên", "attribute": "thuộc tính",
               "overview": "chỉ nêu tên", "out_of_scope": "ngoài phạm vi"}


@st.cache_data(show_spinner=False)
def bench_examples(dataset_dir):
    """Câu hỏi của bench cho dataset đang nạp: mỗi nhóm lấy biến thể có dấu đầu tiên, kèm tập và loại câu."""
    base = ROOT / "eval/graph/bench" / Path(dataset_dir).name
    by_group = {}
    for path, prefix in ((base / "questions.yaml", ""), (base / "generated" / "questions.yaml", "gen-")):
        if not path.exists():
            continue
        for item in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            if item.get("dataset") == Path(dataset_dir).name and (prefix, item["group"]) not in by_group:
                by_group[(prefix, item["group"])] = {**item, "split": prefix + item["split"]}
    ordered = sorted(by_group.values(), key=lambda i: (BENCH_SPLITS.get(i["split"], 9), i["id"]))
    return [{"question": i["question"], "split": i["split"], "kind": i["kind"], "id": i["id"]} for i in ordered]


def connect():
    try:
        return get_store(), None
    except BaseException as error:  # SystemExit khi thiếu thư viện, lỗi kết nối
        get_store.clear()
        return None, str(error)


llm.load_env()  # .env: NEO4J_* và CLOUD_*; đọc trước khi kết nối
store, store_error = connect()
llm_ok, llm_missing = llm.config_status()

# ---------------------------------------------------------------------------------------------------
# Thanh bên

with st.sidebar:
    st.subheader("Neo4j")
    if store is None:
        st.error(f"Không kết nối được Neo4j: {store_error}\n\n"
                 "Kiểm tra NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD và database đã chạy.")
        st.stop()
    meta = store.get_meta()
    stats = store.stats()
    n_nodes = sum(r["count"] for r in stats["nodes"])
    n_rels = sum(r["count"] for r in stats["relationships"])
    st.caption(f"{store.uri}")
    c1, c2 = st.columns(2)
    c1.metric("Node", n_nodes)
    c2.metric("Quan hệ", n_rels)
    if meta:
        st.caption(f"Đang nạp: `{meta.get('dataset')}`, ontology `{meta.get('ontology_dir')}`")

    with st.expander("Nạp dữ liệu vào Neo4j", expanded=n_nodes == 0):
        choice = st.selectbox("Bộ dữ liệu", list(DATASETS))
        reset = st.checkbox("Xóa graph hiện có trước khi nạp", value=True)
        if st.button("Nạp vào Neo4j", type="primary", width="stretch"):
            data_dir, onto_dir = DATASETS[choice]
            with st.spinner("Đang nạp…"):
                try:
                    graph, rejected, found = load_dir(store, ROOT / data_dir, ROOT / onto_dir, reset)
                except Exception as error:
                    st.error(f"Nạp lỗi: {error}")
                    graph = None
            if graph is None and not (ROOT / data_dir).exists():
                st.error(f"Chưa có thư mục {data_dir}.")
            elif graph is None:
                st.error(f"{data_dir} không có file nào để nạp.")
            else:
                store.set_meta({"dataset": data_dir, "ontology_dir": onto_dir})
                st.session_state.pop("answer", None)
                st.success(f"Đã nạp {len(graph['nodes'])} node, {len(graph['relationships'])} quan hệ; "
                           f"loại {len(rejected)} cạnh.")
                st.rerun()

    st.subheader("Hiểu câu hỏi")
    mode_label = st.radio("Bộ phân tích", list(MODES), index=0 if llm_ok else len(MODES) - 1,
                          label_visibility="collapsed")
    mode = MODES[mode_label]
    if llm_ok:
        st.caption(f"LLM: `{os.environ['CLOUD_MODEL']}` qua CLOUD_BASE_URL.")
    else:
        st.caption("LLM chưa cấu hình (thiếu " + ", ".join(llm_missing) + " trong .env). Chế độ `rank` và `rules` vẫn chạy offline.")
    active_reranker = rerank.default_reranker() if mode == "rank" else None
    if mode == "rank":
        if active_reranker is not None:
            st.caption(f"Reranker tầng 1.5: `{active_reranker.model}` ({active_reranker.backend})")
        else:
            st.caption("Reranker tầng 1.5: tắt (chưa cấu hình `RERANK_*` trong .env).")
    limit = st.slider("Số kết quả tối đa", 10, 200, 50, step=10)
    min_confidence = st.slider("Độ tin cậy tối thiểu của cạnh", 0.0, 1.0, engine.DEFAULT_MIN_CONFIDENCE, step=0.05,
                               help="Cạnh do model trích có độ tin cậy 0,2 đến 1,0; cạnh dưới ngưỡng bị ẩn và được đếm trong ghi chú. "
                                    "0 để xem tất cả. Mặc định 0,5 là tạm, chưa chốt bằng mẫu có người chấm.")

ontology_dir = (meta or {}).get("ontology_dir") or "ontology"
dataset_dir = (meta or {}).get("dataset") or ""
try:
    ontology = get_ontology(ontology_dir)
except Exception as error:
    st.error(f"Không đọc được ontology ở {ontology_dir}: {error}")
    st.stop()
client = llm.ChatClient.from_env() if mode != "rules" else None


# ---------------------------------------------------------------------------------------------------
# Các khối hiển thị

def filter_chip(f, step):
    relation = step.lstrip("^")
    return f'{edgefilter.label(f["attribute"], relation)}: {f["value"]}'


def node_filter_chip(f):
    return f'{query.NODE_FILTER_ATTRIBUTES[f["attribute"]]}: {f["value"]}'


def route_html(start, chain, types, n_results, filters=None, node_filters=None):
    parts = [f'<div class="route"><div class="stop start"><span class="pin"></span>'
             f'<span class="name">{html.escape(start["name"])}</span>'
             f'<span class="kind">{html.escape(start["node_type"])}</span></div>']
    for i, step in enumerate(chain):
        back = step.startswith("^")
        parts.append(f'<div class="leg{" back" if back else ""}"><span class="line"></span>'
                     f'<span class="say">{html.escape(nl.step_label(step))}</span>'
                     f'<code>{html.escape(step)}</code>'
                     + "".join(f'<span class="filter">{html.escape(filter_chip(f, step))}</span>'
                               for f in filters or [] if f["step"] == i)
                     + "".join(f'<span class="filter">{html.escape(node_filter_chip(f))}</span>'
                               for f in node_filters or [] if f["step"] == i)
                     + '</div>')
        last = i == len(chain) - 1
        kinds = ", ".join(types[i + 1])
        if last:
            parts.append(f'<div class="stop end"><span class="pin"></span>'
                         f'<span class="name">{n_results} kết quả</span>'
                         f'<span class="kind">{html.escape(kinds)}</span></div>')
        else:
            parts.append(f'<div class="stop"><span class="pin"></span>'
                         f'<span class="name">{html.escape(kinds)}</span></div>')
    parts.append("</div>")
    return "".join(parts)


def legend(nodes):
    present = sorted({n["node_type"] for n in nodes})
    items = "".join(f'<span><i style="background:{graph_view.type_color(t)}"></i>{html.escape(t)}</span>'
                    for t in present)
    items += ('<span><i style="background:#fff;border:2px solid #A8322D"></i>xuất phát</span>'
              '<span><i style="background:#fff;border:2px solid #D99A1E"></i>kết quả</span>'
              '<span><i style="background:#fff;border:2px dashed #6B7785"></i>chỉ được nhắc tới</span>')
    st.markdown(f'<div class="legend">{items}</div>', unsafe_allow_html=True)


def show_graph(graph, start_id, answer_ids, height=560):
    if not graph["nodes"]:
        st.info("Không có đường đi nào để vẽ.")
        return
    legend(graph["nodes"])
    # HTML do pyvis sinh; dữ liệu từ database được chèn qua tojson (đã thoát <, >, &).
    st.iframe(graph_view.render(graph, start_id, answer_ids, height), height=height + 12)


def show_evidence(graph):
    names = {n["node_id"]: n["name"] for n in graph["nodes"]}
    if not graph["edges"]:
        st.caption("Không có cạnh nào.")
        return
    for edge in graph["edges"]:
        attrs = {k: v for k, v in edge["attributes"].items() if v and k != "conflicts"}
        head = (f"**{names.get(edge['source_id'], edge['source_id'])}** "
                f"`{edge['relation_type']}` **{names.get(edge['target_id'], edge['target_id'])}**")
        if attrs:
            head += "  \n" + ", ".join(f"{k}: {v}" for k, v in attrs.items())
        if edge["attributes"].get("conflicts"):
            head += "  \nGiá trị khác ở bằng chứng khác: " + json.dumps(edge["attributes"]["conflicts"],
                                                                      ensure_ascii=False)
        st.markdown(head)
        # Cùng một câu ở cả description và attrs.description: hiện một lần, ghi đủ các trường.
        grouped = {}
        for p in edge["provenance"]:
            grouped.setdefault((p["record_id"], p["evidence"]), []).append(p)
        quotes = "".join(
            f'<div class="quote">“{html.escape(evidence)}”<small>bản ghi {html.escape(record_id)}, '
            f'trường {html.escape(", ".join(p["field"] for p in ps))}, {html.escape(ps[0]["method"])}, '
            f'độ tin cậy {max(p["confidence"] for p in ps)}</small></div>'
            for (record_id, evidence), ps in grouped.items())
        st.markdown(quotes, unsafe_allow_html=True)


def runnable_cypher(cypher, params, start=None):
    """Câu Cypher điền sẵn giá trị tham số, dán thẳng vào Neo4j Browser được. Dòng chú thích đầu nói node xuất phát là ai.

    Chỉ để xem và kiểm tra bằng mắt: khi chạy, ứng dụng vẫn gửi câu có tham số cho driver. Hai dạng cho cùng kết quả.
    Trả (văn bản, đã điền được không): thiếu tham số thì trả nguyên câu có tham số để màn hình không vỡ.
    """
    if not cypher:
        return "", True
    try:
        text = query.inline_params(cypher, params)
    except (KeyError, TypeError, ValueError):
        return cypher, False
    if start:
        label = " ".join(f"{start['name']} ({start['node_type']})".split())  # một dòng, không xuống dòng trong chú thích
        text = f"// Xuất phát từ: {label}\n{text}"
    return text, True


def show_cypher(cypher, params, start=None):
    text, ok = runnable_cypher(cypher, params, start)
    if ok:
        st.caption("Dán thẳng vào Neo4j Browser (http://localhost:7474): giá trị đã điền sẵn, không cần `:param`.")
    else:
        st.warning("Không điền sẵn được giá trị tham số: đang hiện câu có tham số, cần `:param` khi dán vào Neo4j Browser.")
    st.code(text, language="cypher", wrap_lines=True)
    with st.expander("Dạng có tham số (cách ứng dụng gửi cho driver)"):
        code, args = st.columns([3, 1], gap="medium")
        code.code(cypher, language="cypher", wrap_lines=True)
        args.code(json.dumps(params, ensure_ascii=False, indent=2), language="json", wrap_lines=True)


def run_question(question, node_id=None):
    with st.spinner("Đang phân tích và truy vấn Neo4j…"):
        st.session_state["answer"] = engine.answer(question, store, ontology, client, mode, node_id, limit,
                                                   min_confidence=min_confidence)
    st.session_state["question"] = question


def describe(candidate):
    near = "; ".join(f"{n['relation']} {'→' if n['direction'] == 'out' else '←'} {n['name']}"
                     for n in candidate.get("neighbours") or [])
    return f"{candidate['name']}   |   {candidate['node_type']}, {candidate['n_relations']} quan hệ" + \
        (f"   |   {candidate['about']}" if candidate.get("about") else "") + (f"   |   {near}" if near else "")


TIMING_PARTS = (("parse_ms", "Phân tích câu hỏi", "#3B5B92"), ("resolve_ms", "Tìm node", "#D99A1E"),
                ("cypher_app_ms", "Cypher: mạng, driver", "#7FB3A8"), ("neo4j_server_ms", "Cypher: Neo4j server", "#1F7A6B"))


def timing_html(t):
    """Thanh latency của một câu hỏi. Chỉ chứa số, không có dữ liệu người dùng."""
    parts = dict(t, cypher_app_ms=max(t["cypher_ms"] - t["neo4j_server_ms"], 0.0))
    total = max(t["total_ms"], 1e-9)
    bar = "".join(f'<span style="width:{parts[k] / total * 100:.2f}%;background:{c}"></span>'
                  for k, _, c in TIMING_PARTS)
    keys = "".join(f'<span><i style="background:{c}"></i>{label} {parts[k]:.1f}</span>' for k, label, c in TIMING_PARTS)
    if t["llm_ms"]:
        keys += f'<span>trong đó LLM {t["llm_ms"]:.1f}</span>'
    keys += f'<span>{t["db_calls"]} lần gọi database</span>'
    return (f'<div class="timing"><div class="head">Latency <b>{t["total_ms"]:.1f} ms</b></div>'
            f'<div class="bar">{bar}</div><div class="keys">{keys}</div></div>')


def filter_cells(row, filters, chain):
    """Cột giá trị thật trên cạnh đã lọc (Chức vụ, Thành tích, Vị trí), để thấy vì sao dòng này được giữ lại."""
    cells = {}
    for f in filters or []:
        values = (row.get("filter_values") or {}).get(f["attribute"])
        if values is not None:
            column = edgefilter.label(f["attribute"], chain[f["step"]].lstrip("^")).capitalize()
            cells[column] = "; ".join(str(v) for v in values)
    return cells


def shown_cell(row, shown):
    """Cột thuộc tính hiện trên mỗi kết quả ("tuổi của chủ tịch X"); "—" khi node không có, không đoán."""
    if not shown:
        return {}
    value = row.get("attribute")
    return {shown["label"].capitalize(): "—" if value is None else str(value)}


def show_answer(out):
    plan = out["plan"]
    for error in out["parse_errors"]:
        st.caption(f"Bộ luật chưa nhận ra câu hỏi, đã chuyển sang LLM. {error}")
    if out["status"] == "error":
        st.warning(f"Chưa hiểu câu hỏi: {out['error']}")
        st.caption("Viết tên riêng đầy đủ của người hoặc tổ chức và một quan hệ, ví dụ "
                   "“Ai thi đấu cho Hoàng Anh Gia Lai?”.")
        return
    if out["status"] in ("not_found", "no_info"):
        st.warning(out["error"])
        return
    if out["status"] == "choose":
        st.markdown(f"“{html.escape(plan['entity'])}” khớp {len(out['candidates'])} node cùng tên gốc. Chọn "
                    "người hoặc tổ chức bạn muốn hỏi:")
        options = {c["node_id"]: c for c in out["candidates"]}
        picked = st.radio("Node xuất phát", list(options), format_func=lambda i: describe(options[i]),
                          label_visibility="collapsed")
        if st.button("Hỏi với node này", type="primary"):
            run_question(out["question"], picked)
            st.rerun()
        return

    result, start = out["result"], out["start"]
    answer_ids = [r["node_id"] for r in result["rows"]]
    parser = PARSER_LABELS.get(plan["parser"], plan["parser"])
    if result.get("attribute"):
        attribute = result["attribute"]
        st.markdown(f"**{html.escape(start['name'])}**: {html.escape(attribute['label'])} "
                    f"**{html.escape(str(attribute['value']))}**")
    elif plan["chain"]:
        st.markdown(route_html(start, plan["chain"], result["types"], len(result["rows"]), plan.get("filters"),
                               plan.get("node_filters")), unsafe_allow_html=True)
    else:
        st.markdown(f"**{html.escape(start['name'])}** không kèm quan hệ nào trong câu hỏi: hiển thị các quan hệ "
                    "trực tiếp quanh node này.")
    st.caption(f"Hiểu bằng {parser}. {plan['explanation']}")
    st.markdown(timing_html(out["timings"]), unsafe_allow_html=True)
    for note in out["notes"] + plan.get("notes", []):
        st.info(note)
    if out["homonyms"]:
        st.caption("Cùng tên gốc còn: " + "; ".join(c["name"] for c in out["homonyms"]))
        cols = st.columns(min(len(out["homonyms"]), 4))
        for col, candidate in zip(cols, out["homonyms"][:4]):
            if col.button(_short(candidate["name"]), key=f"h-{candidate['node_id']}"):
                run_question(out["question"], candidate["node_id"])
                st.rerun()

    context = result.get("context") if not result["rows"] else None
    left, right = st.columns([3, 2], gap="large")
    with left:
        if context:
            st.caption(f"Không có đường nào khớp chuỗi. Hình dưới là các quan hệ đang có quanh "
                       f"{start['name']} (không phải đáp án).")
            show_graph(context["graph"], start["node_id"], [])
        else:
            show_graph(result["graph"], start["node_id"], answer_ids)
    with right:
        st.markdown(f"#### {len(result['rows'])} kết quả" + ("+" if result.get("truncated") else ""))
        if result.get("truncated"):
            st.warning(f"Còn kết quả nữa: danh sách bị cắt ở {len(result['rows'])}. "
                       "Tăng \"Số kết quả tối đa\" ở thanh bên để xem thêm.")
        if result["rows"]:
            rows = [{"Tên": r["name"], "Loại": r["node_type"],
                     **({"Số đường": r["support"]} if "support" in r else
                        {"Quan hệ": f"{r['relation']} {'→' if r['direction'] == 'out' else '←'}"}),
                     **({"Độ tin cậy": f"{r['confidence']:.2f}"} if r.get("confidence") is not None else {}),
                     **filter_cells(r, result.get("filters"), plan["chain"]), **shown_cell(r, result.get("shown"))}
                    for r in result["rows"]]
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("Graph không có đường đi nào khớp chuỗi quan hệ này.")
            if context:
                st.markdown(f"**Quan hệ đang có quanh {html.escape(start['name'])}**"
                            + (f" ({len(context['rows'])} đầu tiên)" if context["truncated"] else ""))
                st.dataframe([{"Quan hệ": f"{r['relation']} {'→' if r['direction'] == 'out' else '←'}",
                               "Tên": r["name"], "Loại": r["node_type"]} for r in context["rows"]],
                             hide_index=True, width="stretch")

    st.markdown("#### Cypher đã chạy trên Neo4j")
    show_cypher(result["cypher"], result["params"], start)

    tabs = st.tabs(["Bằng chứng", "Câu Cypher trả lời", "Kế hoạch (JSON)", "Chạy Cypher"])
    with tabs[0]:
        show_evidence(result["graph"])
    with tabs[1]:
        if "answer_cypher" in result:
            st.caption("Cùng chuỗi quan hệ, chỉ trả node cuối (dạng dùng trong kịch bản đánh giá).")
            show_cypher(result["answer_cypher"], result.get("answer_params") or {"node_id": start["node_id"]}, start)
        else:
            st.caption("Câu hỏi không có chuỗi quan hệ.")
    with tabs[2]:
        st.json({"plan": plan, "start": start, "candidates": out["candidates"]})
    with tabs[3]:
        cypher_console(runnable_cypher(result["cypher"], result["params"], start)[0])


def _short(text, width=26):
    return text if len(text) <= width else text[:width - 1] + "…"


def cypher_console(cypher):
    st.caption("Sửa và chạy lại câu Cypher (giá trị đã điền sẵn, giống câu dán vào Neo4j Browser). "
               "Chạy trong giao dịch chỉ đọc: câu có ghi sẽ bị Neo4j từ chối.")
    text = st.text_area("Cypher", cypher, height=200, label_visibility="collapsed")
    if st.button("Chạy (chỉ đọc)"):
        try:
            records = store.read(text, {})
        except Exception as error:
            st.error(str(error))
            return
        rows = [{k: _plain(v) for k, v in r.items()} for r in records[:500]]
        st.caption(f"{len(records)} dòng")
        st.dataframe(rows, width="stretch")


def _plain(value):
    if hasattr(value, "nodes") and hasattr(value, "relationships"):
        return " → ".join(dict(n).get("name", "") for n in value.nodes)
    if hasattr(value, "element_id"):
        return dict(value).get("name") or getattr(value, "type", "") or value.element_id
    if isinstance(value, list):
        return ", ".join(str(_plain(v)) for v in value)
    return value


# ---------------------------------------------------------------------------------------------------
# Trang

st.markdown('<h1 class="title">Hỏi đồ thị quan hệ</h1>', unsafe_allow_html=True)
st.markdown('<p class="subtitle">Đặt câu hỏi về người và tổ chức trong dữ liệu. Hệ thống tìm thực thể, '
            'chọn chuỗi quan hệ theo ontology, sinh câu Cypher và chạy trên Neo4j.</p>', unsafe_allow_html=True)

if n_nodes == 0:
    st.info("Neo4j chưa có graph. Mở “Nạp dữ liệu vào Neo4j” ở thanh bên và chọn một bộ dữ liệu.")
    st.stop()

ask_tab, explore_tab, bench_tab = st.tabs(["Hỏi", "Khám phá node", "Đo latency"])

with ask_tab:
    examples = example_questions(dataset_dir, ontology_dir)
    with st.form("ask", border=False):
        cols = st.columns([6, 1])
        question = cols[0].text_input("Câu hỏi", value=st.session_state.get("question", ""),
                                      placeholder=("Ví dụ: Con trai của Quang Trung là ai?" if dataset_dir.endswith(("realb", "data"))
                                                   else "Ví dụ: Ai từng thi đấu cho Hoàng Anh Gia Lai?"),
                                      label_visibility="collapsed")
        submitted = cols[1].form_submit_button("Hỏi", type="primary", width="stretch")
    if examples:
        with st.expander(f"Câu hỏi mẫu của bộ dữ liệu ({len(examples)})", expanded="answer" not in st.session_state):
            picked = st.pills("Câu hỏi mẫu", examples, selection_mode="single", key="example",
                              label_visibility="collapsed")
        if picked and picked != st.session_state.get("last_example"):
            st.session_state["last_example"] = picked
            run_question(picked)
            st.rerun()
    bench = bench_examples(dataset_dir)
    if bench:
        with st.expander(f"Câu hỏi của bench ({len(bench)} nhóm; gen-*: sinh từ graph; fresh viết sau khi chỉnh luật; "
                         "test và dev đã bị chỉnh theo)"):
            f1, f2 = st.columns(2)
            splits = [s for s in BENCH_SPLITS if any(b["split"] == s for b in bench)]
            split_pick = f1.selectbox("Tập", splits + ["tất cả"], key="bench_split")
            kind_pick = f2.selectbox("Loại câu", ["tất cả"] + list(BENCH_KINDS), key="bench_kind",
                                     format_func=lambda k: k if k == "tất cả" else BENCH_KINDS[k])
            shown = {f"{b['id'].split('-')[0]} · {b['question']}": b["question"] for b in bench
                     if split_pick in (b["split"], "tất cả") and kind_pick in (b["kind"], "tất cả")}
            picked_bench = st.pills("Câu hỏi bench", list(shown), selection_mode="single", key="bench_pick",
                                    label_visibility="collapsed")
        if picked_bench and picked_bench != st.session_state.get("last_bench"):
            st.session_state["last_bench"] = picked_bench
            run_question(shown[picked_bench])
            st.rerun()
    if submitted and question.strip():
        run_question(question.strip())
        st.rerun()
    if "answer" in st.session_state:
        st.divider()
        show_answer(st.session_state["answer"])

with explore_tab:
    st.caption("Tìm một node theo tên (gõ thiếu dấu, thiếu chức danh vẫn được) rồi xem các quan hệ trực tiếp.")
    name = st.text_input("Tên node", placeholder="Ví dụ: Vingroup, nguyen viet quang, Lệ Quyên")
    if name.strip():
        found = resolve.candidates_all(store.name_index(), name.strip())
        if not found:
            st.warning(f"Không thấy node nào tên “{name}”.")
        else:
            options = {c["node_id"]: c for c in found}
            node_id = st.selectbox("Node", list(options), format_func=lambda i: describe(options[i]))
            result = engine.neighbourhood(store, node_id, limit, min_confidence)
            if result["hidden_edges"]:
                st.info(f"{result['hidden_edges']} quan hệ bị ẩn vì độ tin cậy dưới {min_confidence:g}; hạ ngưỡng ở thanh bên để xem.")
            left, right = st.columns([3, 2], gap="large")
            with left:
                show_graph(result["graph"], node_id, [])
            with right:
                st.markdown(f"#### {len(result['rows'])} quan hệ trực tiếp")
                if result["rows"]:
                    st.dataframe([{"Quan hệ": f"{r['relation']} {'→' if r['direction'] == 'out' else '←'}",
                                   "Node": r["name"], "Loại": r["node_type"],
                                   **({"Độ tin cậy": f"{r['confidence']:.2f}"} if r.get("confidence") is not None else {})}
                                  for r in result["rows"]],
                                 hide_index=True, width="stretch")
            st.markdown("#### Cypher đã chạy trên Neo4j")
            show_cypher(result["cypher"], result["params"], options[node_id])
            with st.expander("Bằng chứng"):
                show_evidence(result["graph"])

with bench_tab:
    st.caption("Chạy lặp các câu hỏi qua cả luồng (phân tích, tìm node, Cypher trên Neo4j) và đo thời gian từng bước. "
               "Lần chạy khởi động bị bỏ khỏi thống kê vì Neo4j còn phải lập kế hoạch cho câu Cypher mới.")
    pool = example_questions(dataset_dir, ontology_dir)
    chosen = st.multiselect("Câu hỏi", pool, default=pool, placeholder="Chọn câu hỏi mẫu")
    extra = st.text_area("Thêm câu hỏi (mỗi dòng một câu)", height=68)
    c1, c2, c3 = st.columns(3)
    repeats = c1.number_input("Số lần đo mỗi câu", 1, 100, 10)
    warmup = c2.number_input("Số lần khởi động", 0, 10, 1)
    # Bộ phân tích riêng, mặc định chỉ luật: đo bằng LLM là hàng trăm lần gọi endpoint, phải chọn rõ.
    bench_label = c3.selectbox("Bộ phân tích khi đo", list(MODES), index=len(MODES) - 1)
    bench_mode = MODES[bench_label]
    questions = chosen + [q.strip() for q in extra.splitlines() if q.strip()]
    calls = len(questions) * (int(repeats) + int(warmup))
    if bench_mode != "rules" and llm_ok:
        st.warning(f"Đo bằng LLM: khoảng {calls} lần gọi endpoint (tốn phí, câu hỏi được gửi tới nhà cung cấp).")
    if st.button("Đo", type="primary", disabled=not questions):
        bar = st.progress(0.0, text="Đang đo…")
        bench_client = llm.ChatClient.from_env() if bench_mode != "rules" else None
        st.session_state["bench"] = latency.bench(
            store, ontology, questions, bench_client, bench_mode, int(repeats), int(warmup), limit,
            progress=lambda i, n: bar.progress(i / n, text=f"{i}/{n} câu"))
        bar.empty()
    report = st.session_state.get("bench")
    if report:
        st.markdown(f"#### Theo bước: {len(report['questions'])} câu × {report['repeats']} lần, ms")
        st.dataframe([{"Bước": latency.STAGE_LABELS[k], **{c: v[c] for c in ("p50", "p95", "mean", "max")}}
                      for k, v in report["overall"].items() if v],
                     hide_index=True, width="stretch",
                     column_config={"mean": "trung bình", "max": "lớn nhất"})
        st.markdown("#### Theo câu hỏi, ms")
        rows = []
        for q in report["questions"]:
            stg = q["stages"]
            if stg["total_ms"] is None:
                continue
            rows.append({"Câu hỏi": q["question"], "Kết quả": q["status"], "Số bước": q["hops"],
                         "Tổng p50": stg["total_ms"]["p50"], "Tổng p95": stg["total_ms"]["p95"],
                         "Lần đầu": q["cold_total_ms"], "Phân tích": stg["parse_ms"]["p50"],
                         "LLM": stg["llm_ms"]["p50"], "Tìm node": stg["resolve_ms"]["p50"],
                         "Cypher": stg["cypher_ms"]["p50"], "Neo4j server": stg["neo4j_server_ms"]["p50"],
                         "Gọi DB": q["db_calls"]})
        st.dataframe(rows, hide_index=True, width="stretch")
        st.download_button("Tải kết quả (JSON)", json.dumps(report, ensure_ascii=False, indent=2),
                           file_name="latency.json", mime="application/json")
