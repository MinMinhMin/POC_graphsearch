"""Lệnh của nhánh feat/graph-query.

  python3 -m src.graph load [--reset]     nạp một lô vào database, ghi rejected_edges.jsonl
  python3 -m src.graph export             database -> graph.json
  python3 -m src.graph scenarios          chạy kịch bản queries/scenarios.yaml
  python3 -m src.graph find TÊN           tìm node theo tên người dùng gõ, in ứng viên
  python3 -m src.graph ask --name TÊN --chain a,^b   tìm node xuất phát rồi chạy chuỗi quan hệ
  python3 -m src.graph nl "CÂU HỎI"      câu hỏi tiếng Việt -> chuỗi quan hệ -> Cypher -> kết quả
  python3 -m src.graph bench             đo latency cả luồng hỏi đáp (p50, p95 theo từng bước)
  python3 -m src.graph nlbench           chấm rules, llm, auto trên bộ câu hỏi tiếng Việt có đáp án độc lập
  python3 -m src.graph report            ghi out/reports/graph.json

Mặc định: --in out, --out out, --ontology ontology. Backend chọn bằng --backend hoặc GRAPH_BACKEND
(neo4j | memory; mặc định neo4j). Mã thoát: 0 thành công, 1 có lỗi hoặc kịch bản không đạt.
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

from contract.validate import load_ontology
from src.graph import build, edgefilter, query, resolve
from src.graph.store import open_store

STATE_FILE = ".memory_state.json"


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def reason_kind(reason):
    """Gom lý do loại cạnh về nhóm để thống kê (bỏ phần giá trị cụ thể)."""
    return reason.split(":")[0] if reason.startswith(("source", "target")) else reason.split(";")[0]


def load_dir(store, input_dir, ontology_dir, reset=False, records="auto", report=None, connected_only=False, ledger=True):
    """Nạp một lô (thư mục theo docs/contract.md mục 2) vào store.

    records: file bản ghi (branch_B.jsonl) để suy giới tính, năm sinh, câu giới thiệu của người đã gom (derive.py). "auto": dùng
    <lô>/branch_B.jsonl khi lô có persons.jsonl và file đó; None: giữ thuộc tính suy ra của lần nạp trước (nếu có).
    Không reset thì NẠP TIẾP: lô được gộp vào dữ liệu đã nạp (apply_batch) và chỉ phần mới hoặc đổi được ghi vào database.
    report: dict (tùy chọn), được điền build.diff_batch(lô so với dữ liệu đã có) trước khi gộp.
    connected_only: chỉ ghi vào database node là đầu của ít nhất một quan hệ (bỏ node đơn độc); số node bị bỏ ghi vào
    report["isolated"] (theo loại node). Sổ cái (write_state) vẫn giữ đủ để lần nạp sau tính đúng phần mới.
    ledger=False: không ghi sổ cái (:_Ledger, mỗi dòng đầu vào một node đơn độc). Database gọn hơn nhưng không nạp tiếp được, nên
    bắt buộc reset, và lần sau cũng phải reset.
    Trả (graph, cạnh bị loại của lô này, danh sách file đã đọc); graph None khi thư mục không có file nào.
    """
    batch, found = build.read_batch(input_dir)
    if not found:
        return None, [], found
    ontology = load_ontology(ontology_dir)
    if not ledger and not reset:
        raise ValueError("nạp không ghi sổ cái thì không nạp tiếp được: thêm --reset")
    if not reset and store.get_meta().get("ledger") == "none":
        raise ValueError("database này được nạp không có sổ cái: nạp tiếp sẽ làm mất dữ liệu, hãy nạp lại với --reset")
    if reset:
        store.reset()
    before = store.read_state() if ledger else build.empty_state()
    if report is not None:
        report.update(build.diff_batch(before, batch))
    state = build.apply_batch(before, batch)
    if records == "auto":
        here = Path(input_dir)
        records = here / "branch_B.jsonl" if (here / "persons.jsonl").exists() and (here / "branch_B.jsonl").exists() else None
    if records:
        from src.graph import derive
        computed = derive.derive_all(state, build.read_jsonl(records))
        # người mà file bản ghi lần này không có bằng chứng (file chỉ chứa phần thêm) giữ thuộc tính suy ra của lần trước
        kept = {k: v for k, v in state["derived"].items() if k in state["persons"] and k not in computed}
        state = build.apply_batch(state, {k: [] for k in build.FILES}, derived={**kept, **computed})
        found.append(f"{Path(records).name} (thuộc tính suy ra của {len(state['derived'])} người)")
    graph, rejected, _ = build.build_graph(state, ontology, build.ontology_version(ontology_dir))
    if connected_only:
        graph = build.connected_only(graph)
        if report is not None:
            report["isolated"] = graph.pop("isolated")
        else:
            graph.pop("isolated")
    if ledger:
        store.write_state(state)
    store.sync_graph(graph, ontology)
    store.set_meta({"dataset": str(input_dir), "ontology_dir": str(ontology_dir), "ledger": "full" if ledger else "none"})
    in_batch = {build.edge_key(e) for e in batch["edges"]}
    out_rows = [{"edge": r["edge"], "reason": r["reason"]} for r in rejected
                if build.edge_key(r["edge"]) in in_batch]
    return graph, out_rows, found


def cmd_load(args):
    store = open_store(args.backend, args.state)
    try:
        graph, out_rows, found = load_dir(store, args.input, args.ontology, args.reset, args.records or "auto")
    finally:
        store.close()
    if graph is None:
        print(f"không thấy file đầu vào nào trong {args.input}", file=sys.stderr)
        return 2
    write_jsonl(Path(args.out) / "rejected_edges.jsonl", out_rows)
    print(f"đã đọc: {', '.join(found)}")
    print(f"graph: {len(graph['nodes'])} node, {len(graph['relationships'])} quan hệ; "
          f"loại {len(out_rows)} cạnh của lô này")
    return 0


def read_graph(store, ontology_dir):
    graph = store.read_graph()
    if graph is None:
        return None
    graph["ontology_version"] = build.ontology_version(ontology_dir)
    graph["nodes"].sort(key=lambda n: n["node_id"])
    graph["relationships"].sort(key=build.canonical)
    return graph


def cmd_export(args):
    store = open_store(args.backend, args.state)
    try:
        graph = read_graph(store, args.ontology)
    finally:
        store.close()
    if graph is None:
        print("database chưa có graph; chạy load trước", file=sys.stderr)
        return 1
    path = Path(args.out) / "graph.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"đã ghi {path}: {len(graph['nodes'])} node, {len(graph['relationships'])} quan hệ")
    return 0


def run_scenarios(args):
    ontology = load_ontology(args.ontology)
    scenarios = yaml.safe_load(Path(args.scenarios).read_text(encoding="utf-8")) or []
    store = open_store(args.backend, args.state)
    try:
        graph = read_graph(store, args.ontology)
        if graph is None:
            raise SystemExit("database chưa có graph; chạy load trước")
        results, index = [], query.adjacency(graph)
        for scenario in scenarios:
            if scenario["status"] != "supported":
                continue
            results.append(query.run_scenario(store, scenario, graph, ontology, args.repeats, index))
    finally:
        store.close()
    return scenarios, results


def cmd_scenarios(args):
    scenarios, results = run_scenarios(args)
    ok = 0
    for r in results:
        good = r["passed"]
        ok += good
        print(f"{'đạt' if good else 'SAI'}  {r['id']}  {r['hops']} bước  "
              f"{'-' if r['ms'] is None else format(r['ms'], '.1f') + ' ms'}")
        if not good:
            print(f"      mong đợi {r['expected']}\n      database {query.names(r['actual'])}\n"
                  f"      đối chiếu {query.names(r['oracle'])}")
        if args.show_query:
            print("      " + r["cypher"].replace("\n", "\n      "))
    skipped = len(scenarios) - len(results)
    print(f"{ok}/{len(results)} kịch bản supported đạt; {skipped} kịch bản unsupported bỏ qua")
    return 0 if ok == len(results) else 1


def cmd_find(args):
    """Tìm node theo tên. Neo4j: tra trên index trong database; memory: dựng chỉ mục từ graph đã lưu."""
    store = open_store(args.backend, args.state)
    try:
        status, found = resolve.resolve(store.name_index(), args.name, set(args.type) or None)
    finally:
        store.close()
    for candidate in found[:args.limit]:
        print(resolve.describe(candidate))
    print({"none": "không thấy node nào", "one": "một ứng viên", "many": f"{len(found)} ứng viên, chọn một node_id"}[status])
    return 0 if status != "none" else 1


def cmd_ask(args):
    """Chạy một chuỗi quan hệ từ node tìm theo tên hoặc node_id.

    Neo4j: chạy Cypher trên database, không đọc cả graph; thêm --check để so với bản đối chiếu Python.
    memory: chỉ có bản đối chiếu Python.
    """
    if bool(args.name) == bool(args.node_id):
        print("cần đúng một trong --name và --node-id", file=sys.stderr)
        return 1
    ontology = load_ontology(args.ontology)
    store = open_store(args.backend, args.state)
    try:
        index = store.name_index()
        if args.node_id:
            if not _node_exists(store, args.node_id):
                print(f"không có node_id {args.node_id}", file=sys.stderr)
                return 1
            node_id = args.node_id
        else:
            status, found = resolve.resolve(index, args.name, set(args.type) or None)
            if status != "one":
                for candidate in found[:args.limit]:
                    print(resolve.describe(candidate))
                print("không thấy node nào" if status == "none" else "nhiều ứng viên: chạy lại với --node-id")
                return 1 if status == "none" else 2
            node_id = found[0]["node_id"]
        params = {query.NODE_ID_PARAM: node_id}
        chain = [step.strip() for step in args.chain.split(",") if step.strip()]
        oracle = None
        if args.backend == "memory" or args.check:
            graph = read_graph(store, args.ontology)
            oracle = query.traverse(graph, chain, params, ontology)
        try:
            rows = store.query(query.chain_to_cypher(chain, params, ontology), params)
            actual = sorted(({"node_id": r["node_id"], "name": r["name"]} for r in rows),
                            key=lambda r: (r["name"], r["node_id"]))
        except NotImplementedError:
            actual = oracle
    finally:
        store.close()
    print(f"xuất phát từ {node_id}")
    for row in actual:
        print(f"{row['node_id']}  {row['name']}")
    print(f"{len(actual)} kết quả")
    if oracle is not None and actual != oracle:
        print("CẢNH BÁO: kết quả Cypher khác bản đối chiếu Python", file=sys.stderr)
        return 1
    return 0


def _node_exists(store, node_id):
    if hasattr(store, "read"):
        return bool(store.read("MATCH (n:Entity {node_id: $id}) RETURN 1", {"id": node_id}))
    graph = store.read_graph() or {"nodes": []}
    return node_id in {n["node_id"] for n in graph["nodes"]}


def cmd_nl(args):
    """Câu hỏi tiếng Việt -> chuỗi quan hệ -> Cypher -> kết quả trên Neo4j."""
    from src.graph import engine, llm, nl
    client = None if args.mode == "rules" else llm.ChatClient.from_env()
    store = open_store(args.backend, args.state)
    try:
        # Ontology đi cùng dữ liệu: lấy thư mục ghi lúc nạp, trừ khi chỉ định --ontology.
        ontology = load_ontology(args.ontology or (store.get_meta() or {}).get("ontology_dir") or "ontology")
        out = engine.answer(args.question, store, ontology, client, args.mode, args.node_id, args.limit,
                            min_confidence=args.min_confidence, **llm_settings(args))
    finally:
        store.close()
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["status"] == "answered" else 1
    for error in out["parse_errors"]:
        print(f"(bỏ qua {error})")
    plan = out["plan"]
    if plan:
        steps = " → ".join(f"{s} ({nl.step_label(s)})" for s in plan["chain"]) or (
            f"(thuộc tính: {nl.attribute_label(plan['attribute'])})" if plan["intent"] == "attribute"
            else "(quan hệ quanh thực thể)")
        shown_filters = "".join(
            f"; lọc {edgefilter.label(f['attribute'], plan['chain'][f['step']].lstrip('^'))} \"{f['value']}\" ở bước {f['step'] + 1}"
            for f in plan.get("filters") or [])
        shown_filters += "".join(f"; lọc {query.NODE_FILTER_ATTRIBUTES[f['attribute']]} \"{f['value']}\" ở bước {f['step'] + 1}"
                                 for f in plan.get("node_filters") or [])
        print(f"phân tích [{plan['parser']}]: thực thể \"{plan['entity']}\"; chuỗi {steps}{shown_filters}")
    for note in out["notes"] + ((plan or {}).get("notes") or []):
        print(f"lưu ý: {note}")
    if out["status"] == "choose":
        for candidate in out["candidates"][:args.limit]:
            print(resolve.describe(candidate))
        print("nhiều ứng viên: chạy lại với --node-id")
        return 2
    if out["status"] != "answered":
        print(out["error"], file=sys.stderr)
        return 1
    if out["homonyms"]:
        print("cùng tên gốc còn: " + "; ".join(f"{c['name']} ({c['node_id']})" for c in out["homonyms"]))
    result = out["result"]
    print(f"xuất phát từ {out['start']['name']} ({out['start']['node_id']})")
    if result.get("attribute"):
        print(f"{result['attribute']['label']}: {result['attribute']['value']}")
        print(format_timings(out["timings"]))
        return 0
    try:  # điền sẵn giá trị: dán thẳng vào Neo4j Browser được; ứng dụng vẫn chạy câu có tham số
        shown = query.inline_params(result["cypher"], result["params"])
    except (KeyError, TypeError, ValueError):
        shown = result["cypher"]
    print("Cypher (dán thẳng vào Neo4j Browser):\n  " + shown.replace("\n", "\n  "))
    for row in result["rows"]:
        extra = f"  [{row['relation']} {'→' if row['direction'] == 'out' else '←'}]" if "relation" in row else \
            f"  ({row['support']} đường)"
        if row.get("confidence") is not None:
            extra += f"  tin cậy {row['confidence']:.2f}"
        for attribute, values in (row.get("filter_values") or {}).items():
            extra += f"  {attribute}: {'; '.join(str(v) for v in values)}"
        if result.get("shown"):
            value = row.get("attribute")
            extra += f"  {result['shown']['label']}: {'—' if value is None else value}"
        print(f"{row['node_id']}  {row['name']}  {row['node_type']}{extra}")
    print(f"{len(result['rows'])} kết quả" + (f" (còn nữa, đã cắt ở {args.limit}; thêm --limit để xem hết)"
                                             if result.get("truncated") else ""))
    inferred = result.get("inferred")
    if inferred:
        print(f"\nSUY LUẬN (không phải cạnh trong dữ liệu): {inferred['rule']}")
        for row in inferred["rows"]:
            via = "; ".join(f"{v['org']}: {v['start_role'] or '?'} / {v['role'] or 'chưa rõ chức vụ'}" for v in row["via"])
            print(f"{row['node_id']}  {row['name']}  [{row['label']}]  qua {via}  tin cậy {row['confidence']:.2f}")
        print(f"{len(inferred['rows'])} người suy ra" + (" (còn nữa)" if inferred.get("truncated") else ""))
    print(format_timings(out["timings"]))
    return 0


def format_timings(t):
    from src.graph.latency import STAGE_LABELS
    parts = [f"{STAGE_LABELS[k].lower()} {t[k]:.1f}" for k in ("parse_ms", "llm_ms", "resolve_ms", "cypher_ms",
                                                              "neo4j_server_ms") if t[k] or k == "cypher_ms"]
    return f"latency: tổng {t['total_ms']:.1f} ms ({', '.join(parts)}; {t['db_calls']} lần gọi database)"


def _dataset_questions(path):
    items = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    return [s["question"] for s in items if s.get("status", "supported") == "supported"]


def cmd_bench(args):
    """Đo latency cả luồng hỏi đáp trên Neo4j: chạy mỗi câu hỏi warmup lần (bỏ qua) rồi repeats lần."""
    from src.graph import latency, llm
    client = None if args.mode == "rules" else llm.ChatClient.from_env()
    store = open_store(args.backend, args.state)
    try:
        meta = store.get_meta() or {}
        ontology = load_ontology(args.ontology or meta.get("ontology_dir") or "ontology")
        questions = args.question
        if not questions:
            candidates = [args.scenarios] if args.scenarios else \
                [Path(meta.get("dataset") or ".") / "scenarios.yaml", Path("queries/scenarios.yaml")]
            path = next((Path(c) for c in candidates if Path(c).exists()), None)
            if path is None:
                print("không có file kịch bản: chỉ định --scenarios hoặc --question", file=sys.stderr)
                return 1
            questions = _dataset_questions(path)
            print(f"câu hỏi từ {path}")
        if args.mode != "rules" and client is None:
            print("LLM chưa cấu hình (CLOUD_*): đo với bộ luật")
        report = latency.bench(store, ontology, questions, client, args.mode, args.repeats, args.warmup, args.limit,
                               progress=lambda i, n: print(f"\r{i}/{n} câu", end="", file=sys.stderr))
        print(file=sys.stderr)
    finally:
        store.close()
    print(f"{len(questions)} câu hỏi x {args.repeats} lần (bỏ {args.warmup} lần khởi động), mode {args.mode}; ms\n")
    print(f"{'tổng p50':>9} {'p95':>7} {'lần đầu':>8} {'phân tích':>9} {'LLM':>6} {'tìm node':>8} "
          f"{'Cypher':>7} {'server':>7}  câu hỏi")
    for q in report["questions"]:
        st = q["stages"]
        if st["total_ms"] is None:
            continue
        print(f"{st['total_ms']['p50']:9.1f} {st['total_ms']['p95']:7.1f} {q['cold_total_ms']:8.1f} "
              f"{st['parse_ms']['p50']:9.1f} {st['llm_ms']['p50']:6.1f} {st['resolve_ms']['p50']:8.1f} "
              f"{st['cypher_ms']['p50']:7.1f} {st['neo4j_server_ms']['p50']:7.1f}  "
              f"{q['question'][:60]}{'' if q['status'] == 'answered' else '  [' + q['status'] + ']'}")
    print(f"\n{'bước':<24} {'p50':>8} {'p95':>8} {'trung bình':>10} {'lớn nhất':>9}")
    for stage, label in latency.STAGE_LABELS.items():
        sm = report["overall"][stage]
        if sm:
            print(f"{label:<24} {sm['p50']:8.1f} {sm['p95']:8.1f} {sm['mean']:10.1f} {sm['max']:9.1f}")
    if args.save:
        path = Path(args.out) / "reports" / "latency.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"branch": "feat/graph-query", "commit": git_commit(), **report},
                                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nđã ghi {path}")
    return 0


def cmd_nlbench(args):
    """Chấm bộ phân tích câu hỏi (rules, llm, auto) trên eval/graph/bench/questions.yaml; không ghi database."""
    from src.graph import llm, nlbench
    questions = nlbench.load_questions(args.questions, args.split)
    skipped = len(nlbench.load_questions(args.questions, args.split, include_rejected=True)) - len(questions)
    if skipped:
        print(f"bỏ {skipped} câu thuộc nhóm người duyệt chấm Sai (review: rejected); sửa SPEC rồi dựng lại bộ câu hỏi",
              file=sys.stderr)
    modes = [m for m in args.modes.split(",") if m]
    bad = sorted(set(modes) - set(nlbench.MODES))
    if bad:
        print(f"chế độ không hợp lệ: {', '.join(bad)} (chọn trong {', '.join(nlbench.MODES)})", file=sys.stderr)
        return 2
    client = llm.ChatClient.from_env() if set(modes) - {"rules"} else None
    if client is None and set(modes) - {"rules", "rank"}:
        print("LLM chưa cấu hình (CLOUD_*): bỏ qua các chế độ cần LLM (chỉ chạy rules/rank)", file=sys.stderr)
    store = open_store(args.backend, args.state)
    try:
        meta = store.get_meta() or {}
        nlbench.check_dataset(store, questions)
        ontology = load_ontology(args.ontology or meta.get("ontology_dir") or "ontology")
        report = nlbench.run(questions, store, ontology, client, modes,
                             progress=lambda m, i, n: print(f"\r{m}: {i}/{n}", end="", file=sys.stderr),
                             **llm_settings(args))
        print(file=sys.stderr)
    finally:
        store.close()
    info = {"dataset": meta.get("dataset"), "split": args.split, **llm_settings(args), "commit": git_commit(),
            "llm_model": os.environ.get("CLOUD_MODEL") if client else None}
    print(nlbench.render_markdown(report, {k: v for k, v in info.items() if v}))
    if args.save:
        json_path, md_path = nlbench.save(report, args.save, info)
        print(f"\nđã ghi {json_path} và {md_path}", file=sys.stderr)
    status = 0
    if args.baseline:
        baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        for mode, mc in nlbench.compare_reports(report, baseline).items():
            verdict = "có ý nghĩa (p < 0,05)" if mc["significant"] else "chưa đủ khác biệt"
            print(f"MCNEMAR [{mode}] {mc['a_passed']}/{mc['n']} vs {mc['b_passed']}/{mc['n']} "
                  f"(+{mc['a_only']}/-{mc['b_only']}, p={mc['p_value']:.4f}, {verdict})", file=sys.stderr)
        for mode, items in nlbench.regressions(report, baseline).items():
            for item in items:
                print(f"HỒI QUY [{mode}] {item['id']}: {item['question']} ({', '.join(item['labels'])})",
                      file=sys.stderr)
                status = 1
    return status


def cmd_retrieval(args):
    """Đo schema linking và bộ chọn ví dụ trên bộ câu hỏi, không gọi LLM, không cần Neo4j."""
    from src.graph import embed, nlbench, rerank, retrieval
    ontology = load_ontology(args.ontology or "ontology")
    if args.edges:
        ontology = retrieval.grounded_from_edges(ontology, args.edges)
    embedder = embed.Embedder.from_env() if args.embed else None
    if args.embed and embedder is None:
        print("chưa cấu hình CLOUD_EMBED_MODEL: đo không có embedding", file=sys.stderr)
    reranker = rerank.Reranker.from_env() if args.rerank else None
    if args.rerank and reranker is None:
        print("chưa cấu hình reranker (RERANK_BASE_URL + RERANK_MODEL, hoặc RERANK_BACKEND=local): đo chỉ tầng 1",
              file=sys.stderr)
    questions = nlbench.load_questions(args.questions, args.split)
    nodes_path = args.nodes
    if not nodes_path and args.edges:
        sibling = Path(args.edges).with_name("nodes.jsonl")
        if sibling.exists():
            nodes_path = str(sibling)
    print(retrieval.render(retrieval.evaluate(questions, ontology, embed=embedder, reranker=reranker,
                                              rerank_margin_threshold=args.rerank_margin,
                                              rerank_weight=args.rerank_weight,
                                              use_rules=args.with_rules,
                                              nodes_path=nodes_path)))
    return 0


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def cmd_report(args):
    scenarios, results = run_scenarios(args)
    store = open_store(args.backend, args.state)
    try:
        graph = read_graph(store, args.ontology)
    finally:
        store.close()
    rejected_path = Path(args.out) / "rejected_edges.jsonl"
    rejected = [json.loads(line) for line in rejected_path.read_text(encoding="utf-8").splitlines()] \
        if rejected_path.exists() else []
    metrics = [
        {"name": "nodes", "value": len(graph["nodes"]), "sample_size": None, "how": "đếm node trong database"},
        {"name": "relationships", "value": len(graph["relationships"]), "sample_size": None,
         "how": "đếm quan hệ trong database"},
        {"name": "rejected_edges", "value": len(rejected), "sample_size": None,
         "how": "dòng của out/rejected_edges.jsonl (lô nạp gần nhất)"},
    ]
    for kind, count in sorted(Counter(reason_kind(r["reason"]) for r in rejected).items()):
        metrics.append({"name": f"rejected: {kind}", "value": count, "sample_size": len(rejected),
                        "how": "gom theo lý do loại cạnh"})
    good = sum(r["passed"] for r in results)
    metrics.append({"name": "scenarios_passed", "value": good, "sample_size": len(results),
                    "how": "kịch bản supported: bản đối chiếu Python khớp expected theo node, "
                           "kết quả Cypher trùng bản đối chiếu"})
    for hops, ms in query.time_by_hops(results).items():
        metrics.append({"name": f"query_ms_{hops}_hop", "value": round(ms, 2),
                        "sample_size": sum(r["hops"] == hops for r in results),
                        "how": f"trung vị {args.repeats} lần chạy, đơn vị ms"})
    path = Path(args.out) / "reports" / "graph.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"branch": "feat/graph-query", "commit": git_commit(), "metrics": metrics},
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"đã ghi {path}")
    return 0


def llm_options(sp):
    """Công tắc của nhánh LLM, dùng chung cho nl và nlbench (và để chạy ablation)."""
    from src.graph import nl
    sp.add_argument("--selector", choices=("fixed", "semantic", "vir2", "graph_vir2"), default=nl.DEFAULT_SELECTOR,
                    help="bộ chọn ví dụ few-shot cho LLM (mặc định %(default)s)")
    sp.add_argument("--subschema", choices=("off", "hints", "prune"), default=nl.DEFAULT_SUBSCHEMA,
                    help="schema linking trong prompt: off không gợi ý; hints gợi ý quan hệ khớp; prune thêm cắt lược đồ khi "
                         "đủ chắc (mặc định %(default)s)")


def llm_settings(args):
    return {"selector": args.selector, "subschema": args.subschema}


def parser():
    p = argparse.ArgumentParser(prog="python3 -m src.graph", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, scenarios=False):
        sp.add_argument("--ontology", help="thư mục ontology (mặc định ontology; lệnh nl: ontology của lô "
                                            "đã nạp vào database)")
        sp.add_argument("--out", default="out")
        sp.add_argument("--backend", choices=("neo4j", "memory"), default=os.environ.get("GRAPH_BACKEND", "neo4j"))
        sp.add_argument("--state", help="file lưu trạng thái cho backend memory (mặc định <out>/" + STATE_FILE + ")")
        if scenarios:
            sp.add_argument("--scenarios", default="queries/scenarios.yaml")
            sp.add_argument("--repeats", type=int, default=5)

    load = sub.add_parser("load", help=cmd_load.__doc__)
    common(load)
    load.add_argument("--in", dest="input", default="out")
    load.add_argument("--reset", action="store_true", help="xóa database trước khi nạp")
    load.add_argument("--records", help="branch_B.jsonl để suy thuộc tính người đã gom (mặc định: <in>/branch_B.jsonl khi "
                                        "lô có persons.jsonl)")
    load.set_defaults(func=cmd_load)
    export = sub.add_parser("export")
    common(export)
    export.set_defaults(func=cmd_export)
    scen = sub.add_parser("scenarios")
    common(scen, scenarios=True)
    scen.add_argument("--show-query", action="store_true")
    scen.set_defaults(func=cmd_scenarios)
    find = sub.add_parser("find", help=cmd_find.__doc__)
    common(find)
    find.add_argument("name")
    find.add_argument("--type", action="append", default=[], help="chỉ lấy node_type này (lặp được)")
    find.add_argument("--limit", type=int, default=10)
    find.set_defaults(func=cmd_find)
    ask = sub.add_parser("ask", help=cmd_ask.__doc__)
    common(ask)
    ask.add_argument("--name", help="tên node xuất phát; nhiều ứng viên thì dừng và in danh sách")
    ask.add_argument("--node-id", help="chọn đúng node xuất phát, bỏ qua tìm theo tên")
    ask.add_argument("--chain", required=True, help="chuỗi quan hệ cách nhau bằng dấu phẩy, ví dụ works_for,^works_for")
    ask.add_argument("--type", action="append", default=[], help="chỉ lấy node_type này khi tìm theo tên")
    ask.add_argument("--limit", type=int, default=10)
    ask.add_argument("--check", action="store_true", help="so kết quả Cypher với bản đối chiếu Python (đọc cả graph)")
    ask.set_defaults(func=cmd_ask)
    nlp = sub.add_parser("nl", help=cmd_nl.__doc__)
    common(nlp)
    nlp.add_argument("question")
    nlp.add_argument("--mode", choices=("rank", "rules", "llm"), default="rank",
                     help="rank: luật + xếp hạng, chưa chắc thì LLM chọn; rules: chỉ luật; llm: LLM lập kế hoạch")
    nlp.add_argument("--node-id", help="chọn node xuất phát khi tên khớp nhiều node")
    nlp.add_argument("--limit", type=int, default=50)
    nlp.add_argument("--min-confidence", type=float, default=0.5,
                     help="ẩn kết quả có cạnh dưới ngưỡng độ tin cậy này (mặc định 0,5 là tạm; 0 để xem tất cả)")
    llm_options(nlp)
    nlp.add_argument("--json", action="store_true")
    nlp.set_defaults(func=cmd_nl)
    bench = sub.add_parser("bench", help=cmd_bench.__doc__)
    common(bench)
    bench.add_argument("--scenarios", help="lấy câu hỏi supported từ file này (mặc định scenarios.yaml của lô "
                                           "đã nạp, rồi queries/scenarios.yaml)")
    bench.add_argument("--question", action="append", default=[], help="câu hỏi cần đo (lặp được)")
    bench.add_argument("--repeats", type=int, default=10)
    bench.add_argument("--warmup", type=int, default=1)
    bench.add_argument("--mode", choices=("rank", "rules", "llm"), default="rules")
    bench.add_argument("--limit", type=int, default=50)
    bench.add_argument("--save", action="store_true", help="ghi <out>/reports/latency.json")
    bench.set_defaults(func=cmd_bench)
    nlb = sub.add_parser("nlbench", help=cmd_nlbench.__doc__)
    common(nlb)
    nlb.add_argument("--questions", default="eval/graph/bench/questions.yaml")
    nlb.add_argument("--split", choices=("all", "dev", "test", "fresh"), default="all",
                     help="dev để chỉnh luật và prompt, test chỉ để chấm; mặc định chạy cả hai")
    nlb.add_argument("--modes", default="rules,rank,llm", help="các chế độ cách nhau bằng dấu phẩy: rules, rank, llm")
    llm_options(nlb)
    nlb.add_argument("--save", metavar="THƯ_MỤC", help="ghi nlbench.json và nlbench.md vào thư mục này")
    nlb.add_argument("--baseline", metavar="FILE", help="nlbench.json cũ: thoát mã 1 nếu câu từng đạt nay không đạt")
    nlb.set_defaults(func=cmd_nlbench)
    ret = sub.add_parser("retrieval", help=cmd_retrieval.__doc__)
    common(ret)
    ret.add_argument("--questions", default="eval/graph/bench/contract/questions.yaml")
    ret.add_argument("--split", choices=("all", "dev", "test", "fresh"), default="dev")
    ret.add_argument("--edges", help="edges.jsonl để chỉ giữ quan hệ có dữ liệu")
    ret.add_argument("--nodes", help="nodes.jsonl để lấy loại node thật thay vì đoán (mặc định tự tìm cạnh --edges)")
    ret.add_argument("--embed", action="store_true", help="dùng embedding (cần CLOUD_EMBED_MODEL)")
    ret.add_argument("--rerank", action="store_true", help="đo thêm tầng 1.5 (cần RERANK_* trong .env)")
    ret.add_argument("--rerank-margin", type=float, help="ngưỡng biên sau rerank để hiệu chỉnh (mặc định như tầng 1)")
    ret.add_argument("--rerank-weight", type=float, help="trọng số trộn điểm reranker (mặc định ranker.RERANK_WEIGHT)")
    ret.add_argument("--with-rules", action="store_true", help="bật rule_parse khi đo tầng 1 để khớp luồng rank_parse thật")
    ret.set_defaults(func=cmd_retrieval)
    report = sub.add_parser("report")
    common(report, scenarios=True)
    report.set_defaults(func=cmd_report)
    return p


def main(argv=None):
    from src.graph.llm import load_env
    load_env()  # .env ở gốc repo (NEO4J_*, CLOUD_*); không ghi đè biến đã đặt
    args = parser().parse_args(argv)
    if args.ontology is None and args.command not in ("nl", "bench", "nlbench"):
        args.ontology = "ontology"
    if args.state is None and args.backend == "memory":
        args.state = str(Path(args.out) / STATE_FILE)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
