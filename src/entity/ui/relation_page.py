"""Quan hệ giữa hai người đã gom: từng bước lọc giữ lại bao nhiêu, các cạnh tìm được, các cặp bị bỏ. Trang chỉ đọc."""
import html
from collections import Counter

import streamlit as st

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


def _numbers(result):
    summary, counts = result.summary, result.summary["counts"]
    first, second, third, fourth = st.columns(4)
    first.metric("Cặp người ứng viên", counts["pairs"],
                 help="Hai người khác nhau có tên trên cùng một dòng dữ liệu; mỗi cặp chỉ tính một lần.")
    second.metric("Cạnh quan hệ", counts["edges"])
    third.metric("Người có quan hệ", summary["people_with_relation"])
    fourth.metric("Tiền hỏi Jev (USD)", f"{summary['usd']:.4f}",
                  help=f"Tổng mọi lần gọi đã trả tiền: {sum(summary['tokens'].values())} token gửi đi.")


def _steps(result):
    counts, limits = result.summary["counts"], result.summary["thresholds"]
    steps = [("1. Tìm cặp người cùng dòng", counts["pairs"], counts["pairs"], "hai người khác nhau sau khi gom"),
             ("2. Model trên máy lọc (không tốn tiền)", counts["pairs"], counts["local_passed"],
              f"điểm từ {_decimal(limits['local'])}"),
             ("3. Hỏi Jev: hai người có quan hệ trực tiếp không", counts["local_passed"], counts["gate_passed"],
              f"điểm từ {_decimal(limits['gate'])}"),
             ("4. Hỏi Jev: quan hệ gì, ai với ai", counts["gate_passed"], counts["type_passed"],
              f"tổng điểm các đáp án là quan hệ từ {_decimal(limits['type'])}"),
             ("5. Ghi cạnh kèm câu bằng chứng", counts["type_passed"], counts["edges"],
              "chép được nguyên văn một câu của dòng")]
    st.subheader("Từng bước lọc")
    st.dataframe([{"Bước": step, "Số cặp vào": taken, "Số cặp giữ lại": kept, "Giữ khi": rule}
                  for step, taken, kept, rule in steps], hide_index=True)
    st.caption("Ba mức điểm được chọn trên 240 cặp mẫu do máy đọc. Độ đúng của cạnh chưa được người chấm.")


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
    lines.append(f"Tên dòng: {html.escape(row['title'])} · hai người cùng có mặt ở {row['records']} dòng")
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


def _edges(result):
    st.subheader("Cạnh quan hệ")
    present = Counter(result.summary["edges_by_type"])
    kind = st.selectbox("Loại quan hệ", ["", *(name for name in relations.KINDS if present[name])],
                        format_func=lambda name: relations.KINDS[name].title if name else "Tất cả",
                        key="relation_kind")
    query = st.text_input("Tìm theo tên người", key="relation_query")
    found = browse.edges(result, kind, query)
    if not found:
        st.info("Không cạnh nào khớp.")
        return
    shown = found[:SHOWN]
    st.caption(f"{len(found)} cạnh khớp; hiện {len(shown)} cạnh Jev chắc nhất.")
    st.dataframe([{"Người thứ nhất": browse.ends(result, row)[0],
                   "Quan hệ": relations.KINDS[row["type"]["kind"]].says,
                   "Người thứ hai": browse.ends(result, row)[1], "Chắc đúng loại": row["type"]["probability"],
                   "Chắc có quan hệ": row["gate"], "Tên dòng": row["title"]} for row in shown], hide_index=True)
    _pick(result, shown, "Xem cạnh", "relation_edge", lambda row: browse.statement(result, row))


def _dropped(result):
    states = {row["status"] for row in result.rows}
    steps = [status for status in STOPPED if status in states]
    if not steps:
        return
    st.subheader("Cặp không thành cạnh")
    st.caption("Để xem bước lọc có bỏ nhầm không. Cặp gần được giữ lại nhất đứng đầu.")
    step = st.radio("Dừng ở đâu", steps, format_func=STOPPED.get, key="relation_step")
    query = st.text_input("Tìm theo tên người", key="relation_stopped_query")
    found = browse.stopped(result, step, query)
    if not found:
        st.info("Không cặp nào khớp.")
        return
    shown = found[:SHOWN]
    st.caption(f"{len(found)} cặp khớp; hiện {len(shown)}.")
    st.dataframe([{"Người A": browse.name(result, row, "a"), "Người B": browse.name(result, row, "b"),
                   "Điểm ở bước bỏ": browse.shown_score(browse.dropped_score(row)),
                   "Tên dòng": row["title"]} for row in shown],
                 hide_index=True)
    _pick(result, shown, "Xem cặp", "relation_pair",
          lambda row: f"{browse.name(result, row, 'a')} và {browse.name(result, row, 'b')}")


def render(paths):
    st.title(common.RELATION)
    st.caption("Quan hệ giữa hai người đã gom. Mỗi cạnh giữ một câu bằng chứng chép nguyên văn từ dòng dữ liệu.")
    try:
        result = common.relation(paths.out)
        if result is None:
            st.info(f"Chưa có kết quả. Chạy ở gốc repo: `{COMMAND}`. Lệnh gửi đoạn văn và hai tên của những cặp qua "
                    "được bước lọc trên máy tới dịch vụ Jev, có tính tiền. Thêm `--no-api` để chỉ chạy bước lọc trên "
                    "máy.")
            return
        if browse.stale(result, common.rows(paths.out / "membership.jsonl")):
            st.warning(f"Kết quả này được tạo từ lần gom người khác lần đang có: chạy lại `{COMMAND}`.")
        waiting = result.summary["counts"]["waiting"]
        if waiting:
            st.warning(f"Chưa chạy xong: còn {waiting} cặp chưa hỏi Jev, nên out/edges.jsonl chưa được ghi.")
        _numbers(result)
        _steps(result)
        _kinds(result)
        _edges(result)
        _dropped(result)
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Không đọc được: {error!r}")
