"""Lệnh của nhánh feat/graph-query.

  python3 -m src.graph load [--reset]     nạp một lô vào database, ghi rejected_edges.jsonl
  python3 -m src.graph export             database -> graph.json
  python3 -m src.graph scenarios          chạy kịch bản queries/scenarios.yaml
  python3 -m src.graph find TÊN           tìm node theo tên người dùng gõ, in ứng viên
  python3 -m src.graph ask --name TÊN --chain a,^b   tìm node xuất phát rồi chạy chuỗi quan hệ
  python3 -m src.graph report             ghi out/reports/graph.json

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
from src.graph import build, query, resolve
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


def cmd_load(args):
    batch, found = build.read_batch(args.input)
    if not found:
        print(f"không thấy file đầu vào nào trong {args.input}", file=sys.stderr)
        return 2
    ontology = load_ontology(args.ontology)
    store = open_store(args.backend, args.state)
    try:
        if args.reset:
            store.reset()
        state = build.apply_batch(store.read_state(), batch)
        graph, rejected, reasons = build.build_graph(state, ontology, build.ontology_version(args.ontology))
        store.write_state(state)
        store.sync_graph(graph, ontology)
    finally:
        store.close()
    in_batch = {build.edge_key(e) for e in batch["edges"]}
    out_rows = [{"edge": r["edge"], "reason": r["reason"]} for r in rejected
                if build.edge_key(r["edge"]) in in_batch]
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


def load_graph_or_exit(args):
    store = open_store(args.backend, args.state)
    try:
        graph = read_graph(store, args.ontology)
    except BaseException:
        store.close()
        raise
    if graph is None:
        store.close()
        raise SystemExit("database chưa có graph; chạy load trước")
    return store, graph


def cmd_find(args):
    store, graph = load_graph_or_exit(args)
    store.close()
    status, found = resolve.resolve(resolve.NameIndex(graph), args.name, set(args.type) or None)
    for candidate in found[:args.limit]:
        print(resolve.describe(candidate))
    print({"none": "không thấy node nào", "one": "một ứng viên", "many": f"{len(found)} ứng viên, chọn một node_id"}[status])
    return 0 if status != "none" else 1


def cmd_ask(args):
    if bool(args.name) == bool(args.node_id):
        print("cần đúng một trong --name và --node-id", file=sys.stderr)
        return 1
    ontology = load_ontology(args.ontology)
    store, graph = load_graph_or_exit(args)
    try:
        if args.node_id:
            if args.node_id not in {n["node_id"] for n in graph["nodes"]}:
                print(f"không có node_id {args.node_id}", file=sys.stderr)
                return 1
            node_id = args.node_id
        else:
            status, found = resolve.resolve(resolve.NameIndex(graph), args.name, set(args.type) or None)
            if status != "one":
                for candidate in found[:args.limit]:
                    print(resolve.describe(candidate))
                print("không thấy node nào" if status == "none" else "nhiều ứng viên: chạy lại với --node-id")
                return 1 if status == "none" else 2
            node_id = found[0]["node_id"]
        params = {query.NODE_ID_PARAM: node_id}
        chain = [step.strip() for step in args.chain.split(",") if step.strip()]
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
    if actual != oracle:
        print("CẢNH BÁO: kết quả Cypher khác bản đối chiếu Python", file=sys.stderr)
        return 1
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


def parser():
    p = argparse.ArgumentParser(prog="python3 -m src.graph", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, scenarios=False):
        sp.add_argument("--ontology", default="ontology")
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
    ask.set_defaults(func=cmd_ask)
    report = sub.add_parser("report")
    common(report, scenarios=True)
    report.set_defaults(func=cmd_report)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.state is None and args.backend == "memory":
        args.state = str(Path(args.out) / STATE_FILE)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
