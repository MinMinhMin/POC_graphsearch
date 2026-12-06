"""Suy giới tính của một người từ mô tả bản ghi (không đoán: thiếu bằng chứng thì None).

Bằng chứng, theo độ mạnh:
  mạnh (3)  câu đầu nói thẳng chủ thể ("là nam ca sĩ", "là nữ diễn viên", "là con trai của", "là vợ của", "ái nữ")
  thường (1) đại từ đứng đầu câu: "Ông", "Anh" (nam); "Bà", "Cô", "Chị" (nữ). Chỉ tính đầu câu vì "con trai ông X" nói về người khác.
Giới tính là nam/nữ khi một bên có điểm và bên kia dưới một nửa điểm của nó (hòa hay sát nhau thì None). Trả (giới tính, bằng chứng):
bằng chứng là danh sách chuỗi ngắn, để người đọc thấy vì sao. Tên bản ghi cũng được xét ("Bà Triệu", "Vua Lê Thánh Tông").
"""
import re
import unicodedata

MALE, FEMALE = "nam", "nữ"

# Câu đầu của mô tả nói thẳng chủ thể là gì: (giới tính, điểm, mẫu). Chức danh vua, hoàng đế, tướng quân chỉ 1 điểm vì có nữ vương
# ("Lý Chiêu Hoàng ... là Nữ Hoàng ... cũng là Hoàng Đế cuối cùng"). Mẫu viết có dấu; so trên chữ đã NFC, chữ thường.
STRONG = [
    (MALE, 3, r"\blà (?:một |vị |người )?(?:nam|người đàn ông|chàng trai)\b"),
    (FEMALE, 3, r"\blà (?:một |vị |người )?(?:nữ|người phụ nữ|cô gái|công chúa|hoàng hậu|thái hậu|hoàng thái hậu|vương phi|phu nhân|bà)\b"),
    (MALE, 3, r"\blà (?:con trai|trưởng tử|thứ tử|anh trai|em trai|chồng|cha|bố|ba)\b"),
    (FEMALE, 3, r"\blà (?:con gái|ái nữ|trưởng nữ|chị gái|em gái|vợ|mẹ|má)\b|\bái nữ của\b"),
    (MALE, 1, r"\blà (?:một |vị |người )?(?:vua|hoàng đế|hoàng tử|thái tử|đức vua|tướng quân)\b"),
]
# Đầu câu: đại từ chỉ chính người đó. Không tính "anh trai của", "cô giáo", "bà nội": đó là người khác.
KIN_AFTER = r"(?!\s+(?:trai|em|chị|gái|giáo|ruột|nội|ngoại|bà|chủ|tổ|cả|họ|và|hoặc|\d))"
PRONOUN = {MALE: r"(?:ông|anh)", FEMALE: r"(?:bà|cô|chị)"}
NAME_TITLE = [
    (MALE, r"^(?:ông|vua|hoàng đế|đức vua|thái tử|hoàng tử)\b"),
    (FEMALE, r"^(?:bà|nữ hoàng|công chúa|hoàng hậu|thái hậu|hoàng thái hậu|nữ)\b"),
]
SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")


def _norm(text):
    return unicodedata.normalize("NFC", text or "").strip()


def evidence_from_text(name, description):
    """[(giới tính, điểm, bằng chứng)] từ tên và mô tả của một bản ghi."""
    found = []
    lower_name = _norm(name).lower()
    for gender, pattern in NAME_TITLE:
        if re.search(pattern, lower_name):
            found.append((gender, 3, f"tên: {_norm(name)[:40]}"))
    text = _norm(description)
    sentences = [m.group().strip() for m in SENTENCE.finditer(text) if m.group().strip()]
    for i, sentence in enumerate(sentences):
        low = sentence.lower()
        if i == 0:  # câu đầu: bỏ phần ngoặc ngày sinh rồi xét "là ..."
            head = re.sub(r"\([^)]*\)", " ", low)
            for gender, points, pattern in STRONG:
                m = re.search(pattern, head)
                if m:
                    found.append((gender, points, f"câu đầu: {m.group().strip()}"))
        for gender, pattern in PRONOUN.items():
            if re.match(rf"{pattern}\b{KIN_AFTER}", low):
                found.append((gender, 1, f"đầu câu: {sentence[:30]}"))
                break
    return found


def decide(evidence):
    """(giới tính hoặc None, tối đa 3 bằng chứng) từ danh sách [(giới tính, điểm, chữ)] của mọi bản ghi của một người."""
    score = {MALE: 0, FEMALE: 0}
    for gender, points, _ in evidence:
        score[gender] += points
    high, low = (MALE, FEMALE) if score[MALE] >= score[FEMALE] else (FEMALE, MALE)
    if score[high] < 1 or score[low] * 2 >= score[high]:   # không có bằng chứng, hoặc bên kia từ nửa trở lên: không đoán
        return None, []
    kept = [text for gender, _, text in evidence if gender == high]
    return high, kept[:3]


def infer(records):
    """records: [(tên, mô tả)] của mọi bản ghi thuộc một người. Trả (giới tính hoặc None, bằng chứng)."""
    evidence = []
    for name, description in records:
        evidence += evidence_from_text(name, description)
    return decide(evidence)
