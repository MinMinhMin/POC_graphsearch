"""Tìm node xuất phát theo tên người dùng gõ (P1), không dùng LLM.

Mỗi node có tên và các cách viết khác (aliases). Mỗi tên sinh ra khóa ở ba mức, từ chặt đến lỏng:
  exact   chuẩn hóa Unicode NFC, chữ thường, gộp khoảng trắng (đúng quy tắc contract.ids.normalize_name)
  clean   bỏ phần trong ngoặc, bỏ chức danh đầu tên, bỏ dấu câu; phần đứng trước " - " cũng là một khóa
  folded  như clean và bỏ dấu tiếng Việt, để gõ "nguyen van hung" vẫn tìm được

Tra cứu lấy mức chặt nhất có kết quả, nên gõ đúng dấu thì không lẫn với tên khác dấu ("Hùng" và "Hưng").
Không mức nào khớp thì tìm theo từng từ (partial): mọi từ gõ vào (đã bỏ dấu) phải có trong tên.
Kết quả là danh sách ứng viên kèm vài quan hệ để người dùng phân biệt. Có đúng một ứng viên thì chọn,
nhiều ứng viên thì trả lại để người dùng chọn node_id; không tự chọn bừa.

Hai chỉ mục cùng giao diện (lookup, partial, find):
  NameIndex   dựng trong bộ nhớ từ graph.json; dùng cho backend memory và test.
  StoreIndex  tra trên Neo4j (node :NameKey có index, full-text index trên tên bỏ dấu); không kéo graph về.
"""
import json
import re
import unicodedata
from collections import defaultdict

from contract.ids import normalize_name
from src.graph import rule_switch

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
    while rule_switch.enabled("res_clean_strip_titles") and len(words) > 2:
        for title in TITLE_WORDS:
            if words[:len(title)] == list(title) and len(words) - len(title) >= 2:
                words = words[len(title):]
                break
        else:
            break
    return " ".join(words)


def keys(text, level, split_head=True):
    """Các khóa của một tên ở một mức (tên đầy đủ, và phần đứng trước dấu gạch/phẩy).

    split_head=False: chỉ khóa của cả chuỗi. Dùng khi chuỗi là một đoạn cắt từ câu hỏi, không phải tên: nếu cắt
    phần đứng trước dấu gạch thì "Thể Công – Viettel đã học ở trường nào" trùng khóa "thể công" và nuốt cả câu.
    """
    if level == "exact":
        return {normalize_name(text)}
    parts = {text, HEAD_SPLIT.split(text)[0]} if (split_head and rule_switch.enabled("res_keys_split_head")) else {text}
    cleaned = {clean_key(p) for p in parts}
    return {fold(k) for k in cleaned if k} if level == "folded" else {k for k in cleaned if k}


def node_keys(name, aliases):
    """[(khóa có tiền tố mức, cách viết sinh ra khóa)] của một node, để lưu vào database."""
    out = {}
    for text in [name, *aliases]:
        for level in LEVELS:
            for key in keys(text, level):
                out.setdefault(f"{level}:{key}", text)
    return sorted(out.items())


def folded_words(text):
    """Các từ đã bỏ dấu, bỏ ngoặc và dấu câu: dùng cho tìm theo từng từ."""
    return fold(normalize_name(PUNCTUATION.sub(" ", BRACKETS.sub(" ", text)))).split()


def folded_name_text(name, aliases):
    """Chuỗi tên bỏ dấu của node (tên và mọi cách viết), lưu để full-text index tìm theo từ."""
    return " | ".join(" ".join(folded_words(t)) for t in [name, *aliases])


ABOUT_MAX = 110


def about(attributes):
    """Một dòng nhận diện cho người chọn giữa các node trùng tên: giới tính, năm sinh, đầu câu mô tả ("" nếu node chưa có gì)."""
    from src.graph import profile  # nhập muộn: giữ resolve.py không phụ thuộc gì ngoài contract khi nạp
    if isinstance(attributes, str):
        try:
            attributes = json.loads(attributes or "{}")
        except ValueError:
            attributes = {}
    attributes = profile.view(attributes)
    bits = [attributes["gender"]] if attributes.get("gender") else []
    if attributes.get("birth_year"):
        bits.append(f"sinh {attributes['birth_year']}")
    summary = profile.summary(attributes.get("description"), ABOUT_MAX)
    return ", ".join(bits) + (": " if bits and summary else "") + (summary or "")


def _with_about(row):
    row["about"] = about(row.pop("attributes_json", None))
    return row


def _sorted(candidates):
    return sorted(candidates, key=lambda c: (-c["n_relations"], c["node_id"]))


class _Index:
    """Phần chung: find() tra lần lượt từng mức qua lookup(); partial() do lớp con cài."""

    def lookup(self, prefixed_keys, types=None):
        """{khóa có tiền tố: [ứng viên]} cho các khóa có node khớp."""
        raise NotImplementedError

    def partial(self, text, types=None, limit=20):
        raise NotImplementedError

    def find(self, text, types=None):
        """Ứng viên ở mức chặt nhất có kết quả, nhiều quan hệ trước. types: lọc theo node_type."""
        stop_first = rule_switch.enabled("res_find_level_priority")
        hits = {}
        for level in LEVELS:
            for found in self.lookup([f"{level}:{k}" for k in keys(text, level)], types).values():
                for candidate in found:
                    hits.setdefault(candidate["node_id"], candidate)
            if stop_first and hits:
                return _sorted(hits.values())
        return _sorted(hits.values()) if hits else []


class NameIndex(_Index):
    """Chỉ mục tên -> node, dựng một lần từ graph rồi tra nhiều lần."""

    def __init__(self, graph):
        self.nodes = {n["node_id"]: n for n in graph["nodes"]}
        self.table = defaultdict(dict)
        for node in graph["nodes"]:
            for key, text in node_keys(node["name"], node["aliases"]):
                self.table[key].setdefault(node["node_id"], text)
        self.edges = defaultdict(list)
        for rel in graph["relationships"]:
            self.edges[rel["source_id"]].append((rel["relation_type"], "out", rel["target_id"]))
            self.edges[rel["target_id"]].append((rel["relation_type"], "in", rel["source_id"]))
        self.words = {i: {w for t in [n["name"], *n["aliases"]] for w in folded_words(t)}
                      for i, n in self.nodes.items()}
        self._relationships = graph["relationships"]

    def filter_values(self):
        """Giá trị lọc có trên cạnh (chức vụ, vị trí...): xem edgefilter.values_of."""
        from src.graph import edgefilter  # nhập muộn: edgefilter nhập lại resolve
        return edgefilter.values_of({"relationships": self._relationships})

    def has_gender(self):
        """Graph có node nào ghi giới tính không (không thì luật không lọc theo "vợ", "con trai"...)."""
        from src.graph import profile  # nhập muộn như about()
        return any(profile.view(n.get("attributes")).get("gender") for n in self.nodes.values())

    def candidate(self, node_id, level, matched):
        node = self.nodes[node_id]
        edges = self.edges[node_id]
        return {
            "node_id": node_id, "name": node["name"], "node_type": node["node_type"],
            "match": level, "matched": matched, "n_relations": len(edges), "about": about(node.get("attributes")),
            "neighbours": [{"relation": r, "direction": d, "name": self.nodes[o]["name"]}
                           for r, d, o in sorted(edges, key=lambda e: (e[0], e[2]))[:NEIGHBOURS]],
        }

    def lookup(self, prefixed_keys, types=None):
        out = {}
        for key in prefixed_keys:
            found = [self.candidate(i, key.split(":", 1)[0], m) for i, m in self.table.get(key, {}).items()
                     if types is None or self.nodes[i]["node_type"] in types]
            if found:
                out[key] = found
        return out

    def partial(self, text, types=None, limit=20):
        want = set(folded_words(text))
        if not want:
            return []
        found = [self.candidate(i, "partial", self.nodes[i]["name"]) for i, words in self.words.items()
                 if want <= words and (types is None or self.nodes[i]["node_type"] in types)]
        return _sorted(found)[:limit]


class StoreIndex(_Index):
    """Tra tên trên database qua Neo4jStore; không giữ graph trong bộ nhớ."""

    def __init__(self, store):
        self.store = store

    def lookup(self, prefixed_keys, types=None):
        out = defaultdict(list)
        for row in self.store.lookup_names(sorted(set(prefixed_keys)), sorted(types or [])):
            out[row.pop("key")].append(_with_about(row))
        return dict(out)

    def partial(self, text, types=None, limit=20):
        words = folded_words(text)
        return [_with_about(r) for r in self.store.search_names(words, sorted(types or []), limit)] if words else []

    def filter_values(self):
        """Giá trị lọc có trên cạnh trong database (một truy vấn mỗi lần gọi)."""
        return self.store.filter_values()

    def has_gender(self):
        return self.store.has_gender()


def candidates_all(index, text, types=None):
    """Mọi node khớp ở bất kỳ mức nào (mỗi node giữ mức chặt nhất), để duyệt cả người trùng tên gốc.

    Thứ tự: mức chặt trước, rồi nhiều quan hệ trước. Không mức nào khớp thì tìm theo từng từ.
    """
    best = {}
    for level in LEVELS:
        for found in index.lookup([f"{level}:{k}" for k in keys(text, level)], types).values():
            for candidate in found:
                best.setdefault(candidate["node_id"], candidate)
    found = sorted(best.values(), key=lambda c: (LEVEL_ORDER[c["match"]], -c["n_relations"], c["node_id"]))
    return found or index.partial(text, types)


LEVEL_ORDER = {level: i for i, level in enumerate(LEVELS)}


def resolve(index, text, types=None):
    """("one", [ứng viên]) | ("many", [ứng viên]) | ("none", []).

    Không khớp ở ba mức thì tìm theo từng từ; kết quả khi đó mang match = "partial".
    """
    found = index.find(text, types) or index.partial(text, types)
    return ("none" if not found else "one" if len(found) == 1 else "many"), found


# Loại node mà một thuộc tính chỉ có nghĩa với nó.
ATTRIBUTE_TYPES = {"age": {"Person"}, "birth": {"Person"}, "birth_place": {"Person"}, "salary": {"Person"},
                   "revenue": {"Organization", "Company"}}


def prefer_types(candidates, types):
    """Ứng viên đúng loại; không ứng viên nào đúng loại thì giữ nguyên (loại chỉ là gợi ý, không được làm mất tên)."""
    if not rule_switch.enabled("res_prefer_types"):
        return candidates
    return [c for c in candidates if c["node_type"] in types] or candidates if types else candidates


def _unpunctuated(name):
    return " ".join(PUNCTUATION.sub(" ", normalize_name(name)).split())


def is_spelling_variant(chosen, other):
    """other chỉ là cách viết khác dấu câu của chosen ("Tai Tzu Ying" / "Tai Tzu-ying") và KHÔNG có quan hệ nào.

    Node như vậy không thể góp gì cho câu hỏi quan hệ. Mọi trường hợp khác (có phần trong ngoặc, khác loại, khác dấu tiếng
    Việt, tên trùng hẳn, hoặc node có quan hệ) vẫn là trùng tên và phải hỏi lại.
    """
    if not rule_switch.enabled("res_spelling_variant_filter"):
        return False
    return (not other.get("n_relations") and other["node_type"] == chosen["node_type"]
            and not BRACKETS.search(other["name"]) and normalize_name(other["name"]) != normalize_name(chosen["name"])
            and _unpunctuated(other["name"]) == _unpunctuated(chosen["name"]))


def describe(candidate):
    """Một dòng mô tả ứng viên cho người chọn."""
    near = "; ".join(f"{n['relation']}{'→' if n['direction'] == 'out' else '←'} {n['name']}"
                     for n in candidate["neighbours"]) or "chưa có quan hệ"
    shown = "" if candidate["matched"] == candidate["name"] else f' (khớp "{candidate["matched"]}")'
    return (f"{candidate['node_id']}  {candidate['name']}{shown}  [{candidate['node_type']}, "
            f"{candidate['match']}, {candidate['n_relations']} quan hệ]  {near}"
            + (f"  | {candidate['about']}" if candidate.get("about") else ""))
