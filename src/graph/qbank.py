"""Ngân hàng câu ví dụ: hiểu câu hỏi bằng truy hồi (kNN) trên các câu đã che tên, không thêm luật, không train, không gọi LLM.

Ý tưởng (semantic parsing tăng cường truy hồi, vd CASPER - Pasupat và cộng sự 2021; bộ nhớ đệm truy vấn của sản phẩm tìm kiếm):
câu hỏi mới được hiểu theo những câu ĐÃ BIẾT giống nó nhất. Mỗi mục trong ngân hàng là (câu hỏi đã che tên thành [ENTITY],
chuỗi quan hệ). Khi ranker chưa đủ chắc, k câu gần nhất (chỉ những câu có chuỗi hợp kiểu với thực thể đang hỏi) bỏ phiếu;
phiếu đủ tập trung và câu gần nhất đủ giống thì chốt, không cần LLM. Câu nào phải hỏi LLM thì quyết định của LLM được ghi lại
vào ngân hàng (`remember`), nên lần sau câu tương tự không phải gọi LLM nữa.

Độ giống: cosine trên n-gram 4 ký tự của câu đã bỏ dấu (chạy offline, chịu được câu không dấu, gõ sai nhẹ, đảo vài chữ).
Thử nghiệm 08/12 cho thấy n-gram ký tự gần bằng embedding text-embedding-3-small cho việc này.

File: out/cache/qbank.jsonl (không commit). Chỉ chứa câu đã che tên và chuỗi quan hệ, không tên người, không dữ liệu graph.
Hạt giống: câu viết tay trong qbank_seed.yaml (đa dạng cách hỏi cho từng bước có chiều) + các bộ bench có nhãn.
Dựng lại: `python -m src.graph.qbank build`.
"""
import argparse
import collections
import hashlib
import json
import math
import re
import sys
import threading
import unicodedata
from pathlib import Path

from src.graph import llm, nl

PLACEHOLDER = "[ENTITY]"  # cùng ký hiệu với ranker.ENTITY_PLACEHOLDER (ranker nhập module này)

BANK = llm.ROOT / "out" / "cache" / "qbank.jsonl"
NGRAM = 4
K = 5
# Ngưỡng chọn trên dev (out/clean/bench/dev_free.yaml) và giữ nguyên khi đo các bộ khác; xem eval/graph/bench/README.md.
MIN_SHARE = 0.9      # tỷ lệ phiếu (theo độ giống^POWER) của chuỗi thắng trong k câu gần nhất
MIN_SIM = 0.6        # độ giống của câu gần nhất có cùng chuỗi thắng
EXACT_SIM = 0.96     # khớp gần như y hệt mẫu đã biết/đã học (tránh láng giềng khung câu ~0,65 phủ quyết câu sim=1,0)
EXACT_GAP = 0.18     # đối thủ khác chuỗi gần nhất phải kém hơn ít nhất khoảng này mới nhận nhánh khớp gần tuyệt đối
LEARN_MIN_MARGIN = 0.5  # chỉ học lựa chọn của LLM khi biên xác suất (logprobs) giữa hai lựa chọn đầu đủ lớn
LEARN_MIN_CONFIRM = 2   # cần đồng thuận từ >= 2 thực thể khác nhau trước khi đưa mẫu học từ LLM vào ngân hàng chính
POWER = 4            # phiếu = độ giống^POWER: câu gần hẳn nặng hơn hẳn các câu xa trong k câu

# Các bộ có nhãn dùng làm hạt giống. KHÔNG đưa bộ dùng để đo (dev_free, multitype, fresh*) vào đây, kể cả bộ SINH TỪ chúng:
# out/clean/bench/variants.yaml sinh từ dev_free (make_variants.py) nên bị loại.
SEED_FILES = (
    "eval/graph/bench/realb/questions.yaml",
    "out/clean/bench/contract.yaml",
    "eval/graph/bench/mockb/questions.yaml",
    "eval/graph/bench/mockb/generated/questions.yaml",
    "eval/graph/bench/questions.yaml",
)


def fold(text):
    """Chữ thường, bỏ dấu, đ -> d, gộp khoảng trắng; [ENTITY] thành một ký hiệu để không tạo n-gram giả."""
    text = text.replace(PLACEHOLDER, "§")
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").replace("đ", "d")
    text = re.sub(r"[^\w§]+", " ", text)
    return " " + re.sub(r"\s+", " ", text).strip() + " "


SIDE_WEIGHT = 2.0  # trọng số của đặc trưng "từ ở phía nào của [ENTITY]" so với n-gram ký tự


def vector(text):
    """Đặc trưng thưa đã chuẩn hóa L2: {đặc trưng: trọng số}.

    - n-gram 4 ký tự của câu bỏ dấu: chịu được gõ sai, không dấu, biến thể chữ;
    - từ đơn và cặp từ, đánh dấu đứng TRƯỚC (<) hay SAU (>) [ENTITY]: chiều của quan hệ trong tiếng Việt nằm chủ yếu ở trật tự
      này ("ai lên thay X" khác "X lên thay ai"). Không có danh sách từ nào: phía của từ tự học từ câu ví dụ.
    """
    t = fold(text)
    counts = collections.Counter(t[i:i + NGRAM] for i in range(max(0, len(t) - NGRAM + 1)))
    words = t.split()
    if "§" in words:
        first, last = words.index("§"), len(words) - 1 - words[::-1].index("§")
        sides = ["<" if i < first else ">" if i > last else "=" for i in range(len(words))]
        for i, w in enumerate(words):
            if w == "§":
                continue
            counts[f"{sides[i]}{w}"] += SIDE_WEIGHT
            if i + 1 < len(words) and words[i + 1] != "§" and sides[i + 1] == sides[i]:
                counts[f"{sides[i]}{w}_{words[i + 1]}"] += SIDE_WEIGHT
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1.0
    return {g: v / norm for g, v in counts.items()}


def _pending_path(path):
    if path is None:
        return None
    p = Path(path)
    return p.with_name(f"{p.stem}_pending{p.suffix}")


def _entity_digest(entity_id):
    if not entity_id:
        return None
    return hashlib.sha256(str(entity_id).encode("utf-8")).hexdigest()[:12]


def _read_jsonl(path):
    """Các dòng JSON của file; dòng hỏng (ghi dở khi tiến trình bị dừng) bị bỏ kèm cảnh báo, không làm hỏng cả tầng kNN."""
    if path is None or not Path(path).exists():
        return []
    out, bad = [], 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(item, dict):
            out.append(item)
        else:
            bad += 1
    if bad:
        print(f"qbank: bỏ {bad} dòng hỏng trong {path}", file=sys.stderr)
    return out


class Bank:
    def __init__(self, path=None, entries=(), frozen=False, pending=()):
        self.path = Path(path) if path else None
        self.pending_path = _pending_path(self.path)
        self.frozen = frozen  # True: không học thêm (test)
        self.entries, self.vectors, self.texts = [], [], {}
        self.inverted = collections.defaultdict(list)
        self.pending = {}
        self.lock = threading.Lock()
        self._valid = {}
        for entry in entries:
            self._add(entry)
        for rec in pending:
            if rec.get("q"):
                self.pending[fold(rec["q"])] = dict(rec)

    @classmethod
    def load(cls, path=BANK):
        path = Path(path)
        entries = [e for e in _read_jsonl(path) if isinstance(e.get("q"), str) and e.get("chain")]
        pending = _read_jsonl(_pending_path(path))
        return cls(path, entries, pending=pending)

    def __len__(self):
        return len(self.entries)

    def _add(self, entry):
        key = fold(entry["q"])
        if key in self.texts:
            return False
        i = len(self.entries)
        self.texts[key] = i
        self.entries.append(entry)
        vec = vector(entry["q"])
        self.vectors.append(vec)
        for gram, weight in vec.items():
            self.inverted[gram].append((i, weight))
        return True

    def _blocked(self, entry):
        """Mẫu HỌC TỪ LLM mà hàng chờ đã ghi nhận xung đột (LLM về sau chọn chuỗi khác): không cho bỏ phiếu nữa."""
        if str(entry.get("source", "")).startswith("seed:"):
            return False
        rec = self.pending.get(fold(entry["q"]))
        return rec is not None and rec.get("status") == "conflict"

    def _fits(self, chain, ontology, start_types):
        key = (frozenset(ontology.relations), chain, frozenset(start_types or ()))
        if key not in self._valid:
            self._valid[key] = nl.check_chain(list(chain), ontology, set(start_types) if start_types else None) is None
        return self._valid[key]

    def neighbours(self, masked, ontology, start_types, k=K):
        """k câu gần nhất có chuỗi hợp kiểu với loại node xuất phát: [(độ giống, mục)]."""
        scores = collections.defaultdict(float)
        for gram, weight in vector(masked).items():
            for i, w in self.inverted.get(gram, ()):
                scores[i] += weight * w
        out = []
        for i, sim in sorted(scores.items(), key=lambda kv: -kv[1]):
            entry = self.entries[i]
            if self._blocked(entry):
                continue
            if self._fits(tuple(entry["chain"]), ontology, start_types):
                out.append((round(sim, 4), entry))
                if len(out) >= k:
                    break
        return out

    def lookup(self, masked, ontology, start_types, k=K, min_share=MIN_SHARE, min_sim=MIN_SIM,
               exact_sim=EXACT_SIM, exact_gap=EXACT_GAP):
        """Bỏ phiếu trên k câu gần nhất (kèm nhánh khớp gần tuyệt đối không xung đột).

        Trả dict {chain, share, sim, accepted, match, neighbours} hoặc None khi ngân hàng trống.
        """
        near = self.neighbours(masked, ontology, start_types, k)
        if not near:
            return None
        votes, best_sim = collections.Counter(), {}
        for sim, entry in near:
            chain = tuple(entry["chain"])
            votes[chain] += sim ** POWER
            best_sim[chain] = max(best_sim.get(chain, 0.0), sim)
        total = sum(votes.values()) or 1.0
        top1_sim, top1_entry = near[0]
        top1_chain = tuple(top1_entry["chain"])
        best_other_sim = max((s for s, e in near if tuple(e["chain"]) != top1_chain), default=0.0)
        same_folded = fold(masked) == fold(top1_entry["q"])
        exact_hit = same_folded or (top1_sim >= exact_sim and (top1_sim - best_other_sim) >= exact_gap)
        if exact_hit:
            chain = top1_chain
            share = votes[chain] / total
            sim = top1_sim
            accepted, match = True, "exact"
        else:
            chain, weight = votes.most_common(1)[0]
            share, sim = weight / total, best_sim[chain]
            accepted = share >= min_share and sim >= min_sim
            match = "vote" if accepted else None
        return {"chain": list(chain), "share": round(share, 3), "sim": round(sim, 3),
                "accepted": accepted, "match": match,
                "neighbours": [{"q": e["q"], "chain": list(e["chain"]), "sim": s} for s, e in near]}

    def _save_pending(self):
        if self.pending_path is None:
            return
        self.pending_path.parent.mkdir(parents=True, exist_ok=True)
        self.pending_path.write_text(
            "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in self.pending.values()),
            encoding="utf-8",
        )

    def _append_active(self, entry):
        if not self._add(entry):
            return False
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return True

    def remember(self, masked, chain, source="llm"):
        """Ghi ngay một quyết định vào ngân hàng và file. Câu đã có (sau khi bỏ dấu) thì bỏ qua."""
        if self.frozen or not masked or not chain or PLACEHOLDER not in masked:
            return False
        entry = {"q": masked, "chain": list(chain), "source": source}
        with self.lock:
            return self._append_active(entry)

    def observe(self, masked, chain, entity_id=None, source="llm", min_confirm=LEARN_MIN_CONFIRM):
        """Học tiếp có kiểm soát (đồng thuận đa thực thể & phát hiện xung đột).

        Chỉ đưa mẫu mới vào ngân hàng chính khi có >= `min_confirm` lượt đồng thuận cùng chuỗi trên các thực thể
        khác nhau (băm ẩn danh entity_id, không lưu tên thật). Nếu cùng mẫu câu xuất hiện hai chuỗi trái ngược thì
        đánh dấu 'conflict' và dừng học tự động cho mẫu đó để tránh nhiễm độc bộ nhớ đệm.
        Trả trạng thái: 'promoted' | 'pending' | 'conflict' | 'exists' | 'ignored'.
        """
        if self.frozen or not masked or not chain or PLACEHOLDER not in masked:
            return "ignored"
        chain_list = list(chain)
        key = fold(masked)
        digest = _entity_digest(entity_id)
        with self.lock:
            if key in self.texts:
                existing = self.entries[self.texts[key]]
                if list(existing["chain"]) == chain_list:
                    return "exists"
                if str(existing.get("source", "")) == "llm":
                    self.pending[key] = {
                        "q": masked, "chain": chain_list, "prev_chain": list(existing["chain"]),
                        "status": "conflict", "source": source,
                    }
                    self._save_pending()
                    return "conflict"
                return "exists"
            rec = self.pending.get(key)
            if rec is not None:
                if rec.get("status") == "conflict":
                    return "conflict"
                if list(rec["chain"]) != chain_list:
                    rec["status"] = "conflict"
                    rec["alt_chain"] = chain_list
                    self._save_pending()
                    return "conflict"
            else:
                rec = {"q": masked, "chain": chain_list, "source": source,
                       "entities": [], "count": 0, "status": "pending"}
                self.pending[key] = rec
            if digest is not None:
                if digest in rec["entities"]:
                    return "pending"
                rec["entities"].append(digest)
                rec["count"] = len(rec["entities"])
            else:
                rec["count"] = int(rec.get("count", 0)) + 1
            if rec["count"] >= max(1, int(min_confirm)):
                self.pending.pop(key, None)
                self._save_pending()
                self._append_active({"q": masked, "chain": chain_list, "source": source})
                return "promoted"
            self._save_pending()
            return "pending"


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default():
    """Ngân hàng dùng chung của tiến trình (nạp lười từ out/cache/qbank.jsonl).

    Mỗi tiến trình giữ bản riêng trong bộ nhớ: mục do tiến trình khác (CLI, giao diện khác) ghi thêm chỉ thấy sau khi khởi động lại.
    """
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = Bank.load(BANK)
    return _DEFAULT


def set_default(bank):
    """Cho test và đo: thay ngân hàng dùng chung (None: nạp lại từ file ở lần gọi sau)."""
    global _DEFAULT
    _DEFAULT = bank


# ---------------------------------------------------------------------------------------------------
# Dựng hạt giống từ các bộ bench có nhãn

WRITTEN = Path(__file__).with_name("qbank_seed.yaml")


def written_entries(ontology, path=WRITTEN):
    """Câu ví dụ viết tay (qbank_seed.yaml): {chuỗi: [câu]}. Chuỗi không hợp ontology hiện tại thì báo và bỏ qua."""
    import yaml

    out = []
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    for key, questions in data.items():
        chain = [s.strip() for s in str(key).split(",") if s.strip()]
        if not all(s.lstrip("^") in ontology.relations for s in chain) or nl.check_chain(chain, ontology) is not None:
            print(f"qbank_seed.yaml: bỏ qua chuỗi không hợp ontology: {key}", file=sys.stderr)
            continue
        chain = nl.canonical_chain(chain, ontology)
        for q in questions or ():
            if PLACEHOLDER not in q:
                raise ValueError(f"qbank_seed.yaml: câu thiếu {PLACEHOLDER}: {q!r}")
            out.append({"q": q, "chain": list(chain), "source": f"seed:{Path(path).name}"})
    return out


def seed_entries(files, ontology, root=llm.ROOT):
    """Mục hạt giống từ câu có chuỗi quan hệ (kind answer/empty), không có bộ lọc, chuỗi hợp ontology hiện tại."""
    import yaml

    from src.graph import ranker

    out = []
    for name in files:
        path = Path(root) / name
        if not path.exists():
            print(f"bỏ qua (không có file): {name}", file=sys.stderr)
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else (data or {}).get("questions") or []
        for q in items:
            chain, names = q.get("chain") or [], list(q.get("start_names") or [])
            if q.get("kind") not in ("answer", "empty") or not chain or not names:
                continue
            if q.get("filters") or q.get("node_filters"):
                continue
            if not all(s.lstrip("^") in ontology.relations for s in chain):
                continue
            try:
                chain = nl.canonical_chain(list(chain), ontology)
            except Exception:  # noqa: BLE001 - chuỗi của ontology cũ
                continue
            masked = ranker.mask_entities(q["question"], ranker.locate_entity(q["question"], names), names)
            if masked:
                out.append({"q": masked, "chain": list(chain), "source": f"seed:{name}"})
    return out


def build(ontology, files=SEED_FILES, path=BANK, keep_learned=True):
    """Ghi lại file ngân hàng: hạt giống + (tùy chọn) các mục đã học từ LLM trước đó. Trả (số hạt giống, số mục đã học)."""
    path = Path(path)
    learned = []
    if keep_learned and path.exists():
        learned = [e for e in _read_jsonl(path) if not str(e.get("source", "")).startswith("seed:")]
    bank = Bank(None, written_entries(ontology) + seed_entries(files, ontology) + learned)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in bank.entries), encoding="utf-8")
    seeds = sum(1 for e in bank.entries if str(e.get("source", "")).startswith("seed:"))
    set_default(None)
    return seeds, len(bank) - seeds


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ngân hàng câu ví dụ cho tầng kNN của ranker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="dựng lại out/cache/qbank.jsonl từ các bộ bench có nhãn (giữ mục LLM đã học)")
    b.add_argument("--ontology", default="ontology")
    b.add_argument("--reset-learned", action="store_true", help="bỏ cả các mục LLM đã học")
    s = sub.add_parser("stats", help="đếm mục theo nguồn")
    s.add_argument("--path", default=str(BANK))
    p = sub.add_parser("pending", help="xem các câu đang chờ đồng thuận hoặc xung đột")
    p.add_argument("--path", default=str(BANK))
    args = parser.parse_args(argv)
    if args.cmd == "build":
        from contract.validate import load_ontology

        seeds, learned = build(load_ontology(args.ontology), keep_learned=not args.reset_learned)
        print(f"đã ghi {BANK}: {seeds} câu hạt giống, {learned} câu đã học từ LLM")
    elif args.cmd == "pending":
        bank = Bank.load(args.path)
        if not bank.pending:
            print("không có mục chờ duyệt hoặc xung đột")
        for rec in bank.pending.values():
            print(f"[{rec.get('status', 'pending')}] count={rec.get('count', 0)} {rec['chain']} | {rec['q']}")
    else:
        bank = Bank.load(args.path)
        print(len(bank), dict(collections.Counter(e.get("source", "?").split(":")[0] for e in bank.entries)),
              f"pending={len(bank.pending)}")


if __name__ == "__main__":
    main()
