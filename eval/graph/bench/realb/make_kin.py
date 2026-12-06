"""Dựng bộ câu hỏi về quan hệ người–người trên data thật (dataset realb), khung câu cố định, không LLM.

  python eval/graph/bench/realb/make_kin.py            # ghi eval/graph/bench/realb/questions.yaml
  python eval/graph/bench/realb/make_kin.py --check    # kiểm: file đã ghi còn khớp cách sinh hiện tại không

Vì sao khác mockb: cạnh thật nối người với người, mười sáu quan hệ, độ tin cậy 0,2 đến 1,0, và đáp án nhiều câu kèm giới tính
("con trai của X", "vợ của X"). Bộ này kiểm đúng những thứ đó: chiều của quan hệ, lọc giới tính (không đoán: node chưa rõ giới
tính không được tính vào đáp án), ngưỡng độ tin cậy 0,5, và các câu trùng tên hoặc ngoài phạm vi.

Đáp án tính bằng rawgraph.py: đọc thẳng các file jsonl của realb, không dùng build.py, query.py, nl.py, Cypher hay Neo4j.
Mỗi nhóm = một khung câu x một người; ba biến thể (dau, khong_dau, dien_dat) chung đáp án và chung tập dev/test. Người được chọn
phải có tên duy nhất (cả khi bỏ dấu, bỏ phần trong ngoặc, tính cả alias) trừ nhóm trùng tên, để câu không dấu không bị hiểu nhầm.
Chọn người theo băm md5 của (khung, node_id): không chọn theo việc luật có trả lời đúng hay không.

Khung câu và từ vựng do cùng một người (Claude) viết cùng lúc với luật trong src/graph/social.py, nên số đo trên tập này là số của
"người viết luật tự ra đề": không chứng minh tổng quát. Tập `fresh` viết riêng sau khi luật đóng băng (chưa có).
Đáp án do Claude/máy ghi (review: claude-mock), chưa có người chấm.
"""
import argparse
import hashlib
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))

from rawgraph import RawGraph  # noqa: E402

GRAPH = ROOT / "eval/graph/realb"
OUT = HERE / "questions.yaml"
THRESHOLD = 0.5            # ngưỡng độ tin cậy mặc định của engine: đáp án chỉ tính cạnh từ ngưỡng này
PER_FRAME = 6              # số người mỗi khung câu
MIN_STARTS = 8             # khung phải có ít nhất ngần này người (tên duy nhất) mới được đưa vào
M, F = "nam", "nữ"
SIBLING_NOTE = "graph không ghi anh hay em: đáp án là mọi anh chị em ruột đúng giới tính"

# (mã, chuỗi, bộ lọc giới tính [(bước, giới tính)], câu có dấu, câu diễn đạt khác, ghi chú). {X} là tên người.
FRAMES = [
    ("con", ["parent_of"], [], "Con của {X} là ai?", "{X} có những người con nào?", ""),
    ("con_trai", ["parent_of"], [(0, M)], "Con trai của {X} là ai?", "{X} có những người con trai nào?", ""),
    ("con_gai", ["parent_of"], [(0, F)], "Con gái của {X} là ai?", "{X} có những người con gái nào?", ""),
    ("cha_me", ["^parent_of"], [], "Cha mẹ của {X} là ai?", "{X} là con của ai?", ""),
    ("cha", ["^parent_of"], [(0, M)], "Cha của {X} là ai?", "Ai là cha của {X}?", ""),
    ("me", ["^parent_of"], [(0, F)], "Mẹ của {X} là ai?", "Ai là mẹ của {X}?", ""),
    ("vo_chong", ["spouse_of"], [], "Vợ hoặc chồng của {X} là ai?", "{X} kết hôn với ai?", ""),
    ("vo", ["spouse_of"], [(0, F)], "Vợ của {X} là ai?", "Ai là vợ của {X}?", ""),
    ("chong", ["spouse_of"], [(0, M)], "Chồng của {X} là ai?", "Ai là chồng của {X}?", ""),
    ("anh_chi_em", ["sibling_of"], [], "Anh chị em ruột của {X} là những ai?", "{X} có những anh chị em nào?", ""),
    ("anh_em_trai", ["sibling_of"], [(0, M)], "Anh trai của {X} là ai?", "Em trai của {X} là ai?", SIBLING_NOTE),
    ("chi_em_gai", ["sibling_of"], [(0, F)], "Chị gái của {X} là ai?", "Em gái của {X} là ai?", SIBLING_NOTE),
    ("ho_hang", ["relative_of"], [], "Họ hàng của {X} là những ai?", "{X} có những người họ hàng nào?", ""),
    ("cap_tren", ["^superior_of"], [], "Cấp trên của {X} là ai?", "Ai chỉ huy {X}?", ""),
    ("cap_duoi", ["superior_of"], [], "Cấp dưới của {X} là những ai?", "{X} chỉ huy những ai?", ""),
    ("ke_nhiem", ["^successor_of"], [], "Ai kế nhiệm {X}?", "Người kế nhiệm của {X} là ai?", ""),
    ("tien_nhiem", ["successor_of"], [], "{X} kế nhiệm ai?", "Người tiền nhiệm của {X} là ai?", ""),
    ("thay", ["^mentor_of"], [], "Thầy của {X} là ai?", "Ai là sư phụ của {X}?", ""),
    ("hoc_tro", ["mentor_of"], [], "Học trò của {X} là những ai?", "{X} dạy những ai?", ""),
    ("ban", ["friend_of"], [], "Bạn của {X} là ai?", "{X} là bạn của những ai?", ""),
    ("nguoi_yeu", ["partner_of"], [], "Người yêu của {X} là ai?", "Bạn đời của {X} là ai?", ""),
    ("hop_tac", ["collaborates_with"], [], "{X} hợp tác với những ai?", "Đồng nghiệp của {X} là ai?", ""),
    ("cung_nhom", ["same_group_as"], [], "Những ai cùng nhóm với {X}?", "Đồng đội của {X} là ai?", ""),
    ("cung_su_kien", ["co_involved_with"], [], "Những ai cùng tham gia sự kiện với {X}?",
     "{X} cùng tham gia sự kiện với những ai?", ""),
    ("doi_thu", ["confronts"], [], "Đối thủ của {X} là ai?", "{X} đối đầu với những ai?", ""),
    ("dong_vai", ["portrays"], [], "{X} đóng vai ai?", "{X} thủ vai những nhân vật nào?", ""),
    ("duoc_dong", ["^portrays"], [], "Ai đóng vai {X}?", "Ai thủ vai {X}?", ""),
    ("the_hien", ["performs_work_of"], [], "{X} thể hiện tác phẩm của ai?", "{X} hát nhạc của ai?", ""),
    ("duoc_the_hien", ["^performs_work_of"], [], "Ai thể hiện tác phẩm của {X}?", "Ai hát nhạc của {X}?", ""),
    # Hai bước
    ("cap_duoi_cua_cap_tren", ["^superior_of", "superior_of"], [], "Cấp dưới của cấp trên của {X} là ai?",
     "Những người cấp dưới của cấp trên của {X} là ai?", ""),
    ("vo_chong_cua_anh_em", ["sibling_of", "spouse_of"], [], "Vợ hoặc chồng của anh chị em của {X} là ai?",
     "Vợ hoặc chồng của anh chị em ruột của {X} là những ai?", ""),
    ("anh_em_cua_cha_me", ["^parent_of", "sibling_of"], [], "Anh chị em của cha mẹ của {X} là ai?",
     "Anh chị em của cha mẹ {X} là những ai?", ""),
]

# Câu ngoài phạm vi: graph chỉ có quan hệ người–người nên cả câu về nơi làm việc, trường học, sở hữu cũng ngoài phạm vi.
OUT_OF_SCOPE = [
    "Hôm nay thời tiết Hà Nội thế nào?",
    "Cách nấu phở bò ngon nhất là gì?",
    "Giá vàng hôm nay bao nhiêu?",
    "{X} làm việc ở đâu?",
    "{X} học ở trường nào?",
    "Công ty nào do {X} sở hữu?",
]


def fold(text):
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").casefold()


# Chức danh đứng đầu tên (viết thường, bỏ dấu): "Bà Lê Chân" và "Lê Chân" là hai cách viết cùng một tên gốc. Danh sách này viết lại
# theo hiểu biết về cách gọi người Việt, không đọc từ src/graph/resolve.py (cái đang được đo).
TITLES = [tuple(t.split()) for t in ("nsnd", "nsut", "gs", "pgs", "ts", "ths", "bs", "ks", "ong", "ba", "hlv", "nha bao", "ca si",
                                     "dien vien", "doanh nhan", "cau thu", "nhac si", "dao dien", "nghe si", "huan luyen vien")]


def strip_titles(folded_name):
    words = folded_name.split()
    while len(words) > 2:
        title = next((t for t in TITLES if tuple(words[:len(t)]) == t and len(words) - len(t) >= 2), None)
        if not title:
            break
        words = words[len(title):]
    return " ".join(words)


def head(text):
    """Phần đứng trước dấu phẩy hoặc dấu gạch ("Thể Công – Viettel" -> "Thể Công")."""
    return re.split(r"\s[-–—]\s|,", text)[0]


def clean(name):
    return re.sub(r"\s*\([^)]*\)\s*$", "", unicodedata.normalize("NFC", name)).strip()


def without_marks(question):
    return re.sub(r"\s+", " ", re.sub(r"[?!.,]", "", fold(question))).strip()


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


class Maker:
    def __init__(self):
        self.g = RawGraph(GRAPH)
        self.own = defaultdict(set)      # tên đã bỏ dấu, bỏ ngoặc, hạ chữ thường (của tên hoặc alias) -> các node mang tên đó
        self.loose = defaultdict(set)    # như trên nhưng thêm dạng bỏ từ đầu ("Bà Lê Chân" khớp "Lê Chân"): engine coi là cùng tên gốc
        self.keys = {}
        for node_id, node in self.g.nodes.items():
            texts = [node["name"], *node["aliases"]]
            own = {fold(clean(text)) for text in texts}
            loose = own | {strip_titles(fold(clean(part))) for text in texts for part in (text, head(text))}
            self.keys[node_id] = own, loose
            for k in own:
                self.own[k].add(node_id)
            for k in loose:
                self.loose[k].add(node_id)

    def unique(self, node_id):
        """Không node nào khác trùng tên với node này, kể cả khi bỏ dấu và bỏ một từ đầu ở bên nào đó."""
        own, loose = self.keys[node_id]
        others = {n for k in own for n in self.loose[k]} | {n for k in loose for n in self.own[k]}
        return others <= {node_id}

    def homonym_group(self, key):
        """Các node trùng tên gốc đúng `key` và không còn node nào khác chỉ khớp lỏng: bộ ứng viên engine phải hỏi lại."""
        ids = self.own[key]
        return ids if len(ids) >= 2 and self.loose[key] == ids else None

    def pick(self, frame, candidates, count):
        return sorted(candidates, key=lambda i: md5(f"{frame}|{i}"))[:count]

    def question(self, group, kind, variant, text, start, chain, expected, node_filters=(), note="", **extra):
        names = lambda ids: [self.g.nodes[i]["name"] for i in ids]
        return {"id": None, "dataset": "realb", "group": group, "split": None, "kind": kind, "variant": variant,
                "question": text, "hops": len(chain),
                "direction": None if not chain else "reverse" if all(s.startswith("^") for s in chain) else
                "forward" if not any(s.startswith("^") for s in chain) else "mixed",
                "start": list(start), "start_names": names(start), "chain": list(chain),
                **({"node_filters": [{"step": s, "attribute": "gender", "value": v} for s, v in node_filters]}
                   if node_filters else {}),
                "expected": sorted(expected), "expected_names": [self.g.nodes[i]["name"] for i in sorted(expected)],
                "review": "claude-mock", "note": note, **extra}

    def variants(self, group, kind, texts, start, chain, expected, node_filters=(), note="", **extra):
        out = [self.question(group, kind, "dau", texts[0], start, chain, expected, node_filters, note, **extra),
               self.question(group, kind, "khong_dau", without_marks(texts[0]), start, chain, expected, node_filters,
                             note, **extra)]
        if len(texts) > 1:
            out.append(self.question(group, kind, "dien_dat", texts[1], start, chain, expected, node_filters, note, **extra))
        return out

    def build(self):
        g, groups = self.g, []   # groups: [(loại, mã khung, [câu])]
        number = defaultdict(int)

        def add(kind, frame, questions):
            number[kind] += 1
            groups.append((kind, frame, questions))

        for code, chain, node_filters, dau, other, note in FRAMES:
            nodes = list(g.nodes)
            full = [s for s in nodes if g.answer(s, chain, node_filters, THRESHOLD)]
            usable = [s for s in full if self.unique(s)]
            if len(usable) < MIN_STARTS:
                print(f"bỏ khung {code}: chỉ {len(usable)} người đủ điều kiện (cần {MIN_STARTS})", file=sys.stderr)
                continue
            for start in self.pick(code, usable, PER_FRAME):
                name = g.nodes[start]["name"]
                expected = g.answer(start, chain, node_filters, THRESHOLD)
                add("answer", code, self.variants(f"{code}:{start[:8]}", "answer",
                                                   [dau.format(X=name), other.format(X=name)], [start], chain, expected,
                                                   node_filters, note, frame=code))
            # Đáp án rỗng, hai kiểu đối chứng: (1) quan hệ có nhưng toàn cạnh dưới ngưỡng; (2) có người nhưng chưa rõ giới tính.
            below = [s for s in nodes if not g.answer(s, chain, node_filters, THRESHOLD) and g.answer(s, chain, node_filters, 0.0)
                     and self.unique(s)]
            unknown = []
            if node_filters:
                relaxed = [s for s in nodes if g.answer(s, chain, [], THRESHOLD) and not g.answer(s, chain, node_filters, THRESHOLD)
                           and self.unique(s)]
                # "chưa rõ giới tính" thật sự: có ít nhất một node đáp án chưa có giới tính
                unknown = [s for s in relaxed if any(g.gender(n) is None for n in g.answer(s, chain, [], THRESHOLD))]
            for label, pool, why in (("below", below, "toàn cạnh dưới ngưỡng 0,5 nên không có đáp án"),
                                     ("unknown", unknown, "có người nhưng chưa rõ giới tính nên không tính (không đoán)")):
                for start in self.pick(f"{code}-{label}", pool, 1):
                    name = g.nodes[start]["name"]
                    add("empty", code, self.variants(f"{code}-{label}:{start[:8]}", "empty",
                                                       [dau.format(X=name), other.format(X=name)], [start], chain, [], node_filters,
                                                       f"{note + '; ' if note else ''}{why}", frame=code))

        # Tổng quan và thuộc tính
        connected = [n for n in g.nodes if self.unique(n) and any(
            g.out[r, n] or g.inn[r, n] for r in g.symmetric)]
        for start in self.pick("overview", connected, 8):
            name = g.nodes[start]["name"]
            add("overview", "overview", self.variants(f"overview:{start[:8]}", "overview",
                                                      [f"{name} là ai?", f"Cho tôi biết về {name}"], [start], [], []))
        born = [n for n in connected if g.nodes[n]["attributes"].get("birth_year")]
        for start in self.pick("birth", born, 8):
            node = g.nodes[start]
            add("attribute", "birth", self.variants(f"birth:{start[:8]}", "attribute",
                                                    [f"{node['name']} sinh năm nào?", f"Năm sinh của {node['name']}?"], [start], [], [],
                                                    attribute="birth_year", expected_value=node["attributes"]["birth_year"]))
        unborn = [n for n in connected if not g.nodes[n]["attributes"].get("birth_year")]
        for start in self.pick("unborn", unborn, 3):
            name = g.nodes[start]["name"]
            add("attribute", "unborn", self.variants(f"unborn:{start[:8]}", "attribute",
                                                     [f"{name} sinh năm nào?"], [start], [], [], attribute="birth_year",
                                                     expected_value=None, note="graph không có năm sinh của người này"))

        # Trùng tên: các node cùng tên gốc (giữ dấu), ít nhất một node có cạnh, câu hỏi một quan hệ có trong graph
        homonyms = []
        for key in self.own:
            ids = self.homonym_group(key)
            # tên dùng trong câu hỏi: tên chính (không phải alias) của một node trong nhóm, và mọi node trong nhóm đều có tên chính
            # hoặc alias đúng bằng tên đó khi bỏ dấu
            names = sorted({clean(g.nodes[i]["name"]) for i in ids or () if fold(clean(g.nodes[i]["name"])) == key})
            if ids and names and any(g.answer(i, ["parent_of"], [], 0.0) or g.answer(i, ["spouse_of"], [], 0.0) for i in ids):
                homonyms.append((sorted(ids), names[0]))
        for ids, name in sorted(homonyms, key=lambda t: md5("|".join(t[0])))[:8]:
            add("ambiguous", "homonym", self.variants(f"homonym:{md5(name)[:8]}", "ambiguous",
                                                       [f"Con của {name} là ai?"], ids, ["parent_of"], [])[:1])

        for text in OUT_OF_SCOPE:
            start = self.pick(f"oos{text}", connected, 1)[0] if "{X}" in text else None
            question = text.format(X=g.nodes[start]["name"]) if start else text
            add("out_of_scope", "oos", [self.question(f"oos:{md5(text)[:8]}", "out_of_scope", "dau", question, [], [], [])])
        return groups

    def questions(self):
        """Gán id và tập dev/test: trong mỗi khung, xếp nhóm theo băm rồi xen kẽ dev, test."""
        groups = self.build()
        by_frame = defaultdict(list)
        for kind, frame, questions in groups:
            by_frame[kind, frame].append(questions)
        out = []
        counters = defaultdict(int)
        for (kind, frame), items in sorted(by_frame.items()):
            items.sort(key=lambda qs: md5(qs[0]["group"]))
            for i, qs in enumerate(items):
                split = "dev" if i % 2 == 0 else "test"
                for q in qs:
                    q["split"] = split
                out.append(qs)
        out.sort(key=lambda qs: (qs[0]["kind"] != "answer", qs[0]["group"]))
        flat = []
        for n, qs in enumerate(out, 1):
            for k, q in enumerate(qs, 1):
                q["group"], q["id"] = f"P{n:03d}", f"P{n:03d}-{k}"
                flat.append(q)
        return flat


HEADER = """# [graph-query] Bộ câu hỏi quan hệ người–người trên data thật (dataset realb), sinh bằng
# eval/graph/bench/realb/make_kin.py, không sửa tay. Đáp án tính từ cạnh thô (rawgraph.py), ngưỡng độ tin cậy {threshold}.
# kind: answer | empty (đáp án rỗng, kèm lý do ở note) | overview | attribute | ambiguous | out_of_scope.
# node_filters: bộ lọc giới tính gold ({{step, attribute, value}}; bước đếm từ 0). frame: khung câu (xem FRAMES).
# Ghi lại ở eval/graph/bench/README.md tập nào đã chạy mấy lần; đáp án do máy ghi (review: claude-mock).
"""


def render(questions):
    return HEADER.format(threshold=THRESHOLD) + yaml.safe_dump(questions, allow_unicode=True, sort_keys=False, width=140)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    questions = Maker().questions()
    text = render(questions)
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("khớp" if same else f"{OUT} khác cách sinh hiện tại")
        sys.exit(0 if same else 1)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    kinds, splits = defaultdict(int), defaultdict(int)
    for q in questions:
        kinds[q["kind"]] += 1
        splits[q["split"]] += 1
    print(f"đã ghi {OUT.relative_to(ROOT)}: {len(questions)} câu, {len({q['group'] for q in questions})} nhóm; "
          f"{dict(kinds)}; {dict(splits)}")


if __name__ == "__main__":
    main()
