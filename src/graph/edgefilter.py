"""Lọc theo thuộc tính chữ của CẠNH: chức vụ trên works_for ("chủ tịch"), thành tích trên participates_in ("huy chương vàng"),
vị trí trên plays_for ("thủ môn").

Câu hỏi quan hệ đi theo chuỗi loại quan hệ; thuộc tính nằm trên từng cạnh (ontology khai ở `attributes` của quan hệ). Một bộ lọc
gắn vào MỘT bước của chuỗi và chỉ giữ đường đi mà cạnh ở bước đó mang giá trị khớp:

    {"step": 0, "attribute": "role", "value": "chủ tịch"}      step đếm từ 0 theo chuỗi quan hệ

Khớp theo từ đầu: giá trị trên cạnh, đã bỏ dấu và chữ thường, bằng giá trị hỏi hoặc bắt đầu bằng giá trị hỏi và một khoảng
trắng. "chủ tịch" khớp "Chủ tịch" và "Chủ tịch Hội đồng quản trị", không khớp "Phó Chủ tịch" (bắt đầu bằng "phó") và không
khớp "Tổng Giám đốc" khi hỏi "giám đốc". Muốn phó chủ tịch thì hỏi "phó chủ tịch". Không có bảng từ đồng nghĩa: "CEO" và
"Tổng giám đốc" là hai giá trị khác nhau.

Database lưu thêm một thuộc tính `key_<thuộc tính>` trên cạnh (giá trị đã chuẩn hóa) để so khớp không phụ thuộc dấu; chỉ số này
do store.rel_props ghi, nên database nạp bằng bản cũ cần nạp lại (xem engine.check_filter_columns).
"""
import re

from contract.ids import normalize_name
from src.graph import resolve, semantic

# Thuộc tính chữ của cạnh lọc được -> nhãn tiếng Việt. Ngày (start_date, end_date) chưa hỗ trợ.
FILTER_ATTRIBUTES = semantic.EDGE_FILTERS  # lexicon.yaml

_PUNCTUATION = re.compile(r"[^\w\s]|_")


def key(text):
    """Khóa so khớp: chữ thường, bỏ dấu tiếng Việt, bỏ dấu câu, gộp khoảng trắng. Rỗng nếu không còn chữ nào."""
    if not isinstance(text, str):
        return ""
    return " ".join(resolve.fold(normalize_name(_PUNCTUATION.sub(" ", text))).split())


def prop(attribute):
    """Tên thuộc tính trên cạnh trong database giữ khóa đã chuẩn hóa."""
    return f"key_{attribute}"


def matches(stored_key, wanted_key):
    """Khớp theo từ đầu (xem đầu file). Cả hai đã qua key()."""
    return bool(wanted_key) and bool(stored_key) and (
        stored_key == wanted_key or stored_key.startswith(wanted_key + " "))


def relation_attributes(name, ontology):
    """Các thuộc tính lọc được của một quan hệ, theo thứ tự ontology khai."""
    return [a for a in ontology.relations[name].get("attributes") or [] if a in FILTER_ATTRIBUTES]


# Cùng thuộc tính `role` nhưng nghĩa khác theo quan hệ: chức vụ trên works_for, thành tích trên participates_in.
RELATION_LABELS = semantic.FILTER_LABELS  # lexicon.yaml (relations.*.filter_labels)


def label(attribute, relation=None):
    return RELATION_LABELS.get((relation, attribute)) or FILTER_ATTRIBUTES.get(attribute, attribute)


def edge_matches(attributes, attribute, wanted_key):
    """Cạnh (dict thuộc tính) có giá trị `attribute` khớp wanted_key không. Dùng cho bản đối chiếu bằng Python."""
    return matches(key(attributes.get(attribute)), wanted_key)


def values_of(graph):
    """[{"relation", "attribute", "key", "value", "count"}]: giá trị lọc có trên cạnh của graph, mỗi khóa kèm một cách viết gốc.

    Cùng kết quả với Neo4jStore.filter_values (bộ đếm theo khóa chuẩn hóa), tính từ graph trong bộ nhớ.
    """
    found = {}
    for rel in graph["relationships"]:
        for attribute in FILTER_ATTRIBUTES:
            value = rel["attributes"].get(attribute)
            if key(value):
                entry = found.setdefault((rel["relation_type"], attribute, key(value)), {"value": value, "count": 0})
                entry["count"] += 1
    return [{"relation": r, "attribute": a, "key": k, "value": e["value"], "count": e["count"]}
            for (r, a, k), e in sorted(found.items())]
