"""Tìm node xuất phát theo tên người dùng gõ (P1), không dùng LLM.

Mỗi node có tên và các cách viết khác (aliases). Mỗi tên sinh ra khóa ở ba mức, từ chặt đến lỏng:
  exact   chuẩn hóa Unicode NFC, chữ thường, gộp khoảng trắng (đúng quy tắc contract.ids.normalize_name)
  clean   bỏ phần trong ngoặc, bỏ chức danh đầu tên, bỏ dấu câu; phần đứng trước " - " cũng là một khóa
  folded  như clean và bỏ dấu tiếng Việt, để gõ "nguyen van hung" vẫn tìm được

Tra cứu lấy mức chặt nhất có kết quả, nên gõ đúng dấu thì không lẫn với tên khác dấu ("Hùng" và "Hưng").
Kết quả là danh sách ứng viên kèm vài quan hệ để người dùng phân biệt. Có đúng một ứng viên thì chọn,
nhiều ứng viên thì trả lại để người dùng chọn node_id; không tự chọn bừa.
"""
import re
import unicodedata
from collections import defaultdict

from contract.ids import normalize_name

LEVELS = ("exact", "clean", "folded")
NEIGHBOURS = 3

# Chức danh đứng đầu tên, viết thường, đã bỏ dấu chấm. Chỉ bỏ khi phần còn lại có từ hai từ trở lên.
TITLE_WORDS = [tuple(t.split()) for t in (
    "nsnd", "nsưt", "gs", "pgs", "ts", "ths", "bs", "ks", "ông", "bà", "hlv",
    "nhà báo", "ca sĩ", "diễn viên", "doanh nhân", "cầu thủ", "nhạc sĩ", "đạo diễn", "nghệ sĩ",
    "huấn luyện viên")]

HEAD_SPLIT = re.compile(r"\s[-–—]\s|,")
BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
PUNCTUATION = re.compile(r"[^\w\s]|_")


def fold(text):
    """Bỏ dấu tiếng Việt (đ -> d)."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return unicodedata.normalize("NFC", "".join(c for c in text if unicodedata.category(c) != "Mn"))


def clean_key(text):
    """Khóa mức clean: bỏ ngoặc, dấu câu và chức danh đầu tên."""
    words = normalize_name(PUNCTUATION.sub(" ", BRACKETS.sub(" ", text))).split()
    while len(words) > 2:
        for title in TITLE_WORDS:
            if words[:len(title)] == list(title) and len(words) - len(title) >= 2:
                words = words[len(title):]
                break
        else:
            break
    return " ".join(words)


def keys(text, level):
    """Các khóa của một tên ở một mức (tên đầy đủ, và phần đứng trước dấu gạch/phẩy)."""
    if level == "exact":
        return {normalize_name(text)}
    parts = {text, HEAD_SPLIT.split(text)[0]}
    cleaned = {clean_key(p) for p in parts}
    return {fold(k) for k in cleaned if k} if level == "folded" else {k for k in cleaned if k}


class NameIndex:
    """Chỉ mục tên -> node, dựng một lần từ graph rồi tra nhiều lần."""

    def __init__(self, graph):
        self.nodes = {n["node_id"]: n for n in graph["nodes"]}
        self.table = {level: defaultdict(dict) for level in LEVELS}
        for node in graph["nodes"]:
            for text in [node["name"], *node["aliases"]]:
                for level in LEVELS:
                    for key in keys(text, level):
                        self.table[level][key].setdefault(node["node_id"], text)
        self.edges = defaultdict(list)
        for rel in graph["relationships"]:
            self.edges[rel["source_id"]].append((rel["relation_type"], "out", rel["target_id"]))
            self.edges[rel["target_id"]].append((rel["relation_type"], "in", rel["source_id"]))

    def candidate(self, node_id, level, matched):
        node = self.nodes[node_id]
        edges = self.edges[node_id]
        return {
            "node_id": node_id, "name": node["name"], "node_type": node["node_type"],
            "match": level, "matched": matched, "n_relations": len(edges),
            "neighbours": [{"relation": r, "direction": d, "name": self.nodes[o]["name"]}
                           for r, d, o in sorted(edges, key=lambda e: (e[0], e[2]))[:NEIGHBOURS]],
        }

    def find(self, text, types=None):
        """Ứng viên ở mức chặt nhất có kết quả, nhiều quan hệ trước. types: lọc theo node_type."""
        for level in LEVELS:
            hits = {}
            for key in keys(text, level):
                for node_id, matched in self.table[level].get(key, {}).items():
                    if types is None or self.nodes[node_id]["node_type"] in types:
                        hits.setdefault(node_id, matched)
            if hits:
                found = [self.candidate(i, level, m) for i, m in hits.items()]
                return sorted(found, key=lambda c: (-c["n_relations"], c["node_id"]))
        return []


def resolve(index, text, types=None):
    """("one", [ứng viên]) | ("many", [ứng viên]) | ("none", [])."""
    found = index.find(text, types)
    return ("none" if not found else "one" if len(found) == 1 else "many"), found


def describe(candidate):
    """Một dòng mô tả ứng viên cho người chọn."""
    near = "; ".join(f"{n['relation']}{'→' if n['direction'] == 'out' else '←'} {n['name']}"
                     for n in candidate["neighbours"]) or "chưa có quan hệ"
    shown = "" if candidate["matched"] == candidate["name"] else f' (khớp "{candidate["matched"]}")'
    return (f"{candidate['node_id']}  {candidate['name']}{shown}  [{candidate['node_type']}, "
            f"{candidate['match']}, {candidate['n_relations']} quan hệ]  {near}")
