"""Suy cấp trên / cấp dưới qua tổ chức khi graph thiếu cạnh superior_of.

"Ai là cấp dưới của X?": graph có thể không có cạnh X superior_of Y, nhưng có X works_for FPT với chức vụ "chủ tịch Hội đồng quản
trị" và Y works_for FPT với chức vụ "Phó Tổng Giám đốc". Khi đó Y được SUY là cấp dưới của X, kèm đường đi làm bằng chứng:

    X -[works_for | member_of, chức vụ của X]-> tổ chức <-[works_for, chức vụ của Y]- Y

Luật (từ vựng ở lexicon.yaml: role_ranks, role_head_rank, role_former):
  - bậc chức vụ lấy từ role ghi trên cạnh; mẫu đầu tiên khớp được dùng; role không khớp mẫu nào là chưa rõ, không đoán;
  - chức vụ đã thôi (cựu/nguyên, hay cạnh có end_date) không dùng;
  - cấp dưới: bậc của Y thấp hơn hẳn bậc của X (cùng bậc là đồng cấp, không tính). Y chưa rõ chức vụ chỉ được liệt kê khi X đứng
    đầu tổ chức (bậc <= role_head_rank), và ghi riêng là "chưa rõ chức vụ";
  - cấp trên: ngược lại. X chưa rõ chức vụ thì chỉ người đứng đầu tổ chức được liệt kê, ghi riêng.
Phía người được hỏi tới đi qua works_for hoặc member_of (chủ tịch một hiệp hội có thể chỉ là member_of); phía người còn lại chỉ
qua works_for (là hội viên của hiệp hội không có nghĩa là cấp dưới của chủ tịch hiệp hội).

Kết quả suy luận không phải cạnh trong dữ liệu: engine trả riêng ở result["inferred"], không trộn vào result["rows"].
"""
import json
import re
import unicodedata

from src.graph import semantic

DIRECTIONS = {("superior_of",): "down", ("^superior_of",): "up"}

BASIS_LABELS = {
    "lower_rank": "chức vụ thấp hơn",
    "higher_rank": "chức vụ cao hơn",
    "unknown_role": "cùng tổ chức, chưa rõ chức vụ hiện tại",
    "head_of_org": "đứng đầu tổ chức; chưa rõ chức vụ của người được hỏi",
}

_FORMER = re.compile(semantic.ROLE_FORMER, re.IGNORECASE)
_RANKS = [(rank, re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.IGNORECASE)) for rank, pattern in semantic.ROLE_RANKS]

# Một dòng mỗi đường X -> tổ chức <- Y. {left} là cạnh của X, {right} là cạnh của Y.
_CYPHER = (
    "MATCH path = (s:Entity {{node_id: $node_id}})-[a:{left}]->(o:Entity)<-[b:{right}]-(p:Person)\n"
    "WHERE p <> s AND coalesce(a.max_confidence, 1.0) >= $min_confidence\n"
    "  AND coalesce(b.max_confidence, 1.0) >= $min_confidence\n"
    "RETURN o.node_id AS org_id, o.name AS org, p.node_id AS node_id, p.name AS name, p.node_type AS node_type,\n"
    "       a.attributes_json AS start_attributes, b.attributes_json AS other_attributes,\n"
    "       coalesce(a.max_confidence, 1.0) AS start_confidence, coalesce(b.max_confidence, 1.0) AS other_confidence,\n"
    "       path\n"
    "ORDER BY org, name, node_id\n"
    "LIMIT $limit")

# Số đường tối đa đọc về; tổ chức đông nhất trong graph sạch có vài trăm người.
MAX_PATHS = 3000


def direction(chain):
    """"down" (tìm cấp dưới), "up" (tìm cấp trên) hoặc None khi chuỗi không phải một bước superior_of."""
    return DIRECTIONS.get(tuple(chain or ()))


def cypher(which):
    """Cypher cho một hướng; tham số $node_id, $min_confidence, $limit."""
    if which == "down":
        return _CYPHER.format(left="works_for|member_of", right="works_for")
    if which == "up":
        return _CYPHER.format(left="works_for", right="works_for|member_of")
    raise ValueError(f"hướng không hợp lệ: {which!r}")


def _norm(text):
    return unicodedata.normalize("NFC", str(text or "")).lower()


def current_role(attributes):
    """Chức vụ đang giữ ghi trên cạnh, hoặc None (không ghi, đã thôi: có end_date hay có chữ cựu/nguyên).

    attributes: dict hoặc chuỗi attributes_json của cạnh."""
    if isinstance(attributes, str) or attributes is None:
        attributes = json.loads(attributes or "{}")
    role = (attributes.get("role") or "").strip()
    if not role or attributes.get("end_date") or _FORMER.search(_norm(role)):
        return None
    return role


def role_rank(role):
    """Bậc của một chức vụ (1 là cao nhất), hoặc None nếu không khớp mẫu nào trong lexicon.yaml role_ranks."""
    text = _norm(role)
    if not text:
        return None
    return next((rank for rank, pattern in _RANKS if pattern.search(text)), None)


def _best(roles):
    """(bậc cao nhất, chức vụ mang bậc đó) trong các chức vụ; (None, chức vụ đầu tiên hoặc None) nếu không bậc nào."""
    ranked = sorted(((role_rank(r), r) for r in roles if r), key=lambda x: (x[0] is None, x[0] or 0, x[1]))
    if ranked and ranked[0][0] is not None:
        return ranked[0]
    return None, (ranked[0][1] if ranked else None)


def classify(records, which, exclude=(), head_rank=None):
    """Từ các dòng của cypher(which), chọn người là cấp dưới ("down") hoặc cấp trên ("up") của node xuất phát.

    records: dòng có org_id, org, node_id, name, node_type, start_attributes, other_attributes, start_confidence,
    other_confidence. exclude: node_id đã có trong kết quả theo cạnh superior_of (không lặp lại).
    Trả (rows, kept): rows là danh sách người theo thứ tự (bậc chắc trước, bậc cao trước, tên); mỗi dòng có basis, label, rank,
    confidence và via [{org_id, org, start_role, role, basis}]; kept là chỉ số các dòng records làm bằng chứng.
    """
    head_rank = semantic.ROLE_HEAD_RANK if head_rank is None else head_rank
    exclude = set(exclude)
    by_org, by_pair = {}, {}
    for i, record in enumerate(records):
        org = by_org.setdefault(record["org_id"], {"name": record["org"], "start": set()})
        start_role = current_role(record["start_attributes"])
        if start_role:
            org["start"].add(start_role)
        pair = by_pair.setdefault((record["org_id"], record["node_id"]), {"record": record, "roles": set(), "rows": [],
                                                                          "confidence": 0.0})
        role = current_role(record["other_attributes"])
        if role:
            pair["roles"].add(role)
        pair["rows"].append(i)
        pair["confidence"] = max(pair["confidence"], min(record["start_confidence"], record["other_confidence"]))

    people, kept = {}, []
    for (org_id, node_id), pair in by_pair.items():
        if node_id in exclude:
            continue
        start_rank, start_role = _best(by_org[org_id]["start"])
        other_rank, other_role = _best(pair["roles"])
        basis = None
        if which == "down":
            if start_rank is None:
                continue
            if other_rank is not None:
                basis = "lower_rank" if other_rank > start_rank else None
            elif start_rank <= head_rank:
                basis = "unknown_role"
        else:
            if other_rank is None:
                continue
            if start_rank is not None:
                basis = "higher_rank" if other_rank < start_rank else None
            elif other_rank <= head_rank:
                basis = "head_of_org"
        if basis is None:
            continue
        record = pair["record"]
        person = people.setdefault(node_id, {"node_id": node_id, "name": record["name"], "node_type": record["node_type"],
                                             "via": [], "confidence": 0.0, "rank": None})
        person["via"].append({"org_id": org_id, "org": by_org[org_id]["name"], "start_role": start_role,
                              "role": other_role, "basis": basis})
        person["confidence"] = max(person["confidence"], pair["confidence"])
        if other_rank is not None and (person["rank"] is None or other_rank < person["rank"]):
            person["rank"] = other_rank
        kept.extend(pair["rows"])

    rows = []
    for person in people.values():
        sure = [v for v in person["via"] if v["basis"] in ("lower_rank", "higher_rank")]
        person["basis"] = sure[0]["basis"] if sure else person["via"][0]["basis"]
        person["label"] = BASIS_LABELS[person["basis"]]
        person["confidence"] = round(person["confidence"], 4)
        rows.append(person)
    rows.sort(key=lambda r: (r["basis"] in ("unknown_role", "head_of_org"),
                             r["rank"] if r["rank"] is not None else 99, r["name"] or "", r["node_id"]))
    return rows, sorted(set(kept))


def rule_text(which):
    """Một câu giải thích luật suy, để hiện cùng kết quả."""
    if which == "down":
        return ("Suy từ chức vụ ghi trên cạnh: người cùng tổ chức có chức vụ thấp hơn. Người chưa rõ chức vụ chỉ được nêu khi "
                "người được hỏi đứng đầu tổ chức. Đây không phải cạnh cấp trên/cấp dưới có trong dữ liệu.")
    return ("Suy từ chức vụ ghi trên cạnh: người cùng tổ chức có chức vụ cao hơn (hoặc đứng đầu tổ chức khi chưa rõ chức vụ "
            "của người được hỏi). Đây không phải cạnh cấp trên/cấp dưới có trong dữ liệu.")
