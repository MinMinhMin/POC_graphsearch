"""Câu hỏi tiếng Việt -> kế hoạch truy vấn: thực thể xuất phát và chuỗi quan hệ trong ontology.

Hai bộ phân tích cho cùng một kết quả (Plan):
  rules  luật và từ khóa, không cần mạng. Thực thể tìm bằng cách thử mọi cụm từ liên tiếp trong câu
         với chỉ mục tên trên database (cụm dài nhất có node khớp); quan hệ nhận theo cụm từ khóa,
         chiều suy từ vị trí so với thực thể, thứ tự theo khoảng cách tới thực thể.
  llm    LLM chỉ được chọn tên thực thể và chuỗi quan hệ có trong ontology; không viết Cypher.
Mọi chuỗi đều qua query.position_types (đúng loại node từng bước) trước khi sinh Cypher.

Bộ lọc theo thuộc tính của cạnh (Plan.filters, xem edgefilter.py): "ai là chủ tịch của Vingroup" là chuỗi ^works_for kèm bộ lọc
role = "chủ tịch" ở bước đó. Luật nhận cụm lọc bằng chính các giá trị có trên cạnh trong database (index.filter_values), không
có danh sách chức vụ viết tay; LLM điền trường filter.

Mỗi kế hoạch có một ý định (intent):
  relation      đi theo chuỗi quan hệ từ thực thể
  overview      "X là ai": xem các quan hệ quanh thực thể
  attribute     hỏi một thuộc tính của thực thể (sinh năm nào, doanh thu): chỉ trả lời khi node có thuộc tính đó
  out_of_scope  (chỉ LLM) câu hỏi ngoài những gì graph trả lời được
Chế độ auto: luật chạy trước; luật không nhận ra ý định thì mới hỏi LLM.
"""
import itertools
import json
import re
import unicodedata
from dataclasses import dataclass, field

from src.graph import edgefilter, query, resolve

LEVEL_RANK = {level: i for i, level in enumerate(resolve.LEVELS)}
MAX_SPAN = 12

# Nhãn tiếng Việt cho từng quan hệ: (chiều xuôi, chiều ngược). Dùng cho LLM và giao diện.
RELATION_LABELS = {
    "works_for": ("làm việc, giữ chức vụ tại", "có người làm việc là"),
    "owns": ("sở hữu", "thuộc sở hữu của"),
    "participates_in": ("tham gia sự kiện", "có người tham gia là"),
    "subsidiary_of": ("là công ty con của", "có công ty con là"),
    "develops": ("phát triển dự án", "được phát triển bởi"),
    "organizes": ("tổ chức sự kiện", "do ai tổ chức"),
    "hosts": ("có hoạt động, sự kiện", "diễn ra tại dự án"),
    "spouse_of": ("là vợ hoặc chồng của", "là vợ hoặc chồng của"),
    "plays_for": ("thi đấu cho", "có cầu thủ là"),
    "studied_at": ("học tại", "có người từng học là"),
    "part_of": ("thuộc hệ thống", "gồm các cơ sở"),
}


def step_label(step):
    reverse, name = step.startswith("^"), step.lstrip("^")
    labels = RELATION_LABELS.get(name)
    if not labels:
        return step
    return labels[1] if reverse else labels[0]


class ParseError(ValueError):
    pass


class OutOfScope(ParseError):
    """LLM xác định câu hỏi nằm ngoài phạm vi graph; không thử bộ phân tích khác."""


# Thuộc tính của node (không phải quan hệ): (khóa, nhãn, mẫu trong câu hỏi, các khóa có thể có trong node["attributes"]).
# Node hiện chưa mang thuộc tính nào (attributes = {}), nên câu hỏi loại này được từ chối cho tới khi dữ liệu có.
ATTRIBUTES = [
    # Tuổi không lưu trong graph: tính từ năm sinh (engine._age). Đứng trước "birth" để "bao nhiêu tuổi" vào đây.
    ("age", "tuổi", r"bao nhiêu tuổi|mấy tuổi|tuổi của|tuổi bao nhiêu|tuổi mấy|tuổi là|bao nhiêu xuân",
     ("age", "birth_year", "birth_date", "born", "year_of_birth")),
    ("birth", "ngày hoặc năm sinh", r"sinh năm|năm sinh|sinh vào năm|sinh ngày|ngày sinh|sinh khi nào",
     ("birth_year", "birth_date", "born", "year_of_birth")),
    ("birth_place", "nơi sinh", r"nơi sinh|sinh ra ở|sinh ra tại|quê quán|quê ở|quê", ("birth_place", "hometown")),
    ("revenue", "doanh thu", r"doanh thu|doanh số|lợi nhuận", ("revenue", "profit")),
    ("wealth", "tài sản", r"tài sản|vốn hóa|vốn điều lệ|giá cổ phiếu", ("net_worth", "market_cap", "capital")),
    ("contact", "thông tin liên hệ", r"số điện thoại|điện thoại|email|địa chỉ|website", ("phone", "email", "address")),
    ("salary", "thu nhập", r"lương|thu nhập", ("salary", "income")),
]
OVERVIEW = (r"là ai|là gì|là người nào|là công ty nào|liên quan|thông tin|giới thiệu|kể về|quan hệ của|quan hệ với"
            r"|cho (?:tôi|mình|em) biết về|nói (?:cho (?:tôi|mình) )?về|tìm hiểu về")


def attribute_label(key):
    return next((label for k, label, _, _ in ATTRIBUTES if k == key), key)


def attribute_names(key):
    """Các khóa có thể có trong node["attributes"] cho một thuộc tính (khóa của ATTRIBUTES hoặc tên LLM đặt)."""
    names = next((list(n) for k, _, _, n in ATTRIBUTES if k == key), [])
    return [key, *names]


@dataclass
class Plan:
    entity: str                    # cụm từ chỉ thực thể xuất phát, như người dùng viết
    chain: list                    # ["works_for", "^subsidiary_of", ...]; rỗng = xem quan hệ quanh thực thể
    parser: str                    # "rules" | "llm"
    entity_types: list = None      # loại node gợi ý cho thực thể (None: không lọc)
    candidates: list = None        # ứng viên đã tra được trong lúc phân tích (rules), để khỏi tra lại
    explanation: str = ""
    notes: list = field(default_factory=list)
    alternatives: list = field(default_factory=list)  # chuỗi hợp lệ khác khi cụm từ có nhiều nghĩa
    intent: str = "relation"       # relation | overview | attribute
    attribute: str = None          # intent attribute: thuộc tính của thực thể; intent relation: thuộc tính hiện trên mỗi kết quả
    unused: list = field(default_factory=list)  # từ chỉ quan hệ (HINT_WORDS) luật thấy mà không dùng vào chuỗi
    filters: list = field(default_factory=list)  # [{"step": 0, "attribute": "role", "value": "chủ tịch"}], xem edgefilter.py

    def as_dict(self):
        return {"entity": self.entity, "chain": self.chain, "parser": self.parser,
                "entity_types": self.entity_types, "explanation": self.explanation, "notes": self.notes,
                "alternatives": self.alternatives, "intent": self.intent, "attribute": self.attribute,
                "unused": self.unused, "filters": self.filters}


def check_chain(chain, ontology, start_types=None):
    """Lỗi (chuỗi) nếu chuỗi sai, None nếu dùng được. start_types: loại của node xuất phát."""
    if not chain:
        return None
    try:
        types = query.position_types(chain, ontology)
    except ValueError as error:
        return str(error)
    if start_types and not set(types[0]) & set(start_types):
        return (f"bước đầu {chain[0]} cần node loại {', '.join(types[0])}, "
                f"nhưng thực thể là {', '.join(sorted(start_types))}")
    return None


# ---------------------------------------------------------------------------------------------------
# Bộ phân tích bằng luật

# Cụm danh từ chỉ quan hệ, chuỗi cố định bất kể vị trí ("đồng đội của X", "công ty con của X").
NOUNS = [
    (r"đồng nghiệp(?:\s+\w+){0,3}?\s+cùng\s+(?:làm việc|làm|công tác)(?:\s+(?:tại|ở|với))?"
     r"|đồng nghiệp|cùng (?:làm việc|công tác) với|làm cùng công ty với", [["works_for", "^works_for"]]),
    (r"đồng đội|cùng (?:câu lạc bộ|đội|clb) với|chơi cùng đội với", [["plays_for", "^plays_for"]]),
    (r"(?:học )?cùng trường(?: với)?|bạn học|bạn cùng trường", [["studied_at", "^studied_at"]]),
    (r"công ty con|công ty thành viên|đơn vị thành viên|thành viên của tập đoàn", [["^subsidiary_of"]]),
    (r"công ty mẹ|tập đoàn mẹ", [["subsidiary_of"]]),
    (r"(?:người )?(?:vợ|chồng)(?: của)?", [["spouse_of"]]),
    # Cùng làm một việc với X: hai bước, đi qua nơi/sự kiện chung rồi về phía người.
    (r"(?:chơi|đá|thi đấu) cùng(?: với)?|cùng (?:thi đấu|chơi|đá)(?: với)?", [["plays_for", "^plays_for"]]),
    (r"cùng (?:tham gia|tham dự|góp mặt|dự)(?: (?:sự kiện|giải đấu|giải|cuộc thi|chương trình))?(?: với)?",
     [["participates_in", "^participates_in"]]),
    (r"(?:cùng|chung) (?:tập đoàn|hệ thống|công ty mẹ)(?: với)?", [["subsidiary_of", "^subsidiary_of"]]),
    # Vòng 2 (thêm sau khi đã xem lỗi của tập test mockb; xem eval/graph/bench/README.md)
    (r"(?:(?:làm việc|làm|công tác) )?cùng (?:nơi|cơ quan|đơn vị|chỗ)(?: làm việc)?(?: với)?",
     [["works_for", "^works_for"]]),
    (r"(?:(?:tham gia|tham dự|góp mặt|dự thi|dự) )?cùng (?:sự kiện|giải đấu|giải|cuộc thi|chương trình)(?: với)?",
     [["participates_in", "^participates_in"]]),
    (r"đồng môn|bạn đồng khóa", [["studied_at", "^studied_at"]]),
    (r"(?:nhân sự|nhân viên)(?: của)?", [["^works_for"], []]),
    (r"đội hình(?: của)?", [["^plays_for"], []]),
    # Danh từ chỉ vai đứng trước tên tổ chức ("cầu thủ Hà Nội FC", "cựu sinh viên Đại học Y"): tập người của tổ chức.
    # Option [] ở cuối: đứng trước tên người thì là chức danh ("cầu thủ Bùi Tiến Dũng"), bỏ qua.
    (r"cầu thủ(?: của)?", [["^plays_for"], []]),
    (r"cựu (?:sinh viên|học sinh|học viên)(?: của)?", [["^studied_at"], []]),
]

# Động từ chỉ quan hệ: chiều theo vị trí (thực thể đứng trước -> xuôi, đứng sau -> ngược).
VERBS = [
    (r"làm việc|làm (?:ở|tại|cho)|công tác|giữ chức(?: vụ)?|đảm nhiệm|giữ vị trí|lãnh đạo|điều hành"
     r"|giảng dạy|dạy (?:ở|tại)|làm (?:tổng giám đốc|giám đốc|chủ tịch|ceo|huấn luyện viên)", ["works_for"]),
    (r"thi đấu|khoác áo|chơi cho|đá cho|chơi bóng cho", ["plays_for"]),
    # "học" đứng một mình mới là động từ; trong "đại học", "trung học", "khoa học" thì là danh từ.
    (r"tốt nghiệp|theo học|được đào tạo|(?<!đại )(?<!trung )(?<!tiểu )(?<!cao )(?<!khoa )(?<!nhập )học", ["studied_at"]),
    (r"sở hữu|là chủ(?: sở hữu)?(?!\s+tịch)", ["owns"]),
    (r"tham gia|tham dự|góp mặt|có mặt|dự thi", ["participates_in"]),
    (r"phát triển|xây dựng|thực hiện|triển khai", ["develops"]),
    (r"(?:đứng ra )?tổ chức(?= (?:sự kiện|hội|lễ|chương trình|giải|cuộc|những|các))|do \w+(?: \w+)? tổ chức",
     ["organizes"]),
    (r"có (?:những |các )?(?:hoạt động|sự kiện)|diễn ra", ["hosts"]),
    (r"trực thuộc|thuộc(?: về)?|là thành viên của", ["subsidiary_of", "part_of"]),
]
# Từ gần như chắc chắn mang ý quan hệ ("học chung trường với", "cùng ... với"). Luật có nhận ra chuỗi mà còn sót
# một từ này thì chuỗi có thể thiếu bước: auto hỏi thêm LLM (xem parse). Không đưa "còn", "khác", "nữa" vào đây:
# "đồng đội của X còn thi đấu cho ... nào" luật hiểu đúng dù "còn" không thuộc cụm nào.
HINT_WORDS = {"cung", "chung", "dong"}
CONJUNCTION = re.compile(r"^[\s,/]*(?:(?:hoặc|và|hay|cũng như|hoặc là)[\s,/]*)*$")
WORD = re.compile(r"\w+", re.UNICODE)
STOP = set("""ai những các nào gì đâu ở tại cho của với là có đã đang từng hiện còn người ông bà anh chị cô
em hãy biết liệt kê tìm bao nhiêu mấy không vậy thì được và hoặc hay cùng một mà nơi vào đó này kia ra
công ty tập đoàn câu lạc bộ clb đội trường dự án sự kiện hoạt động tổ chức hệ thống thống""".split())


def _norm(text):
    return unicodedata.normalize("NFC", text).lower()


@dataclass
class _Segment:
    start: int
    end: int
    options: list      # các phương án chuỗi (list[list[str]]) theo thứ tự ưu tiên
    text: str


def _mask(text, spans):
    chars = list(text)
    for start, end in spans:
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def find_entity_span(question, index, levels=resolve.LEVELS):
    """Cụm từ dài nhất trong câu có node khớp tên. Trả (start, end, cụm, ứng viên) hoặc None.

    levels: các mức khớp được tính (mặc định cả ba; bỏ "folded" thì chỉ nhận tên gõ đúng dấu).
    """
    words = list(WORD.finditer(question))
    spans = {}
    for i in range(len(words)):
        for j in range(i, min(len(words), i + MAX_SPAN)):
            start, end = words[i].start(), words[j].end()
            if question[start:end].count("(") > question[start:end].count(")") and question[end:end + 1] == ")":
                end += 1  # "Lệ Quyên (bolero)": lấy cả dấu đóng ngoặc, không thì phần phân biệt không khớp tên nào
            text = question[start:end]
            for level in levels:
                for key in resolve.keys(text, level, split_head=False):
                    spans.setdefault(f"{level}:{key}", []).append((start, end, text, j - i + 1))
    found = index.lookup(list(spans))
    best = None
    for key, candidates in found.items():
        level = key.split(":", 1)[0]
        for start, end, text, length in spans[key]:
            score = (length, -LEVEL_RANK[level], -start)
            if best is None or score > best[0]:
                best = (score, start, end, text, level)
    if best is None:
        return None
    _, start, end, text, level = best
    status, candidates = resolve.resolve(index, text)
    return start, end, text, candidates


def _partial_entity(question, masked, index):
    """Không cụm nào khớp đúng tên: thử tìm theo từng từ trên phần còn lại của câu."""
    words = [m for m in WORD.finditer(masked) if _norm(m.group()) not in STOP]
    chunks, current = [], []
    for w in words:
        if current and masked[current[-1].end():w.start()].strip():
            chunks.append(current)
            current = []
        current.append(w)
    if current:
        chunks.append(current)
    for chunk in sorted(chunks, key=len, reverse=True):
        start, end = chunk[0].start(), chunk[-1].end()
        found = index.partial(question[start:end])
        if found:
            return start, end, question[start:end], found
    return None


def _folded(text):
    """Chữ thường, bỏ dấu, giữ nguyên độ dài (mỗi ký tự NFC thành đúng một ký tự)."""
    folded = resolve.fold(_norm(text))
    assert len(folded) == len(text)
    return folded


def _segments(question, entity_start, entity_end):
    # So khớp trên câu đã bỏ dấu với mẫu đã bỏ dấu: gõ "lam viec o dau" vẫn nhận ra quan hệ.
    lower = _folded(question)
    taken = [(entity_start, entity_end)]
    segments = []
    for patterns, is_noun in ((NOUNS, True), (VERBS, False)):
        for pattern, options in patterns:
            for m in re.finditer(rf"(?<!\w)(?:{_folded(pattern)})(?!\w)", _mask(lower, taken)):
                if not m.group().strip():
                    continue
                if is_noun:
                    opts = [list(o) for o in options]
                else:
                    after = m.start() >= entity_end
                    forward = [[name] for name in options]
                    backward = [["^" + name] for name in options]
                    opts = forward + backward if after else backward + forward
                segments.append(_Segment(m.start(), m.end(), opts, question[m.start():m.end()]))
                taken.append((m.start(), m.end()))
    return sorted(segments, key=lambda s: s.start)


def _merge_alternatives(segments, question):
    """'làm việc hoặc giữ chức vụ tại' là một bước: gộp hai đoạn liền nhau cùng phương án.

    Hai quan hệ khác nhau nối bằng 'hoặc' ('làm việc hoặc học ở') là phép hợp, chuỗi một đường không
    biểu diễn được: báo lỗi thay vì ghép thành chuỗi sai.
    """
    merged = []
    for seg in segments:
        joined = merged and bool(CONJUNCTION.match(_norm(question[merged[-1].end:seg.start])))
        if joined and merged[-1].options == seg.options:
            merged[-1] = _Segment(merged[-1].start, seg.end, seg.options, question[merged[-1].start:seg.end])
        elif joined:
            raise ParseError(f'câu hỏi gộp hai quan hệ khác nhau ("{merged[-1].text}", "{seg.text}"); '
                             "chuỗi quan hệ chỉ đi một đường, hãy hỏi từng quan hệ")
        else:
            merged.append(seg)
    return merged


def _context_order(segments, question):
    """'thuộc' là subsidiary_of hay part_of: ưu tiên theo từ trong câu."""
    lower = _norm(question)
    prefer_part = re.search(r"trường|hệ thống|cơ sở", lower) and not re.search(r"tập đoàn|công ty mẹ", lower)
    for seg in segments:
        if prefer_part and any(o and o[0].lstrip("^") == "subsidiary_of" for o in seg.options) and \
                any(o and o[0].lstrip("^") == "part_of" for o in seg.options):
            seg.options.sort(key=lambda o: not o or o[0].lstrip("^") != "part_of")
    return segments


def _attribute(question):
    """(khóa, nhãn) của thuộc tính được hỏi, hoặc None. So khớp trên chữ đã bỏ dấu để gõ không dấu vẫn nhận ra."""
    lower = _folded(question)
    for key, label, pattern, _ in ATTRIBUTES:
        if re.search(rf"(?<!\w)(?:{_folded(pattern)})(?!\w)", lower):
            return key, label
    return None


def _is_overview(question, start, end):
    """Câu chỉ nêu thực thể ("Vingroup"), hoặc hỏi chung ("X là ai?"), không kèm yêu cầu nào khác."""
    if re.search(rf"(?<!\w)(?:{_folded(OVERVIEW)})(?!\w)", _folded(question)):
        return True
    rest = _mask(question, [(start, end)])
    return not [m for m in WORD.finditer(rest) if _norm(m.group()) not in STOP]


def _after_role_noun(question, start, end):
    """Cụm tên bắt đầu bằng danh từ chỉ vai ("Cầu thủ Hà Nội FC", "Cựu sinh viên Đại học Y"): vị trí bắt đầu phần tên.

    Chỉ số mức clean coi "cầu thủ", "cựu sinh viên" là chức danh nên cụm dài nhất nuốt luôn từ này; ở đây tách ra để
    nó thành một cụm quan hệ (xem NOUNS, mục có option []).
    """
    folded = _folded(question)
    for pattern, options in NOUNS:
        if [] in options:
            m = re.match(rf"(?:{_folded(pattern)})\s+", folded[start:end])
            if m and start + m.end() < end:
                return start + m.end()
    return start


# "cựu giám đốc", "nguyên chủ tịch": hỏi chức vụ đã thôi. Graph có start_date, end_date nhưng chưa lọc theo thời gian,
# nên không trả lời bằng cách coi đó là chức vụ hiện tại.
FORMER_WORDS = {"cuu", "nguyen"}
MAX_FILTER_WORDS = 7


def _find_filter(question, entity_start, entity_end, index):
    """Cụm chỉ giá trị lọc trong câu ("chủ tịch", "huy chương vàng", "thủ môn"), hoặc None.

    Các giá trị lấy từ cạnh trong database (index.filter_values), so trên chữ đã bỏ dấu, theo trọn từ, cụm dài nhất; không
    tính cụm chồng lên tên thực thể. Trả {"start", "end", "text", "key", "options": [(quan hệ, thuộc tính, số cạnh)]}.
    Trước cụm có "cựu/nguyên", hoặc một từ mở đầu chức vụ khác mà graph không có chức vụ ghép ("phó hiệu trưởng" khi
    graph chỉ có "hiệu trưởng"): báo lỗi chứ không lọc theo cụm ngắn hơn, vì như vậy trả lời sai nghĩa.
    """
    values = getattr(index, "filter_values", lambda: [])()
    if not values:
        return None
    table, firsts = {}, set()
    for v in values:
        table.setdefault(v["key"], []).append((v["relation"], v["attribute"], v["count"]))
        firsts.add(v["key"].split()[0])
    folded = _folded(question)
    words = list(WORD.finditer(folded))
    best = None
    for i in range(len(words)):
        for j in range(i, min(len(words), i + MAX_FILTER_WORDS)):
            if j > i and folded[words[j - 1].end():words[j].start()].strip():
                break  # dấu câu giữa hai từ: cụm không đi qua
            start, end = words[i].start(), words[j].end()
            if start < entity_end and end > entity_start:
                continue
            key = " ".join(w.group() for w in words[i:j + 1])
            if key in table:
                score = (j - i + 1, -start)
                if best is None or score > best[0]:
                    best = (score, i, start, end, key)
    if best is None:
        return None
    _, i, start, end, key = best
    text = question[start:end]
    if i > 0 and not folded[words[i - 1].end():start].strip():  # từ đứng liền trước cụm
        previous = words[i - 1].group()
        if previous in FORMER_WORDS:
            raise OutOfScope(f'câu hỏi nói chức vụ đã thôi ("{question[words[i - 1].start():end]}"); '
                             "graph chưa lọc theo thời gian (start_date, end_date)")
        if previous in firsts and len(previous) >= 3:
            raise ParseError(f'graph không có giá trị "{question[words[i - 1].start():end]}" (chỉ có "{text}" và các giá trị '
                             "bắt đầu bằng nó); không lọc theo cụm ngắn hơn vì sẽ trả lời sai nghĩa")
    options = sorted(table[key], key=lambda o: -o[2])
    return {"start": start, "end": end, "text": text, "key": key, "options": options}


def check_former_holder(question, plan):
    """Câu nói chức vụ đã thôi ("cựu chủ tịch", "nguyên giám đốc") mà kế hoạch lọc theo đúng chức vụ đó: dừng, vì graph chưa
    phân biệt theo thời gian và kết quả sẽ là người đang giữ chức. Mọi bộ phân tích đều qua đây, không riêng luật, để LLM
    bỏ sót chữ "cựu" không biến thành câu trả lời sai. Ném OutOfScope (auto không quay sang bộ phân tích khác)."""
    folded = _folded(question)
    for f in plan.filters or []:
        wanted = _folded(f["value"]).strip()
        pos = folded.find(wanted) if wanted else -1
        while pos >= 0:
            before = list(WORD.finditer(folded[:pos]))
            if before and not folded[before[-1].end():pos].strip() and before[-1].group() in FORMER_WORDS:
                raise OutOfScope(f'câu hỏi nói chức vụ đã thôi ("{question[before[-1].start():pos + len(wanted)]}"); '
                                 "graph chưa lọc theo thời gian (start_date, end_date)")
            pos = folded.find(wanted, pos + 1)
    return plan


def reconcile_filters(question, plan, index, ontology):
    """Kế hoạch của LLM với bộ lọc lấy từ cụm chức vụ có trong câu hỏi và trong dữ liệu (cùng bộ tìm của luật).

    LLM giỏi chọn thực thể và chuỗi quan hệ nhưng hay bỏ sót trường filter ("Ai là hậu vệ của X?" ra chuỗi đúng mà không lọc,
    trả cả đội), hoặc chép sai giá trị ("phó chủ tịch" thành "phó tổng giám đốc", "huấn luyện viên trưởng" thành "huấn luyện
    viên"). Cụm chức vụ là chữ có sẵn trong câu và trong dữ liệu nên không cần LLM đoán: nếu câu có cụm đó và một bước của chuỗi
    mang giá trị đó thì bộ lọc là của luật. Không có cụm nào, hoặc không bước nào khớp quan hệ, thì giữ nguyên kế hoạch của LLM.
    Trả plan (có thể đã sửa filters, ghi chú nói rõ). Câu nói chức vụ đã thôi ("cựu chủ tịch") ném OutOfScope như luật.
    """
    if plan.intent != "relation" or not plan.chain:
        return plan
    entity = _folded(plan.entity or "").strip()
    pos = _folded(question).find(entity) if entity else -1
    span = (pos, pos + len(entity)) if pos >= 0 else (0, 0)
    try:
        hit = _find_filter(question, span[0], span[1], index)
    except OutOfScope:
        raise
    except ParseError:
        return plan
    found = _filter_for_chain(plan.chain, hit, ontology) if hit else None
    if not found:
        return plan
    same = [(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in plan.filters] == \
           [(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in found]
    if not same:
        plan.notes.append(f'bộ lọc {edgefilter.label(found[0]["attribute"], plan.chain[found[0]["step"]].lstrip("^"))} '
                          f'"{found[0]["value"]}" lấy theo cụm có trong câu hỏi và trong dữ liệu'
                          + (f' (LLM đề xuất "{plan.filters[0]["value"]}")' if plan.filters else " (LLM bỏ sót)"))
        plan.filters = found
    return plan


def _filter_chains(hit, ontology, start_types):
    """[(chuỗi, bộ lọc)] suy từ cụm lọc khi câu không có từ chỉ quan hệ nào: quan hệ mang giá trị đó, chiều theo loại node
    của thực thể (là đích thì đi ngược). Nhiều quan hệ cùng có giá trị ("huấn luyện viên": works_for, plays_for) thì
    xếp theo số cạnh, cái đầu là kế hoạch chính, các cái sau là phương án khác."""
    out = []
    for relation, attribute, _ in hit["options"]:
        rel = ontology.relations[relation]
        for step, ends in ((relation, rel["source"]["types"]), ("^" + relation, rel["target"]["types"])):
            if set(ends) & set(start_types):
                out.append(([step], [{"step": 0, "attribute": attribute, "value": hit["text"]}]))
                break
    return out


def _filter_for_chain(chain, hit, ontology):
    """Bộ lọc áp vào chuỗi đã có: bước cuối mà quan hệ mang giá trị đó. None nếu không bước nào hợp."""
    allowed = {(relation, attribute) for relation, attribute, _ in hit["options"]}
    for i in range(len(chain) - 1, -1, -1):
        name = chain[i].lstrip("^")
        for relation, attribute, _ in hit["options"]:
            if relation == name and (relation, attribute) in allowed:
                return [{"step": i, "attribute": attribute, "value": hit["text"]}]
    return None


def rule_parse(question, index, ontology):
    question = unicodedata.normalize("NFC", question.strip())
    hit = find_entity_span(question, index)
    notes = []
    if hit is None:
        relation_words = [(s.start, s.end) for s in _segments(question, 0, 0)]
        hit = _partial_entity(question, _mask(question, relation_words), index)
        if hit:
            notes.append(f'không có tên nào khớp đúng; tìm theo từng từ "{hit[2]}"')
    if hit is None:
        raise ParseError("không tìm thấy thực thể nào của graph trong câu hỏi")
    start, end, text, candidates = hit
    start = _after_role_noun(question, start, end)
    text = question[start:end]
    flt = _find_filter(question, start, end, index)
    if flt and notes:
        # Lọc theo chức vụ cần một node xuất phát chắc chắn: "chủ tịch nước của Việt Nam" không được trả về chủ tịch của
        # đội tuyển hay hội nào đó có chữ "Việt Nam" trong tên.
        raise ParseError(f'"{flt["text"]}" cần một thực thể xác định, nhưng "{text}" không khớp đúng tên node nào')
    segments = _context_order(_merge_alternatives(_segments(question, start, end), question), question)
    # Chuỗi quan hệ chỉ đi từ một node. Câu nêu thêm một thực thể khác ("so sánh FPT và Vingroup", "A và B có quen
    # nhau không") mà bỏ qua nó thì trả lời lệch ý: báo lỗi để auto hỏi LLM hoặc từ chối.
    spans = [(start, end), *((s.start, s.end) for s in segments), *([(flt["start"], flt["end"])] if flt else [])]
    rest = _mask(question, spans)
    other = find_entity_span(rest, index, levels=("exact", "clean"))
    if other and {c["node_id"] for c in other[3]}.isdisjoint(c["node_id"] for c in candidates):
        raise ParseError(f'câu hỏi nêu từ hai thực thể ("{text}" và "{other[2]}"); chuỗi quan hệ chỉ đi từ một node')
    before = sorted((s for s in segments if s.end <= start), key=lambda s: start - s.end)
    after = sorted((s for s in segments if s.start >= end), key=lambda s: s.start - end)
    # "công ty mà X làm việc": mệnh đề quan hệ, động từ sau tên áp trước rồi mới tới danh từ đứng trước chữ "mà".
    relative = re.search(r"(?<!\w)mà\s*$", _norm(question[:start]))
    ordered = after + before if relative else before + after
    start_types = {c["node_type"] for c in candidates}
    if not ordered and flt:
        chains = _filter_chains(flt, ontology, start_types)
        if not chains:
            raise ParseError(f'"{flt["text"]}" là giá trị của quan hệ {", ".join(sorted({o[0] for o in flt["options"]}))}, '
                             f'nhưng thực thể là {", ".join(sorted(start_types))}')
        (chain, filters), others = chains[0], chains[1:]
        shown = _attribute(_mask(question, [(start, end), (flt["start"], flt["end"])]))
        return Plan(text, chain, "rules", candidates=candidates, notes=notes, filters=filters,
                    alternatives=[{"chain": c, "filters": f} for c, f in others], attribute=shown[0] if shown else None,
                    explanation=f'"{flt["text"]}" → {edgefilter.label(filters[0]["attribute"], chain[0].lstrip("^"))} trên cạnh {chain[0]}'
                                + (f"; hiển thị {shown[1]} của kết quả" if shown else ""))
    if not ordered:
        attribute = _attribute(_mask(question, [(start, end)]))
        if attribute:
            return Plan(text, [], "rules", candidates=candidates, notes=notes, intent="attribute",
                        attribute=attribute[0], explanation=f"hỏi {attribute[1]} của thực thể")
        if _is_overview(question, start, end):
            return Plan(text, [], "rules", candidates=candidates, notes=notes, intent="overview",
                        explanation="hỏi chung về thực thể: xem các quan hệ quanh nó")
        raise ParseError("không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể")
    last_error, valid = None, []
    for combo in itertools.islice(itertools.product(*(s.options for s in ordered)), 256):
        chain = [step for option in combo for step in option]
        if not chain:  # mọi cụm đều là option bỏ qua: không còn quan hệ nào
            continue
        last_error = check_chain(chain, ontology, start_types)
        filters = []
        if last_error is None and flt:
            filters = _filter_for_chain(chain, flt, ontology)
            if filters is None:
                last_error = f'không có bước nào của chuỗi mang giá trị "{flt["text"]}"'
        if last_error is None and chain not in [c[0] for c in valid]:
            explanation = "; ".join(f'"{s.text}" → {", ".join(o) or "(chức danh, bỏ qua)"}'
                                    for s, o in zip(ordered, combo))
            if filters:
                step = filters[0]["step"]
                explanation += (f'; "{flt["text"]}" → {edgefilter.label(filters[0]["attribute"], chain[step].lstrip("^"))} '
                                f'ở bước {step + 1}')
            valid.append((chain, explanation, sum(1 for o in combo if not o), filters))
    if not valid:
        raise ParseError(f"cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: {last_error}")
    # Phương án khác chỉ tính khi khác tên quan hệ ("thuộc": subsidiary_of / part_of), không tính đảo chiều, và không
    # tính cách đọc bỏ thêm một cụm: "cầu thủ Sông Lam Nghệ An làm việc ở đâu" không được rơi về "ai làm việc ở Sông Lam
    # Nghệ An" khi cách đọc đúng cho kết quả rỗng.
    (chain, explanation, dropped, filters) = valid[0]
    names = [s.lstrip("^") for s in chain]
    others = [c for c, _, d, _ in valid[1:] if d <= dropped and [s.lstrip("^") for s in c] != names][:2]
    if filters:  # phương án khác của câu có bộ lọc cũng phải mang bộ lọc của chính nó
        others = [{"chain": c, "filters": f} for c, _, d, f in valid[1:]
                  if d <= dropped and [s.lstrip("^") for s in c] != names][:2]
    unused = [m.group() for m in WORD.finditer(_mask(question, spans)) if _folded(m.group()) in HINT_WORDS]
    # "tuổi của chủ tịch X": chuỗi tìm ra người, thuộc tính hiện trên từng người. Bỏ tên thực thể và cụm chức vụ trước khi tìm:
    # "Nhà hát Cải lương" không được thành thuộc tính "lương".
    shown = _attribute(_mask(question, [(start, end), *([(flt["start"], flt["end"])] if flt else [])]))
    if shown:
        explanation += f"; hiển thị {shown[1]} của kết quả"
    return Plan(text, chain, "rules", candidates=candidates, explanation=explanation, notes=notes,
                alternatives=others, unused=unused, filters=filters, attribute=shown[0] if shown else None)


# ---------------------------------------------------------------------------------------------------
# Bộ phân tích bằng LLM

SYSTEM = """Bạn chuyển câu hỏi tiếng Việt thành kế hoạch truy vấn trên knowledge graph.
Không viết Cypher. Chỉ trả về một object JSON:
{"intent": "relation" | "overview" | "attribute" | "out_of_scope",
 "entity": "<tên thực thể xuất phát, chép đúng như trong câu; rỗng nếu out_of_scope>",
 "entity_type": "<một loại node trong danh sách hoặc null>",
 "chain": ["<quan hệ>", ...],
 "filter": null | {"attribute": "role" | "position", "value": "<cụm chức vụ, thành tích hoặc vị trí, chép đúng như trong câu>"},
 "attribute": "<thuộc tính được hỏi: với intent attribute là của thực thể; với intent relation là thuộc tính cần hiện cho mỗi kết quả, ví dụ \"tuổi của chủ tịch X\"; không hỏi thì null>",
 "explanation": "<một câu ngắn>"}

Ý định:
- relation: câu hỏi cần đi qua một hoặc nhiều quan hệ trong danh sách. chain KHÔNG được rỗng.
- overview: chỉ hỏi chung về thực thể ("X là ai?", "thông tin về X"). chain rỗng.
- attribute: hỏi một thuộc tính của thực thể, không phải quan hệ (sinh năm nào, doanh thu, địa chỉ). chain rỗng.
- out_of_scope: câu hỏi không nói về thực thể và quan hệ trong graph (thời tiết, tin tức, kiến thức chung).

Cách đặt chain:
- Thực thể xuất phát là người hoặc tổ chức có tên riêng trong câu; câu hỏi đi từ nó tới đáp án.
- Quan hệ "nguồn -> đích" đi được hai chiều: xuôi (viết đúng tên) từ nguồn tới đích; ngược (thêm "^" trước tên) từ đích về nguồn.
- Chọn chiều theo vai của thực thể xuất phát: nó là NGUỒN của quan hệ thì đi xuôi, là ĐÍCH thì đi ngược.
  Ví dụ works_for là Person -> Company|Organization|School. "Người A làm việc ở đâu?": A là người (nguồn) nên đi xuôi,
  chain ["works_for"]. "Ai làm việc tại công ty C?": C là đích nên đi ngược, chain ["^works_for"].
- Loại node cuối bước trước phải là loại nguồn của bước sau (sau khi tính chiều).
- "đồng nghiệp" = works_for, ^works_for; "đồng đội" = plays_for, ^plays_for; "học cùng trường" = studied_at, ^studied_at.
- Không có quan hệ nào phù hợp thì KHÔNG để chain rỗng với intent relation: dùng overview, attribute hoặc out_of_scope.

Bộ lọc (filter): một số quan hệ mang thuộc tính trên từng cạnh (danh sách quan hệ ghi "lọc được theo"). Câu hỏi giới hạn theo
chức vụ ("chủ tịch", "giám đốc"), thành tích ("huy chương vàng") hoặc vị trí ("thủ môn") thì đặt filter, còn chain vẫn là quan hệ
mang thuộc tính đó. KHÔNG biến chức vụ thành quan hệ khác: chủ tịch của công ty là "^works_for" kèm role "chủ tịch", không phải
"owns". value chép đúng cụm trong câu (không thêm "tập đoàn", "công ty"); không có giới hạn như vậy thì filter là null.

Ví dụ:
"Ai làm việc tại công ty A?" -> {"intent": "relation", "entity": "công ty A", "entity_type": "Company", "chain": ["^works_for"], "explanation": "A là đích của works_for"}
"B làm việc ở đâu?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["works_for"], "explanation": "B là người, nguồn của works_for"}
"B học cùng trường với những ai?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["studied_at", "^studied_at"], "explanation": "trường của B rồi người học trường đó"}
"Những người làm ở công ty con của C?" -> {"intent": "relation", "entity": "C", "entity_type": "Company", "chain": ["^subsidiary_of", "^works_for"], "explanation": "công ty con của C rồi người làm ở đó"}
"Ai là chủ tịch của công ty A?" -> {"intent": "relation", "entity": "A", "entity_type": "Company", "chain": ["^works_for"], "filter": {"attribute": "role", "value": "chủ tịch"}, "explanation": "người làm việc ở A, giữ chức vụ chủ tịch"}
"B là ai?" -> {"intent": "overview", "entity": "B", "entity_type": null, "chain": [], "explanation": "hỏi chung về B"}
"B sinh năm nào?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "chain": [], "attribute": "birth", "explanation": "hỏi năm sinh"}
"B bao nhiêu tuổi?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "chain": [], "attribute": "age", "explanation": "hỏi tuổi"}
"Tuổi của chủ tịch công ty A?" -> {"intent": "relation", "entity": "A", "entity_type": "Company", "chain": ["^works_for"], "filter": {"attribute": "role", "value": "chủ tịch"}, "attribute": "age", "explanation": "người giữ chức chủ tịch ở A, hiện tuổi của họ"}
"Hôm nay trời có mưa không?" -> {"intent": "out_of_scope", "entity": "", "entity_type": null, "chain": [], "explanation": "không liên quan tới graph"}
"""


HINT_VALUES = 8   # số giá trị thường gặp nêu trong prompt cho mỗi (quan hệ, thuộc tính) lọc được


def filter_hints(index):
    """{(quan hệ, thuộc tính): [giá trị thường gặp nhất trong database]}: để LLM biết "huấn luyện viên" là giá trị của vị trí
    trên plays_for, "thủ môn" cũng vậy, và nói đúng cách viết dữ liệu dùng. Lấy từ cạnh thật, không viết tay."""
    values = getattr(index, "filter_values", lambda: [])() if index is not None else []
    grouped = {}
    for v in values:
        grouped.setdefault((v["relation"], v["attribute"]), []).append(v)
    return {k: [(x["value"] if x["value"].isupper() else x["value"].lower()) for x in
                sorted(vs, key=lambda x: (-x["count"], x["key"]))[:HINT_VALUES]] for k, vs in grouped.items()}


def filter_phrase(name, ontology, hints=None):
    """"role (chức vụ; giá trị thường gặp: ...)" cho các thuộc tính lọc được của một quan hệ, rỗng nếu không có."""
    parts = []
    for a in edgefilter.relation_attributes(name, ontology):
        common = (hints or {}).get((name, a))
        parts.append(f"{a} ({edgefilter.label(a, name)}" + (f"; giá trị thường gặp: {', '.join(common)}" if common else "") + ")")
    return ", ".join(parts)


def ontology_prompt(ontology, hints=None):
    lines = ["Loại node: " + ", ".join(sorted(ontology.node_types)), "Quan hệ (nguồn -> đích):"]
    for name, rel in sorted(ontology.relations.items()):
        meaning = RELATION_LABELS.get(name, (rel.get("meaning") or "",))[0] or rel.get("meaning") or ""
        sym = " (đối xứng)" if rel.get("symmetric") else ""
        filterable = filter_phrase(name, ontology, hints)
        lines.append(f"- {name}: {'|'.join(rel['source']['types'])} -> {'|'.join(rel['target']['types'])}"
                     f"{sym}; nghĩa: {meaning}" + (f"; lọc được theo: {filterable}" if filterable else ""))
    return "\n".join(lines)


def _chain_field(data):
    """Cách giải mã mặc định: LLM viết thẳng chuỗi quan hệ ("^works_for") trong trường chain."""
    return [str(s).strip() for s in (data.get("chain") or []) if str(s).strip()], None


def filters_field(data, chain, ontology):
    """(bộ lọc, lỗi): đọc trường filter của LLM: {"attribute": "role", "value": "chủ tịch", "step": 1 (tùy chọn, đếm từ 1)}.

    Không nêu step thì áp vào bước cuối mà quan hệ có thuộc tính đó. Trả ([], None) khi không có filter.
    """
    raw = data.get("filter")
    if raw in (None, "", {}, []):
        return [], None
    if not chain:
        return [], "filter chỉ dùng với intent relation (chain không rỗng)"
    if not isinstance(raw, dict):
        return [], 'trường filter phải là null hoặc object {"attribute": ..., "value": ...}'
    attribute, value = raw.get("attribute"), raw.get("value")
    if not isinstance(value, str) or not edgefilter.key(value):
        return [], "filter.value phải là cụm chữ chép từ câu hỏi"
    step = raw.get("step")
    if step is not None and (isinstance(step, bool) or not isinstance(step, int)):
        return [], "filter.step phải là số nguyên đếm từ 1"
    if attribute in edgefilter.FILTER_ATTRIBUTES:
        index = query.default_filter_step(chain, attribute, ontology) if step is None else step - 1
        if index is None:
            return [], f"không có quan hệ nào trong chain mang thuộc tính {attribute} để lọc"
    else:
        # Thiếu hoặc viết sai tên thuộc tính: mỗi quan hệ lọc được chỉ có một thuộc tính lọc nên suy ra từ bước, không bắt
        # LLM nhớ tên. Bước cuối của chuỗi mang thuộc tính lọc nào thì lấy thuộc tính đó.
        index = step - 1 if step is not None else next(
            (i for i in range(len(chain) - 1, -1, -1)
             if edgefilter.relation_attributes(chain[i].lstrip("^"), ontology)), None)
        found = edgefilter.relation_attributes(chain[index].lstrip("^"), ontology) if index is not None and 0 <= index < len(chain) else []
        if len(found) != 1:
            return [], (f"filter.attribute phải là một trong: {', '.join(edgefilter.FILTER_ATTRIBUTES)}"
                        if index is None or not 0 <= index < len(chain) else
                        f"quan hệ ở bước {index + 1} không lọc được theo thuộc tính nào")
        attribute = found[0]
    filters = [{"step": index, "attribute": attribute, "value": value.strip()}]
    error = query.check_filters(chain, filters, ontology)
    return ([], error) if error else (filters, None)


def _entity_from_question(question, entity, index):
    """LLM chép thừa chữ vào tên ("tập đoàn Vingroup" cho "Vingroup"): lấy cụm dài nhất trong câu có node khớp tên, nếu
    cụm đó nằm trong chuỗi LLM trả. Trả (cụm, ứng viên) hoặc None. Không nằm trong chuỗi LLM trả thì không đoán."""
    hit = find_entity_span(question, index)
    if hit and _folded(hit[2]) in _folded(entity):
        return hit[2], hit[3]
    return None


def llm_parse(question, client, ontology, index=None, system=None, context=None, decode=None, parser="llm"):
    """Kế hoạch do LLM đề xuất, kiểm theo ontology và theo loại node thật của thực thể (tra trên index).

    Chuỗi rỗng chỉ hợp lệ với intent overview hoặc attribute; LLM không chắc thì phải nói out_of_scope chứ không
    được trả chuỗi rỗng cho câu hỏi quan hệ. Thiếu intent thì suy ra từ chain (tương thích bản cũ).

    system, context, decode, parser: để bộ phân tích khác (pick.py) dùng chung vòng kiểm tra và thử lại.
    decode(data) -> (chuỗi quan hệ, lỗi hoặc None) đổi câu trả lời của LLM thành chuỗi; mặc định đọc trường chain.
    """
    system = system or SYSTEM
    decode = decode or _chain_field
    user = f"{context or ontology_prompt(ontology, filter_hints(index))}\n\nCâu hỏi: {question.strip()}"
    data = client.complete_json(system, user)
    for attempt in range(2):
        entity = (data.get("entity") or "").strip()
        chain, decode_error = decode(data)
        intent = data.get("intent") or ("relation" if chain else "overview")
        if intent == "out_of_scope":
            raise OutOfScope(data.get("explanation") or "câu hỏi ngoài phạm vi của graph")
        entity_type = data.get("entity_type")
        types = [entity_type] if entity_type in ontology.node_types else None
        error = None if entity else "thiếu entity"
        if error is None and decode_error:
            error = decode_error
        elif error is None and intent not in ("relation", "overview", "attribute"):
            error = f"intent {intent!r} không hợp lệ"
        elif error is None and intent == "relation" and not chain:
            error = "intent relation cần chain không rỗng; không có quan hệ phù hợp thì dùng overview, attribute hoặc out_of_scope"
        elif error is None and intent != "relation" and chain:
            error = f"intent {intent} thì chain phải rỗng"
        candidates = None
        if error is None and index is not None:
            candidates = resolve.resolve(index, entity, set(types or []) or None)[1] or \
                resolve.resolve(index, entity)[1]
            if not candidates:
                fixed = _entity_from_question(question, entity, index)
                if fixed:
                    entity, candidates = fixed
            if not candidates:
                error = f'không có node nào tên "{entity}"; chép đúng tên riêng như trong câu hỏi'
        start_types = {c["node_type"] for c in candidates} if candidates else types
        error = error or check_chain(chain, ontology, start_types)
        filters = []
        if error is None:
            filters, error = filters_field(data, chain, ontology)
        if error is None:
            return Plan(entity, chain, parser, entity_types=types, candidates=candidates,
                        explanation=data.get("explanation") or "", intent=intent, filters=filters,
                        attribute=(data.get("attribute") or None) if intent in ("attribute", "relation") else None)
        if attempt == 0:
            data = client.complete_json(system, f"{user}\n\nLần trước bạn trả {json.dumps(data, ensure_ascii=False)}"
                                                f" nhưng sai: {error}. Sửa lại.")
    raise ParseError(f"LLM trả kế hoạch không hợp lệ: {error}")


def _from_llm(question, plan, index, ontology):
    """Kế hoạch do LLM đề xuất, qua hai chốt của luật: không trả người đang giữ chức cho câu hỏi về người đã thôi, và bộ lọc
    chức vụ lấy theo cụm có trong câu hỏi (reconcile_filters)."""
    return reconcile_filters(question, check_former_holder(question, plan), index, ontology)


def parse(question, index, ontology, client=None, mode="auto"):
    """(Plan, [lỗi của bộ phân tích đã thử trước]). mode: auto | llm | pick | rules.

    pick: LLM chọn từng bước trong danh sách bước có chiều (pick.py) thay vì tự viết chuỗi có dấu ^.

    auto: luật chạy trước (nhanh, ổn định, không tốn LLM); luật không nhận ra câu hỏi thì mới hỏi LLM.
    LLM nói câu hỏi ngoài phạm vi thì dừng, không quay lại luật.
    """
    if mode == "rules":
        return rule_parse(question, index, ontology), []
    if mode in ("llm", "pick"):
        if client is None:
            raise ParseError("chưa cấu hình LLM (CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL)")
        if mode == "pick":
            from src.graph import pick  # nhập muộn: pick.py nhập lại nl.py
            return _from_llm(question, pick.pick_parse(question, client, ontology, index), index, ontology), []
        return _from_llm(question, llm_parse(question, client, ontology, index), index, ontology), []
    try:  # auto
        plan = rule_parse(question, index, ontology)
    except OutOfScope:
        raise  # luật đã biết câu hỏi nằm ngoài phạm vi ("cựu chủ tịch"): LLM không được trả lời thay
    except ParseError as rules_error:
        if client is None:
            raise
        errors = [f"luật: {rules_error}"]
    else:
        if not plan.unused or client is None:
            return plan, []
        # Luật ra chuỗi nhưng còn sót từ chỉ quan hệ: hỏi LLM, dùng kế hoạch của LLM nếu hợp lệ; không thì giữ của luật.
        try:
            return (_from_llm(question, llm_parse(question, client, ontology, index), index, ontology),
                    [f'luật: chưa dùng từ "{", ".join(plan.unused)}"'])
        except Exception:  # noqa: BLE001 - OutOfScope, ParseError, lỗi mạng: luật vẫn có kế hoạch dùng được
            plan.notes.append(f'chưa dùng từ "{", ".join(plan.unused)}" trong câu hỏi; kết quả có thể thiếu bước')
            return plan, []
    try:
        return _from_llm(question, llm_parse(question, client, ontology, index), index, ontology), errors
    except OutOfScope:
        raise
    except Exception as error:  # LLMError, ParseError, lỗi mạng
        raise ParseError(f"{errors[0]}; LLM: {error}") from error
