"""Gom node người trong out/ thành "người" (thiết kế gom node người, mục 8 và 9).

Chỉ đọc nodes.jsonl, id_map.jsonl; không đổi hai file đó. Cùng input, cùng mô hình thì ghi ra giống hệt từng byte.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from src.entity import files
from src.entity.grouping import cluster, encoder, evaluate, inputs

STATUSES = ("grouped", "single", "name_only", "test_record")
FILES = ("persons.jsonl", "membership.jsonl", "suggestions.jsonl", "grouping_summary.json")
DIGITS = 6                                  # số chữ số lẻ của điểm ghi ra


class GroupError(Exception):
    """Không gom được; thông báo nêu cách sửa."""


def _score(value):
    return None if value is None else round(float(value), DIGITS)


def assemble(items, sources, vectors, pairs, merge, hint):
    """(persons, membership, suggestions) của items đã sắp theo node_id; sources: node_id -> source_ids."""
    if not items:
        return [], [], []
    labels = cluster.agglomerate(vectors, pairs, merge)
    scores = cluster.member_scores(vectors, labels)
    members = {}
    for index, label in enumerate(labels.tolist()):
        members.setdefault(label, []).append(index)
    persons = []
    for label, found in sorted(members.items()):
        spellings = Counter(items[i].name for i in found)
        name = min(spellings, key=lambda value: (-spellings[value], value))
        persons.append({"person_id": items[label].node_id, "name": name,
                        "aliases": sorted(set(spellings) - {name}), "node_ids": [items[i].node_id for i in found],
                        "source_ids": sorted({s for i in found for s in sources[items[i].node_id]})})
    membership = []
    for item, label, score in zip(items, labels.tolist(), scores):
        status = item.status or ("grouped" if len(members[label]) > 1 else "single")
        membership.append({"node_id": item.node_id, "person_id": items[label].node_id, "status": status,
                           "score": _score(score)})
    near = [] if hint is None else cluster.suggestions(vectors, pairs, labels, hint, merge)
    suggestions = [{"person_id_a": items[a].node_id, "person_id_b": items[b].node_id, "score": _score(score)}
                   for a, b, score in near]
    return persons, membership, suggestions


def settings(model, report):
    """Ngưỡng và cách sinh ứng viên đã đo cho đúng mô hình ở thư mục model; chưa qua cổng thì không dùng."""
    try:
        measured = json.loads(Path(report).read_text("utf-8"))
        trained = json.loads((Path(model) / "train.json").read_text("utf-8"))
    except (OSError, ValueError) as error:
        raise GroupError(f"không đọc được báo cáo đo hoặc train.json: {error}") from error
    marked = measured.get("modes", {}).get(evaluate.TUNED)
    if not marked or marked.get("trained") != trained:
        raise GroupError("báo cáo đo không phải của mô hình này: chạy lại group-eval --modes mean span marked "
                         "--trained <thư mục mô hình>")
    if not measured.get("gate", {}).get("passed") or marked["merge_threshold"] is None:
        raise GroupError("mô hình chưa đạt mức yêu cầu khi đo (thiết kế mục 13.3), không dùng để gom")
    return {"merge": marked["merge_threshold"], "suggest": marked["suggest_threshold"],
            "neighbours": marked["neighbours"], "same_name": marked["same_name_candidates"],
            "pooling": trained["pooling"], "trained": trained}


def _summary(items, persons, membership, suggestions, chosen):
    counts = Counter(row["status"] for row in membership)
    grouped = [found for found in persons if len(found["node_ids"]) > 1]
    largest = sorted(grouped, key=lambda found: (-len(found["node_ids"]), found["person_id"]))[:10]
    trained = chosen["trained"]
    return {"nodes": len(items), "persons": len(persons), "persons_with_two_nodes": len(grouped),
            "status": {status: counts.get(status, 0) for status in STATUSES}, "suggestions": len(suggestions),
            "largest": [{"person_id": f["person_id"], "name": f["name"], "nodes": len(f["node_ids"])} for f in largest],
            "thresholds": {"merge": chosen["merge"], "suggest": chosen["suggest"]},
            "neighbours": chosen["neighbours"], "same_name_candidates": chosen["same_name"],
            "model": {key: trained.get(key) for key in ("base", "dump", "pooling", "seed", "epochs", "steps")}}


def group(out, model, report, device="auto", progress=print, to=None):
    """Gom các node Person trong out/, ghi bốn file của mục 9 vào to (không nêu thì vào out/). Trả nội dung
    grouping_summary.json."""
    chosen = settings(model, report)
    out = Path(out)
    nodes = files.read_rows(out / "nodes.jsonl")
    if not nodes:
        raise GroupError(f"không có {out / 'nodes.jsonl'}: chạy python -m src.entity build trước")
    items = inputs.items(nodes, files.read_rows(out / "id_map.jsonl"))
    sources = {node["node_id"]: node["source_ids"] for node in nodes}
    model_ = encoder.Encoder(evaluate.TUNED, model, device, pooling=chosen["pooling"])
    compared = evaluate.compared(items)
    vectors = np.zeros((len(items), model_.net.config.hidden_size), dtype=np.float32)
    progress(f"mã hóa {len(compared)} trên {len(items)} node người")
    vectors[compared] = model_.encode([items[i] for i in compared], progress)
    device = model_.device
    pairs = evaluate.candidates(vectors, items, chosen["neighbours"], chosen["same_name"], device)
    progress(f"{len(pairs)} cặp ứng viên, đang gom")
    persons, membership, suggestions = assemble(items, sources, vectors, pairs, chosen["merge"], chosen["suggest"])
    summary = _summary(items, persons, membership, suggestions, chosen)
    texts = (files.jsonl(persons), files.jsonl(membership), files.jsonl(suggestions),
             json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    files.write_files({Path(to or out) / name: text for name, text in zip(FILES, texts)})
    return summary


def main(args):
    try:
        summary = group(args.out, args.model, args.report, args.device,
                        progress=lambda line: print(line, flush=True), to=args.to)
    except (GroupError, encoder.EncoderError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    print(f"đã gom {summary['nodes']} node thành {summary['persons']} người "
          f"({summary['persons_with_two_nodes']} người có từ hai node); gợi ý: {summary['suggestions']} cặp")
    return 0
