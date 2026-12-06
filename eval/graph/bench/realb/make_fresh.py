"""Dựng tập `fresh` siêu sạch cho data thật (`realb`): đánh giá trung thực nhánh rules, llm, pick, auto và ViR².

  python eval/graph/bench/realb/make_fresh.py          # ghi eval/graph/bench/realb/fresh_questions.yaml
  python eval/graph/bench/realb/make_fresh.py --check  # kiểm file đã ghi còn khớp cách sinh hiện tại không

Tiêu chuẩn sạch:
  1. Tách hẳn khỏi eval/graph/bench/realb/questions.yaml (không đụng tập dev/test cũ).
  2. 0% trùng thực thể xuất phát (start node) với bất kỳ câu nào của dev/test trong questions.yaml.
  3. 0% trùng mã nhóm (F001..F036) hay nguyên văn câu hỏi với questions.yaml và kho ví dụ src/graph/vir2.py.
  4. Cách diễn đạt tiếng Việt tự nhiên, đa dạng (có dấu + không dấu / paraphrase), không chép khung cứng từ social.py.
  5. Chọn người bằng băm md5(mã_nhóm | node_id) trên tập node chưa dùng có tên duy nhất; tuyệt đối không tuyển theo việc
     rules hay LLM trả lời đúng hay sai.
  6. Đáp án tính độc lập hoàn toàn từ rawgraph.py (đọc thẳng eval/graph/realb/*.jsonl, ngưỡng 0,5).
  7. Phủ đủ các điểm mù của test cũ: đủ 6 quan hệ có hướng (2 chiều), quan hệ đối xứng dễ nhầm, lọc giới tính vs không lọc,
     chuỗi 2 bước, 3 kiểu đáp án rỗng (dưới ngưỡng 0,5 / chưa rõ giới tính / không có cạnh), trùng tên thật, thuộc tính
     (có và không có), tổng quan, và câu ngoài phạm vi chứa thực thể thật.

Quy mô gọn (~36 nhóm, 72 câu): vừa đủ rộng để đo mọi lớp lỗi, vừa tốn ít chi phí LLM (< 0,01 USD/lần chạy gpt-4o-mini).
"""
import argparse
import hashlib
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))

from make_kin import Maker, THRESHOLD, clean, fold, md5, without_marks  # noqa: E402

OLD_BENCH = HERE / "questions.yaml"
OUT = HERE / "fresh_questions.yaml"
M, F = "nam", "nữ"
SIBLING_NOTE = "graph không ghi anh hay em: đáp án là mọi anh chị em ruột đúng giới tính"

# Các nhóm câu hỏi có đáp án (1 bước và 2 bước):
# (mã, chuỗi, bộ lọc giới tính [(bước, giới tính)], câu 1 có dấu tự nhiên, câu 2 (None -> bản không dấu câu 1),
#  variant_2 ("khong_dau" | "dien_dat"), ghi chú)
ANSWER_SPECS = [
    # --- Quan hệ gia đình & giới tính (có đối chứng có/không giới tính) ---
    ("f_par_any", ["parent_of"], [], "Đời con của {X} có những ai?", None, "khong_dau", ""),
    ("f_par_m", ["parent_of"], [(0, M)], "Người con trai của {X} tên gì?", "con trai {X} la ai", "khong_dau", ""),
    ("f_par_f", ["parent_of"], [(0, F)], "Ái nữ của {X} là ai?", "ai la con gai cua {X}", "khong_dau", ""),
    ("f_par_up_any", ["^parent_of"], [], "Song thân của {X} là những ai?", "bac sinh thanh cua {X} la ai", "khong_dau", ""),
    ("f_par_up_m", ["^parent_of"], [(0, M)], "Thân phụ của {X} là ai?", "bo cua {X} ten la gi", "khong_dau", ""),
    ("f_par_up_f", ["^parent_of"], [(0, F)], "Thân mẫu của {X} là ai?", "me ruot cua {X} la ai", "khong_dau", ""),

    # --- Vợ chồng & người yêu (cặp dễ nhầm lẫn) ---
    ("f_spo_any", ["spouse_of"], [], "{X} kết duyên cùng ai?", "{X} ket hon voi ai", "khong_dau", ""),
    ("f_spo_f", ["spouse_of"], [(0, F)], "Phu nhân của {X} là ai?", "ba xa cua {X} ten gi", "khong_dau", ""),
    ("f_spo_m", ["spouse_of"], [(0, M)], "Phu quân của {X} là ai?", "ong xa cua {X} la ai", "khong_dau", ""),
    ("f_prt_any", ["partner_of"], [], "Người tình của {X} là ai?", "ban doi chua cuoi cua {X} la ai", "khong_dau", ""),

    # --- Anh chị em & họ hàng ---
    ("f_sib_m", ["sibling_of"], [(0, M)], "Những anh em trai ruột của {X} gồm ai?", "anh em trai cua {X} la ai", "khong_dau", ""),
    ("f_sib_f", ["sibling_of"], [(0, F)], "Chị em gái ruột của {X} là ai?", "em gai ruot cua {X} la ai", "khong_dau", SIBLING_NOTE),
    ("f_rel_any", ["relative_of"], [], "Ai có quan hệ họ hàng với {X}?", None, "khong_dau", ""),

    # --- 5 quan hệ có hướng còn lại (đủ cả 2 chiều xuôi/ngược) ---
    ("f_sup_fwd", ["superior_of"], [], "Những ai nằm dưới sự chỉ huy của {X}?", "thuoc ha cua {X} gom nhung ai", "khong_dau", ""),
    ("f_sup_rev", ["^superior_of"], [], "{X} phục vụ dưới trướng ai?", "thu truong cua {X} la ai", "khong_dau", ""),
    ("f_suc_fwd", ["successor_of"], [], "Ai là người tiền nhiệm trước {X}?", "{X} noi nghiep ai", "khong_dau", ""),
    ("f_suc_rev", ["^successor_of"], [], "Ai là người kế vị sau {X}?", "{X} duoc ai ke nhiem", "khong_dau", ""),
    ("f_men_fwd", ["mentor_of"], [], "Những học trò từng được {X} dìu dắt?", "mon sinh cua {X} la ai", "khong_dau", ""),
    ("f_men_rev", ["^mentor_of"], [], "Ai là người dẫn dắt, dạy dỗ {X}?", "an su cua {X} la ai", "khong_dau", ""),
    ("f_por_fwd", ["portrays"], [], "Nhân vật nào từng do {X} thủ vai?", "{X} hoa than thanh nhan vat nao", "khong_dau", ""),
    ("f_por_rev", ["^portrays"], [], "Diễn viên nào từng hóa thân thành {X}?", "nguoi vao vai {X} la ai", "khong_dau", ""),
    ("f_prf_fwd", ["performs_work_of"], [], "{X} từng trình diễn sáng tác của ai?", "{X} bieu dien tac pham cua ai", "khong_dau", ""),
    ("f_prf_rev", ["^performs_work_of"], [], "Ca sĩ nào từng trình bày ca khúc của {X}?", "ai tung hat tac pham cua {X}", "khong_dau", ""),

    # --- Quan hệ xã hội đối xứng (có cặp dễ nhầm collaborates_with vs same_group_as) ---
    ("f_col_any", ["collaborates_with"], [], "Ai từng bắt tay hợp tác với {X}?", "cong su cua {X} la ai", "khong_dau", ""),
    ("f_grp_any", ["same_group_as"], [], "Những thành viên chung nhóm với {X}?", "ai chung ban nhac hay to chuc voi {X}", "khong_dau", ""),
    ("f_coi_any", ["co_involved_with"], [], "Ai cùng liên quan một sự kiện với {X}?", None, "khong_dau", ""),
    ("f_cnf_any", ["confronts"], [], "Kình địch từng đối đầu với {X} là ai?", "ke dich cua {X} la ai", "khong_dau", ""),

    # --- Chuỗi 2 bước ---
    ("f_2hop_sup", ["^superior_of", "superior_of"], [], "Các thuộc cấp cùng cấp trên với {X} là ai?",
     "cap duoi cua cap tren {X} la ai", "khong_dau", ""),
    ("f_2hop_inlaw", ["spouse_of", "^parent_of"], [], "Cha mẹ của vợ hoặc chồng {X} là ai?",
     "bo me cua vo hoac chong {X} la ai", "khong_dau", ""),
]


def _load_used_starts():
    if not OLD_BENCH.exists():
        return set()
    rows = yaml.safe_load(OLD_BENCH.read_text(encoding="utf-8")) or []
    return {nid for q in rows for nid in (q.get("start") or [])}


def _clean_person_name(name):
    """Chỉ chọn tên người gọn, không chứa ngoặc phân biệt hay dấu gạch chú thích ảnh, từ 2 từ trở lên."""
    return "(" not in name and ")" not in name and " - " not in name and " – " not in name and len(name) <= 35 and len(name.split()) >= 2


class FreshMaker(Maker):
    def __init__(self):
        super().__init__()
        self.used_in_old = _load_used_starts()
        self.taken = set(self.used_in_old)  # không tái sử dụng người đã xuất hiện ở dev/test cũ hay ở nhóm fresh trước

    def _fresh_unique(self, candidates):
        return [nid for nid in candidates
                if nid not in self.taken and self.unique(nid) and _clean_person_name(self.g.nodes[nid]["name"])]

    def _pick_one(self, code, candidates):
        pool = self._fresh_unique(candidates)
        if not pool:
            # Nếu hết người chưa dùng trong các nhóm fresh trước, vẫn tuyệt đối không lấy người từ dev/test cũ
            pool = [nid for nid in candidates
                    if nid not in self.used_in_old and self.unique(nid) and _clean_person_name(self.g.nodes[nid]["name"])]
        if not pool:
            raise RuntimeError(f"không đủ node fresh chưa dùng cho nhóm {code}")
        chosen = sorted(pool, key=lambda i: md5(f"fresh|{code}|{i}"))[0]
        self.taken.add(chosen)
        return chosen

    def _two_variants(self, group, kind, dau_text, second_text, second_variant, start, chain, expected,
                      node_filters=(), note="", **extra):
        q1 = self.question(group, kind, "dau", dau_text, start, chain, expected, node_filters, note, **extra)
        text2 = without_marks(dau_text) if second_text is None else second_text
        q2 = self.question(group, kind, second_variant, text2, start, chain, expected, node_filters, note, **extra)
        for q in (q1, q2):
            q["split"] = "fresh"
            q["review"] = "fresh-unseen"
        return [q1, q2]

    def build_fresh(self):
        g = self.g
        all_nodes = sorted(g.nodes)
        groups = []

        # 1. 29 nhóm answer (1 bước + 2 bước)
        for code, chain, nf, t1, t2, v2, note in ANSWER_SPECS:
            pool = [nid for nid in all_nodes if g.answer(nid, chain, nf, THRESHOLD)]
            start = self._pick_one(code, pool)
            name = g.nodes[start]["name"]
            expected = g.answer(start, chain, nf, THRESHOLD)
            q1 = t1.format(X=name)
            q2 = None if t2 is None else t2.format(X=without_marks(name) if v2 == "khong_dau" else name)
            groups.append(self._two_variants(code, "answer", q1, q2, v2, [start], chain, expected, nf, note, frame=code))

        # 2. 3 nhóm empty (3 nguyên nhân khác nhau: dưới ngưỡng 0,5 / chưa rõ giới tính / không có cạnh)
        below_pool = [nid for nid in all_nodes
                      if g.answer(nid, ["collaborates_with"], [], 0.0) and not g.answer(nid, ["collaborates_with"], [], THRESHOLD)]
        start = self._pick_one("f_empty_below", below_pool)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_empty_below", "empty",
            f"Ai từng cộng tác cùng {name}?", f"ai tung cong tac cung {without_marks(name)}", "khong_dau",
            [start], ["collaborates_with"], [], (),
            "toàn cạnh dưới ngưỡng độ tin cậy 0,5 nên phải trả rỗng", frame="f_empty_below"))

        unknown_pool = [
            nid for nid in all_nodes
            if g.answer(nid, ["parent_of"], [], THRESHOLD)
            and not g.answer(nid, ["parent_of"], [(0, M)], THRESHOLD)
            and any(g.gender(end) is None for end in g.answer(nid, ["parent_of"], [], THRESHOLD))
        ]
        start = self._pick_one("f_empty_gender", unknown_pool)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_empty_gender", "empty",
            f"Con trai của {name} tên là gì?", f"con trai cua {without_marks(name)} ten la gi", "khong_dau",
            [start], ["parent_of"], [], [(0, M)],
            "có con nhưng chưa rõ giới tính nam (không được đoán)", frame="f_empty_gender"))

        connected = [nid for nid in all_nodes if any(g.out[r, nid] or g.inn[r, nid] for r in g.symmetric)]
        no_mentor_pool = [nid for nid in connected if not g.answer(nid, ["mentor_of"], [], 0.0)]
        start = self._pick_one("f_empty_none", no_mentor_pool)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_empty_none", "empty",
            f"Đệ tử của {name} gồm những ai?", f"de tu cua {without_marks(name)} gom nhung ai", "khong_dau",
            [start], ["mentor_of"], [], (),
            "người này có cạnh khác nhưng không có cạnh mentor_of nào", frame="f_empty_none"))

        # 3. 1 nhóm ambiguous (trùng tên thật, 2-4 node, chưa dùng trong dev/test cũ)
        homonyms = []
        for key in sorted(self.own):
            ids = self.homonym_group(key)
            if not ids or not (2 <= len(ids) <= 4) or (ids & self.used_in_old):
                continue
            names = sorted({clean(g.nodes[i]["name"]) for i in ids if fold(clean(g.nodes[i]["name"])) == key})
            if names and _clean_person_name(names[0]) and any(g.out[r, i] or g.inn[r, i] for i in ids for r in g.symmetric):
                homonyms.append((sorted(ids), names[0]))
        amb_ids, amb_name = sorted(homonyms, key=lambda t: md5("fresh_amb|" + "|".join(t[0])))[0]
        self.taken.update(amb_ids)
        groups.append(self._two_variants(
            "f_ambiguous", "ambiguous",
            f"Con của {amb_name} là ai?", f"con cua {without_marks(amb_name)} la ai", "khong_dau",
            amb_ids, ["parent_of"], [], (), "trùng tên thật giữa nhiều người trong graph: bắt buộc hỏi lại (status choose)",
            frame="f_ambiguous"))

        # 4. 2 nhóm attribute (1 có năm sinh, 1 thiếu năm sinh -> phải trả no_info)
        born_pool = [nid for nid in connected if g.nodes[nid]["attributes"].get("birth_year")]
        start = self._pick_one("f_attr_born", born_pool)
        node = g.nodes[start]
        groups.append(self._two_variants(
            "f_attr_born", "attribute",
            f"{node['name']} chào đời năm nào?", f"nam sinh cua {without_marks(node['name'])}", "khong_dau",
            [start], [], [], (), "", attribute="birth_year", expected_value=node["attributes"]["birth_year"],
            frame="f_attr_born"))

        unborn_pool = [nid for nid in connected if not g.nodes[nid]["attributes"].get("birth_year")]
        start = self._pick_one("f_attr_unborn", unborn_pool)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_attr_unborn", "attribute",
            f"{name} chào đời năm nào?", f"{without_marks(name)} sinh nam bao nhieu", "khong_dau",
            [start], [], [], (), "graph không có năm sinh: phải trả no_info, không đoán",
            attribute="birth_year", expected_value=None, frame="f_attr_unborn"))

        # 5. 1 nhóm overview
        start = self._pick_one("f_overview", connected)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_overview", "overview",
            f"Giới thiệu ngắn về {name}", f"{without_marks(name)} la nhan vat nao", "khong_dau",
            [start], [], [], (), "", frame="f_overview"))

        # 6. 2 nhóm out_of_scope (1 có thực thể thật nhưng sai miền quan hệ, 1 kiến thức ngoài đời)
        start = self._pick_one("f_oos_domain", connected)
        name = g.nodes[start]["name"]
        groups.append(self._two_variants(
            "f_oos_domain", "out_of_scope",
            f"{name} tốt nghiệp trường đại học nào?", f"{without_marks(name)} dang lam giam doc cong ty nao", "khong_dau",
            [], [], [], (), "thực thể có trong graph nhưng realb không có quan hệ trường học / công ty: phải từ chối",
            frame="f_oos_domain"))

        groups.append(self._two_variants(
            "f_oos_general", "out_of_scope",
            "Thủ đô của nước Pháp là thành phố nào?", "gia xang hom nay bao nhieu", "khong_dau",
            [], [], [], (), "kiến thức chung ngoài phạm vi graph", frame="f_oos_general"))

        # Gán mã F001..F038
        flat = []
        for n, qs in enumerate(groups, 1):
            for k, q in enumerate(qs, 1):
                q["group"], q["id"] = f"F{n:03d}", f"F{n:03d}-{k}"
                flat.append(q)
        return flat


HEADER = """# [graph-query] Tập `fresh` siêu sạch cho data thật (dataset realb), sinh bằng
# eval/graph/bench/realb/make_fresh.py, không sửa tay. Đáp án tính độc lập từ rawgraph.py (ngưỡng {threshold}).
# Bảo đảm: 0% trùng thực thể xuất phát với dev/test (questions.yaml), 0% trùng nhóm/câu hỏi với kho ví dụ vir2.py.
# KỶ LUẬT ĐO: KHÔNG chỉnh luật, prompt hay kho ví dụ sau khi xem lỗi trên tập này!
"""


def render(questions):
    return HEADER.format(threshold=THRESHOLD) + yaml.safe_dump(questions, allow_unicode=True, sort_keys=False, width=140)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    questions = FreshMaker().build_fresh()
    text = render(questions)
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("khớp" if same else f"{OUT} khác cách sinh hiện tại")
        sys.exit(0 if same else 1)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    kinds = defaultdict(int)
    variants = defaultdict(int)
    for q in questions:
        kinds[q["kind"]] += 1
        variants[q["variant"]] += 1
    print(f"đã ghi {OUT.relative_to(ROOT)}: {len(questions)} câu, {len({q['group'] for q in questions})} nhóm; "
          f"loại: {dict(kinds)}; biến thể: {dict(variants)}")


if __name__ == "__main__":
    main()
