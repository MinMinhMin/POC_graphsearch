"""Danh sách quan hệ người – người, nhãn của model trên máy và câu hỏi gửi Jev.

Khai báo đầy đủ của từng loại ở ontology/relation_types.yaml. Chữ gửi model giữ đúng bản đã đo; đổi chữ thì ngưỡng
trong pipeline.py không còn đúng.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    name: str
    symmetric: bool
    title: str              # tên loại trên giao diện
    says: str               # "<nguồn> <says> <đích>"


KINDS = {kind.name: kind for kind in (
    Kind("parent_of", False, "Cha mẹ – con", "là cha hoặc mẹ của"),
    Kind("spouse_of", True, "Vợ chồng", "là vợ chồng với"),
    Kind("partner_of", True, "Người yêu", "là người yêu của"),
    Kind("sibling_of", True, "Anh chị em", "là anh chị em với"),
    Kind("relative_of", False, "Họ hàng khác", "là họ hàng bề trên của"),
    Kind("friend_of", True, "Bạn bè", "là bạn của"),
    Kind("mentor_of", False, "Thầy – trò", "là thầy của"),
    Kind("superior_of", False, "Vua, cấp trên – người dưới", "là vua hoặc cấp trên của"),
    Kind("successor_of", False, "Kế vị, kế nhiệm", "kế vị hoặc kế nhiệm"),
    Kind("same_group_as", True, "Cùng nhóm", "cùng nhóm với"),
    Kind("collaborates_with", True, "Cộng tác", "cộng tác với"),
    Kind("performs_work_of", False, "Hát, diễn, viết về", "hát, diễn hoặc viết về"),
    Kind("portrays", False, "Đóng vai", "đóng vai"),
    Kind("business_partner_of", True, "Làm ăn chung", "làm ăn chung với"),
    Kind("confronts", False, "Đánh bại, đối đầu", "đánh bại, sát hại hoặc đối đầu"),
    Kind("co_involved_with", True, "Cùng vụ việc", "cùng một vụ việc với"),
)}

# model trên máy: nhãn tiếng Việt đưa vào model -> loại
LOCAL_ENTITY = "người"
LOCAL_LABELS = {
    "là cha hoặc mẹ của": "parent_of", "là vợ hoặc chồng của": "spouse_of", "là người yêu của": "partner_of",
    "là anh chị em của": "sibling_of", "là họ hàng của": "relative_of", "là bạn của": "friend_of",
    "là thầy của": "mentor_of", "là cấp trên của": "superior_of", "kế vị": "successor_of",
    "cùng nhóm nhạc với": "same_group_as", "cộng tác với": "collaborates_with",
    "hát tác phẩm của": "performs_work_of", "đóng vai": "portrays", "đối đầu với": "confronts",
}

RULE = ("Mỗi câu hỏi kèm một đoạn văn tiếng Việt và hai tên A, B. Chỉ dựa vào đoạn văn. Quan hệ trực tiếp là điều đoạn "
        "văn nói rõ nối A với B: gia đình, tình cảm, bạn bè, thầy trò, vua hoặc cấp trên với người dưới, kế vị, cùng "
        "nhóm, cộng tác, làm ăn, đóng vai, hát hoặc viết về nhau, đánh bại hoặc sát hại, cùng vụ việc. Không phải quan "
        "hệ trực tiếp: chỉ được kể tên chung một danh sách; chỉ nhắc đời vua làm mốc thời gian; A và B là cùng một "
        "người; một bên không phải người; phải suy qua người thứ ba.")

# (đáp án, loại, phía là nguồn; None khi đối xứng)
OPTIONS = (
    ("A cha mẹ B", "parent_of", "A"), ("B cha mẹ A", "parent_of", "B"), ("vợ chồng", "spouse_of", None),
    ("người yêu", "partner_of", None), ("anh chị em", "sibling_of", None), ("A bề trên họ B", "relative_of", "A"),
    ("B bề trên họ A", "relative_of", "B"), ("bạn bè", "friend_of", None), ("A thầy B", "mentor_of", "A"),
    ("B thầy A", "mentor_of", "B"), ("A cấp trên B", "superior_of", "A"), ("B cấp trên A", "superior_of", "B"),
    ("A kế vị B", "successor_of", "A"), ("B kế vị A", "successor_of", "B"), ("cùng nhóm", "same_group_as", None),
    ("cộng tác", "collaborates_with", None), ("A hát/viết về B", "performs_work_of", "A"),
    ("B hát/viết về A", "performs_work_of", "B"), ("A đóng vai B", "portrays", "A"), ("B đóng vai A", "portrays", "B"),
    ("làm ăn chung", "business_partner_of", None), ("A hạ B", "confronts", "A"), ("B hạ A", "confronts", "B"),
    ("cùng vụ việc", "co_involved_with", None),
)
NEGATIVE = ("không quan hệ", "cùng một người", "không phải người")      # đáp án chặn
SHOWN_OPTIONS = 4                                                       # số đáp án cao nhất được lưu để xem lại


def _head(passage, name_a, name_b):
    return f"{passage}\nA: {name_a}. B: {name_b}."


def gate_question(passage, name_a, name_b):
    return {"type": "noul", "instructions": _head(passage, name_a, name_b) + " Có quan hệ trực tiếp?"}


def type_question(passage, name_a, name_b):
    return {"type": "choice", "instructions": _head(passage, name_a, name_b),
            "criteria": {option: "" for option in (*(found[0] for found in OPTIONS), *NEGATIVE)}}


def read_type(probabilities):
    """Loại và chiều khả dĩ nhất, xác suất của đáp án đó, và tổng xác suất mọi đáp án là một quan hệ."""
    option, kind, source = max(OPTIONS, key=lambda found: probabilities.get(found[0], 0.0))
    top = sorted(probabilities.items(), key=lambda found: -found[1])[:SHOWN_OPTIONS]
    return {"kind": kind, "source": source, "probability": probabilities.get(option, 0.0),
            "relation_sum": round(sum(probabilities.get(found[0], 0.0) for found in OPTIONS), 6),
            "top": [list(found) for found in top]}
