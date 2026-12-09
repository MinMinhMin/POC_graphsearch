#!/usr/bin/env python3
"""Nạp dữ liệu thật (đúng contract docs/contract.md mục 2.10) vào Neo4j: một lệnh, từ thư mục data/ đến graph.

  python load_real_data.py                      # đọc data/ + ontology/, NẠP TIẾP vào Neo4j ở bolt://localhost:7687
  python load_real_data.py --reset              # xóa database trước khi nạp (nạp lại từ đầu)
  python load_real_data.py --data /đường/dẫn    # dữ liệu ở thư mục khác
  python load_real_data.py --no-export          # không ghi file graph đã chuyển đổi
  python load_real_data.py --clean --reset      # làm sạch (src/graph/clean.py) ra out/clean/data rồi nạp, KHÔNG ghi sổ cái

Cần có trong thư mục dữ liệu (nhóm entity/relation gửi tay, không nằm trong git vì chứa thông tin người thật):

  nodes.jsonl        node: mỗi lần nhắc người (~p), tổ chức (~o), địa điểm (~l) và node Other
  edges.jsonl        quan hệ giữa các node
  id_map.jsonl       bản ghi nào sinh ra node nào
  persons.jsonl      gom các lần nhắc thành người
  membership.jsonl   node nào thuộc người nào
  branch_B.jsonl     bản ghi gốc; suy giới tính, năm sinh, mô tả của người

Có thêm tổ chức và địa điểm đã gom thì mỗi loại một cặp file, phải đi cùng nhau:

  organizations.jsonl + membership.organization.jsonl
  locations.jsonl     + membership.location.jsonl

ontology/ phải khớp với dữ liệu (loại node, loại quan hệ); cạnh không khớp bị loại và được liệt kê ở out/rejected_edges.jsonl.

Nạp tiếp: có dữ liệu mới thì chép đè vào data/ rồi chạy lại đúng lệnh trên, không cần --reset. Script so từng dòng với dữ liệu đã
nạp (sổ cái trong Neo4j), báo bao nhiêu dòng mới / đổi / không đổi, và chỉ ghi vào graph node và quan hệ mới hoặc đổi. Các file mới
có thể là bản đầy đủ hoặc chỉ phần thêm (nodes, edges, id_map, branch_B); các file gom (persons, membership, organizations...) luôn
là bản đầy đủ mới nhất. Không nạp tiếp được phần XÓA hay SỬA cạnh: bản ghi hay cạnh không còn trong file mới vẫn ở lại trong graph,
và cạnh được trích lại với nội dung khác (độ tin cậy, bằng chứng) thành thêm một bằng chứng chứ không thay cạnh cũ; muốn thay thì
chạy --reset. Database đang giữ bộ dữ liệu khác (ví dụ mockb) thì script từ chối nạp tiếp, tránh trộn hai bộ; dùng --reset.

Việc nó làm (code ở src/graph/build.py và derive.py, không có file trung gian nào ngoài file xuất ở cuối):
  1. đọc các file trên và ontology/ (loại node, loại quan hệ);
  2. gom người, tổ chức, địa điểm: node = mã nhóm, cạnh trỏ tới mã nhóm; cạnh nối một nhóm với chính nó sau khi gom bị loại;
  3. suy giới tính, năm sinh, mô tả từ bản ghi gốc, ghi vào attributes.derived của người;
  4. ghi vào Neo4j (chỉ phần mới hoặc đổi; xóa phần bị thay thế do gom lại người) và kiểm lại bằng cách đếm trong database;
  5. ghi graph đã chuyển đổi ra --export (mặc định out/converted/) để xem và đối chiếu.

Neo4j: biến môi trường hoặc file .env ở gốc repo (NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD; xem .env.example).
Chưa có Neo4j thì ./run.sh neo4j (podman hoặc docker), hoặc docker compose up -d neo4j.
"""
import argparse
import functools
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

print = functools.partial(print, flush=True)  # stdout và stderr xen kẽ đúng thứ tự khi ghi ra file

REQUIRED = ("nodes", "edges", "id_map", "persons", "membership", "branch_B")
OPTIONAL_PAIRS = (("organizations", "membership.organization"), ("locations", "membership.location"))


def check_files(data):
    """Báo hết file thiếu một lượt, kèm kích thước file có; thoát mã 2 nếu thiếu."""
    missing = []
    names = list(REQUIRED)
    for pair in OPTIONAL_PAIRS:
        if any((data / f"{name}.jsonl").is_file() for name in pair):
            names += pair  # có một file của cặp thì phải có cả hai
    for name in names:
        path = data / f"{name}.jsonl"
        if not path.is_file() or path.stat().st_size == 0:
            missing.append(path)
        else:
            print(f"  {path.name:<31} {path.stat().st_size / 1e6:8.1f} MB")
    if missing:
        print("\nThiếu hoặc rỗng:", file=sys.stderr)
        for path in missing:
            print(f"  {path}", file=sys.stderr)
        print("\nDữ liệu thật không nằm trong git (chứa thông tin người thật): xin nhóm entity/relation đủ các file trên "
              "rồi chép vào thư mục này (docs/handoff/graph-query.md mục 2 và 9).", file=sys.stderr)
        sys.exit(2)


def connect():
    from src.graph.llm import load_env
    from src.graph.store import Neo4jStore
    load_env()
    try:
        return Neo4jStore()
    except SystemExit:
        raise
    except Exception as error:  # neo4j.exceptions.ServiceUnavailable, AuthError...
        import os
        print(f"\nKhông kết nối được Neo4j ở {os.environ.get('NEO4J_URI', 'bolt://localhost:7687')}: "
              f"{type(error).__name__}: {error}\n"
              "Bật Neo4j bằng ./run.sh neo4j (hoặc docker compose up -d neo4j); kiểm NEO4J_URI, NEO4J_USER, "
              "NEO4J_PASSWORD trong .env.", file=sys.stderr)
        sys.exit(3)


KIND_LABELS = (("nodes", "node"), ("edges", "cạnh"), ("id_map", "id_map"), ("persons", "người (persons)"),
               ("membership", "membership người"), ("organizations", "tổ chức"), ("membership_organization", "membership tổ chức"),
               ("locations", "địa điểm"), ("membership_location", "membership địa điểm"))


def print_diff(report):
    """Mỗi loại file: bao nhiêu dòng mới, đổi, không đổi so với dữ liệu đã nạp."""
    print("\nSo với dữ liệu đã nạp:")
    for kind, label in KIND_LABELS:
        c = report.get(kind)
        if c and any(c.values()):
            print(f"  {label:<20} mới {c['new']:>7,} | đổi {c['changed']:>7,} | không đổi {c['unchanged']:>7,}".replace(",", "."))
    if not any(c["new"] or c["changed"] for c in report.values()):
        print("  (không có dòng nào mới hay đổi)")


def refuse_to_mix(store, data):
    """Database đang giữ bộ dữ liệu khác thì không nạp tiếp lên trên: hai bộ id không liên quan sẽ trộn vào một graph."""
    meta = store.get_meta()
    have = store.read("MATCH (n:Entity) RETURN count(n) AS n")[0]["n"]
    loaded = meta.get("dataset")
    if have and loaded and Path(loaded).name != data.name:
        sys.exit(f"Database đang giữ bộ dữ liệu '{loaded}' ({have} node), khác '{data}'. Nạp tiếp sẽ trộn hai bộ vào một graph.\n"
                 "Nạp lại từ đầu bằng: python load_real_data.py --reset")


def report_rejected(rejected, out_dir):
    """Ghi cạnh bị loại vào out/rejected_edges.jsonl và in lý do chính (thường là ontology/ chưa khớp dữ liệu mới)."""
    from src.graph.cli import write_jsonl
    write_jsonl(out_dir / "rejected_edges.jsonl", rejected)
    reasons = Counter((r["edge"]["relation_type"], re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}(~\w+)?", "<id>", r["reason"])[:110])
                      for r in rejected)
    print(f"\n{len(rejected)} cạnh của lô này bị loại (chi tiết: {out_dir / 'rejected_edges.jsonl'}); lý do chính:")
    for (relation, reason), count in reasons.most_common(8):
        print(f"  {count:>6}  {relation}: {reason}")


def export_graph(graph, out_dir):
    """Ghi graph đã chuyển đổi: nodes.jsonl (thuộc tính phẳng, không kèm members) và relationships.jsonl."""
    from src.graph import profile
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "nodes.jsonl").open("w", encoding="utf-8") as f:
        for node in graph["nodes"]:
            attributes = node.get("attributes") or {}
            row = {**{k: node[k] for k in ("node_id", "node_type", "name", "aliases", "source_ids", "external")},
                   "attributes": profile.view(attributes)}
            if profile.is_contract(attributes):
                row["member_ids"] = sorted((attributes.get("members") or {}))
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (out_dir / "relationships.jsonl").open("w", encoding="utf-8") as f:
        for rel in graph["relationships"]:
            f.write(json.dumps(rel, ensure_ascii=False) + "\n")
    return out_dir / "nodes.jsonl", out_dir / "relationships.jsonl"


def count_in_database(store):
    nodes = store.read("MATCH (n:Entity) RETURN n.node_type AS t, count(*) AS c ORDER BY c DESC")
    rels = store.read("MATCH (:Entity)-[r]->(:Entity) RETURN type(r) AS t, count(*) AS c ORDER BY c DESC")
    return {r["t"]: r["c"] for r in nodes}, {r["t"]: r["c"] for r in rels}


def main():
    ap = argparse.ArgumentParser(description="Nạp dữ liệu thật theo contract vào Neo4j.")
    ap.add_argument("--data", default=str(ROOT / "data"), help="thư mục có các file .jsonl (mặc định data/)")
    ap.add_argument("--ontology", default=str(ROOT / "ontology"), help="thư mục ontology (mặc định ontology/)")
    ap.add_argument("--reset", action="store_true", help="xóa database trước khi nạp")
    ap.add_argument("--export", default=str(ROOT / "out/converted"), help="nơi ghi graph đã chuyển đổi (mặc định out/converted/)")
    ap.add_argument("--out", default=str(ROOT / "out"), help="nơi ghi rejected_edges.jsonl (mặc định out/)")
    ap.add_argument("--no-export", action="store_true", help="không ghi file graph đã chuyển đổi")
    ap.add_argument("--keep-isolated", action="store_true",
                    help="nạp cả node đơn độc (không có quan hệ nào); mặc định chỉ nạp node có quan hệ")
    ap.add_argument("--clean", action="store_true",
                    help="làm sạch dữ liệu ra <out>/clean/data trước khi nạp (luật: src/graph/clean_rules.yaml); kéo theo --no-ledger")
    ap.add_argument("--no-ledger", action="store_true",
                    help="không ghi sổ cái nạp tiếp (:_Ledger, các node đơn độc); cần --reset")
    args = ap.parse_args()
    data, ontology = Path(args.data), Path(args.ontology)
    ledger = not (args.no_ledger or args.clean)
    if not ledger and not args.reset:
        sys.exit("--clean và --no-ledger không nạp tiếp được: thêm --reset (xóa database rồi nạp lại)")

    print(f"Dữ liệu: {data}")
    check_files(data)
    if not (ontology / "relation_types.yaml").is_file():
        sys.exit(f"không thấy {ontology}/relation_types.yaml")

    from src.graph.cli import load_dir
    if args.clean:
        from src.graph import clean
        cleaned = Path(args.out) / "clean" / "data"
        print(f"\nLàm sạch ra {cleaned} (dữ liệu gốc giữ nguyên)...")
        summary = clean.run(data, cleaned)
        print(f"  cạnh {summary['edges_in']} -> {summary['edges_out']}; bỏ: {summary['dropped']}")
        for node_type, counts in summary["groups"].items():
            print(f"  {node_type}: {counts['connected_before']} -> {counts['connected_after']} node có quan hệ")
        data = cleaned
    store = connect()
    started = time.time()
    try:
        if not args.reset:
            refuse_to_mix(store, data)
        print(f"\nNạp {'từ đầu (xóa database trước)' if args.reset else 'tiếp vào database hiện có'}; mất khoảng 1 phút...")
        report = {}
        graph, rejected, found = load_dir(store, data, ontology, reset=args.reset, records=data / "branch_B.jsonl", report=report,
                                          connected_only=not args.keep_isolated, ledger=ledger)
        if graph is None:
            sys.exit(f"không đọc được file nào trong {data}")
        print(f"đã đọc: {', '.join(found)}")
        isolated = report.pop("isolated", None)
        print_diff(report)
        if isolated:
            print(f"\nbỏ {sum(isolated.values())} node đơn độc (không có quan hệ): "
                  + ", ".join(f"{t} {c}" for t, c in sorted(isolated.items(), key=lambda kv: -kv[1])))
        print(f"\ngraph : {len(graph['nodes'])} node, {len(graph['relationships'])} quan hệ; "
              f"loại {len(rejected)} cạnh của lô này")
        if rejected:
            report_rejected(rejected, Path(args.out))
        wrote = getattr(store, "last_sync", None)
        if wrote:
            print(f"ghi vào Neo4j: {wrote['nodes_written']} node, {wrote['relationships_written']} quan hệ mới hoặc đổi; "
                  f"xóa {wrote['nodes_removed']} node, {wrote['relationships_removed']} quan hệ không còn; "
                  f"giữ nguyên {wrote['nodes'] - wrote['nodes_written']} node, "
                  f"{wrote['relationships'] - wrote['relationships_written']} quan hệ")
        by_type, by_relation = count_in_database(store)
    finally:
        store.close()

    print(f"\nTrong Neo4j: {sum(by_type.values())} node ({', '.join(f'{t} {c}' for t, c in by_type.items())}), "
          f"{sum(by_relation.values())} quan hệ")
    for name, count in by_relation.items():
        print(f"  {name:<22} {count}")
    if sum(by_type.values()) != len(graph["nodes"]) or sum(by_relation.values()) != len(graph["relationships"]):
        print("\nCẢNH BÁO: số trong database khác số trong graph vừa dựng; nạp lại với --reset.", file=sys.stderr)
        sys.exit(1)
    if not args.no_export:
        paths = export_graph(graph, Path(args.export))
        print("\nGraph đã chuyển đổi: " + ", ".join(f"{p} ({p.stat().st_size / 1e6:.1f} MB)" for p in paths))
    print(f"\nXong sau {time.time() - started:.0f} giây. Mở giao diện: ./run.sh ui (http://127.0.0.1:8501)")


if __name__ == "__main__":
    main()
