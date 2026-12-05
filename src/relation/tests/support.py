"""Một bộ data nhỏ đã tách và gom người, model và Jev giả, dùng chung cho test của feat/relation."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def record(record_id, name, description="", **attrs):
    return {"id": record_id, "canonical_name": name, "description": description, "aliases": [],
            "attrs": {"path": "B › Nhóm › Con", **attrs}}


def mention(field, sentence, name):
    start = sentence.index(name)
    return {"field": field, "start": start, "end": start + len(name), "text": sentence, "score": 0.9}


def node(node_id, name, mentions):
    return {"node_id": node_id, "node_type": "Person", "name": name, "aliases": [],
            "attributes": {"mentions": mentions}, "source_ids": [node_id.split("~")[0]]}


class Data:
    """Bản ghi, node người, id_map và membership; person() thêm một người vào một dòng."""

    def __init__(self):
        self.records, self.nodes, self.id_rows, self.membership = {}, [], [], []

    def add(self, item, flags=()):
        self.records[item["id"]] = item
        self.flags = list(flags)
        self.record_id = item["id"]
        return self

    def person(self, person_id, name, *sentences, subject=False):
        """sentences: (trường, câu) có chứa name; trường "canonical_name" là tên dòng."""
        number = sum(n["source_ids"][0] == self.record_id for n in self.nodes) + 1
        node_id = f"{self.record_id}~p{number}"
        self.nodes.append(node(node_id, name, [mention(field, text, name) for field, text in sentences]))
        self.id_rows.append({"record_id": self.record_id, "node_id": node_id, "method": "rule", "confidence": 0.9,
                             "reason": "", "flags": self.flags, "role": "subject" if subject else "mentioned"})
        self.membership.append({"node_id": node_id, "person_id": person_id or node_id, "status": "single",
                                "score": None})
        return self

    def persons(self):
        names = {node["node_id"]: node["name"] for node in self.nodes}
        members = {}
        for row in self.membership:
            members.setdefault(row["person_id"], []).append(row["node_id"])
        return [{"person_id": person_id, "name": names[found[0]], "aliases": [], "node_ids": found,
                 "source_ids": sorted({node_id.split("~")[0] for node_id in found})}
                for person_id, found in members.items()]

    def write(self, directory):
        """Ghi data.jsonl và out/ (nodes, id_map, membership, persons) vào directory; trả về (data, out)."""
        directory = Path(directory)
        out = directory / "out"
        out.mkdir(parents=True, exist_ok=True)
        found = {directory / "data.jsonl": self.records.values(), out / "nodes.jsonl": self.nodes,
                 out / "id_map.jsonl": self.id_rows, out / "membership.jsonl": self.membership,
                 out / "persons.jsonl": self.persons()}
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
}


class Scorer:
    """Thay local.load: đếm số lần nạp và các đoạn văn đã được hỏi."""

    def __init__(self):
        self.loads, self.seen = 0, []

    def __call__(self):
        self.loads += 1
        return self.score

    def score(self, items):
        self.seen += [text for text, _ in items]
        names = [text[slice(*spans["B"][0])] for text, spans in items]
        return [{"score": LOCAL.get(name, 0.9), "kind": "friend_of", "source": "A"} for name in names]


class Jev:
    """send giả: trả lời theo hai tên trong câu hỏi."""

    def __init__(self):
        self.asked = {"noul": [], "choice": []}

    def __call__(self, body):
        found = {}
        for name, question in body["questions"].items():
            names = question["instructions"].split("\nA: ")[1].split(" Có quan hệ")[0]
            first, second = names.removesuffix(".").split(". B: ")
            self.asked[question["type"]].append((first, second))
            gate, probabilities = ANSWERS[(first, second)]
            found[name] = ({"type": "noul", "noul": gate} if question["type"] == "noul"
                           else {"type": "choice", "probabilities": probabilities})
        return {"answers": found, "usage": {"input_tokens": 1000 * len(found)}}
