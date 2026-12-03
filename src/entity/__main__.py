"""Dòng lệnh của feat/entity. Chạy từ gốc repo: python3 -m src.entity <lệnh> --help"""
import argparse
import sys

from src.entity import build


def _common():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", default="data/branch_B.jsonl")
    common.add_argument("--path-groups", default="contract/path_groups.csv")
    common.add_argument("--record-flags", default="contract/record_flags.csv")
    common.add_argument("--ontology", default="ontology")
    common.add_argument("--out", default="out")
    common.add_argument("--certified", default=str(build.CERTIFIED), help="thiếu file nghĩa là chưa tầng nào đạt")
    return common


def parser():
    top = argparse.ArgumentParser(prog="python3 -m src.entity", description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    parent = [_common()]

    command = commands.add_parser("build", parents=parent, help="tạo nodes.jsonl, id_map.jsonl")
    command.add_argument("--no-model", action="store_true", help="không dùng model cục bộ")
    command.add_argument("--update-ontology", action="store_true", help="ghi số đếm vào node_types.yaml")
    command.set_defaults(run=build.main)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
