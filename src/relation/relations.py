"""Danh sách quan hệ người – người, nhãn của model trên máy và câu hỏi gửi Jev.

Khai báo đầy đủ của từng loại ở ontology/relation_types.yaml. Chữ gửi model giữ đúng bản đã đo; đổi chữ thì ngưỡng
trong pipeline.py không còn đúng.

Mỗi cặp loại node (người, tổ chức, địa điểm) có một hồ sơ (Profile): nhãn của model trên máy, câu quy tắc và các đáp
án gửi Jev. Hồ sơ người – người là bản đã đo trên 240 cặp mẫu; năm hồ sơ còn lại cùng ngưỡng nhưng chưa được kiểm
chứng.
"""
from dataclasses import dataclass

from src.entity import kinds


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
    # giữa người, tổ chức, địa điểm (chưa kiểm chứng)
    Kind("works_for", False, "Làm việc cho", "làm việc cho"),
    Kind("owns", False, "Sở hữu", "sở hữu"),
    Kind("member_of", False, "Là thành viên", "là thành viên của"),
    Kind("born_in", False, "Sinh ra tại", "sinh ra tại"),
    Kind("lives_in", False, "Sống hoặc làm việc tại", "sống hoặc làm việc tại"),
    Kind("subsidiary_of", False, "Đơn vị trực thuộc", "là đơn vị trực thuộc của"),
    Kind("located_in", False, "Đặt tại, nằm trong", "đặt tại hoặc nằm trong"),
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


def type_question(passage, name_a, name_b, profile=None):
    profile = profile or PERSON_PERSON
    return {"type": "choice", "instructions": _head(passage, name_a, name_b),
            "criteria": {option: "" for option in (*(found[0] for found in profile.options), *profile.negative)}}


def read_type(probabilities, profile=None):
    """Loại và chiều khả dĩ nhất, xác suất của đáp án đó, và tổng xác suất mọi đáp án là một quan hệ."""
    options = (profile or PERSON_PERSON).options
    option, kind, source = max(options, key=lambda found: probabilities.get(found[0], 0.0))
    top = sorted(probabilities.items(), key=lambda found: -found[1])[:SHOWN_OPTIONS]
    return {"kind": kind, "source": source, "probability": probabilities.get(option, 0.0),
            "relation_sum": round(sum(probabilities.get(found[0], 0.0) for found in options), 6),
            "top": [list(found) for found in top]}


@dataclass(frozen=True)
class Profile:
    ends: tuple             # (loại của A, loại của B) theo thứ tự kinds.ORDER
    entities: tuple         # tên loại đưa model trên máy, không lặp
    local_labels: dict      # nhãn tiếng Việt của model trên máy -> loại quan hệ
    rule: str               # câu quy tắc gửi Jev
    options: tuple          # (đáp án, loại, phía là nguồn: "A", "B" hoặc None khi đối xứng)
    negative: tuple         # đáp án chặn

    @property
    def key(self):
        return "-".join(self.ends)

    @property
    def title(self):
        return " – ".join(kinds.KINDS[name].title for name in self.ends)


def _rule(first, second, listed):
    return (f"Mỗi câu hỏi kèm một đoạn văn tiếng Việt và hai tên A, B. A là {first}, B là {second}. Chỉ dựa vào đoạn "
            f"văn. Quan hệ trực tiếp là điều đoạn văn nói rõ nối A với B: {listed}. Không phải quan hệ trực tiếp: chỉ "
            "được kể tên chung một danh sách; chỉ nhắc cùng đoạn; A và B là cùng một thực thể; một bên không đúng loại "
            "đã nêu; phải suy qua bên thứ ba.")


_NEGATIVE_OTHER = ("không quan hệ", "cùng một thực thể", "không đúng loại")


def _profile(ends, entities, labels, rule, options, negative=_NEGATIVE_OTHER):
    return Profile(ends, entities, labels, rule, options, negative)


PERSON_PERSON = Profile(("Person", "Person"), (LOCAL_ENTITY,), LOCAL_LABELS, RULE, OPTIONS, NEGATIVE)
PROFILES = {profile.ends: profile for profile in (
    PERSON_PERSON,
    _profile(("Person", "Organization"), ("người", "tổ chức"),
             {"làm việc cho": "works_for", "lãnh đạo": "works_for", "sở hữu": "owns", "thành lập": "owns",
              "là thành viên của": "member_of", "học tại": "member_of"},
             _rule("người", "tổ chức", "làm việc cho, sở hữu hoặc điều hành, là thành viên hoặc học tại"),
             (("A làm việc cho B", "works_for", "A"), ("A sở hữu B", "owns", "A"),
              ("A là thành viên của B", "member_of", "A"))),
    _profile(("Person", "Location"), ("người", "địa điểm"),
             {"sinh ra tại": "born_in", "sống tại": "lives_in", "làm việc tại": "lives_in"},
             _rule("người", "địa điểm", "sinh ra tại, sống hoặc làm việc tại"),
             (("A sinh ra tại B", "born_in", "A"), ("A sống hoặc làm việc tại B", "lives_in", "A"))),
    _profile(("Organization", "Organization"), ("tổ chức",),
             {"là công ty con của": "subsidiary_of", "trực thuộc": "subsidiary_of", "hợp tác với": "collaborates_with"},
             _rule("tổ chức", "tổ chức", "đơn vị này trực thuộc hoặc là công ty con của đơn vị kia, hợp tác"),
             (("A trực thuộc B", "subsidiary_of", "A"), ("B trực thuộc A", "subsidiary_of", "B"),
              ("hợp tác", "collaborates_with", None))),
    _profile(("Organization", "Location"), ("tổ chức", "địa điểm"),
             {"đặt tại": "located_in", "hoạt động tại": "located_in", "thuộc": "located_in"},
             _rule("tổ chức", "địa điểm", "tổ chức đặt trụ sở hoặc hoạt động tại địa điểm"),
             (("A đặt tại B", "located_in", "A"),)),
    _profile(("Location", "Location"), ("địa điểm",),
             {"thuộc": "located_in", "nằm trong": "located_in"},
             _rule("địa điểm", "địa điểm", "địa điểm này nằm trong hoặc thuộc về địa điểm kia"),
             (("A thuộc B", "located_in", "A"), ("B thuộc A", "located_in", "B"))),
)}
PROFILE_BY_KEY = {profile.key: profile for profile in PROFILES.values()}


def profile_for(kind_a, kind_b):
    """Hồ sơ của cặp hai loại, không phân biệt thứ tự; loại lạ hoặc cặp chưa có hồ sơ thì ValueError."""
    ends = tuple(sorted((kind_a, kind_b), key=lambda name: kinds.ORDER.index(name) if name in kinds.ORDER else 99))
    if ends not in PROFILES:
        raise ValueError(f"chưa có hồ sơ quan hệ cho cặp {kind_a} – {kind_b}")
    return PROFILES[ends]
