"""Quan hệ giữa hai node đã gom (người, tổ chức, địa điểm): từng bước lọc giữ lại bao nhiêu, các cạnh tìm được, các cặp
bị bỏ, và số liệu theo từng cặp loại node. Trang chỉ đọc."""
import html
from collections import Counter

import streamlit as st

from src.entity import kinds
from src.entity.grouping import browse as grouping_browse
from src.entity.grouping import inputs
from src.entity.ui import common
from src.relation import browse, relations

SHOWN = 100                 # số dòng hiện trong một bảng
COMMAND = "python3 -m src.relation extract"
STOPPED = {"local_low": "Model trên máy bỏ", "gate_low": "Jev bảo không có quan hệ trực tiếp",
           "type_low": "Jev không đủ chắc là có quan hệ", "no_evidence": "Không chép được câu bằng chứng",
           "waiting_gate": "Chưa hỏi Jev có quan hệ không", "waiting_type": "Chưa hỏi Jev quan hệ gì"}
FIELDS = {"canonical_name": "tên dòng", "description": "mô tả", "attrs.description": "mô tả"}


def _decimal(value):
    return f"{value:g}".replace(".", ",")


def _people_only(result):
    """Lần chạy chỉ có người: trang giữ cách nói "người"; có loại khác thì nói "node" hoặc "bên"."""
    return result.summary["kinds"] == [kinds.PERSON]


def _numbers(result):
    summary, counts = result.summary, result.summary["counts"]
    people = _people_only(result)
    first, second, third, fourth = st.columns(4)
    first.metric("Cặp người ứng viên" if people else "Cặp ứng viên", counts["pairs"],
                 help=("Hai người khác nhau" if people else "Hai node khác nhóm") +
                 " có tên trên cùng một dòng dữ liệu; mỗi cặp chỉ tính một lần.")
    second.metric("Cạnh quan hệ", counts["edges"])
    third.metric("Người có quan hệ" if people else "Thực thể có quan hệ", summary["entities_with_relation"])
    fourth.metric("Tiền hỏi Jev (USD)", f"{summary['usd']:.4f}",
                  help=f"Tổng mọi lần gọi đã trả tiền: {sum(summary['tokens'].values())} token gửi đi.")


def _steps(result):
    counts, limits = result.summary["counts"], result.summary["thresholds"]
    people = _people_only(result)
    steps = [("1. Tìm cặp người cùng dòng" if people else "1. Tìm cặp node cùng dòng", counts["pairs"], counts["pairs"],
              "hai người khác nhau sau khi gom" if people else "hai node khác nhóm sau khi gom"),
             ("2. Model trên máy lọc (không tốn tiền)", counts["pairs"], counts["local_passed"],
              f"điểm từ {_decimal(limits['local'])}"),
             ("3. Hỏi Jev: hai người có quan hệ trực tiếp không" if people
              else "3. Hỏi Jev: hai bên có quan hệ trực tiếp không", counts["local_passed"], counts["gate_passed"],
              f"điểm từ {_decimal(limits['gate'])}"),
             ("4. Hỏi Jev: quan hệ gì, ai với ai", counts["gate_passed"], counts["type_passed"],
              f"tổng điểm các đáp án là quan hệ từ {_decimal(limits['type'])}"),
             ("5. Ghi cạnh kèm câu bằng chứng", counts["type_passed"], counts["edges"],
              "chép được nguyên văn một câu của dòng")]
    st.subheader("Từng bước lọc")
    st.dataframe([{"Bước": step, "Số cặp vào": taken, "Số cặp giữ lại": kept, "Giữ khi": rule}
                  for step, taken, kept, rule in steps], hide_index=True)
    st.caption("Ba mức điểm được chọn trên 240 cặp mẫu người – người do máy đọc. Độ đúng của cạnh chưa được người chấm.")


def _profiles(result):
    """Số liệu theo cặp loại node; chỉ hiện khi lần chạy có từ hai cặp loại."""
    found = result.summary["by_profile"]
    if len(found) < 2:
        return
    st.subheader("Theo cặp loại node")
    st.dataframe([{"Cặp loại node": relations.PROFILE_BY_KEY[key].title, "Cặp ứng viên": row["pairs"],
                   "Qua model trên máy": row["local_passed"], "Jev bảo có quan hệ": row["gate_passed"],
                   "Cạnh": row["edges"], "Token gửi Jev": sum(row["tokens"].values()),
                   "Tiền Jev (USD)": round(row["usd"], 4)} for key, row in found.items()], hide_index=True)
    if any(key != relations.PERSON_PERSON.key for key in found):
        st.caption("Ba mức điểm chỉ được đo cho cặp người – người. Các cặp loại khác dùng đúng ba mức đó nhưng chưa "
                   "kiểm chứng: số cạnh của chúng chưa nói được độ đúng.")


def _profile_filter(result):
    """Khóa cặp loại node đang xem ("" là tất cả); chỉ có ô chọn khi lần chạy có từ hai cặp loại."""
    found = result.summary["by_profile"]
    if len(found) < 2:
        return ""
    return st.selectbox("Cặp loại node", ["", *found],
                        format_func=lambda key: relations.PROFILE_BY_KEY[key].title if key else "Tất cả",
                        key="relation_profile")


def _kinds(result):
    found = result.summary["edges_by_type"]
    if not found:
        return
    st.subheader("Số cạnh theo loại quan hệ")
    st.dataframe([{"Loại quan hệ": relations.KINDS[kind].title, "Số cạnh": count}
                  for kind, count in sorted(found.items(), key=lambda item: (-item[1], item[0]))], hide_index=True)


def _passage(row):
    """Đoạn văn model đã đọc, tên hai người được tô."""
    return " ".join(grouping_browse.highlighted(s["text"], inputs.spans_without_overlap(map(tuple, s["a"] + s["b"])))
                    + ("" if s["text"].rstrip().endswith((".", "!", "?", "…")) else ".")
                    for s in row["sentences"])


def _answers(result, row):
    """Điểm của từng bước đã đi qua."""
    local = row["local"]
    guess = relations.KINDS[local["kind"]].title if local["kind"] else "—"
    found = [{"Bước": "Model trên máy", "Điểm": local["score"], "Trả lời": guess}]
    if row["gate"] is not None:
        found.append({"Bước": "Jev: có quan hệ trực tiếp", "Điểm": row["gate"], "Trả lời": "—"})
    if row["type"] is not None:
        found += [{"Bước": "Jev: đáp án được cân nhắc", "Điểm": score, "Trả lời": answer}
                  for answer, score in row["type"]["top"] if score > 0]
    return found


def _detail(result, row):
    lines = []
    if row["status"] == "edge":
        source, target = browse.ends(result, row)
        says = relations.KINDS[row["type"]["kind"]].says
        lines.append(f"<b>{html.escape(source)}</b> — {html.escape(says)} — <b>{html.escape(target)}</b>")
    both = "hai người" if row["kind_a"] == row["kind_b"] == kinds.PERSON else "hai bên"
    lines.append(f"Tên dòng: {html.escape(row['title'])} · {both} cùng có mặt ở {row['records']} dòng")
    lines.append(f"Đoạn văn đã đọc: “{_passage(row)}”")
    if row["evidence"]:
        field = FIELDS.get(row["evidence"]["field"], row["evidence"]["field"])
        lines.append(f"Câu bằng chứng ghi vào cạnh (lấy từ {html.escape(field)}): "
                     f"“{html.escape(row['evidence']['text'])}”")
    st.html("<div style='margin-bottom:0.6em'>" + "<br><br>".join(lines) + "</div>")
    st.caption(f"Trong các đáp án của Jev, A là “{row['name_a']}”, B là “{row['name_b']}”.")
    st.dataframe(_answers(result, row), hide_index=True)


def _pick(result, rows, title, key, label):
    labels = {row["pair_id"]: f"{number}. {label(row)}" for number, row in enumerate(rows, 1)}
    chosen = st.selectbox(title, list(labels), format_func=labels.get, key=key)
    _detail(result, next(row for row in rows if row["pair_id"] == chosen))


def _edges(result, profile):
    st.subheader("Cạnh quan hệ")
    present = Counter(result.summary["edges_by_type"])
    kind = st.selectbox("Loại quan hệ", ["", *(name for name in relations.KINDS if present[name])],
                        format_func=lambda name: relations.KINDS[name].title if name else "Tất cả",
                        key="relation_kind")
    query = st.text_input("Tìm theo tên người" if _people_only(result) else "Tìm theo tên", key="relation_query")
    found = browse.edges(result, kind, query, profile)
    if not found:
        st.info("Không cạnh nào khớp.")
        return
    shown = found[:SHOWN]
    st.caption(f"{len(found)} cạnh khớp; hiện {len(shown)} cạnh Jev chắc nhất.")
    first, second = ("Người thứ nhất", "Người thứ hai") if _people_only(result) else ("Bên thứ nhất", "Bên thứ hai")
    st.dataframe([{first: browse.ends(result, row)[0], "Quan hệ": relations.KINDS[row["type"]["kind"]].says,
                   second: browse.ends(result, row)[1],
                   **({} if _people_only(result) else {"Loại hai bên": " → ".join(browse.end_kinds(row))}),
                   "Chắc đúng loại": row["type"]["probability"],
                   "Chắc có quan hệ": row["gate"], "Tên dòng": row["title"]} for row in shown], hide_index=True)
    _pick(result, shown, "Xem cạnh", "relation_edge", lambda row: browse.statement(result, row))


def _dropped(result, profile):
    states = {row["status"] for row in result.rows}
    steps = [status for status in STOPPED if status in states]
    if not steps:
        return
    st.subheader("Cặp không thành cạnh")
    st.caption("Để xem bước lọc có bỏ nhầm không. Cặp gần được giữ lại nhất đứng đầu.")
    step = st.radio("Dừng ở đâu", steps, format_func=STOPPED.get, key="relation_step")
    query = st.text_input("Tìm theo tên người" if _people_only(result) else "Tìm theo tên",
                          key="relation_stopped_query")
    found = browse.stopped(result, step, query, profile)
    if not found:
        st.info("Không cặp nào khớp.")
        return
    shown = found[:SHOWN]
    st.caption(f"{len(found)} cặp khớp; hiện {len(shown)}.")
    a, b = ("Người A", "Người B") if _people_only(result) else ("Bên A", "Bên B")
    st.dataframe([{a: browse.name(result, row, "a"), b: browse.name(result, row, "b"),
                   "Điểm ở bước bỏ": browse.shown_score(browse.dropped_score(row)),
                   "Tên dòng": row["title"]} for row in shown],
                 hide_index=True)
    _pick(result, shown, "Xem cặp", "relation_pair",
          lambda row: f"{browse.name(result, row, 'a')} và {browse.name(result, row, 'b')}")


def render(paths):
    st.title(common.RELATION)
    st.caption("Quan hệ giữa hai node đã gom (người, tổ chức, địa điểm). Mỗi cạnh giữ một câu bằng chứng chép nguyên "
               "văn từ dòng dữ liệu.")
    try:
        result = common.relation(paths.out)
        if result is None:
            st.info(f"Chưa có kết quả. Chạy ở gốc repo: `{COMMAND}`. Lệnh gửi đoạn văn và hai tên của những cặp qua "
                    "được bước lọc trên máy tới dịch vụ Jev, có tính tiền. Thêm `--no-api` để chỉ chạy bước lọc trên "
                    "máy. Mặc định chỉ tìm giữa người; thêm `--types Person Organization Location` để tìm cả tổ chức và "
                    "địa điểm (mỗi cặp loại tính tiền riêng).")
            return
        if browse.stale(result, [row for path in browse.membership_files(paths.out, result)
                                 for row in common.rows(path)]):
            st.warning(f"Kết quả này được tạo từ lần gom {'người ' if _people_only(result) else ''}khác lần đang có: "
                       f"chạy lại `{COMMAND}`.")
        waiting = result.summary["counts"]["waiting"]
        if waiting:
            st.warning(f"Chưa chạy xong: còn {waiting} cặp chưa hỏi Jev, nên out/edges.jsonl chưa được ghi.")
        _numbers(result)
        _steps(result)
        _profiles(result)
        _kinds(result)
        profile = _profile_filter(result)
        _edges(result, profile)
        _dropped(result, profile)
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Không đọc được: {error!r}")
