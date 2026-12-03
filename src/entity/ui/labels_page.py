"""Rút mẫu, gán nhãn, chấm. Nhãn do người ghi: màn gán nhãn không hiện câu trả lời của máy, không điền sẵn."""
import hashlib
import json
from collections import Counter

import streamlit as st

from src.entity import certify, dedup, files, signals
from src.entity.ui import common

DRAW, LABEL, SCORE = "Rút mẫu", "Gán nhãn", "Chấm"
BY_TYPE, BY_RULE = "Tầng loại node", "Luật gộp"
SAME, DIFFERENT = "Cùng một đối tượng", "Khác đối tượng"


def _draw(paths):
    path = paths.out / "entity" / "strata.json"
    if not path.is_file():
        st.info(f"Chưa có out/: chạy build ở trang '{common.FULL}' trước.")
        return
    summary = json.loads(path.read_text(encoding="utf-8"))
    stratum, merge = None, None
    if st.radio("Rút mẫu cho", (BY_TYPE, BY_RULE), horizontal=True, key="kind") == BY_TYPE:
        st.dataframe([{"tầng": key, "số bản ghi": value["records"], "đã chứng nhận": value["confirmed"]}
                      for key, value in summary["strata"].items()], hide_index=True)
        stratum = st.selectbox("Tầng (loại/mức)", list(summary["strata"]), key="stratum")
    else:
        rows = common.output_rows(paths.out / "entity" / "merge_candidates.jsonl")
        counts = Counter(row["rule"] for row in rows if not row["blocked"])
        st.dataframe([{"luật": rule, "cặp không bị chặn": counts[rule]} for rule in dedup.RULES], hide_index=True)
        merge = st.selectbox("Luật", list(dedup.RULES), key="rule")
    first, second = st.columns(2)
    size = first.number_input("Cỡ mẫu", 1, 5000, certify.DEFAULT_SIZE, key="sample_size")
    seed = second.number_input("Seed", 0, 1_000_000, 1, key="sample_seed")
    dev = st.checkbox("Mẫu để sửa luật (dev), không dùng chứng nhận", key="dev")
    if st.button("Rút mẫu", type="primary", key="draw"):
        _, sheet, drawn = certify.sample(paths.args(stratum=stratum, merge=merge, size=int(size), seed=int(seed),
                                                    dev=dev))
        st.success(f"Đã rút {drawn} mục. Gán ở bước '{LABEL}', hoặc điền phiếu {sheet} rồi chạy import-labels.")


def _show(record):
    attrs = record.get("attrs") or {}
    st.text(record.get("canonical_name") or "")
    st.caption(f"record_id: {record['id']}")
    st.text(f"path: {attrs.get('path') or '—'}")
    st.text(signals.description(record) or "(không có mô tả)")
    with st.expander("Bản ghi gốc"):
        st.json(record)


def _sample_title(name, manifest):
    """Không nêu tầng hay luật, để người gán không bị dẫn theo câu trả lời của máy."""
    code = hashlib.sha256(name.encode()).hexdigest()[:6]
    unit = "cặp" if "pairs" in manifest else "bản ghi"
    count = len(manifest.get("pairs") or manifest.get("record_ids"))
    return f"Mẫu {code} · {count} {unit}" + (" · dev" if manifest["dev"] else "")


def _label(paths):
    samples = {path.stem: manifest for path, manifest in certify.manifests(paths.eval)}
    if not samples:
        st.info(f"Chưa có mẫu nào. Rút mẫu ở bước '{DRAW}'.")
        return
    name = st.selectbox("Mẫu", list(samples), key="sample", format_func=lambda n: _sample_title(n, samples[n]))
    manifest = samples[name]
    pairs = "pairs" in manifest
    if pairs:
        target = certify.pair_labels_path(paths.eval, manifest["dev"])
        keys = [tuple(sorted(pair)) for pair in manifest["pairs"]]
        labelled = {(row["record_id_a"], row["record_id_b"]): row for row in files.read_rows(target)}
    else:
        target = certify.labels_path(paths.eval, manifest["dev"])
        keys = manifest["record_ids"]
        labelled = {row["record_id"]: row for row in files.read_rows(target)}
    done = sum(key in labelled for key in keys)
    st.progress(done / len(keys), text=f"đã gán {done}/{len(keys)}")
    labeler = st.text_input("Người gán", key="labeler").strip()
    if st.toggle("Chọn mục theo số (xem lại, sửa nhãn)", key="revisit"):
        index = int(st.number_input("Mục số", 1, len(keys), 1, key=f"position-{name}")) - 1
    else:
        index = next((i for i, key in enumerate(keys) if key not in labelled), None)
        if index is None:
            st.success(f"Đã gán đủ mẫu này. Sang bước '{SCORE}'.")
            return
    key = keys[index]
    records = common.records_by_id(paths.data)
    st.subheader(f"Mục {index + 1}/{len(keys)}")
    if pairs:
        for column, record_id in zip(st.columns(2), key):
            with column:
                _show(records[record_id])
    else:
        _show(records[key])
    old = labelled.get(key)
    if old:
        said = (SAME if old["same"] else DIFFERENT) if pairs else old["expected_node_type"]
        st.info(f"Mục này đã gán '{said}' bởi {old['labeler']}. Lưu lại sẽ thay nhãn cũ.")
    others = ""
    with st.form(f"form-{name}-{index}"):
        if pairs:
            answer = st.radio("Hai bản ghi này", (SAME, DIFFERENT), index=None, key=f"same-{name}-{index}")
        else:
            answer = st.selectbox("Loại đúng của bản ghi", certify.declared_types(paths.ontology), index=None,
                                  placeholder="chọn loại", key=f"type-{name}-{index}")
            others = st.text_input("Cùng đối tượng với record_id (ngăn bằng |; để trống nếu không biết)",
                                   key=f"others-{name}-{index}")
        saved = st.form_submit_button("Lưu nhãn", type="primary")
    if not saved:
        return
    if not labeler:
        st.error("Thiếu tên người gán.")
    elif answer is None:
        st.error("Chưa chọn câu trả lời.")
    else:
        if pairs:
            certify.save_pair_label({"record_id_a": key[0], "record_id_b": key[1], "same": answer == SAME,
                                     "labeler": labeler}, target)
        else:
            same = [x.strip() for x in others.split("|") if x.strip()]
            certify.save_label({"record_id": key, "expected_node_type": answer, "same_entity_as": same,
                                "labeler": labeler}, target)
        st.rerun()


def _score(paths):
    if st.button("Chấm các mẫu đủ nhãn", type="primary", key="score"):
        for note in certify.score(paths.args()):
            st.markdown(f"- {note}")
        st.info("Chạy lại build để cập nhật trạng thái node.")
    certified = certify.load_certified(paths.certified)
    if certified:
        st.dataframe(list(certified.values()), hide_index=True)
    else:
        st.caption("Chưa tầng hay luật nào có kết quả chấm.")


def render(paths):
    st.title(common.LABELS)
    st.caption("Nhãn do người ghi. Mẫu chứng nhận ghi vào eval/entity/, kết quả chấm vào certified.yaml.")
    views = {DRAW: _draw, LABEL: _label, SCORE: _score}
    step = st.radio("Bước", list(views), horizontal=True, key="step")
    try:
        views[step](paths)
    except (certify.CertifyError, OSError, ValueError, KeyError) as error:
        st.error(str(error))
