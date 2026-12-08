"""Chọn ngưỡng gộp và chấm cổng bằng cặp có nhãn trên data thật (kế hoạch gom tổ chức).

group-eval đo trên Wikipedia; số đó không nói trước được độ đúng trên data của mình. Lệnh này gom data thật bằng đúng
mô hình và cách sinh ứng viên của báo cáo đó, chọn ngưỡng trên cặp phần "chọn ngưỡng", chấm cổng trên cặp rút riêng, rồi
ghi lại vào báo cáo. Số Wikipedia giữ ở wiki_merge_threshold, wiki_suggest_threshold và wiki_gate.
"""
import json
import sys
from pathlib import Path

import numpy as np

from src.entity import files, kinds
from src.entity.grouping import cluster, encoder, evaluate, grade, inputs, realpairs

GOAL = 0.85                                                    # mỗi nhóm cặp phải đúng trên mức này
GRID = tuple(round(0.50 + 0.005 * step, 3) for step in range(95))       # 0,50 … 0,97
BAND = 0.05                                                    # gợi ý: các cặp cụm ngay dưới ngưỡng gộp


def grouped_real(out, model, marked, pooling, kind, device="auto", progress=print, lowest=GRID[0]):
    """(items, chuỗi lần gộp) của data thật theo đúng mô hình và cách sinh ứng viên đã nêu."""
    import torch
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    out = Path(out)
    items = inputs.items(files.read_rows(out / "nodes.jsonl"), files.read_rows(out / "id_map.jsonl"), kind)
    if not items:
        raise ValueError(f"chưa có node {kind} trong {out}")
    net = encoder.Encoder(evaluate.TUNED, model, device, pooling=pooling)
    chosen = evaluate.compared(items)
    vectors = np.zeros((len(items), net.net.config.hidden_size), dtype=np.float32)
    progress(f"mã hóa {len(chosen)} node")
    vectors[chosen] = net.encode([items[i] for i in chosen])
    pairs = evaluate.candidates(vectors, items, marked["neighbours"], marked["same_name_candidates"], device)
    progress(f"{len(pairs)} cặp ứng viên, đang gom")
    return items, cluster.merges(vectors, pairs, lowest)


def leakage(out, kind, trained, rows):
    """Số node đã dạy (từ trained["pair_files"]); có node nào của rows (cặp đo) dính tới chúng thì ValueError."""
    out = Path(out)
    items = inputs.items(files.read_rows(out / "nodes.jsonl"), files.read_rows(out / "id_map.jsonl"), kind)
    used = realpairs.teachable(grade.labelled(trained["pair_files"]), items,
                               grade.nodes_of(trained.get("measured_files") or ()))
    taught = {node for _, a, b, _ in used for node in (a, b)}
    shared = realpairs.tainted(items, taught) & {node for _, a, b, _ in rows for node in (a, b)}
    if shared:
        raise ValueError(f"{len(shared)} node trong file đo bị lẫn với cặp đã dạy (chung dòng, tên dòng, câu hoặc tên): "
                         "số đo sẽ cao giả, không đo")
    return {"training_nodes": len(taught), "shared_with_measuring": 0}


def _weakest(measured):
    shares = {name: row["precision"] for name, row in measured["groups"].items() if row["precision"] is not None}
    return list(min(shares.items(), key=lambda found: found[1])) if shares else None


def said(measured):
    parts = [f"{name} {row['precision']:.0%} ({row['right']}/{row['right'] + row['wrong']})"
             for name, row in measured["groups"].items() if row["precision"] is not None]
    return "; ".join(parts) + f"; cặp đúng tìm ra {measured['found']}/{measured['same']} (gộp tên trùng: " \
        f"{measured['found_by_name']})"


def run(out, model, report, pairs, gate=(), kind=kinds.ORGANIZATION, goal=GOAL, device="auto", progress=print,
        margin=0.0, threshold=None, require_found=True, lowest=GRID[0]):
    """Ngưỡng được chọn sao cho mọi nhóm trên cặp chọn ngưỡng đúng quá goal + margin; cổng chấm đúng mức goal.

    threshold: ngưỡng người dùng đã quyết, dùng thay cho ngưỡng tự chọn. require_found False: chọn ngưỡng và chấm cổng
    chỉ xét độ đúng từng nhóm, không đòi tìm được ít nhất bằng cách gộp tên trùng. lowest: mức thấp nhất được gom thử
    và đo; gom tới mức thấp tốn rất nhiều RAM khi một loại có đông node."""
    grid = tuple(level for level in GRID if level >= lowest)
    if not grid or (threshold is not None and threshold < grid[0]):
        raise ValueError(f"ngưỡng {threshold} thấp hơn mức thấp nhất được đo ({lowest})")
    result = json.loads(Path(report).read_text("utf-8"))
    trained = json.loads((Path(model) / "train.json").read_text("utf-8"))
    marked = result["modes"][evaluate.TUNED]
    if marked.get("trained") != trained:
        raise ValueError("báo cáo đo không phải của mô hình này: chạy group-eval trước")
    clean = None
    if trained.get("pair_files") is not None:
        clean = leakage(out, kind, trained, grade.labelled([*pairs, *gate]))
    items, sequence = grouped_real(out, model, marked, trained["pooling"], kind, device, progress, grid[0])

    def at(threshold, rows):
        return realpairs.measure(items, cluster.labels_at(len(items), sequence, threshold), rows)

    rows = grade.labelled(pairs)
    table = [(threshold, at(threshold, rows)) for threshold in grid]
    chosen = realpairs.choose(table, goal + margin, require_found) if threshold is None else threshold
    for level, measured in table[::10]:
        progress(f"  {level:.2f}: {said(measured)}")
    marked.setdefault("wiki_merge_threshold", marked.get("merge_threshold"))
    marked.setdefault("wiki_suggest_threshold", marked.get("suggest_threshold"))
    result.setdefault("wiki_gate", result.get("gate"))
    marked["merge_threshold"] = chosen
    marked["suggest_threshold"] = None if chosen is None else round(chosen - BAND, 3)
    tested = at(chosen, grade.labelled(gate)) if gate and chosen is not None else None
    passed = tested is not None and realpairs.reaches(tested, goal, require_found)
    shown = tested or (None if chosen is None else at(chosen, rows))
    result["gate"] = {"passed": passed, "basis": "cặp trên data thật, nhãn máy (Codex)", "goal": goal,
                      "found_condition": require_found, "weakest": None if shown is None else _weakest(shown)}
    result["real"] = {"goal": goal, "margin": margin, "threshold": chosen, "fixed_threshold": threshold is not None,
                      "found_condition": require_found, **({} if clean is None else {"leakage": clean}),
                      "calibration": {"files": [Path(p).name for p in pairs],
                                      "at_threshold": None if chosen is None else at(chosen, rows),
                                      "curve": [[t, measured] for t, measured in table[::5]]},
                      "gate": {"files": [Path(p).name for p in gate], "measured": tested}}
    files.write_files({Path(report): json.dumps(result, ensure_ascii=False, indent=1) + "\n"})
    if chosen is None:
        progress(f"không ngưỡng nào đạt trên {goal + margin:.0%} ở mọi nhóm"
                 + (" mà vẫn tìm được ít nhất bằng cách gộp tên trùng" if require_found else ""))
    else:
        progress(f"ngưỡng {chosen}: {said(at(chosen, rows))}")
        if tested is not None:
            progress(f"cổng {'ĐẠT' if passed else 'KHÔNG ĐẠT'}: {said(tested)}")
    return result


def main(args):
    try:
        run(args.out, args.model or kinds.model_dir(args.out, args.type),
            args.report or kinds.eval_report(args.out, args.type), args.pairs, args.gate, args.type, args.goal,
            args.device, progress=lambda line: print(line, flush=True), margin=args.margin, threshold=args.threshold,
            require_found=not args.precision_only, lowest=args.lowest)
    except (encoder.EncoderError, grade.GradeError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    return 0
