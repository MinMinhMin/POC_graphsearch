"""Chạy cả hai model trên toàn data (lần lượt), xem chúng khác nhau ở đâu, rồi chọn bản ghi ra out/."""
import json
from collections import Counter

import streamlit as st

from contract.check import check_directory
from src.entity import build, combine, compare, explore, gold, kinds, models
from src.entity.ui import common

ERRORS_SHOWN = 50
WILL_WRITE, WRITTEN = "Sẽ ghi", "File đang có trong out/"
JUST_WRITTEN = "just_written"


def _run_both(paths, device):
    if common.run_command(["extract", "--model", "all", *paths.common_options(), "--device", device],
                          "Đang chạy lần lượt hai model, mỗi model một tiến trình…"):
        return
    for name in build.CHOICES:
        if common.run_command(["build", *paths.build_options(), "--model", name, "--no-publish", "--device", device],
                              "Đang dựng node…"):
            return
    st.success("Đã chạy xong cả hai model.")


def _written(paths):
    """Số liệu của nodes.jsonl đang có trong thư mục kết quả; chưa ghi lần nào thì None."""
    summary = paths.out / "entity" / "summary.json"
    return json.loads(summary.read_text(encoding="utf-8")) if summary.is_file() else None


def _existing_kinds(paths):
    return [kind for kind, count in ((_written(paths) or {}).get("nodes_by_type") or {}).items()
            if count and kind in kinds.KINDS]


def _run_default(paths, device):
    """Chỉ NlpHUST (đủ cho cả ba loại node), dựng đúng các loại thư mục đang có."""
    types = _existing_kinds(paths) or [kinds.PERSON]
    if not common.run_command(["build", *paths.build_options(), "--model", models.DEFAULT, "--no-publish",
                               "--device", device, "--types", *types], "Đang chạy NlpHUST và dựng node…"):
        st.success("Đã chạy xong NlpHUST.")


def _differences(paths, outputs):
    outputs = {name: outputs[name] for name in models.MODELS}            # chỉ so hai model, không tính bản kết hợp
    st.subheader("Hai model khác nhau ở đâu")
    table = common.model_comparison(paths)
    for column, (kind, title) in zip(st.columns(len(explore.KIND_TITLES)), explore.KIND_TITLES.items()):
        column.metric(title, str(len(table[kind])))
    st.caption("Đếm theo bản ghi. “Viết khác”: cùng chỗ trong câu nhưng khác chuỗi, ví dụ có hoặc không có “Bà”.")
    kind = st.radio("Xem", list(explore.KIND_TITLES), format_func=explore.KIND_TITLES.get, horizontal=True, key="kind")
    left, right = st.columns([2, 1])
    query = left.text_input("Tên bản ghi chứa", key="diff_query")
    seed = right.number_input("Đổi số để xem ví dụ khác", 0, 1_000_000, 1, key="diff_seed")
    found, total = explore.sample_rows(table[kind], query, seed=int(seed))
    if not found:
        st.info("Không có bản ghi nào khớp.")
        return
    st.caption(f"{total} bản ghi; đang hiện {len(found)} ví dụ lấy ngẫu nhiên.")
    st.dataframe(found, hide_index=True)
    names = {row["record_id"]: row["Bản ghi"] for row in found}
    key = st.selectbox("Xem một bản ghi theo cả hai model", list(names), key="diff_record",
                       format_func=lambda i: f"{names[i]} · {i}")
    record = common.records_by_id(paths.data)[key]
    flags = common.flags(paths).get(key, frozenset())
    for column, (name, nodes) in zip(st.columns(len(outputs)), outputs.items()):
        with column:
            st.markdown(f"**{explore.SHORT[name]}**")
            common.show_view(record, flags, nodes)


def _scores(paths, outputs):
    st.subheader("Độ đúng theo nhãn của người")
    manifest = gold.read_manifest(paths.eval)
    wanted = set(manifest["random"]) | set(manifest["disagreement"]) if manifest else set()
    known = gold.answers(paths.eval) if manifest else {}
    done = sum(key in known for key in wanted)
    if not done:
        st.info(f"Chưa gán bản ghi nào: sang trang “{common.LABELS}”. Có nhãn rồi mới biết model nào đúng hơn.")
        return
    st.caption(f"Đã gán {done}/{len(wanted)} bản ghi.")
    by_model = {name: {key: [n["name"] for n in found] for key, found in compare.by_record(nodes).items()}
                for name, nodes in outputs.items()}
    for row in gold.score(manifest, known, by_model):
        st.markdown(f"**{common.model_title(row['model'])}**")
        st.markdown("\n".join(f"- {sentence}" for sentence in gold.sentences(row)))


def _preview(paths, name, planned):
    """Cho xem node sẽ được ghi (hoặc đang có trong out/) trước khi bấm ghi."""
    nodes = planned[0]
    counts = Counter(node["node_type"] for node in nodes)
    shown_kinds = [(kinds.KINDS[kind].title, counts[kind]) for kind in kinds.ORDER
                   if kind == kinds.PERSON or counts[kind]]
    shown_kinds.append(("Khác", counts[build.OTHER]))
    for column, (title, count) in zip(st.columns(len(shown_kinds)), shown_kinds):
        column.metric(f"Sẽ ghi: {title}", str(count))
    current = (common.rows(paths.out / "nodes.jsonl"), common.rows(paths.out / "id_map.jsonl"))
    source = WILL_WRITE
    if current[0]:
        added, removed = explore.changes(nodes, current[0])
        st.caption(f"So với file đang có trong out/: thêm {added} node người, bớt {removed}."
                   if added or removed else "Danh sách người giống file đang có trong out/.")
        source = st.radio("Xem ví dụ của", (WILL_WRITE, WRITTEN), horizontal=True, key="preview_source")
    shown, shown_map = planned if source == WILL_WRITE else current
    kind = st.radio("Loại", (explore.PEOPLE_ONLY, explore.OTHERS_ONLY), horizontal=True, key="preview_kind")
    left, right = st.columns([2, 1])
    query = left.text_input("Tên node chứa", key="preview_query")
    seed = right.number_input("Đổi số để xem ví dụ khác", 0, 1_000_000, 1, key="preview_seed")
    found, total = explore.examples(shown, kind, query, seed=int(seed))
    if not found:
        st.info("Không có node nào khớp.")
        return
    st.caption(f"{total} node khớp; đang hiện {len(found)} ví dụ lấy ngẫu nhiên.")
    st.dataframe(explore.node_rows(found), hide_index=True)
    by_id = {node["node_id"]: node for node in found}
    with st.expander("Xem đúng nội dung ghi vào file"):
        key = st.selectbox("Node", list(by_id), format_func=lambda i: f"{by_id[i]['name']} · {i}", key="preview_node")
        st.markdown("Dòng trong `nodes.jsonl`")
        st.code(json.dumps(by_id[key], ensure_ascii=False, indent=1), language="json")
        row = next((r for r in shown_map if r["node_id"] == key), None)
        if row:
            st.markdown("Dòng trong `id_map.jsonl`")
            st.code(json.dumps(row, ensure_ascii=False, indent=1), language="json")


def _write(paths, outputs, device):
    st.subheader("Xem trước rồi ghi ra out/")
    if st.session_state.pop(JUST_WRITTEN, False):
        st.success("Đã ghi vào out/.")
    name = st.radio("Dùng output nào", list(outputs), format_func=common.model_title, horizontal=True,
                    key="publish_model")
    planned = (outputs[name], common.rows(build.model_directory(paths.out, name) / "id_map.jsonl"))
    options = []
    if name == build.COMBINED:
        seen = [node["attributes"].get("found_by", []) for node in planned[0] if node["node_type"] == build.PERSON]
        st.caption(f"Cả hai model thấy {sum(len(s) > 1 for s in seen)} node người, chỉ NlpHUST "
                   f"{sum(s == ['nlphust'] for s in seen)}, chỉ GLiNER {sum(s == ['gliner'] for s in seen)}.")
        roles = sum(combine.is_gliner_role(n["name"], n["aliases"], n["attributes"].get("found_by", []))
                    for n in planned[0] if n["node_type"] == build.PERSON)
        if st.checkbox(f"Bỏ cụm vai trò chung mà chỉ GLiNER thấy (khoảng {roles} node)", key="drop_roles"):
            planned, dropped = common.combined_without_roles(paths)
            options = ["--drop-gliner-roles"]
            st.caption(f"Đã bỏ {dropped} cụm trong bản xem trước.")
    _preview(paths, name, planned)
    written = _written(paths)
    st.markdown("**Loại node ghi vào out/** (để gom theo từng loại ở trang “Gom node”)")
    existing = _existing_kinds(paths)
    types = common.kind_choice(name, "write_kind", "Node của loại tick thêm được dựng khi ghi, từ kết quả NlpHUST đã "
                                                    "chạy.", ticked=tuple(existing) or (kinds.PERSON,))
    present = [kind for kind in existing if kind not in types]
    if present:
        st.warning("out/ đang có node " + ", ".join(kinds.KINDS[kind].local_entity for kind in present) +
                   ": ghi với lựa chọn này sẽ bỏ chúng khỏi nodes.jsonl, và kết quả gom của các loại đó không còn khớp.")
    if types and st.button("Ghi nodes.jsonl và id_map.jsonl", type="primary", key="build"):
        if not common.run_command(["build", *paths.build_options(), "--model", name, "--device", device,
                                   "--types", *types, *options, *common.ontology_options(paths)], "Đang ghi…"):
            st.session_state[JUST_WRITTEN] = True
            st.rerun()                      # để phần xem trước đọc lại file vừa ghi
    if written is None:
        return
    more = [f"{written['nodes_by_type'][kind]} node {kinds.KINDS[kind].local_entity}" for kind in kinds.ORDER
            if kind != kinds.PERSON and written.get("nodes_by_type", {}).get(kind)]
    st.caption(f"out/ hiện có {', '.join([f'{written['person_nodes']} node người', *more])} và "
               f"{written['other_nodes']} node khác, theo {common.model_title(written['model'])}.")
    if st.button("Chạy contract.check trên out/", key="check"):
        with st.spinner("Đang kiểm…"):
            errors = check_directory(paths.out, paths.ontology, paths.data, paths.record_flags).errors
        if errors:
            st.error(f"contract.check: {len(errors)} lỗi")
            st.code("\n".join(errors[:ERRORS_SHOWN]))
        else:
            st.success("contract.check: đạt (0 lỗi)")


def render(paths):
    st.title(common.COMPARE)
    st.caption(f"Chạy từng model trên toàn bộ {paths.data}. Có ba output riêng: NlpHUST, GLiNER và bản kết hợp.")
    device = common.device_choice("full_device")
    first, second = st.columns(2)
    if first.button("Chạy cả hai model trên toàn bộ data", type="primary", key="run_all"):
        _run_both(paths, device)
    if second.button(f"Chỉ chạy {explore.SHORT[models.DEFAULT]} trên toàn bộ data", key="run_default",
                     help="Đủ để tách người, tổ chức, địa điểm; GLiNER chỉ cần khi muốn so hai model."):
        _run_default(paths, device)
    if not paths.data.is_file():
        st.error(f"Không thấy {paths.data}.")
        return
    outputs = common.model_outputs(paths)
    if not outputs:
        st.info("Chưa có output nào trên toàn bộ data: bấm nút phía trên. Lần đầu mất khoảng 15 phút trên GPU.")
        return
    st.subheader("Mỗi model tách được gì, tốn gì")
    st.dataframe(explore.model_table(paths.out, outputs), hide_index=True)
    if set(models.MODELS) <= set(outputs):
        _differences(paths, outputs)
    else:
        st.info("Cần output của cả hai model để so.")
    _scores(paths, outputs)
    _write(paths, outputs, device)
