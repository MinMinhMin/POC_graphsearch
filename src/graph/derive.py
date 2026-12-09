"""Thuộc tính suy ra của người khi nạp dữ liệu contract (docs/contract.md mục 2.10): giới tính, năm sinh, câu giới thiệu.

Contract để `attributes` của node người là {"members": {node_id: attributes}}; không có khóa nào cho giới tính hay năm sinh, mà
câu hỏi "con trai của X", "X sinh năm nào" cần chúng. Nhánh graph-query suy chúng lúc nạp (cách (b) ở
docs/reports/graph-query-real-data.md mục 9, điểm 4) và ghi vào một khóa riêng `attributes.derived`, không lẫn với
`members` của nhóm entity:

    {"members": {...}, "derived": {"gender": "nữ", "gender_evidence": [...], "birth_year": 1969, "description": "..."}}

Cùng luật với eval/graph/realb/make_realb.py (bộ realb cũ), để đáp án bench giữ nguyên khi chuyển sang dữ liệu contract:
  - chỉ xét bản ghi mà người đó là CHỦ THỂ (dòng id_map role subject) và có trong branch_B;
  - bản ghi bị cờ name_description_mismatch không dùng;
  - năm sinh: bản ghi đầu tiên (theo thứ tự node_ids của persons.jsonl) có mô tả và có năm sinh (profile.birth_year);
  - giới tính: gender.infer trên mọi bản ghi dùng được; thiếu bằng chứng thì không có khóa;
  - câu giới thiệu: một hai câu đầu của mô tả dài nhất.
Không đoán: người không có bản ghi riêng thì không có `derived`.
"""
from src.graph import gender, profile

MISMATCH = "name_description_mismatch"


def person_attributes(person, subject_rows, records, mismatched):
    """dict thuộc tính suy ra của một người (rỗng nếu không có bằng chứng nào).

    subject_rows: node_id -> dòng id_map role subject; records: record_id -> bản ghi branch_B; mismatched: tập record_id bị cờ.
    """
    mine = []
    for node_id in person["node_ids"]:
        row = subject_rows.get(node_id)
        if row and row["record_id"] in records:
            mine.append(records[row["record_id"]])
    usable = [r for r in mine if r["id"] not in mismatched]
    described = [r for r in usable if r.get("description")]
    out = {}
    year = next((y for r in described if (y := profile.birth_year(r["canonical_name"], r["description"]))), None)
    if year:
        out["birth_year"] = year
    sex, why = gender.infer([(r["canonical_name"], r.get("description")) for r in usable])
    if sex:
        out["gender"], out["gender_evidence"] = sex, why
    if described:
        best = max(described, key=lambda r: len(r["description"]))
        out["description"] = profile.summary(best["description"])
    return out


def derive_all(state, records):
    """person_id -> thuộc tính suy ra, cho mọi người trong state có ít nhất một bằng chứng.

    state: state của build.py (id_map khóa record|node, persons); records: các bản ghi branch_B (iterable dict có "id").
    """
    records = {r["id"]: r for r in records}
    id_rows = list(state["id_map"].values())
    subject_rows = {r["node_id"]: r for r in id_rows if r.get("role", "subject") == "subject"}
    mismatched = {r["record_id"] for r in id_rows if MISMATCH in (r.get("flags") or [])}
    out = {}
    for person_id, person in state.get("persons", {}).items():
        attrs = person_attributes(person, subject_rows, records, mismatched)
        if attrs:
            out[person_id] = attrs
    return out
