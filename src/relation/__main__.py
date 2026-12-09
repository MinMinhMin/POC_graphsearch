"""Dòng lệnh của feat/relation. Chạy từ gốc repo: python3 -m src.relation <lệnh> --help"""
import argparse
import sys

from src.entity import files, kinds
from src.relation import export, jev, local, pairs, pipeline, relations


def _extract(args):
    if args.to and args.update_ontology:
        print("lỗi: --to là bản xem trước nên không đi cùng --update-ontology", file=sys.stderr)
        return 1
    try:
        send = None if args.no_api else jev.http_transport(jev.load_key(args.env))
        summary = pipeline.run(args.data, args.out, args.ontology, lambda: local.load(args.device), send,
                               limit=args.limit, progress=lambda line: print(line, flush=True),
                               kinds=kinds.parse(args.types), to=args.to,
                               roles=None if args.no_attributes else lambda: local.load_roles(args.device))
        if args.update_ontology and summary["complete"]:
            pipeline.update_ontology(f"{args.ontology}/relation_types.yaml",
                                     files.read_rows(f"{args.out}/edges.jsonl"))
    except jev.JevError as error:
        print(f"lỗi: {error}\nCâu Jev đã trả lời nằm trong cache, chạy lại không trả tiền lần nữa.", file=sys.stderr)
        return 1
    except (pipeline.RelationError, pairs.PairError, local.LocalError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    counts = summary["counts"]
    print(f"{counts['pairs']} cặp ứng viên -> model trên máy giữ {counts['local_passed']} -> Jev bảo có quan hệ "
          f"{counts['gate_passed']} -> {counts['edges']} cạnh, {summary['entities_with_relation']} thực thể có quan hệ")
    for key, found in summary["by_profile"].items():
        print(f"  {relations.PROFILE_BY_KEY[key].title}: {found['pairs']} cặp -> {found['local_passed']} -> "
              f"{found['gate_passed']} -> {found['edges']} cạnh; Jev {sum(found['tokens'].values())} token, "
              f"{found['usd']:.4f} USD")
    filled = summary.get("attributes")
    if filled and filled["edges"]:
        print(f"chức vụ, thời gian: {filled['edges']} cạnh thuộc phạm vi -> có chức vụ {filled['role']}, có ngày bắt "
              f"đầu {filled['start_date']}, có ngày kết thúc {filled['end_date']}")
    print(f"Jev đã tính tổng {sum(summary['tokens'].values())} token vào, khoảng {summary['usd']:.4f} USD")
    where = args.to or pipeline.folder(args.out) / ("trial" if args.limit else "")
    whole = args.to or args.out
    if summary["complete"]:
        print(f"đã ghi {whole}/edges.jsonl, {whole}/reports/relation.json và {where}/")
    else:
        if counts["waiting"]:
            print(f"còn {counts['waiting']} cặp chưa hỏi Jev (chưa hỏi gì thì tốn khoảng "
                  f"{pipeline.estimate_usd({key: found['waiting'] for key, found in summary['by_profile'].items()}):.4f}"
                  " USD): chạy lại không có --no-api")
        if filled and filled["waiting"]:
            print(f"còn {filled['waiting']} cạnh chưa hỏi Jev về chức vụ, thời gian (khoảng "
                  f"{pipeline.estimate_attributes_usd(filled['waiting']):.4f} USD): chạy lại không có --no-api")
        print(f"chưa ghi {whole}/edges.jsonl; kết quả từng cặp ở {where}/")
    return 0


def _export(args):
    try:
        found = export.write(args.out, args.ontology)
    except (export.ExportError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    print(f"đã ghi {args.out}/graph.json: {found['nodes']} node, {found['relationships']} quan hệ; "
          f"{found['rejected']} cạnh bị loại ở {args.out}/rejected_edges.jsonl")
    return 0


def _fetch_model(args):
    try:
        print(f"model lọc đã sẵn sàng: {local.fetch()}")
    except (local.LocalError, OSError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0


def parser():
    top = argparse.ArgumentParser(prog="python3 -m src.relation", description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    command = commands.add_parser("extract", help="tìm quan hệ giữa các thực thể đã gom, ghi out/edges.jsonl")
    command.add_argument("--data", default="data/branch_B.jsonl")
    command.add_argument("--out", default="out", help="thư mục có nodes.jsonl, id_map.jsonl và file gom của các loại "
                                                      "được chọn (membership.jsonl cho người)")
    command.add_argument("--types", nargs="+", default=[kinds.PERSON], metavar="LOẠI",
                         help=f"loại node cần tìm quan hệ, mỗi cặp loại một hồ sơ riêng và tốn tiền Jev riêng "
                              f"(mặc định {kinds.PERSON}; có: {', '.join(kinds.ORDER)})")
    command.add_argument("--ontology", default="ontology")
    command.add_argument("--env", help="file chứa TYPE_SAFE_API_KEY (mặc định .env ở gốc repo)")
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.add_argument("--no-api", action="store_true",
                         help="không gọi Jev: chỉ chạy model trên máy và dùng câu đã có trong cache")
    command.add_argument("--no-attributes", action="store_true",
                         help="không trích chức vụ, ngày bắt đầu, ngày kết thúc của cạnh người – tổ chức")
    command.add_argument("--limit", type=int, help="chỉ làm chừng này cặp đầu, ghi vào out/relation/trial/")
    command.add_argument("--to", help="ghi kết quả vào thư mục này thay cho --out, để ước tính hoặc xem trước "
                                      "(cache vẫn ở --out)")
    command.add_argument("--update-ontology", action="store_true", help="ghi số cạnh vào relation_types.yaml")
    command.set_defaults(run=_extract)
    command = commands.add_parser("export", help="xuất node, quan hệ và thuộc tính ra out/graph.json")
    command.add_argument("--out", default="out", help="thư mục kết quả đã tách node (gom và quan hệ nếu có)")
    command.add_argument("--ontology", default="ontology")
    command.set_defaults(run=_export)
    command = commands.add_parser("fetch-model", help="tải model lọc đã ghim revision (khoảng 1,3 GB)")
    command.set_defaults(run=_fetch_model)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
