"""Phần không phụ thuộc streamlit của UI: đọc data raw, chạy một model trên tập con, dựng bảng dễ đọc."""
import html
import json
import os
import random
from dataclasses import dataclass, fields, replace
from pathlib import Path

from contract import ids
from contract.make_path_groups import path_levels
from src.entity import build, compare, extract, files, kinds, models, runs, text

ROOT = extract.ROOT
PROBLEMS_SHOWN = 20
EXAMPLES = 20
PEOPLE_ONLY, OTHERS_ONLY = "Node người", "Node khác"
SHORT = {"nlphust": "NlpHUST", "gliner": "GLiNER", build.COMBINED: "Kết hợp"}
FIELD_TITLES = {"canonical_name": "tên bản ghi", "description": "mô tả", "attrs.description": "mô tả phụ"}
KIND_TITLES = {"different": "Khác người", "wording": "Cùng người, viết khác", "same": "Giống nhau",
               "none": "Cả hai không thấy người"}


class RawDataError(ValueError):
    """Data raw không đọc được; thông báo nêu dòng hoặc phần tử."""


@dataclass(frozen=True)
class Paths:
    data: Path
    out: Path
    eval: Path
    ontology: Path
    path_groups: Path
    record_flags: Path

    @classmethod
    def from_env(cls, environ=None):
        """Mặc định theo gốc repo; biến môi trường ENTITY_<TÊN> đổi từng đường dẫn."""
        environ = os.environ if environ is None else environ
        defaults = cls(ROOT / "data" / "branch_B.jsonl", ROOT / "out", ROOT / "eval" / "entity", ROOT / "ontology",
                       ROOT / "contract" / "path_groups.csv", ROOT / "contract" / "record_flags.csv")
        return cls(*(Path(environ.get(f"ENTITY_{f.name.upper()}") or getattr(defaults, f.name)) for f in fields(cls)))

    def common_options(self):
        return ["--data", str(self.data), "--record-flags", str(self.record_flags), "--out", str(self.out)]

    def build_options(self):
        return [*self.common_options(), "--ontology", str(self.ontology), "--path-groups", str(self.path_groups)]


def output_root(found):
    """Thư mục chứa các thư mục kết quả; lần chạy mới được tạo trong đó (thường là out/)."""
    inside = (found.out / runs.RUN_FILE).is_file() or (found.out.parent / "nodes.jsonl").is_file()
    return found.out.parent if inside else found.out


def output_folders(found):
    """Các thư mục kết quả chọn được trên UI: thư mục đang cấu hình, cùng thư mục gốc và các thư mục con có
    nodes.jsonl hoặc là một lần chạy tạo từ giao diện. -> list Path đã sắp."""
    base = output_root(found)
    near = [base, *(path for path in base.iterdir() if path.is_dir())] if base.is_dir() else []
    return sorted({found.out, *(path for path in near
                                if (path / "nodes.jsonl").is_file() or (path / runs.RUN_FILE).is_file())})


def switched(found, folder, environ=None):
    """Đường dẫn khi UI đọc thư mục kết quả folder: dùng danh mục loại nằm trong thư mục đó nếu có. ENTITY_ONTOLOGY
    đặt tay vẫn được giữ cho đúng thư mục đã cấu hình. Lần chạy tạo từ giao diện dùng dữ liệu và nhãn của chính nó."""
    environ = os.environ if environ is None else environ
    folder = Path(folder)
    if folder == found.out and environ.get("ENTITY_ONTOLOGY"):
        chosen = found
    else:
        beside = folder / "ontology"
        fallback = found.ontology if folder == found.out else ROOT / "ontology"
        chosen = replace(found, out=folder, ontology=beside if beside.is_dir() else fallback)
    if (folder / runs.RUN_FILE).is_file():
        chosen = replace(chosen, data=folder / runs.INPUT_FILE, eval=folder / "eval")
    return chosen


# ---- data raw ----

def _problem(record, seen):
    if not isinstance(record, dict):
        return "không phải object"
    if not isinstance(record.get("id"), str) or not record["id"]:
        return "thiếu id"
    if not isinstance(record.get("canonical_name"), str) or not record["canonical_name"]:
        return "thiếu canonical_name"
    aliases = record.get("aliases", [])
    if not isinstance(aliases, list) or not all(isinstance(x, str) for x in aliases):
        return "aliases phải là danh sách chuỗi"
    attrs = record.get("attrs", {})
    if not isinstance(attrs, dict):
        return "attrs phải là object"
    if not isinstance(attrs.get("path") or "", str):
        return "attrs.path phải là chuỗi"
    if not isinstance(record.get("description") or "", str):
        return "description phải là chuỗi"
    return f"id lặp lại: {record['id']}" if record["id"] in seen else ""


def _parse(lines):
    """[(vị trí, giá trị JSON)] từ JSONL, một mảng JSON, hoặc một object."""
    whole_text = "\n".join(lines)
    if not whole_text.strip():
        raise RawDataError("không có bản ghi nào")
    try:
        whole = json.loads(whole_text)
    except json.JSONDecodeError as error:
        if whole_text.lstrip().startswith("["):
            raise RawDataError(f"dòng {error.lineno}: JSON không hợp lệ: {error.msg}") from error
    else:
        if isinstance(whole, list):
            return [(f"phần tử {number}", item) for number, item in enumerate(whole, 1)]
        return [(f"dòng {next(n for n, line in enumerate(lines, 1) if line.strip())}", whole)]
    found = []
    for number, line in enumerate(lines, 1):
        if line.strip():
            try:
                found.append((f"dòng {number}", json.loads(line)))
            except json.JSONDecodeError as error:
                raise RawDataError(f"dòng {number}: JSON không hợp lệ: {error.msg}") from error
    return found


def load_raw(lines):
    """Bản ghi raw, giữ nguyên như trong nguồn."""
    lines = [line.rstrip("\r\n") for line in lines]
    if lines:
        lines[0] = lines[0].lstrip("﻿")
    records, problems, seen = [], [], set()
    for where, record in _parse(lines):
        problem = _problem(record, seen)
        if problem:
            problems.append(f"{where}: {problem}")
        else:
            seen.add(record["id"])
            records.append(record)
    if problems:
        raise RawDataError("\n".join(problems[:PROBLEMS_SHOWN]))
    if not records:
        raise RawDataError("không có bản ghi nào")
    return records


def _path(record):
    return (record.get("attrs") or {}).get("path") or ""


def groups(records):
    """cấp 1 -> các cấp 2 có trong records."""
    found = {}
    for record in records:
        level1, level2 = path_levels(_path(record))
        found.setdefault(level1, set()).add(level2)
    return {level1: sorted(found[level1]) for level1 in sorted(found)}


def _named(record, needle):
    return any(needle in ids.normalize_name(value)
               for value in [record.get("canonical_name") or "", *(record.get("aliases") or [])])


def select(records, level1="", level2="", query="", size=200, seed=1):
    """Tập con theo nhóm path và tên; nhiều hơn size thì lấy ngẫu nhiên theo seed. size=0: lấy hết."""
    needle = ids.normalize_name(query)
    chosen = []
    for record in records:
        found = path_levels(_path(record))
        if (not level1 or found[0] == level1) and (not level2 or found[1] == level2) \
                and (not needle or _named(record, needle)):
            chosen.append(record)
    chosen.sort(key=lambda r: r["id"])
    if size and len(chosen) > size:
        chosen = sorted(random.Random(seed).sample(chosen, size), key=lambda r: r["id"])
    return chosen


def preview(records):
    return [{"Tên": text.node_name(r), "Mô tả": text.description(r)[:200], "Nhóm dữ liệu": _path(r), "id": r["id"]}
            for r in records]


# ---- chạy một lựa chọn trên tập con ----

def run_model(records, choice, paths, device="auto", on_line=None, drop_gliner_roles=False, types=(kinds.PERSON,)):
    """Chạy model (hoặc cả hai, lần lượt) trong tiến trình riêng rồi dựng node, không đụng out/nodes.jsonl.

    types: các loại node cần dựng (kinds.ORDER); chỉ NlpHUST tách được ngoài người.
    -> ({nodes, id_map, summary, stats: model -> số liệu, flags}, "") hoặc (None, lời nhắn lỗi).
    """
    types = kinds.parse(types)
    unsupported = [kinds.KINDS[kind].local_entity for kind in types if not models.supports(choice, kind)]
    if unsupported:
        return None, (f"{SHORT[choice]} chỉ tách được người, không tách được {', '.join(unsupported)}: chọn "
                      f"{SHORT[models.DEFAULT]}.")
    directory = paths.out / "entity" / "ui"
    data = directory / "data.jsonl"
    files.write_files({data: files.jsonl(records)})
    flags = extract.read_flags(paths.record_flags)
    results, stats = {}, {}
    for name in build.needed(choice):
        lines = []

        def keep(line):
            lines.append(line)
            if on_line:
                on_line(line)
        code = extract.spawn(["extract", "--model", name, "--data", str(data), "--record-flags",
                              str(paths.record_flags), "--out", str(directory), "--cache-dir",
                              str(extract.person_directory(paths.out)), "--device", device], keep)
        found = None if code else extract.load_results(directory, name, records, flags)
        if found is None:
            reason = next((line for line in reversed(lines) if line.strip()), f"mã thoát {code}")
            return None, f"{SHORT[name]}: {reason}"
        results[name] = found
        stats[name] = {**extract.read_stats(directory, name), "vram_after_mb": extract.gpu_used_mb()}
    nodes, id_map, summary = build.assemble(records, flags, results if choice == build.COMBINED else results[choice],
                                            choice, drop_gliner_roles, types)
    return {"nodes": nodes, "id_map": id_map, "summary": summary, "stats": stats, "flags": flags}, ""


# ---- bảng ----

def _record_name(node):
    return node["attributes"]["record"].get("canonical_name") or ""


def _found_in(node):
    return ", ".join(dict.fromkeys(FIELD_TITLES[m["field"]] for m in node["attributes"].get("mentions", [])))


def kind_rows(nodes, kind):
    """Một dòng mỗi node của loại kind (người, tổ chức hoặc địa điểm)."""
    rows, noun = [], kinds.KINDS[kind].local_entity
    for node in nodes:
        if node["node_type"] != kind:
            continue
        mentions = node["attributes"]["mentions"]
        seen = node["attributes"].get("found_by") or [node["attributes"]["extracted_by"]]
        rows.append({f"Tên {noun}": node["name"], "Model thấy": "cả hai" if len(seen) > 1 else SHORT[seen[0]],
                     "Tìm thấy ở": _found_in(node), "Bản ghi": _record_name(node),
                     "Câu": mentions[0]["text"][:200], "Độ chắc": max(m["score"] for m in mentions),
                     "node_id": node["node_id"]})
    return rows


def person_rows(nodes):
    return kind_rows(nodes, kinds.PERSON)


def other_rows(nodes):
    return [{"Bản ghi": node["name"], "node_id": node["node_id"]} for node in nodes if node["node_type"] == build.OTHER]


def node_rows(nodes):
    return [{"Tên": node["name"], "Kết luận": "Người" if node["node_type"] == build.PERSON else "Khác",
             "Tìm thấy ở": _found_in(node), "Bản ghi gốc": _record_name(node),
             "Tên khác": " · ".join(node["aliases"]), "node_id": node["node_id"]} for node in nodes]


def highlight(value, spans):
    """HTML của value, tô các đoạn (đầu, cuối); mọi ký tự khác được thoát."""
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts, done = [], 0
    for start, end in merged:
        parts += [html.escape(value[done:start]), "<mark>", html.escape(value[start:end]), "</mark>"]
        done = end
    return "".join(parts) + html.escape(value[done:])


def record_view(record, flags, nodes):
    """[(tên trường, HTML)] từng đoạn model đã đọc của một bản ghi, tô các tên người trong nodes."""
    marked = {}
    for node in nodes:
        if node["source_ids"][0] != record["id"]:
            continue
        for mention in node["attributes"].get("mentions", []):
            marked.setdefault((mention["field"], mention["text"]), []).append((mention["start"], mention["end"]))
    return [(FIELD_TITLES[source], highlight(value, marked.get((source, value), [])))
            for source, value in text.segments(record, flags)]


# ---- so hai model ----

def comparison(nodes_a, nodes_b, records_by_id):
    """kind -> các dòng bảng, mỗi dòng một bản ghi (nodes_a của NlpHUST, nodes_b của GLiNER)."""
    first, second = compare.by_record(nodes_a), compare.by_record(nodes_b)
    table = {kind: [] for kind in KIND_TITLES}
    for key in sorted(records_by_id):
        found = compare.compare_record(first.get(key, []), second.get(key, []))
        table[found["kind"]].append({
            "Bản ghi": text.node_name(records_by_id[key]), "Cả hai thấy": " · ".join(found["both"]),
            f"Chỉ {SHORT['nlphust']} thấy": " · ".join(found["only_a"]),
            f"Chỉ {SHORT['gliner']} thấy": " · ".join(found["only_b"]), "record_id": key})
    return table


def sample_rows(rows, query="", size=EXAMPLES, seed=1):
    """(ví dụ lấy ngẫu nhiên theo seed, tổng số dòng khớp) theo tên bản ghi."""
    needle = ids.normalize_name(query)
    found = [row for row in rows if not needle or needle in ids.normalize_name(row["Bản ghi"])]
    chosen = found if len(found) <= size else random.Random(seed).sample(found, size)
    return sorted(chosen, key=lambda r: r["record_id"]), len(found)


def examples(nodes, kind, query="", size=EXAMPLES, seed=1):
    """(node ví dụ lấy ngẫu nhiên theo seed, tổng số node khớp)."""
    wanted = build.PERSON if kind == PEOPLE_ONLY else build.OTHER
    needle = ids.normalize_name(query)
    found = [n for n in nodes if n["node_type"] == wanted and (not needle or needle in ids.normalize_name(n["name"]))]
    chosen = found if len(found) <= size else random.Random(seed).sample(found, size)
    return sorted(chosen, key=lambda n: n["node_id"]), len(found)


def _people(nodes):
    return {(node["source_ids"][0], node["name"]) for node in nodes if node["node_type"] == build.PERSON}


def changes(planned, current):
    """(số node người sẽ thêm, số sẽ bớt) so với file đang có."""
    new, old = _people(planned), _people(current)
    return len(new - old), len(old - new)


def _cost(out_dir, choice):
    """Số liệu chạy của một lựa chọn; bản kết hợp chạy lần lượt: cộng thời gian, lấy đỉnh bộ nhớ lớn hơn."""
    found = [extract.read_stats(out_dir, name) for name in build.needed(choice)]
    if not all(found):
        return {}
    cost = {}
    for key, join in (("seconds", sum), ("vram_peak_mb", max), ("vram_after_mb", max), ("ram_peak_mb", max)):
        values = [stats.get(key) for stats in found]
        if all(value is not None for value in values):
            cost[key] = round(join(values), 1)
    return cost


def model_table(out_dir, outputs):
    """outputs: model -> nodes đã build."""
    table = []
    for name, nodes in outputs.items():
        summary_path = build.model_directory(out_dir, name) / "summary.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
        stats = _cost(out_dir, name)
        table.append({"Model": build.title(name), "Node người": summary.get("person_nodes"),
                      "Node khác": summary.get("other_nodes"), "Bản ghi có người": summary.get("records_with_person"),
                      "Tên có từ 2 người": summary.get("records_with_several_in_name"),
                      "Thời gian chạy (s)": stats.get("seconds"), "VRAM đỉnh (MB)": stats.get("vram_peak_mb"),
                      "VRAM sau khi thoát (MB)": stats.get("vram_after_mb"), "RAM đỉnh (MB)": stats.get("ram_peak_mb"),
                      "Giấy phép": models.MODELS[name].license if name in models.MODELS else "theo cả hai model"})
    return table
