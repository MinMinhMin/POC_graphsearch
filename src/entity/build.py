"""Dựng node từ kết quả tách tên của một model, hoặc bản kết hợp hai model (thiết kế tách node người).

Mỗi tên tìm được là một node có loại (người, tổ chức, địa điểm). Bản ghi mà không node nào đại diện được thì giữ một
node Other của nó. Không gộp node giữa các bản ghi.
"""
import json
import re
import sys
from pathlib import Path

import yaml

from contract import ids
from contract.make_path_groups import path_levels
from src.entity import combine, extract, files, kinds, models, names, text
from src.entity.combine import Person

PERSON, OTHER = kinds.PERSON, "Other"
COMBINED = "combined"
CHOICES = (*models.MODELS, COMBINED)
NAME_FIELD = "canonical_name"
_TRIM = " \t.,;:!?()[]{}\"'“”‘’«»-–—/|&+*"
_PRONOUNS = frozenset(
    "ông bà anh chị cô chú bác em cụ bé cậu dì mợ thím họ người ta mình nó hắn ngài chàng nàng vị thầy ấy này đó kia"
    .split())
_TITLE_ONLY = frozenset(title.casefold() for title in names.TITLES)
_QUALIFIER = re.compile(r"\s*\(([^()]+)\)")
NO_PATH = "(không có path)"
EXAMPLES = 5


class BuildError(Exception):
    """Không dựng được node; thông báo nêu cách sửa."""


def is_name(value):
    """Chuỗi chỉ gồm đại từ, danh xưng hoặc một chức danh trơn thì không phải tên của ai."""
    folded = ids.normalize_name(value)
    return folded not in _TITLE_ONLY and not all(word in _PRONOUNS for word in folded.split())


def title(choice):
    return "Kết hợp NlpHUST + GLiNER" if choice == COMBINED else models.MODELS[choice].title


def needed(choice):
    """Các model phải chạy cho một lựa chọn."""
    return tuple(models.MODELS) if choice == COMBINED else (choice,)


def model_directory(out_dir, model):
    return Path(out_dir) / "models" / model


def _span(segment, start, end):
    """(tên, đầu, cuối) sau khi bỏ dấu câu hai đầu; None nếu không còn gì giống một tên."""
    while start < end and segment[start] in _TRIM:
        start += 1
    while end > start and segment[end - 1] in _TRIM:
        end -= 1
    value = segment[start:end]
    return (value, start, end) if len(value) >= 2 and any(c.isalpha() for c in value) else None


def _qualifier(segment, end):
    """Cụm trong ngoặc đứng ngay sau vị trí end (chỉ cách khoảng trắng), viết " (…)"; rỗng nếu không có."""
    found = _QUALIFIER.match(segment, end)
    inner = " ".join(found.group(1).split()) if found else ""
    return f" ({inner})" if inner else ""


def mentions_of(record, flags, model, raws, kind):
    """Các node của một loại trong một bản ghi, theo thứ tự trường rồi vị trí. Cùng một chuỗi tên thì là một node.

    Tổ chức và địa điểm đứng trong tên dòng mà liền sau là một cụm trong ngoặc thì tên node kèm cụm đó (thiết kế
    nhiều loại node, mục 4); vị trí tô vẫn chỉ là tên."""
    found = {}
    for (source, segment), raw in zip(text.segments(record, flags), raws, strict=True):
        for start, end, score in sorted(models.spans_of(model, raw, kind)):
            cleaned = _span(segment, start, min(end, len(segment)))
            if not cleaned:
                continue
            value, start, end = cleaned
            if kind == PERSON and not is_name(value):
                continue
            key = ids.normalize_name(value)
            name = value + (_qualifier(segment, end) if kind != PERSON and source == NAME_FIELD else "")
            person = found.setdefault(key, Person(name, source, score))
            person.score = max(person.score, score)
            person.mentions.append({"field": source, "start": start, "end": end, "text": segment, "score": score})
    return list(found.values())


def persons(record, flags, model, raws):
    """Các người trong một bản ghi, theo thứ tự trường rồi vị trí. Cùng một chuỗi tên thì là một người."""
    return mentions_of(record, flags, model, raws, PERSON)


def _metadata(record):
    """Metadata của bản ghi, trừ mô tả (đã nằm trong mentions và data gốc)."""
    attrs = {key: value for key, value in (record.get("attrs") or {}).items() if key != "description"}
    return {NAME_FIELD: record.get(NAME_FIELD), "aliases": record.get("aliases") or [], **attrs}


def _other_names(record, name, with_canonical):
    aka = (record.get("attrs") or {}).get("aka") or []
    values = [*(record.get("aliases") or []), *([aka] if isinstance(aka, str) else aka)]
    if with_canonical:
        values.append(record.get(NAME_FIELD))
    return sorted({" ".join((value or "").split()) for value in values} - {"", name})


def _node(node_id, node_type, name, aliases, record, attributes):
    return {"node_id": node_id, "node_type": node_type, "name": name, "aliases": aliases,
            "attributes": {"type_status": "tentative", **attributes, "record": _metadata(record)},
            "source_ids": [record["id"]]}


def _people(record, flags, results, model, drop_gliner_roles):
    """(người của một bản ghi, số cụm vai trò đã bỏ)."""
    if model != COMBINED:
        return persons(record, flags, model, results[record["id"]]), 0
    found = [persons(record, flags, name, results[name][record["id"]]) for name in models.MODELS]
    people = combine.combine(*found, text.segments(record, flags))
    if not drop_gliner_roles:
        return people, 0
    kept = [p for p in people if not combine.is_gliner_role(p.name, p.aliases, p.found_by)]
    return kept, len(people) - len(kept)


def _entities(record, flags, results, model, drop_gliner_roles, types):
    """({loại: [node của loại đó]}, số cụm vai trò đã bỏ). Người dựng như cũ; loại khác chỉ từ NlpHUST."""
    found, gone = {}, 0
    for kind in types:
        if kind == PERSON:
            found[kind], gone = _people(record, flags, results, model, drop_gliner_roles)
        else:
            found[kind] = mentions_of(record, flags, model, results[record["id"]], kind)
    return found, gone


def _subject(found, types, row_name):
    """(node chủ của bản ghi hoặc None, bản ghi có cần node Other làm chủ không), theo thiết kế mục 4.

    Có người trong tên dòng thì luật người như cũ (đúng một: chủ; từ hai: không có chủ). Không có người thì các loại
    khác xét: đúng một trong tên dòng: chủ. Còn lại, nếu đúng một node có loại (tìm ở trường nào cũng được) mang chính
    tên dòng thì node đó làm chủ, để một thực thể không thành hai node; không thì bản ghi có node Other."""
    in_name = {kind: [e for e in found[kind] if e.mentions[0]["field"] == NAME_FIELD] for kind in found}
    people = in_name.get(PERSON, [])
    if people:
        return (people[0] if len(people) == 1 else None), False
    typed = [e for kind in found for e in in_name[kind]]
    if len(typed) == 1:
        return typed[0], False
    wanted = ids.normalize_name(row_name)
    same = [e for kind in found for e in found[kind] if ids.normalize_name(e.name) == wanted]
    return (same[0], False) if len(same) == 1 else (None, True)


def assemble(records, flags, results, model, drop_gliner_roles=False, types=(PERSON,)):
    """results: record_id -> kết quả thô từng đoạn của model; với combined là model -> bảng đó.

    types: các loại node được dựng (kinds.ORDER). -> (nodes, id_map, summary).
    """
    types = kinds.parse(types)
    unsupported = [kind for kind in types if kind != PERSON and model != models.DEFAULT]
    if unsupported:
        raise BuildError(f"{title(model)} chỉ tách được người, không tách được {', '.join(unsupported)}: dùng "
                         f"--model {models.DEFAULT}")
    fixes = names.load_fixes()
    nodes, id_map = [], []
    counts = {"records_with_person": 0, "records_with_several_in_name": 0}
    seen_by, dropped = {"both": 0, **dict.fromkeys(models.MODELS, 0)}, 0
    for record in sorted(records, key=lambda r: r["id"]):
        key = record["id"]
        marked = flags.get(key, frozenset())
        noisy = "name_noise" in marked
        found, gone = _entities(record, marked, results, model, drop_gliner_roles, types)
        dropped += gone
        people = found.get(PERSON, [])
        in_name = [person for person in people if person.mentions[0]["field"] == NAME_FIELD]
        counts["records_with_person"] += bool(people)
        counts["records_with_several_in_name"] += len(in_name) > 1
        name = names.clean_name(record, noisy, fixes)
        subject, needs_other = _subject(found, types, name)
        rows = []
        if needs_other:                                   # bản thân bản ghi không phải một thực thể đã biết
            nodes.append(_node(key, OTHER, name, _other_names(record, name, True), record, {"extracted_by": model}))
            rows.append((key, "identity", 1.0, "", "subject"))
        for kind in types:
            for number, entity in enumerate(found[kind], 1):
                node_id = kinds.node_id(key, kind, number)
                own = _other_names(record, entity.name, noisy) if entity is subject else []
                attributes = {"extracted_by": model, "mentions": entity.mentions}
                if model == COMBINED:
                    attributes["found_by"] = entity.found_by
                    seen_by["both" if len(entity.found_by) > 1 else entity.found_by[0]] += 1
                nodes.append(_node(node_id, kind, entity.name, sorted({*own, *entity.aliases}), record, attributes))
                by = ", ".join(models.MODELS[name].title for name in entity.found_by or [model])
                rows.append((node_id, "rule", entity.score, f"tách từ {entity.field} bằng {by}",
                             "subject" if entity is subject else "mentioned"))
        id_map += [{"record_id": key, "node_id": node_id, "method": method, "confidence": round(confidence, 4),
                    "reason": reason, "flags": sorted(marked), "role": role}
                   for node_id, method, confidence, reason, role in rows]
    by_type = {kind: sum(node["node_type"] == kind for node in nodes) for kind in (*kinds.ORDER, OTHER)}
    summary = {"model": model, "total_records": len(records), "person_nodes": by_type[PERSON],
               "other_nodes": by_type[OTHER], "nodes_by_type": by_type, **counts}
    if model == COMBINED:
        summary.update(found_by=seen_by, roles_dropped=dropped)
    return nodes, id_map, summary


def _files(directory, nodes, id_map, summary, summary_path):
    return {directory / "nodes.jsonl": files.jsonl(nodes), directory / "id_map.jsonl": files.jsonl(id_map),
            summary_path: json.dumps(summary, ensure_ascii=False, indent=1) + "\n"}


def write_outputs(out_dir, nodes, id_map, summary, publish=True):
    """Luôn ghi bản của model vào out/models/<model>/; publish: ghi cả out/nodes.jsonl, out/id_map.jsonl."""
    own = model_directory(out_dir, summary["model"])
    wanted = _files(own, nodes, id_map, summary, own / "summary.json")
    if publish:
        wanted.update(_files(Path(out_dir), nodes, id_map, summary, Path(out_dir) / "entity" / "summary.json"))
    files.write_files(wanted)


def update_ontology(path, records, nodes):
    """Cập nhật record_count (số node), path_groups, example_record_ids, tên thuộc tính; giữ chú thích đầu file."""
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
        sources = {node["source_ids"][0] for node in mine}
        entry["record_count"] = len(mine)
        entry["path_groups"] = sorted({" › ".join(p for p in group_of[key] if p) or NO_PATH for key in sources})
        entry["example_record_ids"] = sorted(sources)[:EXAMPLES]
        entry["attributes"] = sorted({*entry["attributes"], *(key for n in mine for key in n["attributes"])})
    files.write_files({path: header + yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=1000)})


def load_or_extract(args, records, flags, model):
    """Kết quả của một model cho data này; chưa có thì chạy extract trong tiến trình riêng."""
    found = extract.load_results(args.out, model, records, flags)
    if found is not None:
        return found
    label = models.MODELS[model].title
    print(f"chưa có kết quả của {label} cho data này: chạy extract", flush=True)
    argv = ["extract", "--model", model, "--data", str(args.data), "--record-flags", str(args.record_flags),
            "--out", str(args.out), "--device", args.device]
    if args.cache_dir:
        argv += ["--cache-dir", str(args.cache_dir)]
    if args.batch_size:
        argv += ["--batch-size", str(args.batch_size)]
    if extract.spawn(argv, lambda line: print(line, flush=True)):
        raise BuildError(f"không chạy được {label}; xem lỗi phía trên")
    found = extract.load_results(args.out, model, records, flags)
    if found is None:
        raise BuildError(f"{label} không cho đủ kết quả cho data này")
    return found


def run(args):
    records = extract.load_records(args.data)
    flags = extract.read_flags(args.record_flags)
    results = {name: load_or_extract(args, records, flags, name) for name in needed(args.model)}
    if args.model != COMBINED:
        results = results[args.model]
    types = kinds.parse(args.types)
    nodes, id_map, summary = assemble(records, flags, results, args.model, args.drop_gliner_roles, types)
    write_outputs(args.out, nodes, id_map, summary, not args.no_publish)
    if args.update_ontology:
        update_ontology(Path(args.ontology) / "node_types.yaml", records, nodes)
    where = args.out if not args.no_publish else model_directory(args.out, args.model)
    if args.model == COMBINED:
        seen = summary["found_by"]
        print(f"cả hai model thấy {seen['both']} node người, chỉ NlpHUST {seen['nlphust']}, chỉ GLiNER "
              f"{seen['gliner']}; đã bỏ {summary['roles_dropped']} cụm vai trò")
    made = ", ".join(f"{count} node {kind}" for kind, count in summary["nodes_by_type"].items()
                     if kind in types or kind == OTHER)
    print(f"{title(args.model)}: {summary['total_records']} bản ghi -> {made}; "
          f"{summary['records_with_several_in_name']} bản ghi có từ hai người trong tên -> {where}")


def main(args):
    try:
        run(args)
    except (BuildError, extract.InputError, models.ModelError, OSError, KeyError, ValueError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    return 0
