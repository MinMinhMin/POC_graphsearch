"""Chạy build trên toàn bộ data (tiến trình riêng) và xem kết quả trong out/."""
import json
import subprocess
import sys
from collections import Counter, deque

import streamlit as st

from contract.check import check_directory
from src.entity import explore, llm
from src.entity.ui import common

LOG_LINES = 30
ROWS_SHOWN = 500


def _build(paths, options):
    command = [sys.executable, "-m", "src.entity", "build", *paths.options(), "--llm", options.llm,
               "--llm-max-calls", str(options.max_calls)]
    command += ["--device", options.device] if options.use_model else ["--no-model"]
    common.release_gpu()
    log, lines = st.empty(), deque(maxlen=LOG_LINES)
    with st.spinner("Đang chạy build…"):
        process = subprocess.Popen(command, cwd=explore.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace")
        for line in process.stdout:
            lines.append(line.rstrip())
            log.code("\n".join(lines))
        code = process.wait()
    if code:
        st.error(f"build thất bại (mã {code}); xem log phía trên")
    else:
        st.success("build xong")


def _review(paths):
    st.subheader("Hàng chờ xét")
    rows = common.output_rows(paths.out / "entity" / "review.jsonl")
    if not rows:
        st.caption("Không có mục nào.")
        return
    counts = Counter((row["kind"], row.get("rule", "")) for row in rows)
    st.dataframe([{"mục": kind, "luật": rule, "số lượng": n} for (kind, rule), n in sorted(counts.items())],
                 hide_index=True)
    st.caption(f"{min(len(rows), ROWS_SHOWN)} mục đầu:")
    st.dataframe([{"mục": row["kind"], "record_id": row.get("record_id") or " + ".join(row.get("record_ids", [])),
                   "chi tiết": json.dumps({k: v for k, v in row.items() if k not in ("kind", "record_id", "record_ids")},
                                          ensure_ascii=False)} for row in rows[:ROWS_SHOWN]], hide_index=True)


def _nodes(paths):
    st.subheader("Node trong out/")
    nodes = common.output_rows(paths.out / "nodes.jsonl")
    counts = Counter(node["node_type"] for node in nodes)
    if not counts:
        return
    first, second = st.columns(2)
    kinds = sorted(counts)
    kind = first.selectbox("Loại", kinds, index=kinds.index("Person") if "Person" in kinds else 0,
                           format_func=lambda t: f"{t} ({counts[t]})", key="out_type")
    query = second.text_input("Tên chứa", key="out_query").strip().casefold()
    found = [n for n in nodes if n["node_type"] == kind and (not query or query in n["name"].casefold())]
    st.caption(f"{len(found)} node khớp, hiện tối đa {ROWS_SHOWN}.")
    st.dataframe(common.node_table(found[:ROWS_SHOWN]), hide_index=True)


def _results(paths):
    st.header("Kết quả trong out/")
    path = paths.out / "entity" / "strata.json"
    if not path.is_file():
        st.info("Chưa có kết quả trong out/: bấm Chạy build toàn bộ.")
        return
    summary = json.loads(path.read_text(encoding="utf-8"))
    first, second, third = st.columns(3)
    first.metric("Bản ghi", summary["total_records"])
    second.metric("Node", len(common.output_rows(paths.out / "nodes.jsonl")))
    third.metric("Bản ghi đã chốt", summary["confirmed_records"])
    waiting = summary.get("llm_pending")
    if waiting:
        st.caption(f"LLM còn chờ: {waiting['type']} bản ghi mức C, {waiting['pair']} cặp trùng tên. Tầng L và luật "
                   "M4 chỉ rút mẫu chứng nhận được khi phần tương ứng về 0.")
    st.subheader("Số bản ghi mỗi tầng")
    st.dataframe([{"tầng": key, "số bản ghi": value["records"], "đã chứng nhận": value["confirmed"]}
                  for key, value in summary["strata"].items()], hide_index=True)
    _review(paths)
    _nodes(paths)
    if st.button("Chạy contract.check trên out/", key="check_out"):
        with st.spinner("Đang kiểm…"):
            errors = check_directory(paths.out, paths.ontology, paths.data, paths.record_flags).errors
        common.show_check(errors)


def render(paths):
    st.title(common.FULL)
    st.caption(f"Chạy build trên toàn bộ {paths.data} và ghi vào {paths.out}. Lần đầu có model mất khoảng "
               "8 phút trên GPU; lần sau dùng cache.")
    options = common.run_options("full_", llm.MAX_CALLS)
    if st.button("Chạy build toàn bộ", type="primary", key="build"):
        _build(paths, options)
    _results(paths)
