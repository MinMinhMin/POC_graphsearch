"""Một bộ data nhỏ đã tách và gom người, model và Jev giả, dùng chung cho test của feat/relation."""
import json
from pathlib import Path

from src.entity import kinds

ROOT = Path(__file__).resolve().parents[3]


def record(record_id, name, description="", **attrs):
    return {"id": record_id, "canonical_name": name, "description": description, "aliases": [],
            "attrs": {"path": "B › Nhóm › Con", **attrs}}


def mention(field, sentence, name):
    start = sentence.index(name)
    return {"field": field, "start": start, "end": start + len(name), "text": sentence, "score": 0.9}


def node(node_id, name, mentions, kind=kinds.PERSON):
    return {"node_id": node_id, "node_type": kind, "name": name, "aliases": [],
            "attributes": {"mentions": mentions}, "source_ids": [node_id.split("~")[0]]}


class Data:
    """Bản ghi, node đã tách, id_map và membership của mọi loại; person() thêm một người vào một dòng, organization()
    và location() thêm tổ chức và địa điểm."""

    def __init__(self):
        self.records, self.nodes, self.id_rows, self.membership = {}, [], [], []

    def add(self, item, flags=()):
        self.records[item["id"]] = item
        self.flags = list(flags)
        self.record_id = item["id"]
        return self

    def entity(self, kind, group_id, name, *sentences, subject=False):
        """sentences: (trường, câu) có chứa name; trường "canonical_name" là tên dòng."""
        number = sum(n["source_ids"][0] == self.record_id and n["node_type"] == kind for n in self.nodes) + 1
        node_id = kinds.node_id(self.record_id, kind, number)
        self.nodes.append(node(node_id, name, [mention(field, text, name) for field, text in sentences], kind))
        self.id_rows.append({"record_id": self.record_id, "node_id": node_id, "method": "rule", "confidence": 0.9,
                             "reason": "", "flags": self.flags, "role": "subject" if subject else "mentioned"})
        self.membership.append({"node_id": node_id, kinds.KINDS[kind].id_key: group_id or node_id,
                                "status": "single", "score": None})
        return self

    def person(self, person_id, name, *sentences, subject=False):
        return self.entity(kinds.PERSON, person_id, name, *sentences, subject=subject)

    def organization(self, group_id, name, *sentences, subject=False):
        return self.entity(kinds.ORGANIZATION, group_id, name, *sentences, subject=subject)

    def location(self, group_id, name, *sentences, subject=False):
        return self.entity(kinds.LOCATION, group_id, name, *sentences, subject=subject)

    def rows_of(self, kind):
        return [row for row in self.membership if kinds.KINDS[kind].id_key in row]

    def groups(self, kind):
        key = kinds.KINDS[kind].id_key
        names = {node["node_id"]: node["name"] for node in self.nodes}
        members = {}
        for row in self.rows_of(kind):
            members.setdefault(row[key], []).append(row["node_id"])
        return [{key: group_id, "name": names[found[0]], "aliases": [], "node_ids": found,
                 "source_ids": sorted({node_id.split("~")[0] for node_id in found})}
                for group_id, found in members.items()]

    def persons(self):
        return self.groups(kinds.PERSON)

    def write(self, directory, skip=()):
        """Ghi data.jsonl và out/ (nodes, id_map, và file gom của từng loại có node) vào directory; trả về
        (data, out). skip: các loại không ghi file gom (người luôn có file, kể cả rỗng)."""
        directory = Path(directory)
        out = directory / "out"
        out.mkdir(parents=True, exist_ok=True)
        found = {directory / "data.jsonl": self.records.values(), out / "nodes.jsonl": self.nodes,
                 out / "id_map.jsonl": self.id_rows}
        for kind in kinds.ORDER:
            if kind not in skip and (self.rows_of(kind) or kind == kinds.PERSON):
                groups, membership = kinds.group_files(kind)[:2]
                found[out / groups], found[out / membership] = self.groups(kind), self.rows_of(kind)
        for path, rows in found.items():
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        return directory / "data.jsonl", out


NAME, DESCRIPTION = "canonical_name", "description"
MOTHER = "Ngọc Hoan là mẹ của Trịnh Tông."


def family():
    """Một dòng về Ngọc Hoan, mô tả nêu Trịnh Tông; câu đầu có khoảng trắng đôi như data thật."""
    data = Data()
    data.add(record("r1", "Ngọc Hoan", "Ngọc Hoan là mẹ của  Trịnh Tông. Bà quê ở Thanh Hóa."))
    data.person("p-hoan", "Ngọc Hoan", (NAME, "Ngọc Hoan"), (DESCRIPTION, MOTHER), subject=True)
    data.person("p-tong", "Trịnh Tông", (DESCRIPTION, MOTHER))
    return data


def workplace(data=None):
    """Ba dòng có người, tổ chức, địa điểm: mỗi dòng một cặp của một hồ sơ khác nhau. data: thêm vào bộ đã có."""
    data = data or Data()
    data.add(record("w1", "Công ty Mai Linh", "Hùng làm việc cho Mai Linh."))
    data.organization("o-mailinh", "Mai Linh", (NAME, "Công ty Mai Linh"), (DESCRIPTION, "Hùng làm việc cho Mai Linh."),
                      subject=True)
    data.person("p-hung", "Hùng", (DESCRIPTION, "Hùng làm việc cho Mai Linh."))
    data.add(record("w2", "Trường Tân Hà", "Trường Tân Hà đặt tại Lâm Hà."))
    data.organization("o-tanha", "Trường Tân Hà", (NAME, "Trường Tân Hà"),
                      (DESCRIPTION, "Trường Tân Hà đặt tại Lâm Hà."), subject=True)
    data.location("l-lamha", "Lâm Hà", (DESCRIPTION, "Trường Tân Hà đặt tại Lâm Hà."))
    data.add(record("w3", "Lâm Đồng", "Lâm Hà thuộc Lâm Đồng."))
    data.location("l-lamdong", "Lâm Đồng", (NAME, "Lâm Đồng"), (DESCRIPTION, "Lâm Hà thuộc Lâm Đồng."), subject=True)
    data.location("l-lamha", "Lâm Hà", (DESCRIPTION, "Lâm Hà thuộc Lâm Đồng."))
    return data


HIRED = "Hùng làm giám đốc Mai Linh từ năm 2019."


def hired():
    """Một dòng mà câu bằng chứng nêu cả chức vụ lẫn năm bắt đầu."""
    data = Data()
    data.add(record("j1", "Công ty Mai Linh", HIRED))
    data.organization("o-mailinh", "Mai Linh", (NAME, "Công ty Mai Linh"), (DESCRIPTION, HIRED), subject=True)
    data.person("p-hung", "Hùng", (DESCRIPTION, HIRED))
    return data


def mixed():
    """Sáu dòng người – người của village() và ba dòng của workplace()."""
    return workplace(village())


def village():
    """Sáu dòng, mỗi dòng một cặp có kết cục khác nhau ở các bước lọc."""
    data = family()
    for record_id, first, second, sentence in (
            ("r2", "An", "Bình", "An là bạn của Bình."), ("r3", "Cúc", "Dũng", "Có Cúc, Dũng dự lễ."),
            ("r4", "Giang", "Hà", "Giang sống thời Hà."), ("r5", "Khoa", "Lam", "Khoa nhắc đến Lam."),
            ("r6", "Minh", "Nga", "Minh học đàn từ Nga.")):
        data.add(record(record_id, f"Chuyện {first}", sentence))
        # An có mã người lớn hơn Bình, để thấy quan hệ đối xứng xếp lại hai đầu
        data.person("p-z-an" if first == "An" else f"p-{record_id}-1", first, (DESCRIPTION, sentence), subject=True)
        data.person("p-a-binh" if second == "Bình" else f"p-{record_id}-2", second, (DESCRIPTION, sentence))
    return data


LOCAL = {"Dũng": 0.2}                       # theo tên B; không nêu thì 0.9
ANSWERS = {                                 # theo (A, B): (điểm có/không, xác suất các đáp án loại)
    ("Ngọc Hoan", "Trịnh Tông"): (0.95, {"A cha mẹ B": 0.97, "không quan hệ": 0.03}),
    ("An", "Bình"): (0.9, {"bạn bè": 0.99, "không quan hệ": 0.01}),
    ("Giang", "Hà"): (0.5, {}),
    ("Khoa", "Lam"): (0.85, {"cộng tác": 0.6, "không quan hệ": 0.4}),
    ("Minh", "Nga"): (0.8, {"B thầy A": 0.5, "B cấp trên A": 0.45, "không quan hệ": 0.05}),
    ("Hùng", "Mai Linh"): (0.95, {"A làm việc cho B": 0.96, "không quan hệ": 0.04}),
    ("Trường Tân Hà", "Lâm Hà"): (0.9, {"A đặt tại B": 0.95, "không quan hệ": 0.05}),
    ("Lâm Đồng", "Lâm Hà"): (0.9, {"B thuộc A": 0.93, "không quan hệ": 0.07}),
}


class Scorer:
    """Thay local.load: đếm số lần nạp và các đoạn văn đã được hỏi."""

    def __init__(self):
        self.loads, self.seen, self.profiles = 0, [], []

    def __call__(self):
        self.loads += 1
        return self.score

    def score(self, items):
        self.seen += [item[0] for item in items]
        self.profiles += [item[2].key if len(item) > 2 else "Person-Person" for item in items]
        names = [text[slice(*spans["B"][0])] for text, spans, *_ in items]
        return [{"score": LOCAL.get(name, 0.9), "kind": "friend_of", "source": "A"} for name in names]


class Jev:
    """send giả: trả lời theo hai tên trong câu hỏi."""

    def __init__(self):
        self.asked = {"noul": [], "choice": [], "attributes": []}
        self.states = []

    def __call__(self, body):
        self.states.append(body["state"])
        found = {}
        for name, question in body["questions"].items():
            if " Quan hệ: " in question["instructions"]:           # câu hỏi chức vụ, mốc thời gian: chắc 0.95
                self.asked["attributes"].append(question["instructions"].split("\n")[1])
                found[name] = ({"type": "noul", "noul": 0.95} if question["type"] == "noul" else
                               {"type": "choice", "probabilities": {next(iter(question["criteria"])): 0.95}})
                continue
            names = question["instructions"].split("\nA: ")[1].split(" Có quan hệ")[0]
            first, second = names.removesuffix(".").split(". B: ")
            self.asked[question["type"]].append((first, second))
            gate, probabilities = ANSWERS[(first, second)]
            found[name] = ({"type": "noul", "noul": gate} if question["type"] == "noul"
                           else {"type": "choice", "probabilities": probabilities})
        return {"answers": found, "usage": {"input_tokens": 1000 * len(found)}}


class Roles:
    """Thay local.load_roles: đếm số lần nạp; spans: {câu: [cụm chức vụ]}."""

    def __init__(self, spans=None):
        self.spans, self.loads = spans or {}, 0

    def __call__(self):
        self.loads += 1
        return lambda sentences: [[{"text": text, "score": 0.9} for text in self.spans.get(sentence, ())]
                                  for sentence in sentences]
