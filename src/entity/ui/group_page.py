"""Bước 3, gom node: một nút gom mọi loại chưa gom; bên dưới, chọn từng loại (người, tổ chức, địa điểm) để chạy lại ra
bản xem trước, xem kết quả, rồi bấm nút mới ghi vào out/."""
import html
import json
import math

import streamlit as st

from src.entity import kinds, runs
from src.entity.grouping import browse, run
from src.entity.ui import common

PREVIEW, CURRENT = "Bản xem trước", "Đang có trong out/"
SHOWN = 50                  # số nhóm hiện trong bảng tìm
PAGE = 20                   # số node mỗi trang của một nhóm
NEAR = 20                   # số cặp gợi ý hiện cho một nhóm
FLASH, ALL_FLASH = "group_flash", "group_all_flash"
WITH_MODEL, ALONE = "Dùng mô hình đã đo", "Không gom, mỗi node một nhóm"
STATUS = {"single": "đứng một mình", "name_only": "chỉ có tên, không đem so", "test_record": "bản ghi thử, không đem so"}


def _folders(paths, kind):
    """(thư mục mô hình, báo cáo đo, thư mục xem trước) của một loại. Mô hình lấy từ chỗ lần chạy đã ghi (không ghi thì
    chính thư mục kết quả, như lệnh group); bản xem trước luôn nằm trong thư mục kết quả."""
    source = runs.models_folder(paths.out)
    return kinds.model_dir(source, kind), kinds.eval_report(source, kind), kinds.preview_dir(paths.out, kind)


def _pending(paths):
    """Loại có node mà chưa gom. Lần chạy tạo từ giao diện thì tính cả kết quả cũ hơn nodes.jsonl (ghi đè được vì
    là kết quả của chính lần chạy này); thư mục khác không bao giờ bị ghi đè bằng nút gom tất cả."""
    own = runs.read(paths.out) is not None
    return [kind for kind in common.kinds_with_nodes(paths.out)
            if not (paths.out / kinds.group_files(kind)[1]).is_file()
            or (own and common.grouped_before_nodes(paths.out, kind))]


def _usable(model, report):
    try:
        run.settings(model, report)
    except run.GroupError:
        return False
    return True


def _overview(paths, present):
    """Mỗi loại còn bao nhiêu node sau khi gom."""
    rows = []
    for kind in present:
        try:
            found = json.loads((paths.out / kinds.group_files(kind)[3]).read_text("utf-8"))
            rows.append({"Loại": kinds.KINDS[kind].title, "Node trước khi gom": found["nodes"],
                         "Node sau khi gom": found["persons"]})
        except (OSError, ValueError, KeyError):
            continue
    if rows:
        st.dataframe(rows, hide_index=True)


def _all(paths):
    """Một nút gom hết: loại có mô hình đạt thì gom bằng mô hình, loại không có thì mỗi node một nhóm."""
    present = common.kinds_with_nodes(paths.out)
    if not present:
        return
    waiting = _pending(paths)
    if not waiting:
        done = st.session_state.pop(ALL_FLASH, "Đã gom đủ các loại.")
        st.success(f"{done} Kết quả nằm trong {common.short(paths.out)}/.")
        _overview(paths, present)
        common.next_step(common.GROUP)
        return
    titles = [kinds.KINDS[kind].title for kind in waiting]
    alone = [kind for kind in waiting if not _usable(*_folders(paths, kind)[:2])]
    if alone:
        names = ", ".join(kinds.KINDS[kind].local_entity for kind in alone)
        st.caption(f"Chưa có mô hình dùng được cho {names}: loại đó sẽ để mỗi node một nhóm.")
    if st.button(f"Gom tất cả loại chưa gom: {', '.join(titles)}", type="primary", key="group_all"):
        for kind in waiting:
            model, report, _ = _folders(paths, kind)
            argv = ["group", "--out", str(paths.out), "--type", kind]
            argv += ["--no-merge"] if kind in alone else ["--model", str(model), "--report", str(report),
                                                          "--device", "auto"]
            if common.run_command(argv, f"Đang gom {kinds.KINDS[kind].local_entity}…"):
                return
        st.session_state[ALL_FLASH] = f"Đã gom {', '.join(titles)}."
        st.rerun()


def _percent(value):
    return f"{value:.1%}"


def _measured(report):
    """Độ đúng và độ tìm ra trên phần Wikipedia để riêng; báo cáo thiếu số thì None."""
    try:
        found = json.loads(report.read_text("utf-8"))["modes"]["marked"]["test"]["at_merge"]["pairs"]["all"]
        return float(found["precision"]), float(found["recall"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _own_data(report):
    """(số đo trên data của mình, mức phải đạt) của lần chấm cổng ghi trong báo cáo; chưa chấm thì None."""
    try:
        real = json.loads(report.read_text("utf-8"))["real"]
        measured = real["gate"]["measured"]
        return (measured, float(real["goal"])) if measured else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _on_our_data(measured, goal, noun):
    rows = [{"Nhóm cặp": name, "Đúng trên data của mình": _percent(found["precision"]),
             "Số cặp đã chấm": found["right"] + found["wrong"]}
            for name, found in measured["groups"].items() if found["precision"] is not None]
    st.dataframe(rows, hide_index=True, width="stretch")
    missed = (f"Trong {measured['same']} cặp thật sự cùng một {noun} của mẫu, mô hình gộp được {measured['found']}, còn "
              f"cách chỉ gộp tên trùng được {measured['found_by_name']}." if measured["same"] else
              "Mẫu này chỉ gồm các cặp mô hình đã gộp, nên không cho biết còn sót bao nhiêu.")
    st.caption(f"Bảng này đo trên data của mình, đáp án do máy (Codex) chấm, không phải người; mỗi nhóm phải đúng trên "
               f"{goal:.0%}. {missed}")


def _model(model, report, kind):
    """Cho biết mô hình có dùng được không; True thì được chạy."""
    noun = kinds.KINDS[kind].local_entity
    st.subheader("Mô hình")
    st.caption(f"Dùng mô hình ở {common.short(model)}, với ngưỡng gộp đã đo cho đúng mô hình đó; không chỉnh tay.")
    try:
        run.settings(model, report)
    except run.GroupError as error:
        st.error(f"Chưa chạy được: {error}.")
        return False
    measured = _measured(report)
    if measured:
        first, second = st.columns(2)
        first.metric("Mô hình nói đúng", _percent(measured[0]),
                     help=f"Trong các cặp mô hình cho là cùng một {noun}, tỉ lệ đúng là cùng một {noun}.")
        second.metric("Mô hình tìm ra được", _percent(measured[1]),
                      help=f"Trong các cặp thật sự cùng một {noun}, tỉ lệ mô hình gộp được.")
    own = _own_data(report)
    if own:
        if measured:
            st.caption("Hai số trên đo trên Wikipedia tiếng Việt.")
        _on_our_data(*own, noun)
    elif measured:
        st.caption("Hai số này đo trên Wikipedia tiếng Việt. Độ đúng trên data của mình chưa đo; muốn biết thì chấm "
                   f"ở trang “{common.GRADE}”.")
    return True


def _run(paths, nodes, model, report, preview, usable, kind):
    noun = kinds.KINDS[kind].local_entity
    st.subheader("Chạy gom")
    if nodes is None and kind == kinds.PERSON:
        st.info(f"Chưa có node người trong {common.short(paths.out)}/: làm bước “{common.EXTRACT}” trước.")
    elif nodes is None:
        st.info(f"Chưa có node {noun} trong {common.short(paths.out)}/: tách loại này ở bước “{common.EXTRACT}” (hoặc "
                f"chạy `python3 -m src.entity build --types {' '.join(kinds.ORDER)}`).")
    else:
        st.caption(f"Đầu vào: {len(nodes.items)} node {noun} trong {common.short(paths.out)}/. Kết quả vào bản xem trước, chưa đổi "
                   "gì trong out/. Toàn bộ data chạy khoảng một phút trên GPU; trên CPU lâu hơn nhiều.")
    alone = st.radio("Cách gom", (WITH_MODEL, ALONE), horizontal=True, key=f"group_how_{kind}") == ALONE
    if alone:
        st.caption(f"Mỗi node {noun} thành một nhóm riêng, không gộp gì; không cần mô hình. Bước tìm quan hệ vẫn dùng "
                   "được kết quả này.")
    device = common.device_choice("group_device")
    if st.button("Chạy gom", key="group_run", disabled=nodes is None or not (usable or alone)):
        argv = ["group", "--out", str(paths.out), "--type", kind, "--to", str(preview)]
        argv += ["--no-merge"] if alone else ["--model", str(model), "--report", str(report), "--device", device]
        if not common.run_command(argv, "Đang gom…"):
            st.session_state["group_view"] = PREVIEW


def _publish(paths, nodes, preview, kind):
    found = common.grouping(preview, kind)
    if found is None:
        return
    names = run.files_of(kind)
    old = browse.stale(nodes, found)
    same = browse.identical(preview, paths.out, kind)
    if old:
        st.warning("Bản xem trước được gom từ một bộ node khác bộ đang có: chạy gom lại rồi mới ghi.")
    elif same:
        st.caption("Bản xem trước giống hệt kết quả đang có trong out/.")
    else:
        st.caption(f"Ghi vào out/ sẽ thay bốn file: {', '.join(names)}. File node không đổi.")
    if st.button("Ghi bản xem trước vào out/", key="group_publish", disabled=old or same):
        browse.publish(preview, paths.out, kind)
        st.session_state[FLASH] = f"Đã ghi vào out/: {', '.join(names)}."
        st.rerun()


def _numbers(result, folder, kind):
    """Số node trước và sau khi gom, và node sau khi gom được tạo ra thế nào."""
    summary, noun = result.summary, kinds.KINDS[kind].local_entity
    status, before, after = summary["status"], summary["nodes"], summary["persons"]
    first, second, third = st.columns(3)
    first.metric(f"Node {noun} trước khi gom", before)
    second.metric(f"Node {noun} sau khi gom", after, help=f"Mỗi {noun} là một node sau khi gom.")
    third.metric("Bớt được", f"{before - after} ({_percent((before - after) / before if before else 0)})")
    made = [("Gộp từ hai node trở lên", summary["persons_with_two_nodes"], status["grouped"]),
            ("Đứng một mình (đã so, không gộp)", status["single"], status["single"]),
            ("Chỉ có tên nên không đem so", status["name_only"], status["name_only"])]
    if status["test_record"]:
        made.append(("Bản ghi thử nên không đem so", status["test_record"], status["test_record"]))
    made.append(("Tổng", after, before))
    st.dataframe([{"Loại node sau khi gom": kind, "Số node sau khi gom": now, "Lấy từ số node trước khi gom": old}
                  for kind, now, old in made], hide_index=True)
    st.caption(f"Danh sách {after} node sau khi gom nằm ở {common.short(folder / kinds.group_files(kind)[0])}. File nodes.jsonl vẫn giữ các "
               f"node trước khi gom. Còn {summary['suggestions']} cặp gần giống nhưng máy không gộp.")


def _node(nodes, result, node_id, kind):
    item, row = nodes.items[node_id], result.member[node_id]
    note = STATUS.get(row["status"]) or f"điểm trong {kinds.KINDS[kind].local_entity} này: {row['score']:.3f}"
    lines = [f"<b>{html.escape(item.name)}</b> · tên dòng: {html.escape(item.title)} · {html.escape(note)}"]
    if nodes.paths.get(node_id):
        lines.append(f"Nhóm: {html.escape(nodes.paths[node_id])}")
    if item.others:
        lines.append(f"{kinds.KINDS[kind].title} khác trên dòng: {html.escape(', '.join(item.others))}")
    lines += [f"“{browse.highlighted(sentence, spans)}”" for sentence, spans in item.sentences]
    st.html("<div style='margin-bottom:0.6em'>" + "<br>".join(lines) + "</div>")


def _person(nodes, result, person, kind):
    key, noun = result.id_key, kinds.KINDS[kind].local_entity
    members = person["node_ids"]
    st.subheader(f"{person['name']}: {len(members)} node")
    if person["aliases"]:
        st.caption(f"Cách viết khác: {', '.join(person['aliases'])}")
    first = 0
    if len(members) > PAGE:
        pages = math.ceil(len(members) / PAGE)
        page = st.number_input(f"Trang node (1–{pages})", 1, pages, 1, key=f"group_nodes-{person[key]}")
        first = (int(page) - 1) * PAGE
    for node_id in members[first:first + PAGE]:
        _node(nodes, result, node_id, kind)
    near = result.near.get(person[key], [])[:NEAR]
    if near:
        st.caption(f"Có thể cũng là {noun} này: điểm gần ngưỡng nên máy không gộp.")
        st.dataframe([{kinds.KINDS[kind].title: result.persons[other]["name"], "Số node": len(result.persons[other]["node_ids"]),
                       "Tên dòng": nodes.items[other].title, "Điểm": round(score, 3)} for other, score in near],
                     hide_index=True)


def _search(nodes, result, kind):
    title, noun = kinds.KINDS[kind].title, kinds.KINDS[kind].local_entity
    query = st.text_input("Tìm theo tên", key="group_query")
    found, total = browse.search(result, query, SHOWN)
    if not found:
        st.info(f"Không {noun} nào có tên như vậy.")
        return
    st.caption(f"{total} {noun} khớp; hiện {len(found)} {noun} nhiều node nhất.")
    st.dataframe([{title: p["name"], "Số node": len(p["node_ids"]), "Số dòng": len(p["source_ids"]),
                   "Tên khác": ", ".join(p["aliases"])} for p in found], hide_index=True)
    labels = {p[result.id_key]: f"{number}. {p['name']} ({len(p['node_ids'])} node)"
              for number, p in enumerate(found, 1)}
    chosen = st.selectbox(f"Xem {noun}", list(labels), format_func=labels.get, key="group_person")
    _person(nodes, result, result.persons[chosen], kind)


def _results(paths, nodes, preview, kind):
    st.subheader("Kết quả")
    folders = {PREVIEW: preview, CURRENT: paths.out}
    views = [view for view, folder in folders.items() if common.grouping(folder, kind) is not None]
    if not views:
        st.info("Chưa có kết quả gom: bấm “Chạy gom”.")
        return
    view = st.radio("Xem", views, horizontal=True, key="group_view")
    result = common.grouping(folders[view], kind)
    if browse.stale(nodes, result):
        st.warning("Kết quả này được gom từ một bộ node khác bộ đang có: chạy gom lại để xem được.")
        return
    _numbers(result, folders[view], kind)
    _search(nodes, result, kind)


def render(paths):
    st.title(common.GROUP)
    common.step_note(common.GROUP, "nodes.jsonl", f"persons.jsonl, organizations.jsonl, locations.jsonl trong "
                                                  f"{common.short(paths.out)}/")
    st.caption("Gộp các node cùng chỉ một người, một tổ chức hoặc một địa điểm, kể cả ở nhiều dòng và viết tên khác "
               "nhau. Mỗi loại có mô hình riêng, dạy và đo riêng. Vai diễn không gộp với người thật.")
    _all(paths)
    st.subheader("Xem và chỉnh từng loại")
    kind = st.selectbox("Loại node cần gom", list(kinds.ORDER), format_func=lambda name: kinds.KINDS[name].title,
                        key="group_kind")
    model, report, preview = _folders(paths, kind)
    flash = st.session_state.pop(FLASH, None)
    if flash:
        st.success(flash)
    try:
        nodes = common.nodes_of(paths.out, kind) if (paths.out / "nodes.jsonl").is_file() else None
        nodes = nodes if nodes is not None and nodes.items else None
        usable = _model(model, report, kind)
        _run(paths, nodes, model, report, preview, usable, kind)
        if nodes is not None:
            _publish(paths, nodes, preview, kind)
            _results(paths, nodes, preview, kind)
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Không đọc được: {error!r}")
