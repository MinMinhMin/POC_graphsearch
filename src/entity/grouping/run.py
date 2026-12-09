"""Gom node người trong out/ thành "người" (thiết kế gom node người, mục 8 và 9).

Chỉ đọc nodes.jsonl, id_map.jsonl; không đổi hai file đó. Cùng input, cùng mô hình thì ghi ra giống hệt từng byte.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from src.entity import files, kinds
from src.entity.grouping import cluster, encoder, evaluate, inputs

STATUSES = ("grouped", "single", "name_only", "test_record")
FILES = kinds.group_files(kinds.PERSON)
DIGITS = 6                                  # số chữ số lẻ của điểm ghi ra
ALONE = {"merge": None, "suggest": None, "neighbours": None, "same_name": None, "trained": {}, "merged": False}


class GroupError(Exception):
    """Không gom được; thông báo nêu cách sửa."""


def files_of(kind):
    """Bốn file kết quả gom của một loại (người giữ tên cũ)."""
    return kinds.group_files(kind)


def _score(value):
    return None if value is None else round(float(value), DIGITS)


def assemble(items, sources, vectors, pairs, merge, hint, id_key="person_id"):
    """(nhóm, membership, suggestions) của items đã sắp theo node_id; sources: node_id -> source_ids.

    id_key: tên khóa mã nhóm trong các dòng ghi ra (person_id, organization_id, location_id)."""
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
        persons.append({id_key: items[label].node_id, "name": name,
                        "aliases": sorted(set(spellings) - {name}), "node_ids": [items[i].node_id for i in found],
                        "source_ids": sorted({s for i in found for s in sources[items[i].node_id]})})
    membership = []
    for item, label, score in zip(items, labels.tolist(), scores):
        status = item.status or ("grouped" if len(members[label]) > 1 else "single")
        membership.append({"node_id": item.node_id, id_key: items[label].node_id, "status": status,
                           "score": _score(score)})
    near = [] if hint is None else cluster.suggestions(vectors, pairs, labels, hint, merge)
    suggestions = [{f"{id_key}_a": items[a].node_id, f"{id_key}_b": items[b].node_id, "score": _score(score)}
                   for a, b, score in near]
    return persons, membership, suggestions


def settings(model, report, accept_failed_gate=False):
    """Ngưỡng và cách sinh ứng viên đã đo cho đúng mô hình ở thư mục model; chưa qua cổng thì không dùng.

    accept_failed_gate: người dùng chấp nhận một mô hình chưa qua cổng. Chỉ bỏ qua kết luận của cổng; mô hình phải vẫn
    đúng là mô hình của báo cáo và phải có ngưỡng gộp. Việc chấp nhận được ghi lại trong kết quả (khóa "gate")."""
    try:
        measured = json.loads(Path(report).read_text("utf-8"))
        trained = json.loads((Path(model) / "train.json").read_text("utf-8"))
    except (OSError, ValueError) as error:
        raise GroupError(f"không đọc được báo cáo đo hoặc train.json: {error}") from error
    marked = measured.get("modes", {}).get(evaluate.TUNED)
    if not marked or marked.get("trained") != trained:
        raise GroupError("báo cáo đo không phải của mô hình này: chạy lại group-eval --modes mean span marked "
                         "--trained <thư mục mô hình>")
    gate = measured.get("gate", {})
    if marked["merge_threshold"] is None or not (gate.get("passed") or accept_failed_gate):
        raise GroupError("mô hình chưa đạt mức yêu cầu khi đo (thiết kế mục 13.3), không dùng để gom")
    found = {"merge": marked["merge_threshold"], "suggest": marked["suggest_threshold"],
             "neighbours": marked["neighbours"], "same_name": marked["same_name_candidates"],
             "pooling": trained["pooling"], "trained": trained}
    if not gate.get("passed"):
        found["gate"] = {"passed": False, "accepted_by_user": True, "weakest": gate.get("weakest")}
    return found


def _summary(items, persons, membership, suggestions, chosen, kind=kinds.PERSON):
    counts = Counter(row["status"] for row in membership)
    grouped = [found for found in persons if len(found["node_ids"]) > 1]
    key = kinds.KINDS[kind].id_key
    largest = sorted(grouped, key=lambda found: (-len(found["node_ids"]), found[key]))[:10]
    trained = chosen["trained"]
    found = {} if kind == kinds.PERSON else {"kind": kind}
    found |= {"gate": chosen["gate"]} if "gate" in chosen else {}
    found |= {} if chosen.get("merged", True) else {"merged": False}
    return {**found, "nodes": len(items), "persons": len(persons), "persons_with_two_nodes": len(grouped),
            "status": {status: counts.get(status, 0) for status in STATUSES}, "suggestions": len(suggestions),
            "largest": [{key: f[key], "name": f["name"], "nodes": len(f["node_ids"])} for f in largest],
            "thresholds": {"merge": chosen["merge"], "suggest": chosen["suggest"]},
            "neighbours": chosen["neighbours"], "same_name_candidates": chosen["same_name"],
            "model": {key: trained.get(key) for key in ("base", "dump", "pooling", "seed", "epochs", "steps")}}


def group(out, model, report, device="auto", progress=print, to=None, kind=kinds.PERSON, accept_failed_gate=False,
          merge=True):
    """Gom các node của một loại trong out/, ghi bốn file của mục 9 vào to (không nêu thì vào out/). Trả nội dung
    grouping_summary.json của loại đó.

    merge=False: không gộp gì, mỗi node là một nhóm (mã nhóm là mã node); không cần mô hình hay báo cáo đo. Vẫn ghi đủ
    bốn file để các bước sau (quan hệ) dùng như thường."""
    chosen = settings(model, report, accept_failed_gate) if merge else ALONE
    out = Path(out)
    nodes = files.read_rows(out / "nodes.jsonl")
    if not nodes:
        raise GroupError(f"không có {out / 'nodes.jsonl'}: chạy python -m src.entity build trước")
    items = inputs.items(nodes, files.read_rows(out / "id_map.jsonl"), kind)
    if not items:
        raise GroupError(f"chưa có node {kind} trong {out / 'nodes.jsonl'}: chạy python -m src.entity build --types "
                         f"{kind} (hoặc thêm loại này vào các loại đang dựng)")
    sources = {node["node_id"]: node["source_ids"] for node in nodes}
    if merge:
        model_ = encoder.Encoder(evaluate.TUNED, model, device, pooling=chosen["pooling"])
        compared = evaluate.compared(items)
        vectors = np.zeros((len(items), model_.net.config.hidden_size), dtype=np.float32)
        progress(f"mã hóa {len(compared)} trên {len(items)} node {kinds.KINDS[kind].local_entity}")
        vectors[compared] = model_.encode([items[i] for i in compared], progress)
        device = model_.device
        pairs = evaluate.candidates(vectors, items, chosen["neighbours"], chosen["same_name"], device)
        progress(f"{len(pairs)} cặp ứng viên, đang gom")
        floor = chosen["merge"]
    else:
        vectors, pairs, floor = np.zeros((len(items), 1), dtype=np.float32), np.zeros((0, 2), dtype=np.int64), 1.0
    persons, membership, suggestions = assemble(items, sources, vectors, pairs, floor, chosen["suggest"],
                                                kinds.KINDS[kind].id_key)
    summary = _summary(items, persons, membership, suggestions, chosen, kind)
    texts = (files.jsonl(persons), files.jsonl(membership), files.jsonl(suggestions),
             json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    files.write_files({Path(to or out) / name: text for name, text in zip(files_of(kind), texts)})
    return summary


def main(args):
    if args.no_merge and (args.model or args.report or args.accept_failed_gate):
        print("lỗi: --no-merge không gộp gì nên không đi cùng --model, --report hay --accept-failed-gate",
              file=sys.stderr)
        return 1
    try:
        model = args.model or kinds.model_dir(args.out, args.type)
        report = args.report or kinds.eval_report(args.out, args.type)
        summary = group(args.out, model, report, args.device, progress=lambda line: print(line, flush=True),
                        to=args.to, kind=args.type, accept_failed_gate=args.accept_failed_gate,
                        merge=not args.no_merge)
        if "gate" in summary:
            print("lưu ý: mô hình chưa qua cổng đo; gom theo chấp nhận của người dùng "
                  f"(nhóm yếu nhất: {summary['gate']['weakest']})", flush=True)
    except (GroupError, encoder.EncoderError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    word = kinds.KINDS[args.type].local_entity
    print(f"đã {'tách riêng' if args.no_merge else 'gom'} {summary['nodes']} node thành {summary['persons']} {word} "
          f"({summary['persons_with_two_nodes']} {word} có từ hai node); gợi ý: {summary['suggestions']} cặp")
    return 0
