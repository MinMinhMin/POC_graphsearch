"""Sinh bộ biến thể có kiểm soát nghĩa từ tập dev (contract.yaml và dev_free.yaml), không dùng LLM.

Chỉ giữ những biến thể chắc chắn giữ nguyên nghĩa (riêng nhóm trạng từ thời gian đã/từng/đang/hiện được gắn nhãn
`temporal_assumption: true`: với dữ liệu hiện tại cạnh hầu như không ghi ngày nên đáp án giữ nguyên).

Chạy:
  PYTHONUTF8=1 .venv/bin/python eval/graph/bench/make_variants.py \
      --inputs out/clean/bench/contract.yaml out/clean/bench/dev_free.yaml \
      --out out/clean/bench/variants.yaml
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.graph import nlbench, resolve, vn_nlp  # noqa: E402

# Động từ nhận trạng từ quá khứ/trải nghiệm ("đã", "từng") mà vẫn giữ nghĩa tự nhiên.
_PAST_VERBS = (
    "bắt tay hợp tác",
    "hoạt động dưới quyền",
    "tham gia với tư cách",
    "lên nắm vị trí",
    "đứng tên sở hữu",
    "cùng tham gia",
    "làm đồng nghiệp",
    "làm việc",
    "làm chung",
    "công tác",
    "đầu quân",
    "chỉ huy",
    "truyền nghề",
    "hóa thân",
    "trình bày",
    "thể hiện",
    "đóng vai",
    "thủ vai",
    "hợp tác",
    "cộng tác",
    "phối hợp",
    "đối đầu",
    "kế nhiệm",
    "gia nhập",
    "định cư",
    "sinh hoạt",
    "kết hôn",
    "dạy",
    "hát",
)

# Động từ kéo dài (durative) nhận tự nhiên thêm "đang" hoặc "hiện".
_DURATIVE_VERBS = (
    "hoạt động dưới quyền",
    "đứng tên sở hữu",
    "làm đồng nghiệp",
    "làm việc",
    "làm chung",
    "công tác",
    "đầu quân",
    "chỉ huy",
    "hợp tác",
    "cộng tác",
    "định cư",
    "sinh hoạt",
    "dạy",
)

_PAST_VERB_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(v) for v in _PAST_VERBS) + r")(?!\w)",
    re.UNICODE,
)
_DURATIVE_VERB_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(v) for v in _DURATIVE_VERBS) + r")(?!\w)",
    re.UNICODE,
)
# Trạng từ thời gian đứng ngay trước động từ / bị động ("từng được X dìu dắt").
_EXISTING_TEMPORAL_RE = re.compile(
    r"(?<!\w)(đã từng|hiện đang|hiện giờ|đã|từng|đang|hiện)(?=\s+(?:được\b|bị\b|"
    + "|".join(re.escape(v) for v in _PAST_VERBS)
    + r"))",
    re.UNICODE,
)
_PRECEDED_BY_TEMPORAL_RE = re.compile(
    r"(?:đã|từng|đang|hiện|chưa|không|còn|sẽ|vẫn)\s+$",
    re.UNICODE,
)
_PRECEDED_BY_NOMINAL_RE = re.compile(
    r"(?:chỗ|cơ quan|nơi|việc|quá trình|sự)\s+$",
    re.UNICODE,
)
_SENTENCE_TEMPORAL_RE = re.compile(r"(?<!\w)(?:hiện giờ|hiện nay|hiện tại)(?!\w)", re.IGNORECASE | re.UNICODE)


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def _entity_spans(question: str, start_names: list[str]) -> list[tuple[int, int]]:
    """Tìm mọi vị trí khớp nguyên chữ (không phân biệt hoa thường) của start_names trong câu."""
    q_low = _nfc(question).lower()
    spans: list[tuple[int, int]] = []
    for name in sorted((n for n in (start_names or []) if n), key=len, reverse=True):
        needle = _nfc(name).lower().strip()
        if not needle:
            continue
        for m in re.finditer(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", q_low):
            if not any(m.start() < b and m.end() > a for a, b in spans):
                spans.append((m.start(), m.end()))
    return sorted(spans)


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < b and end > a for a, b in spans)


def _preserve_case(old: str, new: str) -> str:
    if old and old[0].isupper():
        return new[0].upper() + new[1:]
    return new


def _strip_all_diacritics(question: str) -> str | None:
    q = _nfc(question)
    if not vn_nlp.has_diacritics(q):
        return None
    out = resolve.fold(q)
    return out if out != q else None


def _strip_non_entity_diacritics(question: str, spans: list[tuple[int, int]]) -> str | None:
    if not spans:
        return None
    q = _nfc(question)
    parts: list[str] = []
    pos = 0
    for start, end in spans:
        parts.append(resolve.fold(q[pos:start]))
        parts.append(q[start:end])
        pos = end
    parts.append(resolve.fold(q[pos:]))
    out = "".join(parts)
    if out == q:
        return None
    # Chỉ nhận khi phần ngoài tên thật sự có dấu để bỏ (out != q đã đảm bảo điều này).
    return out


def _temporal_variants(q: dict, spans: list[tuple[int, int]]) -> list[tuple[str, str]]:
    """Sinh biến thể thêm hoặc đổi trạng từ thời gian (đã / từng / đang / hiện) cho câu có vị ngữ động từ."""
    if q.get("kind") in ("out_of_scope", "attribute", "overview"):
        return []
    question = _nfc(q["question"])
    if not vn_nlp.has_diacritics(question):
        return []
    out: list[tuple[str, str]] = []

    # 1. Nếu câu đã có trạng từ thời gian trước động từ -> đổi sang trạng từ khác tương thích.
    m_exist = None
    for m in _EXISTING_TEMPORAL_RE.finditer(question):
        if not _overlaps(m.start(), m.end(), spans):
            m_exist = m
            break
    if m_exist is not None:
        cur = m_exist.group(1).lower()
        rest = question[m_exist.end():].lstrip()
        is_durative = bool(_DURATIVE_VERB_RE.match(rest))
        targets = ("đã", "từng", "đang", "hiện") if is_durative else ("đã", "từng")
        for adv in targets:
            if adv == cur:
                continue
            rep = _preserve_case(m_exist.group(1), adv)
            cand = question[:m_exist.start()] + rep + question[m_exist.end():]
            tag = {"đã": "da", "từng": "tung", "đang": "dang", "hiện": "hien"}[adv]
            if cand != question:
                out.append((f"temporal_swap_{tag}", cand))
        return out

    # 2. Nếu câu chưa có trạng từ -> chèn trước động từ chính (ngoài span thực thể, không sau danh từ như "chỗ làm", "người kế nhiệm").
    if _SENTENCE_TEMPORAL_RE.search(question):
        return []
    m_verb = None
    for m in _PAST_VERB_RE.finditer(question):
        if _overlaps(m.start(), m.end(), spans):
            continue
        before = question[:m.start()].lower()
        if _PRECEDED_BY_TEMPORAL_RE.search(before) or _PRECEDED_BY_NOMINAL_RE.search(before):
            continue
        if m.group(1).lower() == "kế nhiệm" and re.match(r"\s+của(?!\w)", question[m.end():].lower()):
            continue
        m_verb = m
        break
    if m_verb is None:
        return []

    verb_text = m_verb.group(1).lower()
    is_durative = verb_text in _DURATIVE_VERBS
    targets = ("đã", "từng", "đang", "hiện") if is_durative else ("đã", "từng")
    for adv in targets:
        tag = {"đã": "da", "từng": "tung", "đang": "dang", "hiện": "hien"}[adv]
        if m_verb.start() == 0:
            cand = _preserve_case(m_verb.group(1), adv) + " " + m_verb.group(1)[0].lower() + m_verb.group(1)[1:] + question[m_verb.end():]
        else:
            cand = question[:m_verb.start()] + adv + " " + question[m_verb.start():]
        if cand != question:
            out.append((f"temporal_add_{tag}", cand))
    return out


def _prep_o_tai_variants(q: dict, spans: list[tuple[int, int]]) -> list[tuple[str, str]]:
    """Đổi 'ở' <-> 'tại' ngoài span thực thể; bỏ qua 'ở đâu' và 'hiện tại'."""
    question = _nfc(q["question"])
    if not vn_nlp.has_diacritics(question):
        return []
    out: list[tuple[str, str]] = []
    # ở -> tại (không áp cho "ở đâu")
    m_o = None
    for m in re.finditer(r"(?<!\w)(ở)(?!\w)", question, re.IGNORECASE | re.UNICODE):
        if _overlaps(m.start(), m.end(), spans):
            continue
        after = question[m.end():].lstrip().lower()
        if re.match(r"đâu(?!\w)", after):
            continue
        m_o = m
        break
    if m_o is not None:
        rep = _preserve_case(m_o.group(1), "tại")
        out.append(("prep_o_to_tai", question[:m_o.start()] + rep + question[m_o.end():]))

    # tại -> ở (không áp cho "hiện tại")
    m_tai = None
    for m in re.finditer(r"(?<!\w)(tại)(?!\w)", question, re.IGNORECASE | re.UNICODE):
        if _overlaps(m.start(), m.end(), spans):
            continue
        before = question[:m.start()].rstrip().lower()
        if re.search(r"(?<!\w)hiện$", before):
            continue
        m_tai = m
        break
    if m_tai is not None:
        rep = _preserve_case(m_tai.group(1), "ở")
        out.append(("prep_tai_to_o", question[:m_tai.start()] + rep + question[m_tai.end():]))
    return out


_WH_PATTERNS = (
    ("nhung_ai", re.compile(r"(?<!\w)(những\s+ai)(?!\w)", re.IGNORECASE | re.UNICODE)),
    ("nguoi_nao", re.compile(r"(?<!\w)(người\s+nào)(?!\w)", re.IGNORECASE | re.UNICODE)),
    ("ai", re.compile(r"(?<!\w)(ai)(?!\w)", re.IGNORECASE | re.UNICODE)),
)
_WH_TEXT = {"ai": "ai", "nhung_ai": "những ai", "nguoi_nao": "người nào"}


def _wh_variants(q: dict, spans: list[tuple[int, int]]) -> list[tuple[str, str]]:
    """Đổi 'ai' <-> 'những ai' <-> 'người nào' ngoài tên riêng; bỏ qua câu overview ('X là ai?')."""
    if q.get("kind") == "overview":
        return []
    question = _nfc(q["question"])
    if not vn_nlp.has_diacritics(question):
        return []
    found = None
    for kind, pat in _WH_PATTERNS:
        for m in pat.finditer(question):
            if _overlaps(m.start(), m.end(), spans):
                continue
            # Tránh "ai đó", "bất kỳ ai"
            after = question[m.end():].lstrip().lower()
            if kind == "ai" and re.match(r"đó(?!\w)", after):
                continue
            found = (kind, m)
            break
        if found is not None:
            break
    if found is None:
        return []
    cur_kind, m = found
    out: list[tuple[str, str]] = []
    for target_kind, target_text in _WH_TEXT.items():
        if target_kind == cur_kind:
            continue
        # Tránh sinh cụm trùng từ kiểu "những người nào" hoặc "gồm người nào" bị gãy ngữ pháp không?
        # Nếu trước "ai" đã có "những" thì pat "những ai" đã bắt trước rồi.
        rep = _preserve_case(m.group(1), target_text)
        cand = question[:m.start()] + rep + question[m.end():]
        if cand != question:
            out.append((f"wh_to_{target_kind}", cand))
    return out


def _case_first_char(question: str) -> str | None:
    q = _nfc(question)
    if not q or not q[0].isalpha():
        return None
    m_first = re.match(r"\w+", q, re.UNICODE)
    if m_first and len(m_first.group()) > 1 and m_first.group().isupper():
        return None  # bỏ qua từ viết tắt toàn chữ hoa ở đầu câu
    toggled = q[0].lower() if q[0].isupper() else q[0].upper()
    out = toggled + q[1:]
    return out if out != q else None


def _punct_qmark(question: str) -> tuple[str, str] | None:
    q = _nfc(question).strip()
    if not q:
        return None
    if q.endswith("?"):
        return ("punct_drop_qmark", q[:-1].rstrip())
    if not q.endswith((".", "!")):
        return ("punct_add_qmark", q + "?")
    return None


def make_variants_for_question(q: dict, source_dataset: str) -> list[dict]:
    question = _nfc(q["question"]).strip()
    spans = _entity_spans(question, q.get("start_names") or [])
    raw_items: list[tuple[str, str]] = []

    v_all = _strip_all_diacritics(question)
    if v_all:
        raw_items.append(("strip_all_diacritics", v_all))

    v_non_ent = _strip_non_entity_diacritics(question, spans)
    if v_non_ent:
        raw_items.append(("strip_non_entity_diacritics", v_non_ent))

    raw_items.extend(_temporal_variants(q, spans))
    raw_items.extend(_prep_o_tai_variants(q, spans))
    raw_items.extend(_wh_variants(q, spans))

    v_case = _case_first_char(question)
    if v_case:
        raw_items.append(("case_first_char", v_case))

    v_qmark = _punct_qmark(question)
    if v_qmark:
        raw_items.append(v_qmark)

    out: list[dict] = []
    for transform, new_question in raw_items:
        item = dict(q)
        item["id"] = f"V:{q['id']}:{transform}"
        item["source_id"] = q["id"]
        item["source_dataset"] = source_dataset
        item["source_question"] = question
        item["source_variant"] = q.get("variant")
        item["group"] = q["id"]
        item["variant"] = transform
        item["transform"] = transform
        item["question"] = new_question
        if transform.startswith("temporal_"):
            item["temporal_assumption"] = True
            item["temporal_note"] = "với data hiện tại đáp án giữ nguyên vì cạnh hầu như không ghi ngày"
        out.append(item)
    return out


def build_variants(input_paths: list[Path]) -> list[dict]:
    variants: list[dict] = []
    for path in input_paths:
        source_dataset = path.stem
        questions = nlbench.load_questions(path)
        for q in questions:
            variants.extend(make_variants_for_question(q, source_dataset))
    return variants


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sinh bộ biến thể từ tập dev (không LLM).")
    parser.add_argument(
        "--inputs",
        nargs="+",
        default=["out/clean/bench/contract.yaml", "out/clean/bench/dev_free.yaml"],
        help="Các file YAML câu hỏi dev đầu vào.",
    )
    parser.add_argument(
        "--out",
        default="out/clean/bench/variants.yaml",
        help="File YAML đầu ra (nằm trong out/).",
    )
    args = parser.parse_args(argv)
    input_paths = [Path(p) for p in args.inputs]
    variants = build_variants(input_paths)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.safe_dump(variants, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    counts = Counter(v["transform"] for v in variants)
    print(f"Đã ghi {len(variants)} biến thể vào {out_path}")
    for k, n in sorted(counts.items()):
        print(f"  {k:28s}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
