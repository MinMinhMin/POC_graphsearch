"""Dựng node Person / Other từ kết quả thô của model local (thiết kế 04/12 mục 5).

Kết quả model được giữ riêng với cách quyết định, nên đổi cách quyết định không phải chạy lại model.
"""
import json
import sys
from pathlib import Path

import yaml

from contract.make_path_groups import path_levels
from src.entity import extract, files, models, names, text

PERSON, OTHER = "Person", "Other"
_ALL = tuple(models.MODELS)
DECISIONS = {"nlphust": ("nlphust",), "gliner": ("gliner",), "nli": ("nli",),
             "majority": _ALL, "any": _ALL, "all": _ALL}
NO_PATH = "(không có path)"
EXAMPLES = 5


class BuildError(Exception):
    """Không dựng được node; thông báo nêu cách sửa."""


def models_for(decision):
    return DECISIONS[decision]


def decide(decision, votes):
    """votes: model -> bool. True nghĩa là Person."""
    chosen = [votes[name] for name in models_for(decision)]
    if decision == "majority":
        return sum(chosen) >= 2
    if decision == "all":
        return all(chosen)
    return any(chosen)


def votes(records, flags, results):
    """record_id -> {model: bool} cho những model có trong results (model -> record_id -> kết quả thô)."""
    found = {}
    for record in records:
        name = text.model_input(record, flags.get(record["id"], frozenset()))[0]
        found[record["id"]] = {model: models.is_person(model, name, results[model][record["id"]])
                               for model in _ALL if model in results}
    return found


def load_all(out_dir, records, flags):
    """model -> kết quả thô, chỉ những model có kết quả đầy đủ và đúng với data này."""
    found = {name: extract.load_results(out_dir, name, records, flags) for name in _ALL}
    return {name: rows for name, rows in found.items() if rows is not None}


def _aliases(record, name):
    aka = (record.get("attrs") or {}).get("aka") or []
    values = [record.get("canonical_name"), *(record.get("aliases") or []), *([aka] if isinstance(aka, str) else aka)]
    return sorted({" ".join((value or "").split()) for value in values} - {"", name})


def assemble(records, flags, ballots, decision):
    """ballots: kết quả của votes(). -> (nodes, id_map, disagreements, summary)."""
    nodes, id_map, disagreements = [], [], []
    fixes = names.load_fixes()
    for record in sorted(records, key=lambda r: r["id"]):
        key = record["id"]
        name = names.clean_name(record, "name_noise" in flags.get(key, frozenset()), fixes)
        said = ballots[key]
        node_type = PERSON if decide(decision, said) else OTHER
        nodes.append({"node_id": key, "node_type": node_type, "name": name, "aliases": _aliases(record, name),
                      "attributes": {"type_status": "tentative", "decided_by": decision, "votes": said},
                      "source_ids": [key]})
        id_map.append({"record_id": key, "node_id": key, "method": "identity", "confidence": 1.0, "reason": "",
                       "flags": sorted(flags.get(key, ()))})
        if len(set(said.values())) > 1:
            disagreements.append({"record_id": key, "name": name, "node_type": node_type, "votes": said})
    persons = sum(node["node_type"] == PERSON for node in nodes)
    summary = {"total_records": len(nodes), "persons": persons, "others": len(nodes) - persons, "decision": decision,
               "models": sorted({name for said in ballots.values() for name in said})}
    return nodes, id_map, disagreements, summary


def write_outputs(out_dir, nodes, id_map, disagreements, summary):
    out_dir = Path(out_dir)
    files.write_files({
        out_dir / "nodes.jsonl": files.jsonl(nodes),
        out_dir / "id_map.jsonl": files.jsonl(id_map),
        out_dir / "entity" / "disagreements.jsonl": files.jsonl(disagreements),
        out_dir / "entity" / "summary.json": json.dumps(summary, ensure_ascii=False, indent=1) + "\n",
    })


def update_ontology(path, records, nodes):
    """Cập nhật record_count, path_groups, example_record_ids, tên thuộc tính; giữ chú thích đầu file."""
    path = Path(path)
    content = path.read_text(encoding="utf-8")
    header = ""
    for line in content.splitlines(keepends=True):
        if not line.startswith("#"):
            break
        header += line
    group_of = {record["id"]: path_levels((record.get("attrs") or {}).get("path")) for record in records}
    entries = yaml.safe_load(content) or []
    for entry in entries:
        mine = [node for node in nodes if node["node_type"] == entry["name"]]
        entry["record_count"] = len(mine)
        entry["path_groups"] = sorted({" › ".join(p for p in group_of[n["node_id"]] if p) or NO_PATH for n in mine})
        entry["example_record_ids"] = sorted(n["node_id"] for n in mine)[:EXAMPLES]
        entry["attributes"] = sorted({*entry["attributes"], *(key for n in mine for key in n["attributes"])})
    files.write_files({path: header + yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=1000)})


def _extract_missing(args, records, flags):
    results = load_all(args.out, records, flags)
    for name in models_for(args.decision):
        if name in results:
            continue
        print(f"chưa có kết quả của {models.MODELS[name].title} cho data này: chạy extract", flush=True)
        argv = ["extract", "--model", name, "--data", str(args.data), "--record-flags", str(args.record_flags),
                "--out", str(args.out), "--device", args.device]
        if args.cache_dir:
            argv += ["--cache-dir", str(args.cache_dir)]
        if args.batch_size:
            argv += ["--batch-size", str(args.batch_size)]
        if extract.spawn(argv, lambda line: print(line, flush=True)):
            raise BuildError(f"không chạy được {models.MODELS[name].title}; xem lỗi phía trên")
        rows = extract.load_results(args.out, name, records, flags)
        if rows is None:
            raise BuildError(f"{models.MODELS[name].title} không cho đủ kết quả cho data này")
        results[name] = rows
    return results


def run(args):
    records = extract.load_records(args.data)
    flags = extract.read_flags(args.record_flags)
    results = _extract_missing(args, records, flags)
    nodes, id_map, disagreements, summary = assemble(records, flags, votes(records, flags, results), args.decision)
    write_outputs(args.out, nodes, id_map, disagreements, summary)
    if args.update_ontology:
        update_ontology(Path(args.ontology) / "node_types.yaml", records, nodes)
    print(f"{summary['total_records']} bản ghi -> {summary['persons']} Person, {summary['others']} Other "
          f"(quyết định theo {args.decision}; {len(disagreements)} bản ghi các model bất đồng) -> {args.out}")


def main(args):
    try:
        run(args)
    except (BuildError, extract.InputError, models.ModelError, OSError, KeyError, ValueError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0
