"""Dòng lệnh của feat/entity. Chạy từ gốc repo: python3 -m src.entity <lệnh> --help"""
import argparse
import sys

from src.entity import build, certify, llm, models


def _common():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", default="data/branch_B.jsonl")
    common.add_argument("--path-groups", default="contract/path_groups.csv")
    common.add_argument("--record-flags", default="contract/record_flags.csv")
    common.add_argument("--ontology", default="ontology")
    common.add_argument("--out", default="out")
    common.add_argument("--certified", default=str(build.CERTIFIED), help="thiếu file nghĩa là chưa tầng nào đạt")
    return common


def _fetch_models(args):
    try:
        print(f"model đã sẵn sàng: {models.fetch_models()}")
    except (models.ModelError, OSError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0


def parser():
    top = argparse.ArgumentParser(prog="python3 -m src.entity", description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    parent = [_common()]

    command = commands.add_parser("build", parents=parent, help="tạo nodes.jsonl, id_map.jsonl")
    command.add_argument("--no-model", action="store_true", help="không dùng model cục bộ")
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.add_argument("--batch-size", type=int, default=32)
    command.add_argument("--cache", help="cache kết quả model (mặc định <out>/entity/model_cache.jsonl)")
    command.add_argument("--llm", choices=["off", "cache", "on"], default="cache",
                         help="cache: chỉ dùng câu trả lời đã lưu; on: gọi 9router cho phần chưa có")
    command.add_argument("--llm-max-calls", type=int, default=llm.MAX_CALLS, help="trần lượt gọi mỗi lần build")
    command.add_argument("--llm-cache", help="mặc định <out>/entity/llm_cache.jsonl")
    command.add_argument("--env", help="file chứa CLOUD_BASE_URL, CLOUD_API_KEY (mặc định .env)")
    command.add_argument("--update-ontology", action="store_true", help="ghi số đếm vào node_types.yaml")
    command.set_defaults(run=build.main)

    command = commands.add_parser("sample", parents=parent, help="rút mẫu một tầng và tạo phiếu gán nhãn")
    target = command.add_mutually_exclusive_group(required=True)
    target.add_argument("--stratum", help="Loại/Mức, ví dụ Person/E2")
    target.add_argument("--merge", choices=["M1", "M2", "M3", "M4"], help="lấy mẫu cặp của một luật gộp")
    command.add_argument("--size", type=int, default=certify.DEFAULT_SIZE)
    command.add_argument("--seed", type=int, default=1)
    command.add_argument("--dev", action="store_true", help="mẫu để sửa luật, không dùng chứng nhận")
    command.add_argument("--eval", default="eval/entity")
    command.set_defaults(run=certify.sample_main)

    command = commands.add_parser("import-labels", parents=parent, help="nhập phiếu đã gán")
    command.add_argument("--sheet", required=True)
    command.add_argument("--pairs", action="store_true", help="phiếu cặp của một luật gộp")
    command.add_argument("--dev", action="store_true")
    command.add_argument("--eval", default="eval/entity")
    command.set_defaults(run=certify.import_main)

    command = commands.add_parser("score", parents=parent, help="chấm mẫu, ghi certified.yaml và báo cáo")
    command.add_argument("--eval", default="eval/entity")
    command.set_defaults(run=certify.score_main)

    command = commands.add_parser("fetch-models", help="tải model đã ghim revision")
    command.set_defaults(run=_fetch_models)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
