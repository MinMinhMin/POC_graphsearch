"""Đọc input, ghép các bước, ghi output (thiết kế mục 6.2, 6.7)."""
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

from contract import ids
from contract.make_path_groups import path_levels, read_jsonl, read_path_groups
from contract.validate import read_record_flags
from src.entity import cache, certify, files, levels, llm, models, names, signals

CERTIFIED = Path(__file__).resolve().parent / "certified.yaml"
SENTENCE_LIMIT = 400      # độ dài câu đầu mô tả đưa cho model
DESCRIPTION_LIMIT = 400   # độ dài đoạn mô tả gửi cho LLM
STAGES = ("cheap", "model", "llm")
NO_PATH = "(không có path)"
EXAMPLES = 5


class BuildError(Exception):
    """Input không dựng được node; thông báo nêu cách sửa."""


@dataclass(frozen=True)
class Context:
    group_types: dict        # (cấp1, cấp2) -> loại node
    flags: dict              # record_id -> signals.RecordFlag
    fixes: dict              # record_id -> tên sửa tay
    declared: frozenset      # loại khai trong node_types.yaml


@dataclass
class Item:
    record: dict
    name: str
    flag: signals.RecordFlag
    stages: dict             # chặng -> levels.Decision sau chặng đó
    llm: dict | None = None  # câu trả lời của LLM, kể cả khi không đổi được mức

    @property
    def id(self):
        return self.record["id"]

    @property
    def group(self):
        return path_levels((self.record.get("attrs") or {}).get("path"))

    @property
    def decision(self):
        return next(self.stages[stage] for stage in reversed(STAGES) if stage in self.stages)


@dataclass
class Output:
    nodes: list
    id_map: list
    records: list
    review: list
    strata: dict


def load_context(path_groups, record_flags, ontology, fixes=None):
    try:
        rows = read_path_groups(path_groups)
        flags = {
            row["record_id"]: signals.RecordFlag(
                frozenset(x for x in (row.get("flags") or "").split("|") if x), (row.get("node_type") or "").strip())
            for row in read_record_flags(record_flags)
        }
        declared = yaml.safe_load((Path(ontology) / "node_types.yaml").read_text(encoding="utf-8")) or []
        return Context(
            {(r["level1"], r["level2"]): r["node_type"] for r in rows}, flags,
            names.load_fixes() if fixes is None else fixes, frozenset(item["name"] for item in declared))
    except (OSError, KeyError, ValueError, yaml.YAMLError) as error:
        raise BuildError(f"không đọc được input: {error!r}") from error


def load_records(path):
    """Bản ghi sắp theo id."""
    try:
        records = sorted(read_jsonl(path), key=lambda r: r["id"])
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise BuildError(f"không đọc được data {path}: {error!r}") from error
    repeated = [key for key, count in Counter(r["id"] for r in records).items() if count > 1]
    if repeated:
        raise BuildError(f"data có {len(repeated)} record id lặp lại, ví dụ {repeated[:3]}")
    return records


def group_problems(records, context):
    """Nhóm chưa có loại, hoặc loại chưa khai báo; rỗng nghĩa là dựng được."""
    problems = []
    groups = Counter(path_levels((r.get("attrs") or {}).get("path")) for r in records)
    for group, count in sorted(groups.items()):
        node_type = context.group_types.get(group)
        where = f"level1={group[0]!r}, level2={group[1]!r} ({count} bản ghi)"
        if not node_type or node_type == "unknown":
            problems.append(f"nhóm chưa có loại trong path_groups.csv: {where}")
        elif node_type not in context.declared:
            problems.append(f"loại {node_type} chưa khai trong node_types.yaml: {where}")
    present = {r["id"] for r in records}
    for record_id, flag in sorted(context.flags.items()):
        if record_id in present and flag.node_type and flag.node_type not in context.declared:
            problems.append(f"loại {flag.node_type} chưa khai trong node_types.yaml: record_flags.csv {record_id}")
    return problems


def _sentence(item):
    """Câu đầu mô tả dùng cho model cục bộ."""
    return signals.first_sentence(_description(item, None))[:SENTENCE_LIMIT]


def _description(item, limit):
    """Đoạn đầu mô tả; bỏ mô tả của bản ghi bị cờ lệch tên."""
    if signals.MISMATCH_FLAG in item.flag.flags:
        return ""
    return signals.description(item.record)[:limit]


def _llm_input(item):
    attrs = item.record.get("attrs") or {}
    return {"id": item.id, "name": item.name, "path": attrs.get("path") or "", "dang": attrs.get("dang") or "",
            "description": _description(item, DESCRIPTION_LIMIT)}


def _adjudicate(items, adjudicator):
    """Hỏi LLM về các bản ghi mức C; bản ghi liên quan người hỏi trước để trần lượt gọi ưu tiên node người."""
    targets = sorted((item for item in items if item.decision.level == "C"),
                     key=lambda i: (not any("Person" in s.types for s in i.decision.signals), i.id))
    verdicts = adjudicator.classify([_llm_input(item) for item in targets])
    for item in targets:
        item.llm = verdicts.get(item.id)
        if item.llm:
            extra = llm.llm_signal(item.llm)
            item.stages["llm"] = levels.decide([*item.decision.signals, extra]) if extra else item.decision


def analyze(records, context, model=None, adjudicator=None, progress=None):
    """Item cho mỗi bản ghi, theo thứ tự id. model (models.Runner) hoặc adjudicator (llm.Adjudicator)
    là None thì bỏ chặng tương ứng."""
    items = []
    for record in sorted(records, key=lambda r: r["id"]):
        flag = context.flags.get(record["id"], signals.RecordFlag())
        name = names.clean_name(record, "name_noise" in flag.flags, context.fixes)
        group_type = context.group_types[path_levels((record.get("attrs") or {}).get("path"))]
        found = signals.cheap_signals(record, name, group_type, flag)
        items.append(Item(record, name, flag, {"cheap": levels.decide(found)}))
    if model:
        targets = [item for item in items if item.stages["cheap"].level not in ("E1", "E2")]
        found = model.run([(item.name, _sentence(item)) for item in targets], progress)
        for item, extra in zip(targets, found, strict=True):
            item.stages["model"] = levels.decide([*item.stages["cheap"].signals, *extra])
    if adjudicator:
        _adjudicate(items, adjudicator)
    return items


def signal_texts(decision):
    return sorted(f"{s.source}:{'|'.join(sorted(s.types))}" for s in decision.signals)


def _other_names(record):
    aka = (record.get("attrs") or {}).get("aka") or []
    return [record.get("canonical_name") or "", *(record.get("aliases") or []),
            *([aka] if isinstance(aka, str) else aka)]


def _node(items, confirmed):
    """Node của một nhóm bản ghi (hiện mỗi nhóm một bản ghi)."""
    head = items[0]
    decision = head.decision
    stratum = f"{decision.node_type}/{decision.level}"
    others = {names.collapse(value) for item in items for value in _other_names(item.record)}
    others |= {item.name for item in items}
    return {
        "node_id": ids.node_id(item.id for item in items),
        "node_type": decision.node_type,
        "name": head.name,
        "aliases": sorted(others - {"", head.name}),
        "attributes": {
            "type_status": "confirmed" if stratum in confirmed and decision.level != "C" else "tentative",
            "type_level": decision.level,
            "type_signals": signal_texts(decision),
        },
        "source_ids": sorted(item.id for item in items),
    }


def assemble(items, confirmed=frozenset()):
    """Output từ các Item. confirmed: tập tầng 'Loại/Mức' đã được chứng nhận."""
    nodes, id_map, record_rows, review = [], [], [], []
    strata = Counter()
    confirmed_records = 0
    for item in items:
        decision = item.decision
        node = _node([item], confirmed)
        nodes.append(node)
        flags = set(item.flag.flags)
        if decision.level == "C":
            flags.add("type_conflict")
            entry = {"kind": "type_conflict", "record_id": item.id, "node_type": decision.node_type,
                     "signals": signal_texts(decision)}
            review.append({**entry, "llm": item.llm} if item.llm else entry)
        id_map.append({"record_id": item.id, "node_id": node["node_id"], "method": "identity", "confidence": 1.0,
                       "reason": "", "flags": sorted(flags)})
        record_rows.append({"record_id": item.id, "node_type": decision.node_type, "type_level": decision.level})
        strata[f"{decision.node_type}/{decision.level}"] += 1
        confirmed_records += node["attributes"]["type_status"] == "confirmed"
    summary = {
        "total_records": len(record_rows),
        "confirmed_records": confirmed_records,
        "strata": {key: {"records": count, "confirmed": key in confirmed and not key.endswith("/C")}
                   for key, count in sorted(strata.items())},
    }
    return Output(sorted(nodes, key=lambda n: n["node_id"]), id_map, record_rows, review, summary)


def write_outputs(output, out_dir, extra=None):
    out_dir = Path(out_dir)
    strata = {**output.strata, **(extra or {})}
    files.write_files({
        out_dir / "nodes.jsonl": files.jsonl(output.nodes),
        out_dir / "id_map.jsonl": files.jsonl(output.id_map),
        out_dir / "entity" / "records.jsonl": files.jsonl(output.records),
        out_dir / "entity" / "review.jsonl": files.jsonl(output.review),
        out_dir / "entity" / "strata.json": json.dumps(strata, ensure_ascii=False, indent=1) + "\n",
    })


def update_ontology(path, items, nodes):
    """Cập nhật record_count, path_groups, example_record_ids; giữ dòng chú thích đầu file."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    header = ""
    for line in text.splitlines(keepends=True):
        if not line.startswith("#"):
            break
        header += line
    by_id = {item.id: item for item in items}
    members, groups = {}, {}
    for node in nodes:
        for record_id in node["source_ids"]:
            members.setdefault(node["node_type"], []).append(record_id)
            label = " › ".join(part for part in by_id[record_id].group if part) or NO_PATH
            groups.setdefault(node["node_type"], set()).add(label)
    entries = yaml.safe_load(text) or []
    for entry in entries:
        found = members.get(entry["name"], [])
        entry["record_count"] = len(found)
        entry["path_groups"] = sorted(groups.get(entry["name"], ()))
        entry["example_record_ids"] = sorted(found)[:EXAMPLES]
    files.write_files({path: header + yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=1000)})


def _progress(stage, done, total):
    print(f"  {stage}: {done}/{total}", flush=True)


def _adjudicator(args):
    """(llm.Adjudicator hoặc None, khóa phiên bản của LLM)."""
    if args.llm == "off":
        return None, {"llm_key": "none", "llm_merge_key": "none"}
    settings = llm.load_settings(args.env)
    transport = None
    if args.llm == "on":
        if not settings.configured:
            raise BuildError("--llm on cần CLOUD_BASE_URL và CLOUD_API_KEY (trong .env hoặc biến môi trường)")
        transport = llm.http_transport(settings)
    store = cache.JsonlCache(args.llm_cache or Path(args.out) / "entity" / "llm_cache.jsonl")
    keys = {"llm_key": llm.llm_key(settings, "type"), "llm_merge_key": llm.llm_key(settings, "pair")}
    return llm.Adjudicator(settings, store, transport, args.llm_max_calls), keys


def _report_llm(adjudicator):
    stats = adjudicator.stats
    print(f"LLM: {stats['calls']} lượt gọi, {stats['answered']} câu trả lời mới, {stats['cached']} lấy từ cache, "
          f"{stats['failed']} hỏng, {stats['over_budget']} chưa hỏi vì hết trần hoặc ngừng gọi")
    if adjudicator.last_error:
        print(f"LLM lỗi gần nhất: {adjudicator.last_error}")


def run(args):
    context = load_context(args.path_groups, args.record_flags, args.ontology)
    records = load_records(args.data)
    problems = group_problems(records, context)
    if problems:
        raise BuildError("\n".join(problems))
    model, model_key = None, "none"
    if not args.no_model:
        predictor = models.GlinerPredictor(args.device, args.batch_size)
        model = models.Runner(predictor, cache.JsonlCache(args.cache or Path(args.out) / "entity" / "model_cache.jsonl"))
        model_key = models.model_key()
    adjudicator, keys = _adjudicator(args)
    items = analyze(records, context, model, adjudicator, _progress)
    keys = {"model_key": model_key, **keys}
    versions = certify.versions(args.path_groups, args.record_flags, **keys)
    output = assemble(items, certify.confirmed_strata(certify.load_certified(args.certified), versions))
    write_outputs(output, args.out, {**keys, "rule_versions": versions})
    if args.update_ontology:
        update_ontology(Path(args.ontology) / "node_types.yaml", items, output.nodes)
    if model:
        peak = predictor.peak_memory_mb() if hasattr(predictor, "peak_memory_mb") else None
        print(f"model: {model.stats['predicted']} văn bản mới, {model.stats['cached']} lấy từ cache, "
              f"{model.stats['seconds']:.0f} giây" + (f", đỉnh GPU {peak} MB" if peak else ""))
    if adjudicator:
        _report_llm(adjudicator)
    print(f"{output.strata['total_records']} bản ghi -> {len(output.nodes)} node, "
          f"{output.strata['confirmed_records']} bản ghi đã chốt, {len(output.review)} mục chờ xét ({args.out})")


def main(args):
    try:
        run(args)
    except (BuildError, models.ModelError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0
