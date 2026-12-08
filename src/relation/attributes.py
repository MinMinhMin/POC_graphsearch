"""Chức vụ và mốc thời gian của cạnh người – tổ chức: máy đề xuất ứng viên, Jev chọn.

Ứng viên chức vụ do model trên máy tìm trong câu bằng chứng; ứng viên mốc thời gian là các cụm ngày, tháng, năm viết
sẵn trong câu. Jev chỉ trả lời có/không hoặc chọn trong danh sách, nên không thể bịa ra giá trị không có trong câu.
Giá trị dưới mức chắc của khóa đó (SURE) để trống.
"""
import datetime
import re

from contract import ids
from src.relation import relations

SCOPE = ("works_for", "member_of", "owns")     # phạm vi đã chọn làm trước: cạnh người – tổ chức (ontology khai ba khóa cho mọi loại)
KEYS = ("role", "start_date", "end_date")
ROLE_LABEL = "chức vụ"                          # nhãn đưa model trên máy
# điểm tối thiểu để ghi; hạ chức vụ xuống 0,7 vẫn đúng 93,5% trên mẫu máy chấm, hạ ngày thì sai nhiều
SURE = {"role": 0.7, "start_date": 0.9, "end_date": 0.9}
MAX_ROLES = 6
NOT_STATED = "không nêu"
START, END, NEITHER = "bắt đầu", "kết thúc", "không thuộc quan hệ này"
RULE = ("Mỗi câu hỏi kèm tên dòng, một câu tiếng Việt, hai tên A, B và quan hệ đã biết giữa A và B. Chỉ dựa vào câu đó. "
        "Chức vụ hay mốc thời gian chỉ được tính khi câu nói rõ nó thuộc đúng quan hệ của A với B; thuộc người khác, tổ "
        "chức khác hoặc việc khác thì không tính.")

_YEAR = r"((?:1[5-9]|20)\d\d)"
_BEFORE, _AFTER = r"(?<![\d.,/])", r"(?!\d|[.,/]\d)"
# từ cụ thể đến chung: cụm đã lấy thì cụm chung hơn không lấy đè
_PATTERNS = tuple((re.compile(_BEFORE + pattern + _AFTER, re.IGNORECASE), order) for pattern, order in (
    (rf"(\d{{1,2}}) tháng (\d{{1,2}}) năm {_YEAR}", "dmy"),
    (rf"(\d{{1,2}})[/-](\d{{1,2}})[/-]{_YEAR}", "dmy"),
    (rf"tháng (\d{{1,2}})(?: năm |/){_YEAR}", "my"),
    (rf"(\d{{1,2}})/{_YEAR}", "my"),
    (_YEAR, "y"),
))
_JOINS = re.compile(r"\s*(?:[-–—]|đến|tới)\s*(?:hết\s+)?(?:(?:năm|ngày)\s+)?", re.IGNORECASE)


def _value(match, order):
    """Giá trị YYYY, YYYY-MM hoặc YYYY-MM-DD; None khi các số không phải ngày tháng có thật."""
    numbers = [int(number) for number in match.groups()]
    parts = dict(zip(order, numbers, strict=True))
    try:
        datetime.date(parts["y"], parts.get("m", 1), parts.get("d", 1))
    except ValueError:
        return None
    return "-".join(f"{parts[key]:02d}" for key in "ymd" if key in parts)


def _ordered(first, second):
    """Mốc đầu không sau mốc cuối, so đến mức chi tiết mà cả hai cùng có."""
    length = min(len(first), len(second))
    return first[:length] <= second[:length]


def dates(text):
    """[{"text", "start", "end", "range"}] theo thứ tự trong câu; khoảng "2014–2018" là một ứng viên."""
    found = []
    for pattern, order in _PATTERNS:
        for match in pattern.finditer(text):
            value = _value(match, order)
            if value and not any(match.start() < last and first < match.end() for first, last, _ in found):
                found.append((match.start(), match.end(), value))
    found.sort()
    result, number = [], 0
    while number < len(found):
        first, last, value = found[number]
        following = found[number + 1] if number + 1 < len(found) else None
        if following and _JOINS.fullmatch(text[last:following[0]]) and _ordered(value, following[2]):
            result.append({"text": text[first:following[1]], "start": value, "end": following[2], "range": True})
            number += 2
        else:
            result.append({"text": text[first:last], "start": value, "end": None, "range": False})
            number += 1
    return result


def roles(found, names):
    """Cụm chức vụ giữ nguyên chữ, tối đa MAX_ROLES cụm điểm cao nhất, theo thứ tự trong câu.

    found: [{"text", "score"}] của model trên máy. Cụm chỉ là (một phần) tên của một trong hai đầu thì bỏ.
    """
    owners = [f" {ids.normalize_name(name)} " for name in names]
    best = {}
    for span in found:
        text = " ".join(span["text"].split()).strip(" ,.;:()\"'“”")
        key = ids.normalize_name(text)
        if not key or key == NOT_STATED or any(f" {key} " in owner for owner in owners):
            continue
        place = best.setdefault(key, [len(best), span["score"], text])
        if span["score"] > place[1]:
            place[1:] = span["score"], text
    kept = sorted(sorted(best.values(), key=lambda row: -row[1])[:MAX_ROLES])
    return [row[2] for row in kept]


def _noul(head, question):
    return {"type": "noul", "instructions": head + question}


def _choice(head, question, options):
    return {"type": "choice", "instructions": head + question, "criteria": {option: "" for option in options}}


def questions(edge, found_roles, found_dates):
    """{"role", "date0", "date1", ...: câu hỏi Jev}; không có ứng viên thì không hỏi.

    edge: {"title", "sentence", "name_a", "name_b", "kind"}; Jev chỉ được đọc tên dòng và câu bằng chứng.
    """
    head = (f"{edge['title']}\n{edge['sentence']}\nA: {edge['name_a']}. B: {edge['name_b']}. "
            f"Quan hệ: A {relations.KINDS[edge['kind']].says} B.")
    asked = {}
    if len(found_roles) == 1:
        asked["role"] = _noul(head, f" Chức vụ của A tại B có phải là \"{found_roles[0]}\"?")
    elif found_roles:
        asked["role"] = _choice(head, " Chức vụ của A tại B?", (*found_roles, NOT_STATED))
    for number, found in enumerate(found_dates):
        if found["range"]:
            asked[f"date{number}"] = _noul(head, f" \"{found['text']}\" có phải là thời gian của quan hệ này?")
        else:
            asked[f"date{number}"] = _choice(head, f" Mốc \"{found['text']}\" là gì của quan hệ này?",
                                             (START, END, NEITHER))
    return asked


def values(answers, found_roles, found_dates):
    """{"role", "start_date", "end_date"} từ câu trả lời của Jev; không đủ chắc thì None.

    answers: {mã câu như questions(): câu trả lời}. Nhiều mốc cùng một phía thì lấy mốc chắc nhất.
    """
    result = dict.fromkeys(KEYS)
    sure = dict.fromkeys(KEYS, 0.0)

    def offer(key, value, probability):
        if probability >= SURE[key] and probability > sure[key]:
            result[key], sure[key] = value, probability

    answer = answers.get("role")
    if answer is not None and len(found_roles) == 1:
        offer("role", found_roles[0], answer.get("noul", 0.0))
    elif answer is not None:
        for option in found_roles:
            offer("role", option, (answer.get("probabilities") or {}).get(option, 0.0))
    for number, found in enumerate(found_dates):
        answer = answers.get(f"date{number}")
        if answer is None:
            continue
        if found["range"]:
            offer("start_date", found["start"], answer.get("noul", 0.0))
            offer("end_date", found["end"], answer.get("noul", 0.0))
        else:
            probabilities = answer.get("probabilities") or {}
            offer("start_date", found["start"], probabilities.get(START, 0.0))
            offer("end_date", found["start"], probabilities.get(END, 0.0))
    return result
