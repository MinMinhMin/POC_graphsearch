"""Bảng đăng ký loại node: người, tổ chức, địa điểm (thiết kế nhiều loại node, mục 3).

Một nguồn cho tên loại, mã trong node_id, nhãn của NlpHUST, tên file kết quả gom và thư mục mô hình, để ba luồng tách,
gom và tìm quan hệ không mỗi nơi tự viết lại.
"""
from dataclasses import dataclass
from pathlib import Path

from contract import ids

PERSON, ORGANIZATION, LOCATION = "Person", "Organization", "Location"


@dataclass(frozen=True)
class NodeKind:
    name: str                # node_type
    short: str               # chữ sau dấu ~ trong node_id
    ner: str                 # nhãn của NlpHUST
    noun: str                # tên trong tên file và khóa: person -> person_id
    title: str               # tên hiện trên giao diện
    local_entity: str        # tên loại đưa vào model quan hệ chạy trên máy

    @property
    def id_key(self):
        return f"{self.noun}_id"


KINDS = {kind.name: kind for kind in (
    NodeKind(PERSON, "p", "PERSON", "person", "Người", "người"),
    NodeKind(ORGANIZATION, "o", "ORGANIZATION", "organization", "Tổ chức", "tổ chức"),
    NodeKind(LOCATION, "l", "LOCATION", "location", "Địa điểm", "địa điểm"),
)}
ORDER = tuple(KINDS)
assert all(kind.short in ids.ENTITY_SHORTS for kind in KINDS.values())
_PERSON_FILES = ("persons.jsonl", "membership.jsonl", "suggestions.jsonl", "grouping_summary.json")


def parse(names):
    """Các loại được chọn, sắp theo ORDER, không lặp. Rỗng hoặc tên lạ thì ValueError nêu các loại có."""
    chosen = set(names)
    unknown = sorted(chosen - set(KINDS))
    if not chosen or unknown:
        raise ValueError(f"loại node không có: {', '.join(unknown) or '(trống)'}; các loại có: {', '.join(ORDER)}")
    return tuple(name for name in ORDER if name in chosen)


def group_id(row):
    """Mã nhóm của một dòng membership (person_id, organization_id hoặc location_id)."""
    return next(row[kind.id_key] for kind in KINDS.values() if kind.id_key in row)


def node_id(record_id, kind, number):
    return ids.entity_node_id(record_id, KINDS[kind].short, number)


def group_files(kind):
    """Bốn file kết quả gom của một loại: nhóm, thành viên, gợi ý, tóm tắt. Người giữ tên cũ."""
    if kind == PERSON:
        return _PERSON_FILES
    noun = KINDS[kind].noun
    return (f"{noun}s.jsonl", f"membership.{noun}.jsonl", f"suggestions.{noun}.jsonl",
            f"grouping_summary.{noun}.json")


def _grouping(out, kind):
    return Path(out) / "entity" / f"grouping-{KINDS[kind].noun}"


def model_dir(out, kind):
    return Path(out) / "entity" / "grouping-model" if kind == PERSON else _grouping(out, kind) / "model"


def eval_report(out, kind):
    return Path(out) / "entity" / "grouping" / "eval.json" if kind == PERSON else _grouping(out, kind) / "eval.json"


def preview_dir(out, kind):
    return Path(out) / "entity" / "grouping" / "preview" if kind == PERSON else _grouping(out, kind) / "preview"


def wiki_dir(kind, root="data"):
    return Path(root) / ("wiki" if kind == PERSON else f"wiki-{KINDS[kind].noun}")
