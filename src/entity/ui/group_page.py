"""Gom người: chạy mô hình gom trên node người đã trích, xem trước kết quả, bấm nút mới ghi vào out/."""
import html
import json
import math

import streamlit as st

from src.entity.grouping import browse, run
from src.entity.ui import common

PREVIEW, CURRENT = "Bản xem trước", "Đang có trong out/"
SHOWN = 50                  # số người hiện trong bảng tìm
PAGE = 20                   # số node mỗi trang của một người
NEAR = 20                   # số cặp gợi ý hiện cho một người
FLASH = "group_flash"
STATUS = {"single": "đứng một mình", "name_only": "chỉ có tên, không đem so", "test_record": "bản ghi thử, không đem so"}


def _folders(paths):
    """(thư mục mô hình, báo cáo đo, thư mục xem trước); cùng chỗ mặc định với lệnh group."""
    base = paths.out / "entity"
    return base / "grouping-model", base / "grouping" / "eval.json", base / "grouping" / "preview"


def _percent(value):
    return f"{value:.1%}"


def _measured(report):
    """Độ đúng và độ tìm ra trên phần Wikipedia để riêng; báo cáo thiếu số thì None."""
    try:
        found = json.loads(report.read_text("utf-8"))["modes"]["marked"]["test"]["at_merge"]["pairs"]["all"]
        return float(found["precision"]), float(found["recall"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _model(model, report):
    """Cho biết mô hình có dùng được không; True thì được chạy."""
    st.subheader("Mô hình")
    st.caption(f"Dùng mô hình ở {model}, với ngưỡng gộp đã đo cho đúng mô hình đó; không chỉnh tay.")
    try:
        run.settings(model, report)
    except run.GroupError as error:
        st.error(f"Chưa chạy được: {error}.")
        return False
    measured = _measured(report)
    if measured:
        first, second = st.columns(2)
        first.metric("Mô hình nói đúng", _percent(measured[0]),
                     help="Trong các cặp mô hình cho là cùng một người, tỉ lệ đúng là cùng một người.")
        second.metric("Mô hình tìm ra được", _percent(measured[1]),
                      help="Trong các cặp thật sự cùng một người, tỉ lệ mô hình gộp được.")
        st.caption("Hai số này đo trên Wikipedia tiếng Việt. Độ đúng trên data của mình chưa đo; muốn biết thì chấm "
                   f"ở trang “{common.GRADE}”.")
    return True


def _run(paths, nodes, model, report, preview, usable):
    st.subheader("Chạy gom")
    if nodes is None:
        st.info(f"Chưa có node người trong {paths.out}. Tách node ở trang “{common.COMPARE}” rồi bấm ghi vào out/.")
    else:
        st.caption(f"Đầu vào: {len(nodes.items)} node người trong {paths.out}. Kết quả vào bản xem trước, chưa đổi "
                   "gì trong out/. Toàn bộ data chạy khoảng một phút trên GPU; trên CPU lâu hơn nhiều.")
    device = common.device_choice("group_device")
    if st.button("Chạy gom", type="primary", key="group_run", disabled=nodes is None or not usable):
        argv = ["group", "--out", str(paths.out), "--to", str(preview), "--model", str(model),
                "--report", str(report), "--device", device]
        if not common.run_command(argv, "Đang gom…"):
            st.session_state["group_view"] = PREVIEW


def _publish(paths, nodes, preview):
    found = common.grouping(preview)
    if found is None:
        return
    old = browse.stale(nodes, found)
    same = browse.identical(preview, paths.out)
    if old:
        st.warning("Bản xem trước được gom từ một bộ node khác bộ đang có: chạy gom lại rồi mới ghi.")
    elif same:
        st.caption("Bản xem trước giống hệt kết quả đang có trong out/.")
    else:
        st.caption(f"Ghi vào out/ sẽ thay bốn file: {', '.join(run.FILES)}. File node không đổi.")
    if st.button("Ghi bản xem trước vào out/", key="group_publish", disabled=old or same):
        browse.publish(preview, paths.out)
        st.session_state[FLASH] = f"Đã ghi vào out/: {', '.join(run.FILES)}."
        st.rerun()


def _numbers(result, folder):
    """Số node người trước và sau khi gom, và node sau khi gom được tạo ra thế nào."""
    summary = result.summary
    status, before, after = summary["status"], summary["nodes"], summary["persons"]
    first, second, third = st.columns(3)
    first.metric("Node người trước khi gom", before)
    second.metric("Node người sau khi gom", after, help="Mỗi người là một node sau khi gom.")
    third.metric("Bớt được", f"{before - after} ({_percent((before - after) / before if before else 0)})")
    made = [("Gộp từ hai node trở lên", summary["persons_with_two_nodes"], status["grouped"]),
            ("Đứng một mình (đã so, không gộp)", status["single"], status["single"]),
            ("Chỉ có tên nên không đem so", status["name_only"], status["name_only"])]
    if status["test_record"]:
        made.append(("Bản ghi thử nên không đem so", status["test_record"], status["test_record"]))
    made.append(("Tổng", after, before))
    st.dataframe([{"Loại node sau khi gom": kind, "Số node sau khi gom": now, "Lấy từ số node trước khi gom": old}
                  for kind, now, old in made], hide_index=True)
    st.caption(f"Danh sách {after} node sau khi gom nằm ở {folder / 'persons.jsonl'}. File nodes.jsonl vẫn giữ các "
               f"node trước khi gom. Còn {summary['suggestions']} cặp gần giống nhưng máy không gộp.")


def _node(nodes, result, node_id):
    item, row = nodes.items[node_id], result.member[node_id]
    note = STATUS.get(row["status"]) or f"điểm trong người này: {row['score']:.3f}"
    lines = [f"<b>{html.escape(item.name)}</b> · tên dòng: {html.escape(item.title)} · {html.escape(note)}"]
    if nodes.paths.get(node_id):
        lines.append(f"Nhóm: {html.escape(nodes.paths[node_id])}")
    if item.others:
        lines.append(f"Người khác trên dòng: {html.escape(', '.join(item.others))}")
    lines += [f"“{browse.highlighted(sentence, spans)}”" for sentence, spans in item.sentences]
    st.html("<div style='margin-bottom:0.6em'>" + "<br>".join(lines) + "</div>")


def _person(nodes, result, person):
    members = person["node_ids"]
    st.subheader(f"{person['name']}: {len(members)} node")
    if person["aliases"]:
        st.caption(f"Cách viết khác: {', '.join(person['aliases'])}")
    first = 0
    if len(members) > PAGE:
        pages = math.ceil(len(members) / PAGE)
        page = st.number_input(f"Trang node (1–{pages})", 1, pages, 1, key=f"group_nodes-{person['person_id']}")
        first = (int(page) - 1) * PAGE
    for node_id in members[first:first + PAGE]:
        _node(nodes, result, node_id)
    near = result.near.get(person["person_id"], [])[:NEAR]
    if near:
        st.caption("Có thể cũng là người này: điểm gần ngưỡng nên máy không gộp.")
        st.dataframe([{"Người": result.persons[other]["name"], "Số node": len(result.persons[other]["node_ids"]),
                       "Tên dòng": nodes.items[other].title, "Điểm": round(score, 3)} for other, score in near],
                     hide_index=True)


def _search(nodes, result):
    query = st.text_input("Tìm theo tên", key="group_query")
    found, total = browse.search(result, query, SHOWN)
    if not found:
        st.info("Không người nào có tên như vậy.")
        return
    st.caption(f"{total} người khớp; hiện {len(found)} người nhiều node nhất.")
    st.dataframe([{"Người": p["name"], "Số node": len(p["node_ids"]), "Số dòng": len(p["source_ids"]),
                   "Tên khác": ", ".join(p["aliases"])} for p in found], hide_index=True)
    labels = {p["person_id"]: f"{number}. {p['name']} ({len(p['node_ids'])} node)"
              for number, p in enumerate(found, 1)}
    chosen = st.selectbox("Xem người", list(labels), format_func=labels.get, key="group_person")
    _person(nodes, result, result.persons[chosen])


def _results(paths, nodes, preview):
    st.subheader("Kết quả")
    folders = {PREVIEW: preview, CURRENT: paths.out}
    views = [view for view, folder in folders.items() if common.grouping(folder) is not None]
    if not views:
        st.info("Chưa có kết quả gom: bấm “Chạy gom”.")
        return
    view = st.radio("Xem", views, horizontal=True, key="group_view")
    result = common.grouping(folders[view])
    if browse.stale(nodes, result):
        st.warning("Kết quả này được gom từ một bộ node khác bộ đang có: chạy gom lại để xem được.")
        return
    _numbers(result, folders[view])
    _search(nodes, result)


def render(paths):
    st.title(common.GROUP)
    st.caption("Gộp các node cùng chỉ một người, kể cả ở nhiều dòng và viết tên khác nhau. Vai diễn không gộp với "
               "người thật.")
    model, report, preview = _folders(paths)
    flash = st.session_state.pop(FLASH, None)
    if flash:
        st.success(flash)
    try:
        nodes = common.people(paths.out) if (paths.out / "nodes.jsonl").is_file() else None
        usable = _model(model, report)
        _run(paths, nodes, model, report, preview, usable)
        if nodes is not None:
            _publish(paths, nodes, preview)
            _results(paths, nodes, preview)
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Không đọc được: {error!r}")
