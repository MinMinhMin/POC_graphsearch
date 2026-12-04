"""Dòng lệnh của feat/entity. Chạy từ gốc repo: python3 -m src.entity <lệnh> --help"""
import argparse
import signal
import sys

from src.entity import build, extract, gold, models, verify


def _common():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", default="data/branch_B.jsonl")
    common.add_argument("--record-flags", default="contract/record_flags.csv")
    common.add_argument("--out", default="out")
    return common


def _running():
    running = argparse.ArgumentParser(add_help=False)
    running.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    running.add_argument("--batch-size", type=int, help="mặc định theo từng model")
    running.add_argument("--cache-dir", help="cache kết quả model (mặc định <out>/entity/person)")
    return running


def _fetch_models(args):
    for name in models.MODELS if args.model == "all" else [args.model]:
        try:
            print(f"{models.MODELS[name].title} đã sẵn sàng: {models.fetch(name)}")
        except (models.ModelError, OSError) as error:
            print(f"lỗi: {error}", file=sys.stderr)
            return 1
    return 0


def parser():
    top = argparse.ArgumentParser(prog="python3 -m src.entity", description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    choices = [*models.MODELS, "all"]

    command = commands.add_parser("extract", parents=[_common(), _running()],
                                  help="chạy model local trên data, mỗi model một tiến trình")
    command.add_argument("--model", choices=choices, default=models.DEFAULT, help="mặc định: %(default)s")
    command.set_defaults(run=extract.main)

    command = commands.add_parser("build", parents=[_common(), _running()], help="tạo nodes.jsonl, id_map.jsonl")
    command.add_argument("--path-groups", default="contract/path_groups.csv", help="chưa dùng ở giai đoạn chỉ model")
    command.add_argument("--ontology", default="ontology")
    command.add_argument("--model", choices=list(build.CHOICES), default=models.DEFAULT,
                         help="model tách tên người (mặc định: %(default)s); combined: kết hợp cả hai")
    command.add_argument("--drop-gliner-roles", action="store_true",
                         help="bản kết hợp: bỏ cụm vai trò chung mà chỉ GLiNER thấy")
    command.add_argument("--no-publish", action="store_true",
                         help="chỉ ghi out/models/<model>/, không đụng out/nodes.jsonl")
    command.add_argument("--update-ontology", action="store_true", help="ghi số đếm vào node_types.yaml")
    command.set_defaults(run=build.main)

    command = commands.add_parser("sample-labels", parents=[_common()], help="rút bộ bản ghi để người gán tên người")
    command.add_argument("--random", type=int, default=gold.RANDOM_SIZE)
    command.add_argument("--disagreement", type=int, default=gold.DISAGREEMENT_SIZE)
    command.add_argument("--seed", type=int, default=1)
    command.add_argument("--eval", default="eval/entity")
    command.set_defaults(run=gold.sample_main)

    command = commands.add_parser("score", parents=[_common()], help="chấm từng model theo nhãn, ghi báo cáo")
    command.add_argument("--eval", default="eval/entity")
    command.set_defaults(run=gold.score_main)

    command = commands.add_parser("verify", parents=[_common()],
                                  help="nhờ LLM (9router) chấm mù bộ bản ghi mẫu, so với các bản output")
    command.add_argument("--eval", default="eval/entity")
    command.add_argument("--llm-model", default=verify.DEFAULT_MODEL)
    command.add_argument("--second", help="model LLM thứ hai chấm cùng bộ, để đo hai LLM đồng ý tới đâu")
    command.add_argument("--effort", default=verify.DEFAULT_EFFORT, choices=["low", "medium", "high"])
    command.add_argument("--batch", type=int, default=5, help="số bản ghi mỗi lần gọi")
    command.add_argument("--workers", type=int, default=3, help="số lần gọi chạy cùng lúc")
    command.add_argument("--limit", type=int, help="chỉ hỏi chừng này bản ghi đầu (để thử)")
    command.set_defaults(run=verify.main)

    command = commands.add_parser("fetch-models", help="tải model đã ghim revision")
    command.add_argument("--model", choices=choices, default="all")
    command.set_defaults(run=_fetch_models)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    return args.run(args)


def _exit_on_terminate():
    """Bị yêu cầu dừng thì thoát qua các khối finally, để tiến trình model con cũng dừng và trả VRAM."""
    signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(128 + number))


if __name__ == "__main__":
    _exit_on_terminate()
    sys.exit(main())
