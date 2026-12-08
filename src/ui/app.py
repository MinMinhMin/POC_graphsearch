"""Giao diện hỏi đáp trên knowledge graph (Neo4j).

  streamlit run src/ui/app.py

Câu hỏi tiếng Việt -> thực thể và chuỗi quan hệ (LLM hoặc luật) -> Cypher sinh từ template -> chạy chỉ đọc
trên Neo4j -> cách hệ thống hiểu câu hỏi, kết quả, sơ đồ quan hệ và câu bằng chứng của từng cạnh. Graph nằm trong Neo4j;
app chỉ giữ kết nối và kết quả của câu hỏi đang xem.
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
from src.graph import clean, edgefilter, engine, latency, llm, nl, query, rerank, resolve  # noqa: E402
from src.graph.cli import load_dir  # noqa: E402
from src.graph.store import Neo4jStore  # noqa: E402
from src.ui import data as views, workspace  # noqa: E402

CLEANED = "clean"  # làm sạch data/ rồi nạp, như load_real_data.py --clean --reset
CLEANED_DIR = ROOT / "out/clean/data"
DATASETS = {
    "Dữ liệu thật đã làm sạch: chỉ node có quan hệ, bỏ Other (nên dùng)": (CLEANED, "ontology"),
    "Dữ liệu thật thô theo contract (data/)": ("data", "ontology"),
    "Bộ realb (bản chuyển đổi cũ của data thật)": ("eval/graph/realb", "eval/graph/realb"),
    "Bộ mockb (mock, để hồi quy): 705 node dựng từ branch_B, cạnh do luật trích": ("eval/graph/mockb", "eval/graph/mockb"),
    "Bộ silver: 123 bản ghi branch_B, nhãn do Claude gán": ("eval/graph/silver", "eval/graph/silver"),
    "Fixtures: ví dụ POC, 12 node": ("fixtures", "fixtures"),
    "Fixtures, lô cập nhật (nạp sau fixtures)": ("fixtures/update", "fixtures"),
    "Output pipeline (out/)": ("out", "ontology"),
}
# Câu mẫu cho dữ liệu thật: chỉ tên tổ chức và địa điểm, không ghi tên người vào mã nguồn.
REAL_EXAMPLES = ["Ai là chủ tịch tập đoàn Vingroup?", "Ai là phó chủ tịch Vingroup?", "Ai làm việc tại Vingroup?",
                 "Ai sinh ra ở Hà Nội?", "Ai là chủ sở hữu Vingroup?"]
# Ba chế độ cho người dùng: (mode của nl.parse, có đưa LLM vào không, giải thích). Chuỗi bên trong của "rank": luật và xếp
# hạng đường đi -> reranker nếu cấu hình -> LLM chọn ứng viên -> LLM đầy đủ; mọi nhánh qua ranker._finalize_plan.
MODES = {
    "Cân bằng": ("rank", True, "Luật và xếp hạng tự quyết khi chắc, chưa chắc mới hỏi LLM."),
    "Không dùng LLM": ("rank", False, "Chỉ luật và xếp hạng. Chưa chắc thì không đoán."),
    "Chỉ LLM": ("llm", True, "LLM lập kế hoạch cho mọi câu, dùng để so sánh."),
}
# Các mode còn lại của nl.parse chỉ để đo và tìm lỗi (màn "Đo thời gian"), không đưa vào luồng hỏi.
DEBUG_MODES = {
    "Debug: chỉ luật (rules)": ("rules", False),
}
PARSER_LABELS = {
    "llm": "LLM",
    "rules": "bộ luật",
    "ranker": "xếp hạng tầng 1 (ranker)",
    "ranker_rerank": "xếp hạng + reranker tầng 1.5",
    "ranker_e": "xếp hạng + hướng E (LLM chọn)",
    "ranker_knn": "câu ví dụ gần nhất (kNN)",
}
TYPE_NAMES = {"Person": "Người", "Organization": "Tổ chức", "Location": "Địa điểm", "Company": "Công ty"}
SCREENS = ["Hỏi", "Khám phá node", "Đo thời gian"]

st.set_page_config(page_title="Hỏi đồ thị quan hệ", page_icon=":material/hub:", layout="wide")

CSS = """
/* Cypher phải đọc đúng từng ký tự: tắt ligature (<- và <> không thành mũi tên, hình thoi) */
.stApp code, .stApp pre, .stApp pre * { font-variant-ligatures: none; font-feature-settings: "liga" 0, "calt" 0; }
.stMainBlockContainer { padding-top: 2.2rem; max-width: 1500px; }
.stApp ::selection { background: #FFE27A; color: #1E2B3A; }

.masthead { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem 1.4rem; margin-bottom: .2rem; }
.masthead h1 { font-size: 1.55rem; font-weight: 700; letter-spacing: -.015em; margin: 0; padding: 0; }
.masthead p { margin: 0; color: #4E5C68; font-size: .86rem; font-variant-numeric: tabular-nums; }

/* Dòng đọc câu hỏi: node xuất phát, từng bước quan hệ (mũi tên theo chiều cạnh thật), rồi kết quả */
.reading { display: flex; flex-wrap: wrap; align-items: stretch; row-gap: .6rem; margin: .5rem 0 .35rem; }
.reading .end { display: flex; flex-direction: column; justify-content: center; background: #FFF; border: 1px solid #D8DFE4;
                border-radius: .55rem; padding: .4rem .85rem; max-width: 22rem; }
.reading .end b { font-size: 1rem; line-height: 1.3; }
.reading .end small { color: #4E5C68; font-size: .78rem; }
.reading .end.none { border-style: dashed; border-color: #B9A064; }
.reading .step { display: flex; flex-direction: column; align-items: center; justify-content: center; min-width: 11rem;
                 padding: 0 .3rem; font-size: .84rem; text-align: center; }
.reading .arrow { position: relative; align-self: stretch; height: 2px; background: #1F7A6B; margin: .25rem .15rem; }
.reading .arrow::after { content: ""; position: absolute; right: -1px; top: -4px; border: 5px solid transparent;
                         border-left: 8px solid #1F7A6B; border-right: 0; }
.reading .step.back .arrow::after { right: auto; left: -1px; border-left: 0; border-right: 8px solid #1F7A6B; }
.reading .step code { font-size: .72rem; color: #4E5C68; background: transparent; padding: 0; }
.reading .step mark { background: #FFE27A; color: #1E2B3A; border-radius: .2rem; padding: 0 .3rem; margin-top: .15rem; }
.how { color: #4E5C68; font-size: .84rem; margin: 0 0 .75rem; max-width: 100ch; }

/* Ai đã hiểu câu hỏi: các bước theo đúng thứ tự chạy, bước chốt kế hoạch tô đặc */
.route { margin: .35rem 0 .6rem; }
.route .lead { font-size: .95rem; margin: 0 0 .4rem; }
.route .lead span { color: #4E5C68; font-size: .84rem; }
.route ol { display: flex; flex-wrap: wrap; gap: .4rem 0; list-style: none; margin: 0; padding: 0; counter-reset: step; }
.route li { position: relative; display: flex; flex-direction: column; min-width: 9rem; max-width: 12.6rem;
            padding: .35rem .75rem .4rem 2.05rem; margin: 0 .9rem 0 0; border: 1px solid #D8DFE4; border-radius: .5rem;
            background: #FFF; font-size: .86rem; line-height: 1.3; counter-increment: step; }
.route li::before { content: counter(step); position: absolute; left: .6rem; top: .42rem; width: 1.05rem; height: 1.05rem;
                    border-radius: 50%; font-size: .7rem; font-weight: 700; text-align: center; line-height: 1.05rem;
                    background: #E7ECEF; color: #4E5C68; }
.route li + li::after { content: ""; position: absolute; left: -.95rem; top: 50%; width: .85rem; height: 1px; background: #B7C3CB; }
.route li small { color: #4E5C68; font-size: .76rem; }
.route li.won { background: #1F7A6B; border-color: #1F7A6B; color: #FFF; font-weight: 600; }
.route li.won::before { background: #FFF; color: #1F7A6B; }
.route li.won small { color: #DCEFEA; font-weight: 400; }
.route li.idle, .route li.off { border-style: dashed; color: #6B7882; }
.route li.off { background: #F4F7F8; }

/* Câu hỏi với từ khóa bộ luật nhận ra; màu trùng màu của dòng đọc bên dưới (quan hệ xanh lục, chức vụ vàng) */
.asked { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem 1.2rem; margin: 0 0 .5rem; }
.asked q { quotes: none; font-size: 1.12rem; line-height: 1.7; }
.asked b { font-weight: 700; border-radius: .25rem; padding: .05rem .22rem; }
.asked .keys { display: flex; flex-wrap: wrap; gap: .2rem .9rem; font-size: .78rem; color: #4E5C68; }
.asked .keys i { display: inline-block; width: .7rem; height: .7rem; border-radius: .15rem; margin-right: .3rem;
                 vertical-align: -.05rem; }
.k-entity { background: #E3EAF8; color: #1F468F; }
.k-relation { background: #DDF0EB; color: #155E52; }
.k-filter { background: #FFE27A; color: #1E2B3A; }
.k-attribute { background: #F8E6D3; color: #7A3F0E; }
.k-overview { background: #ECE6F4; color: #553A7D; }
.asked .keys i.k-entity { background: #7E9BD6; } .asked .keys i.k-relation { background: #5FAE9F; }
.asked .keys i.k-filter { background: #E7C33A; } .asked .keys i.k-attribute { background: #D9955A; }
.asked .keys i.k-overview { background: #9C86C2; }

.notice { background: #FFF; border: 1px solid #D8DFE4; border-radius: .55rem; padding: .6rem .85rem; margin: 0 0 .7rem;
          font-size: .9rem; max-width: 110ch; }
.notice p { margin: 0; }
.notice p + p { margin-top: .35rem; }
.notice.empty { background: #FFF8E1; border-color: #E5C77A; }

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


def is_real(dataset_dir):
    return Path(dataset_dir or "").name == "data"


def example_questions(dataset_dir, ontology_dir):
    if is_real(dataset_dir):
        return REAL_EXAMPLES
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


def forget_screen():
    for key in ("answer", "explore_node", "trail"):
        st.session_state.pop(key, None)


def load_dataset(source, ontology_dir, reset):
    """Nạp một bộ vào Neo4j; trả (graph, cạnh bị loại, thư mục đã đọc)."""
    if source == CLEANED:
        clean.run(ROOT / "data", CLEANED_DIR)
        graph, rejected, _ = load_dir(store, CLEANED_DIR, ROOT / ontology_dir, reset=True,
                                      records=CLEANED_DIR / "branch_B.jsonl", connected_only=True, ledger=False)
        return graph, rejected, str(CLEANED_DIR)
    graph, rejected, _ = load_dir(store, ROOT / source, ROOT / ontology_dir, reset)
    return graph, rejected, source


llm.load_env()  # .env: NEO4J_* và CLOUD_*; đọc trước khi kết nối
store, store_error = connect()
llm_ok, llm_missing = llm.config_status()

# ---------------------------------------------------------------------------------------------------
# Thanh bên

with st.sidebar:
    st.subheader("Hiểu câu hỏi")
    mode_label = st.radio("Chế độ", list(MODES), index=0 if llm_ok else 1, captions=[m[2] for m in MODES.values()],
                          label_visibility="collapsed")
    mode, use_llm, _ = MODES[mode_label]
    if llm_ok:
        st.caption(f"LLM: `{os.environ['CLOUD_MODEL']}` qua CLOUD_BASE_URL.")
    else:
        st.caption("LLM chưa cấu hình (thiếu " + ", ".join(llm_missing) + " trong .env): chỉ “Không dùng LLM” chạy đầy đủ.")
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

    st.subheader("Neo4j")
    if store is None:
        st.error(f"Không kết nối được Neo4j: {store_error}\n\n"
                 "Kiểm tra NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD và database đã chạy (`./run.sh neo4j`).")
        st.stop()
    meta = store.get_meta()
    stats = store.stats()
    n_nodes = sum(r["count"] for r in stats["nodes"])
    n_rels = sum(r["count"] for r in stats["relationships"])
    st.caption(store.uri)

    with st.expander("Nạp dữ liệu vào Neo4j", expanded=n_nodes == 0):
        choice = st.selectbox("Bộ dữ liệu", list(DATASETS))
        source, onto_dir = DATASETS[choice]
        if source == CLEANED:
            reset = True
            st.caption("Làm sạch `data/` ra `out/clean/data/` rồi nạp. Luôn xóa graph hiện có; file gốc không đổi.")
        else:
            reset = st.checkbox("Xóa graph hiện có trước khi nạp", value=True)
        if st.button("Xóa và nạp vào Neo4j" if reset else "Nạp tiếp vào Neo4j", type="primary", width="stretch"):
            graph = None
            with st.spinner("Đang nạp, khoảng nửa phút…"):
                try:
                    graph, rejected, loaded_from = load_dataset(source, onto_dir, reset)
                except Exception as error:
                    st.error(f"Nạp lỗi: {error}")
                else:
                    if graph is None:
                        st.error(f"{source} không có file nào để nạp.")
            if graph is not None:
                store.set_meta({"dataset": loaded_from, "ontology_dir": onto_dir})
                forget_screen()
                st.success(f"Đã nạp {len(graph['nodes'])} node, {len(graph['relationships'])} quan hệ; "
                           f"loại {len(rejected)} cạnh.")
                st.rerun()

ontology_dir = (meta or {}).get("ontology_dir") or "ontology"
dataset_dir = (meta or {}).get("dataset") or ""
try:
    ontology = get_ontology(ontology_dir)
except Exception as error:
    st.error(f"Không đọc được ontology ở {ontology_dir}: {error}")
    st.stop()
client = llm.ChatClient.from_env() if use_llm else None


def short_path(path):
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return path


# ---------------------------------------------------------------------------------------------------
# Các khối hiển thị

def esc(value):
    return html.escape(str(value))


def type_name(node_type):
    return TYPE_NAMES.get(node_type, node_type)


def count_text(number):
    return f"{number:,}".replace(",", ".")


def filter_chip(f, step):
    return f'{edgefilter.label(f["attribute"], step.lstrip("^"))}: {f["value"]}'


def node_filter_chip(f):
    return f'{query.NODE_FILTER_ATTRIBUTES[f["attribute"]]}: {f["value"]}'


def reading_html(start, chain, types, n_results, filters=None, node_filters=None):
    """Một dòng nói hệ thống hiểu câu hỏi thế nào. Mũi tên chỉ theo chiều cạnh thật trong graph."""
    parts = [f'<div class="reading"><div class="end"><b>{esc(start["name"])}</b>'
             f'<small>{esc(type_name(start["node_type"]))}, node xuất phát</small></div>']
    for i, step in enumerate(chain):
        marks = [filter_chip(f, step) for f in filters or [] if f["step"] == i]
        marks += [node_filter_chip(f) for f in node_filters or [] if f["step"] == i]
        parts.append(f'<div class="step{" back" if step.startswith("^") else ""}"><span>{esc(nl.step_label(step))}</span>'
                     f'<span class="arrow"></span><code>{esc(step)}</code>'
                     + "".join(f"<mark>{esc(m)}</mark>" for m in marks) + "</div>")
        kinds = ", ".join(type_name(t) for t in types[i + 1])
        if i == len(chain) - 1:
            parts.append(f'<div class="end{"" if n_results else " none"}"><b>{n_results} kết quả</b><small>{esc(kinds)}</small></div>')
        else:
            parts.append(f'<div class="end"><b>{esc(kinds)}</b><small>bước trung gian</small></div>')
    parts.append("</div>")
    return "".join(parts)


def notice(lines, kind=""):
    if lines:
        st.markdown(f'<div class="notice {kind}">' + "".join(f"<p>{esc(line)}</p>" for line in lines) + "</div>",
                    unsafe_allow_html=True)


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
    with st.popover("Dạng có tham số (cách ứng dụng gửi cho driver)"):
        st.code(cypher, language="cypher", wrap_lines=True)
        st.code(json.dumps(params, ensure_ascii=False, indent=2), language="json", wrap_lines=True)


def run_question(question, node_id=None):
    with st.spinner("Đang phân tích và truy vấn Neo4j…"):
        st.session_state["answer"] = engine.answer(question, store, ontology, client, mode, node_id, limit,
                                                   min_confidence=min_confidence)
    st.session_state["answer"]["ui_mode"] = {"label": mode_label, "mode": mode, "llm": use_llm}
    st.session_state["question"] = question
    st.session_state["answer_number"] = st.session_state.get("answer_number", 0) + 1


def open_node(node_id):
    """Chuyển sang màn khám phá tại một node (gọi từ khung sơ đồ, trước lần chạy lại)."""
    trail = st.session_state.setdefault("trail", [])
    previous = st.session_state.get("explore_node")
    if previous and previous != node_id:
        trail.append(previous)
    st.session_state["explore_node"] = node_id
    st.session_state["screen"] = SCREENS[1]


def node_card(node_id):
    found = store.read("MATCH (n:Entity {node_id: $node_id}) RETURN n.node_id AS node_id, n.name AS name, "
                       "n.node_type AS node_type, n.aliases AS aliases", {"node_id": node_id})
    return dict(found[0]) if found else None


def star(start, asked=(), first_types=(), last_relations=()):
    """(view quan hệ quanh node, còn bị cắt không, dòng thô)."""
    records, truncated = views.star_records(store, start["node_id"], min_confidence)
    view = views.star_view(start, records, asked, first_types=first_types, last_relations=last_relations)
    return view, truncated, records


def describe(candidate):
    near = "; ".join(f"{nl.step_label(n['relation'] if n['direction'] == 'out' else '^' + n['relation'])} {n['name']}"
                     for n in candidate.get("neighbours") or [])
    head = f"{type_name(candidate['node_type'])}, {candidate['n_relations']} quan hệ"
    about = candidate.get("about")
    return "  \n".join(p for p in (f"{head}: {about}" if about else head, near) if p)


TIMING_PARTS = (("parse_ms", "Phân tích câu hỏi", "#2B56B0"), ("resolve_ms", "Tìm node", "#D99A1E"),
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


def chain_text(chain, filters=None):
    text = " rồi ".join(nl.step_label(step) for step in chain)
    if filters:
        text += " (" + ", ".join(filter_chip(f, chain[f["step"]]) for f in filters) + ")"
    return text


def pick_reading(out):
    """Cho người dùng đổi sang cách hiểu khác mà bộ phân tích đã liệt kê. Trả (chuỗi, lọc, lọc node, result) đang xem."""
    plan, result = out["plan"], out["result"]
    current = (plan["chain"], plan.get("filters") or [], plan.get("node_filters") or [])
    others = []
    for other in plan.get("alternatives") or []:
        chain, filters, node_filters = ((other["chain"], other.get("filters") or [], other.get("node_filters") or [])
                                        if isinstance(other, dict) else (other, [], []))
        if chain != current[0] and nl.check_chain(chain, ontology, {out["start"]["node_type"]}) is None:
            others.append((chain, filters, node_filters))
    if not others:
        return (*current, result)
    options = [current, *others]
    labels = [("Đang hiểu: " if i == 0 else "Hoặc: ") + chain_text(o[0], o[1]) for i, o in enumerate(options)]
    picked = st.segmented_control("Cách hiểu", range(len(options)), format_func=labels.__getitem__, default=0,
                                  key=f"reading-{st.session_state.get('answer_number', 0)}",
                                  label_visibility="collapsed")
    if not picked:
        return (*current, result)
    chain, filters, node_filters = options[picked]
    other = engine.run_chain(store, chain, out["start"]["node_id"], ontology, limit, filters=filters,
                             node_filters=node_filters, min_confidence=min_confidence)
    return chain, filters, node_filters, other


def route_html(out):
    """Dòng "ai đã hiểu câu hỏi": bước nào của chế độ đang chọn đã chốt kế hoạch, kèm số lượt gọi LLM."""
    plan, ui = out["plan"], out.get("ui_mode") or {"label": mode_label, "mode": mode, "llm": use_llm}
    shown = views.route_steps(plan.get("route"), ui["mode"], ui["llm"])
    calls = out["timings"].get("llm_calls", 0)
    llm_text = "không gọi LLM" if not calls else f"{calls} lượt gọi LLM"
    steps = "".join(f'<li class="{s["state"]}">{esc(s["name"])}<small>{esc(s["note"])}</small></li>' for s in shown["steps"])
    return (f'<div class="route"><p class="lead"><b>{esc(shown["title"])}</b> <span>chế độ {esc(ui["label"])}, {llm_text}, '
            f'{out["timings"]["total_ms"]:.0f} ms</span></p><ol aria-label="Các bước hiểu câu hỏi">{steps}</ol></div>')


def asked_html(out):
    """Câu hỏi với từ khóa bộ luật đã nhận ra, chỉ khi cách đọc cuối là của luật. Rỗng nếu không."""
    plan = out["plan"]
    if not (plan.get("route") or {}).get("rule_used") or not plan.get("spans"):
        return ""
    parts = views.marked_question(out["question"], plan["spans"])
    kinds = list(dict.fromkeys(kind for _, kind in parts if kind))
    if not kinds:
        return ""
    text = "".join(f'<b class="k-{kind}">{esc(chunk)}</b>' if kind else esc(chunk) for chunk, kind in parts)
    keys = "".join(f'<span><i class="k-{kind}"></i>{esc(views.SPAN_KINDS.get(kind, kind))}</span>' for kind in kinds)
    return (f'<div class="asked"><q>{text}</q><span class="keys" aria-label="Chú thích màu: từ khóa bộ luật nhận ra">'
            f'{keys}</span></div>')


def show_answer(out):
    plan = out["plan"]
    for error in out["parse_errors"]:
        st.caption(f"Bộ luật chưa nhận ra câu hỏi, đã chuyển sang LLM. {error}")
    if out["status"] == "error":
        notice([f"Chưa hiểu câu hỏi: {out['error']}",
                "Viết tên riêng đầy đủ và một quan hệ, ví dụ “Ai làm việc tại Vingroup?”."], "empty")
        return
    if plan:  # kể cả khi còn phải chọn node hay không có thông tin: vẫn nói ai đã hiểu câu hỏi
        st.markdown(route_html(out) + asked_html(out), unsafe_allow_html=True)
    if out["status"] in ("not_found", "no_info"):
        notice([out["error"]], "empty")
        return
    if out["status"] == "choose":
        show_choices(out)
        return

    result, start = out["result"], out["start"]
    parser = PARSER_LABELS.get(plan["parser"], plan["parser"])
    # xếp hạng tự quyết: dòng "ai đã hiểu câu hỏi" ở trên đã ghi biên, không nhắc lại
    how = "" if plan["parser"] in ("ranker", "ranker_rerank") else plan["explanation"]
    if result.get("attribute"):
        attribute = result["attribute"]
        st.markdown(f'<div class="reading"><div class="end"><b>{esc(start["name"])}</b><small>{esc(attribute["label"])}</small>'
                    f'</div><div class="step"><span class="arrow"></span></div><div class="end"><b>{esc(attribute["value"])}</b>'
                    f'</div></div><div class="how">{esc(how)}</div>', unsafe_allow_html=True)
        notice(out["notes"] + plan.get("notes", []))
        show_homonyms(out)
        view, _, _ = star(start)
        workspace.show(view, "ws-answer", open_node)
    elif plan["chain"]:
        header = st.container()
        chain, filters, node_filters, result = pick_reading(out)
        chosen_other = chain != plan["chain"]
        if chosen_other:
            how = f"Cách hiểu bạn chọn thay cho cách của {parser}: {' rồi '.join(chain)}."
        with header:
            st.markdown(reading_html(start, chain, result["types"], len(result["rows"]), filters, node_filters)
                        + f'<div class="how">{esc(how)}</div>', unsafe_allow_html=True)
        notice([] if chosen_other else out["notes"] + plan.get("notes", []))
        show_homonyms(out)
        inferred = result.get("inferred")
        if result["rows"]:
            if result.get("truncated"):
                notice([f"Còn kết quả nữa: danh sách bị cắt ở {len(result['rows'])}. "
                        "Tăng “Số kết quả tối đa” ở thanh bên để xem thêm."], "empty")
            workspace.show(views.path_view(result, start, chain, ontology, filters), "ws-answer", open_node)
        elif not inferred:
            show_nearby(start, plan["chain"], result["types"], filters)
        if inferred:
            show_inferred(inferred, start)
    else:
        st.markdown(f'<div class="how">Câu hỏi không nêu quan hệ nào: hiện các quan hệ trực tiếp quanh '
                    f'<b>{esc(start["name"])}</b>. {esc(how)}</div>', unsafe_allow_html=True)
        notice(out["notes"] + plan.get("notes", []))
        show_homonyms(out)
        view, truncated, _ = star(start)
        workspace.show(view, "ws-answer", open_node)

    with st.expander("Cypher, kế hoạch và thời gian"):
        tabs = st.tabs(["Cypher đã chạy", "Chỉ trả node cuối", "Kế hoạch (JSON)", "Sửa và chạy Cypher", "Thời gian"])
        with tabs[0]:
            if result.get("cypher"):
                show_cypher(result["cypher"], result["params"], start)
            else:
                st.caption("Câu này đọc thuộc tính của node, không chạy truy vấn quan hệ.")
        with tabs[1]:
            if "answer_cypher" in result:
                st.caption("Cùng chuỗi quan hệ, chỉ trả node cuối (dạng dùng trong kịch bản đánh giá).")
                show_cypher(result["answer_cypher"], result.get("answer_params") or {"node_id": start["node_id"]}, start)
            else:
                st.caption("Câu hỏi không có chuỗi quan hệ.")
        with tabs[2]:
            st.json({"plan": plan, "start": start, "candidates": out["candidates"]})
        with tabs[3]:
            cypher_console(runnable_cypher(result.get("cypher"), result.get("params"), start)[0])
        with tabs[4]:
            st.markdown(timing_html(out["timings"]), unsafe_allow_html=True)


def show_inferred(inferred, start):
    """Cấp trên / cấp dưới SUY qua chức vụ ở cùng tổ chức (engine.infer_hierarchy): hiện tách khỏi kết quả theo cạnh."""
    st.markdown("**Suy ra qua tổ chức**")
    notice([inferred["rule"]] + (["Danh sách bị cắt; tăng “Số kết quả tối đa” để xem thêm."] if inferred.get("truncated")
                                 else []), "empty")
    workspace.show(views.inferred_view(inferred, start), "ws-inferred", open_node)


def show_nearby(start, chain, types, filters):
    """Không có đáp án: cho đọc các quan hệ quanh node xuất phát. Có lọc chức vụ thì điền sẵn chữ đó vào ô lọc.

    Nhóm có node đúng loại câu hỏi cần ("Ai" -> người) đứng trước; quan hệ bộ phân tích đã chọn (chain) đứng sau các quan hệ
    khác, vì người đọc đang tìm chỗ thông tin còn nằm ngoài nó."""
    asked = views.filter_words(filters)
    view, truncated, records = star(start, asked, types[-1], {step.lstrip("^") for step in chain} if len(chain) == 1 else ())
    word = next((w for w in asked if views.mentions(records, w)), "")
    view["query"] = word
    if not records:
        notice([f"Không có đáp án, và {start['name']} không có quan hệ nào đạt ngưỡng độ tin cậy đang đặt."], "empty")
        return
    if word:
        lead = (f"Không có đáp án. Có {views.mentions(records, word)} quan hệ quanh {start['name']} mà câu bằng chứng nhắc "
                f"“{word}” nhưng không khớp chuỗi hoặc cạnh không ghi như vậy.")
        tail = "Đây là văn bản để bạn đọc, chưa phải đáp án. Xóa ô lọc để xem mọi quan hệ."
    else:
        lead = f"Không có đáp án. Dưới đây là các quan hệ đang có quanh {start['name']}."
        tail = "Chúng không phải đáp án cho câu hỏi."
    notice([lead, tail] + (["Danh sách quan hệ bị cắt vì node có quá nhiều."] if truncated else []), "empty")
    workspace.show(view, "ws-answer", open_node)


def show_choices(out):
    plan = out["plan"]
    options = {c["node_id"]: c for c in out["candidates"]}
    notice([f"“{plan['entity']}” khớp {len(options)} node cùng tên. Chọn node bạn muốn hỏi."] + out["notes"], "empty")
    picked = st.radio("Node xuất phát", list(options), format_func=lambda i: options[i]["name"],
                      captions=[describe(c) for c in options.values()], label_visibility="collapsed")
    if st.button("Hỏi với node này", type="primary"):
        run_question(out["question"], picked)
        st.rerun()


def show_homonyms(out):
    if not out["homonyms"]:
        return
    st.caption("Còn node cùng tên gốc, bấm để hỏi lại với node đó:")
    columns = st.columns(4)
    for column, candidate in zip(columns, out["homonyms"][:4]):
        if column.button(candidate["name"], key=f"h-{candidate['node_id']}", help=describe(candidate), width="stretch"):
            run_question(out["question"], candidate["node_id"])
            st.rerun()


def cypher_console(cypher):
    st.caption("Chạy trong giao dịch chỉ đọc: câu có ghi sẽ bị Neo4j từ chối.")
    text = st.text_area("Cypher", cypher, height=200, label_visibility="collapsed",
                        key=f"console-{st.session_state.get('answer_number', 0)}")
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
# Các màn

def ask_screen():
    with st.form("ask", border=False):
        cols = st.columns([8, 1])
        question = cols[0].text_input(
            "Câu hỏi", value=st.session_state.get("question", ""), label_visibility="collapsed",
            placeholder="Ví dụ: Ai là phó chủ tịch Vingroup?" if is_real(dataset_dir)
            else "Ví dụ: Ai từng thi đấu cho Hoàng Anh Gia Lai?")
        submitted = cols[1].form_submit_button("Hỏi", type="primary", width="stretch")
    examples = example_questions(dataset_dir, ontology_dir)
    if examples:
        picked = st.pills("Câu hỏi mẫu", examples, selection_mode="single", key="example", label_visibility="collapsed")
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
            shown = {f"{b['id'].split('-')[0]}: {b['question']}": b["question"] for b in bench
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
        show_answer(st.session_state["answer"])
    else:
        st.caption("Gõ một câu hỏi hoặc bấm một câu mẫu. Mỗi quan hệ trong câu trả lời đều mở được câu văn làm bằng chứng.")


def explore_screen():
    name = st.text_input("Tên người, tổ chức hoặc địa điểm (gõ thiếu dấu vẫn được)",
                         placeholder="Ví dụ: Vingroup, ha noi", key="explore_name")
    found = resolve.candidates_all(store.name_index(), name.strip()) if name.strip() else []
    if name.strip() and name != st.session_state.get("explore_searched"):
        st.session_state["explore_searched"] = name
        if found:
            st.session_state["explore_node"], st.session_state["trail"] = found[0]["node_id"], []
    if name.strip() and not found:
        notice([f"Không thấy node nào tên “{name.strip()}”. Thử gõ ít chữ hơn."], "empty")
    if len(found) > 1:
        options = {c["node_id"]: c for c in found}

        def choose():
            st.session_state["explore_node"], st.session_state["trail"] = st.session_state["explore_pick"], []

        shown = st.session_state.get("explore_node")
        st.selectbox(f"{len(found)} node khớp tên này", list(options), key="explore_pick", on_change=choose,
                     index=list(options).index(shown) if shown in options else None,
                     format_func=lambda i: f"{options[i]['name']}: {' '.join(describe(options[i]).split())}")

    node_id = st.session_state.get("explore_node")
    start = node_card(node_id) if node_id else None
    if start is None:
        st.caption("Chọn một node để xem mọi quan hệ trực tiếp của nó, chia theo chiều đi vào và đi ra.")
        return
    trail = st.session_state.get("trail") or []
    if trail and (previous := node_card(trail[-1])):
        def back():
            st.session_state["explore_node"] = st.session_state["trail"].pop()

        st.button(f"Quay lại {previous['name']}", icon=":material/arrow_back:", on_click=back)
    view, truncated, records = star(start)
    st.markdown(f'<div class="reading"><div class="end"><b>{esc(start["name"])}</b>'
                f'<small>{esc(type_name(start["node_type"]))}, {len(records)} quan hệ trực tiếp</small></div></div>',
                unsafe_allow_html=True)
    hidden = store.read(engine.NEIGHBOURHOOD_HIDDEN_CYPHER,
                        {"node_id": node_id, "min_confidence": float(min_confidence)})[0]["hidden"] if min_confidence else 0
    lines = []
    if hidden:
        lines.append(f"{hidden} quan hệ bị ẩn vì độ tin cậy dưới {min_confidence:g}; hạ ngưỡng ở thanh bên để xem.")
    if truncated:
        lines.append(f"Chỉ hiện {len(records)} quan hệ đầu.")
    notice(lines)
    if records:
        workspace.show(view, "ws-explore", open_node)
        with st.expander("Cypher đã chạy trên Neo4j"):
            show_cypher(views.STAR_CYPHER, {"node_id": node_id, "min_confidence": float(min_confidence),
                                            "limit": views.STAR_LIMIT}, start)
    else:
        st.caption("Node này không có quan hệ nào đạt ngưỡng đang đặt.")


def timing_screen():
    st.caption("Chạy lặp các câu hỏi qua cả luồng (phân tích, tìm node, Cypher trên Neo4j) và đo thời gian từng bước. "
               "Lần chạy khởi động bị bỏ khỏi thống kê vì Neo4j còn phải lập kế hoạch cho câu Cypher mới.")
    pool = example_questions(dataset_dir, ontology_dir)
    chosen = st.multiselect("Câu hỏi", pool, default=pool, placeholder="Chọn câu hỏi mẫu")
    extra = st.text_area("Thêm câu hỏi (mỗi dòng một câu)", height=68)
    c1, c2, c3 = st.columns(3)
    repeats = c1.number_input("Số lần đo mỗi câu", 1, 100, 10)
    warmup = c2.number_input("Số lần khởi động", 0, 10, 1)
    # Chế độ riêng, mặc định không dùng LLM: đo bằng LLM là hàng trăm lần gọi endpoint, phải chọn rõ.
    choices = {**{label: m[:2] for label, m in MODES.items()}, **DEBUG_MODES}
    bench_label = c3.selectbox("Chế độ khi đo", list(choices), index=list(choices).index("Không dùng LLM"))
    bench_mode, bench_llm = choices[bench_label]
    questions = chosen + [q.strip() for q in extra.splitlines() if q.strip()]
    calls = len(questions) * (int(repeats) + int(warmup))
    if bench_llm and llm_ok:
        st.warning(f"Đo bằng LLM: khoảng {calls} lần gọi endpoint (tốn phí, câu hỏi được gửi tới nhà cung cấp).")
    if st.button("Đo", type="primary", disabled=not questions):
        bar = st.progress(0.0, text="Đang đo…")
        bench_client = llm.ChatClient.from_env() if bench_llm else None
        st.session_state["bench"] = latency.bench(
            store, ontology, questions, bench_client, bench_mode, int(repeats), int(warmup), limit,
            progress=lambda i, n: bar.progress(i / n, text=f"{i}/{n} câu"))
        bar.empty()
    report = st.session_state.get("bench")
    if not report:
        return
    st.markdown(f"#### Theo bước: {len(report['questions'])} câu × {report['repeats']} lần, ms")
    st.dataframe([{"Bước": latency.STAGE_LABELS[k], **{c: v[c] for c in ("p50", "p95", "mean", "max")}}
                  for k, v in report["overall"].items() if v],
                 hide_index=True, width="stretch", column_config={"mean": "trung bình", "max": "lớn nhất"})
    st.markdown("#### Theo câu hỏi, ms")
    rows = []
    for q in report["questions"]:
        stages = q["stages"]
        if stages["total_ms"] is None:
            continue
        rows.append({"Câu hỏi": q["question"], "Kết quả": q["status"], "Số bước": q["hops"],
                     "Tổng p50": stages["total_ms"]["p50"], "Tổng p95": stages["total_ms"]["p95"],
                     "Lần đầu": q["cold_total_ms"], "Phân tích": stages["parse_ms"]["p50"],
                     "LLM": stages["llm_ms"]["p50"], "Tìm node": stages["resolve_ms"]["p50"],
                     "Cypher": stages["cypher_ms"]["p50"], "Neo4j server": stages["neo4j_server_ms"]["p50"],
                     "Gọi DB": q["db_calls"]})
    st.dataframe(rows, hide_index=True, width="stretch")
    st.download_button("Tải kết quả (JSON)", json.dumps(report, ensure_ascii=False, indent=2),
                       file_name="latency.json", mime="application/json")


# ---------------------------------------------------------------------------------------------------
# Trang

loaded = f" từ {short_path(dataset_dir)}" if dataset_dir else ""
st.markdown(f'<div class="masthead"><h1>Hỏi đồ thị quan hệ</h1><p>{count_text(n_nodes)} node, {count_text(n_rels)} quan hệ'
            f'{esc(loaded)}</p></div>', unsafe_allow_html=True)

if n_nodes == 0:
    st.info("Neo4j chưa có graph. Mở “Nạp dữ liệu vào Neo4j” ở thanh bên và chọn một bộ dữ liệu.")
    st.stop()

st.session_state.setdefault("screen", SCREENS[0])
screen = st.segmented_control("Màn hình", SCREENS, key="screen", label_visibility="collapsed") or SCREENS[0]
render = {SCREENS[0]: ask_screen, SCREENS[1]: explore_screen, SCREENS[2]: timing_screen}[screen]
render()
