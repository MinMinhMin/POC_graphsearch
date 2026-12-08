"""Dòng lệnh của feat/entity. Chạy từ gốc repo: python3 -m src.entity <lệnh> --help"""
import argparse
import signal
import sys

from src.entity import build, dedup, extract, gold, kinds, models, verify
from src.entity.grouping import calibrate, encoder, evaluate, grade, run, sample, train, wiki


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


ENCODER = "encoder"                    # bộ mã hóa của bước gom


def _fetch_models(args):
    for name in [*models.MODELS, ENCODER] if args.model == "all" else [args.model]:
        try:
            if name == ENCODER:
                print(f"bộ mã hóa {encoder.REPO} đã sẵn sàng: {encoder.fetch()}")
            else:
                print(f"{models.MODELS[name].title} đã sẵn sàng: {models.fetch(name)}")
        except (models.ModelError, encoder.EncoderError, OSError) as error:
            print(f"lỗi: {error}", file=sys.stderr)
            return 1
    return 0


def parser():
    top = argparse.ArgumentParser(prog="python3 -m src.entity", description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    choices = [*models.MODELS, "all"]

    command = commands.add_parser("dedup", help="bỏ bản ghi chép trong data, giữ bản gốc ở file riêng")
    command.add_argument("--data", default="data/branch_B.jsonl", help="file được lọc tại chỗ")
    command.add_argument("--original", default="data/branch_B.original.jsonl", help="bản gốc; chưa có thì tạo")
    command.add_argument("--map", default="contract/duplicate_records.csv", help="ghi id bị bỏ và id được giữ")
    command.add_argument("--keep", default="fixtures/records.jsonl", help="không bỏ id xuất hiện trong file này")
    command.set_defaults(run=dedup.main)

    command = commands.add_parser("extract", parents=[_common(), _running()],
                                  help="chạy model local trên data, mỗi model một tiến trình")
    command.add_argument("--model", choices=choices, default=models.DEFAULT, help="mặc định: %(default)s")
    command.set_defaults(run=extract.main)

    command = commands.add_parser("build", parents=[_common(), _running()], help="tạo nodes.jsonl, id_map.jsonl")
    command.add_argument("--path-groups", default="contract/path_groups.csv", help="chưa dùng ở giai đoạn chỉ model")
    command.add_argument("--ontology", default="ontology")
    command.add_argument("--model", choices=list(build.CHOICES), default=models.DEFAULT,
                         help="model tách tên người (mặc định: %(default)s); combined: kết hợp cả hai")
    command.add_argument("--types", nargs="+", choices=list(kinds.ORDER), default=[kinds.PERSON],
                         help="các loại node được dựng (mặc định: %(default)s); loại khác người cần --model nlphust")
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

    command = commands.add_parser("wiki", help="dựng dữ liệu dạy bước gom từ dump Wikipedia tiếng Việt")
    command.add_argument("--dump", required=True, help="file *-pages-articles.xml.bz2")
    command.add_argument("--kind", choices=list(kinds.ORDER), default=kinds.PERSON,
                         help="loại node; loại khác người chọn trang theo hộp thông tin và chia sạch (mặc định: %(default)s)")
    command.add_argument("--out", help="mặc định data/wiki, hoặc data/wiki-<loại>")
    command.add_argument("--share", type=float, default=0.2, help="loại khác người: phần trang được lấy theo băm tên")
    command.add_argument("--per-page", type=int, default=30, help="số lần nhắc tối đa mỗi trang (người: 50)")
    command.add_argument("--limit-pages", type=int, help="chỉ đọc chừng này bài để thử")
    command.add_argument("--sample", default="out/review/wiki_pairs_sample.md", help="mẫu 50 cặp cho người xem (chỉ người)")
    command.set_defaults(run=wiki.main)

    command = commands.add_parser("wiki-audit", help="đếm node kiểm thử, kiểm định dùng chung gì với tập dạy")
    command.add_argument("--data", default="data/wiki", help="thư mục do lệnh wiki ghi")
    command.set_defaults(run=wiki.audit)

    command = commands.add_parser("group-eval", help="đo cách mã hóa của bước gom trên dữ liệu Wikipedia")
    command.add_argument("--kind", choices=list(kinds.ORDER), default=kinds.PERSON, help="loại node (mặc định: %(default)s)")
    command.add_argument("--data", help="thư mục do lệnh wiki ghi (mặc định theo loại)")
    command.add_argument("--modes", nargs="+", choices=list(encoder.MODES), default=["mean", "span"],
                         help="mean: A, trung bình cả đoạn; span: B, token của tên; marked: C, mô hình đã dạy")
    command.add_argument("--trained", help="thư mục mô hình do group-train ghi, cần cho cách marked (mặc định theo loại)")
    command.add_argument("--out", default="out", help="output tách node, để lấy phần node không có câu")
    command.add_argument("--report", help="mặc định theo --out và loại")
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.add_argument("--limit", type=int, help="chỉ đo chừng này node đầu mỗi tập (để thử)")
    command.set_defaults(run=evaluate.main)

    command = commands.add_parser("group-train", help="tinh chỉnh bộ mã hóa của bước gom trên dữ liệu Wikipedia")
    command.add_argument("--kind", choices=list(kinds.ORDER), default=kinds.PERSON, help="loại node (mặc định: %(default)s)")
    command.add_argument("--data", help="thư mục do lệnh wiki ghi (mặc định theo loại)")
    command.add_argument("--out", help="nơi ghi mô hình (mặc định theo loại)")
    command.add_argument("--pooling", choices=list(encoder.POOLINGS), default="mean",
                         help="mean: trung bình cả đoạn; mark: vector tại dấu [M]")
    command.add_argument("--epochs", type=int, default=train.EPOCHS)
    command.add_argument("--batch", type=int, default=train.BATCH)
    command.add_argument("--accumulate", type=int, default=train.ACCUMULATE, help="số lô cho một lần cập nhật")
    command.add_argument("--lr", type=float, default=train.LEARNING_RATE)
    command.add_argument("--temperature", type=float, default=train.TEMPERATURE)
    command.add_argument("--seed", type=int, default=1)
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.add_argument("--limit", type=int, help="chỉ dạy trên chừng này node đầu (để thử)")
    command.add_argument("--near", choices=["last", "leading"], default="last",
                         help="\"tên gần giống\" khi lấy cặp khó: trùng chữ cuối, hay trùng hai chữ đầu (cho tổ chức)")
    command.add_argument("--pairs", nargs="+", default=[], help="file cặp đã chấm trên data thật để dạy thêm")
    command.add_argument("--real", default="out", help="thư mục có nodes.jsonl, id_map.jsonl của các cặp đó")
    command.add_argument("--pair-repeat", type=int, default=1, help="số lần dạy mỗi cặp trong một lượt")
    command.add_argument("--only-pairs", action="store_true", help="chỉ dạy bằng cặp có nhãn, bỏ lô Wikipedia")
    command.add_argument("--measured", nargs="+", default=[],
                         help="bắt buộc khi có --pairs: các file cặp của bộ đo; cặp dạy dính tới chúng bị loại (in số cặp loại)")
    command.add_argument("--base", help="dạy tiếp từ mô hình ở thư mục này (mặc định: bộ mã hóa gốc)")
    command.add_argument("--dump", help="tên bản dump đã dùng, để ghi vào train.json")
    command.add_argument("--dump-sha1", help="mã kiểm của bản dump")
    command.set_defaults(run=train.main)

    command = commands.add_parser("group", help="gom node của một loại trong out/ thành từng thực thể")
    command.add_argument("--type", choices=list(kinds.ORDER), default=kinds.PERSON, help="loại node (mặc định: %(default)s)")
    command.add_argument("--out", default="out", help="thư mục có nodes.jsonl, id_map.jsonl; ghi kết quả vào đây")
    command.add_argument("--to", help="ghi bốn file kết quả vào thư mục này thay cho --out, để xem trước")
    command.add_argument("--model", help="mô hình do group-train ghi (mặc định theo --out và loại)")
    command.add_argument("--report", help="báo cáo đo của đúng mô hình đó, để lấy ngưỡng (mặc định theo --out và loại)")
    command.add_argument("--no-merge", action="store_true",
                         help="không gộp gì: mỗi node một nhóm, không cần mô hình; ghi đủ bốn file để bước quan hệ dùng tiếp")
    command.add_argument("--accept-failed-gate", action="store_true",
                         help="chấp nhận một mô hình chưa qua cổng đo (quyết định của người dùng; được ghi vào grouping_summary)")
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.set_defaults(run=run.main)

    command = commands.add_parser("group-sample", help="rút mẫu cặp đã gom để chủ repo chấm tay")
    command.add_argument("--type", choices=list(kinds.ORDER), default=kinds.PERSON, help="loại node (mặc định: %(default)s)")
    command.add_argument("--out", default="out", help="thư mục có nodes.jsonl, id_map.jsonl, membership.jsonl")
    command.add_argument("--data", default="data/branch_B.jsonl", help="để in mô tả của dòng cho người chấm")
    command.add_argument("--review", default="out/review/group_pairs_sample.md")
    command.add_argument("--seed", type=int, default=1)
    command.set_defaults(run=sample.main)

    command = commands.add_parser("group-pairs", help="rút cặp trên data thật để chấm mù bằng máy")
    command.add_argument("--type", choices=list(kinds.ORDER), default=kinds.ORGANIZATION, help="loại node")
    command.add_argument("--out", default="out", help="thư mục có nodes.jsonl, id_map.jsonl")
    command.add_argument("--data", default="data/branch_B.jsonl", help="để lấy mô tả của dòng")
    command.add_argument("--to", required=True, help="thư mục chứa các file cặp; cặp đã có ở đó không rút lại")
    command.add_argument("--per", type=int, default=100, help="số cặp mỗi nhóm, mỗi phần")
    command.add_argument("--seed", type=int, default=1)
    command.add_argument("--merged", help="rút từ kết quả gom trong thư mục này thay vì mẫu tìm: để chấm cổng, hoặc "
                                           "kèm --train để dạy đúng những chỗ đang gộp")
    command.add_argument("--train", action="store_true", help="rút cặp để dạy: chỉ dòng thuộc phần chọn ngưỡng và "
                                                              "không có node nào trong các file --avoid")
    command.add_argument("--model", help="với --train: mô hình đã dạy dùng để tìm cặp khác tên khó phân biệt")
    command.add_argument("--trained-on", nargs="+", default=[], help="file cặp đã dạy: node dính tới chúng (cả trùng "
                                                                     "tên) không vào mẫu chấm cổng")
    command.add_argument("--name", default="gate", help="tên file khi dùng --merged")
    command.add_argument("--avoid", nargs="+", default=[], help="node trong các file này đã dùng để chọn ngưỡng, không vào mẫu chấm cổng")
    command.add_argument("--skip", nargs="+", default=[], help="không rút lại các cặp trong những file này")
    command.add_argument("--controls", help="thư mục Wikipedia lấy cặp đối chứng (mặc định theo loại)")
    command.add_argument("--control-count", type=int, default=16)
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.set_defaults(run=grade.draw_main)

    command = commands.add_parser("group-grade", help="chấm mù file cặp bằng Codex CLI (gửi nội dung cặp ra ngoài)")
    command.add_argument("files", nargs="+")
    command.add_argument("--model", default=grade.MODEL)
    command.add_argument("--reasoning", default=grade.REASONING)
    command.add_argument("--batch", type=int, default=grade.BATCH, help="số cặp mỗi lần gọi")
    command.add_argument("--workers", type=int, default=grade.WORKERS, help="số lần gọi chạy cùng lúc")
    command.set_defaults(run=grade.main)

    command = commands.add_parser("group-calibrate", help="chọn ngưỡng và chấm cổng bằng cặp có nhãn trên data thật")
    command.add_argument("--type", choices=list(kinds.ORDER), default=kinds.ORGANIZATION, help="loại node")
    command.add_argument("--out", default="out", help="thư mục có nodes.jsonl, id_map.jsonl")
    command.add_argument("--model", help="mô hình do group-train ghi (mặc định theo --out và loại)")
    command.add_argument("--report", help="báo cáo group-eval của đúng mô hình đó (mặc định theo --out và loại)")
    command.add_argument("--pairs", nargs="+", required=True, help="file cặp đã chấm để chọn ngưỡng")
    command.add_argument("--gate", nargs="+", default=[], help="file cặp đã chấm để chấm cổng")
    command.add_argument("--goal", type=float, default=calibrate.GOAL, help="mỗi nhóm cặp phải đúng trên mức này")
    command.add_argument("--margin", type=float, default=0.0,
                         help="khi chọn ngưỡng đòi thêm chừng này trên cặp chọn ngưỡng; cổng vẫn chấm theo --goal")
    command.add_argument("--threshold", type=float, help="dùng đúng ngưỡng đã quyết này, không tự chọn")
    command.add_argument("--lowest", type=float, default=0.5,
                         help="ngưỡng thấp nhất được gom thử và đo; nâng lên khi loại có đông node để đỡ tốn RAM")
    command.add_argument("--precision-only", action="store_true",
                         help="chọn ngưỡng và chấm cổng chỉ xét độ đúng từng nhóm cặp, không đòi tìm được ít nhất bằng cách gộp tên trùng")
    command.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    command.set_defaults(run=calibrate.main)

    command = commands.add_parser("fetch-models", help="tải model đã ghim revision")
    command.add_argument("--model", choices=[*choices, ENCODER], default="all")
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
