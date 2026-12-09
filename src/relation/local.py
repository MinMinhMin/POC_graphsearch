"""Model lọc chạy trên máy (GLiNER-relex): điểm cho "hai tên này có quan hệ" trước khi trả tiền hỏi Jev.

Vị trí hai tên được đưa thẳng vào model, không để model tự dò. torch, gliner, huggingface_hub chỉ được import khi
thật sự tải hoặc chạy.
"""
import functools
import importlib.util
import os
from pathlib import Path

from src.relation.attributes import ROLE_LABEL
from src.relation.relations import PERSON_PERSON

REPO = "knowledgator/gliner-relex-multi-v1.0"          # Apache-2.0
REVISION = "e990d9ba6f471b846f7d78bf7e4b4dab11761ada"
FILES = ("added_tokens.json", "gliner_config.json", "model.safetensors", "special_tokens_map.json", "spm.model",
         "tokenizer.json", "tokenizer_config.json")
VRAM_MB = 2000                              # đo trên RTX 4050 khoảng 1,3 GB, cộng dư
INSTALL = "pip install -r src/relation/requirements.txt"
NOTHING = {"score": 0.0, "kind": None, "source": None}
ROLE_MIN = 0.3                              # điểm thấp nhất để một cụm thành ứng viên chức vụ; Jev mới là bên chọn


class LocalError(Exception):
    """Không chạy được model lọc; thông báo nêu cách sửa."""


def cache_key(profile=None):
    """Mã của mọi thứ quyết định điểm; đổi thì phải chạy lại model. Hồ sơ người – người giữ đúng mã đã lưu điểm."""
    profile = profile or PERSON_PERSON
    return f"{REPO}@{REVISION}|{','.join(profile.entities)}|{','.join(profile.local_labels)}"


def role_key():
    """Mã của mọi thứ quyết định cụm chức vụ tìm được."""
    return f"{REPO}@{REVISION}|{ROLE_LABEL}|{ROLE_MIN}"


def _weights():
    cache = os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache" /
                                                    "huggingface") / "hub"
    return Path(cache) / f"models--{REPO.replace('/', '--')}" / "snapshots" / REVISION / "model.safetensors"


def problem():
    """Lý do model không chạy được trên máy; rỗng nghĩa là chạy được."""
    if any(importlib.util.find_spec(name) is None for name in ("torch", "gliner", "huggingface_hub")):
        return f"thiếu thư viện model: {INSTALL}"
    if not _weights().exists():
        return "chưa tải model lọc: chạy python -m src.relation fetch-model"
    return ""


def _snapshot(local_only):
    try:
        from huggingface_hub import snapshot_download
    except ImportError as error:
        raise LocalError(f"thiếu thư viện model: {INSTALL}") from error
    return snapshot_download(REPO, revision=REVISION, allow_patterns=list(FILES), local_files_only=local_only)


def fetch():
    """Tải đúng revision đã ghim (khoảng 1,3 GB); trả về thư mục model."""
    return _snapshot(False)


@functools.lru_cache(maxsize=1)
def _model(device):
    """(model đã nạp, torch); hai bước dùng model chung một bản trong bộ nhớ."""
    reason = problem()
    if reason:
        raise LocalError(reason)
    import torch
    from gliner import GLiNER
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    elif device == "cuda" and not torch.cuda.is_available():
        raise LocalError("không thấy GPU: dùng --device cpu")
    if device == "cuda" and torch.cuda.mem_get_info()[0] // 2**20 < VRAM_MB:
        raise LocalError(f"GPU không đủ {VRAM_MB} MB trống: tắt tiến trình đang dùng GPU hoặc thêm --device cpu")
    try:
        model = GLiNER.from_pretrained(_snapshot(True), local_files_only=True).to(device).eval()
    except torch.cuda.OutOfMemoryError as error:
        raise LocalError("hết VRAM khi nạp model lọc: tắt tiến trình đang dùng GPU") from error
    except OSError as error:
        raise LocalError(f"không nạp được model lọc: {error}") from error
    return model, torch


def load_roles(device="auto"):
    """(danh sách câu) -> [[{"text", "score"}]]: các cụm chức vụ trong từng câu."""
    model, torch = _model(device)

    def find(sentences):
        try:
            with torch.no_grad():
                return [[{"text": span["text"], "score": round(float(span["score"]), 6)}
                         for span in model.predict_entities(sentence, [ROLE_LABEL], threshold=ROLE_MIN)]
                        for sentence in sentences]
        except torch.cuda.OutOfMemoryError as error:
            raise LocalError("hết VRAM khi tìm chức vụ: tắt tiến trình đang dùng GPU hoặc thêm --device cpu") \
                from error
    return find


def load(device="auto"):
    """(danh sách (đoạn văn, vị trí tên {"A": [...], "B": [...]}[, hồ sơ quan hệ])) -> [{"score", "kind", "source"}].

    Không nêu hồ sơ thì là hồ sơ người – người."""
    model, torch = _model(device)

    def one(text, spans, profile):
        """Điểm cao nhất trên mọi cặp (tên của bên này, tên của bên kia) và mọi nhãn của hồ sơ."""
        labels = list(profile.local_labels)
        marked = [{"start": start, "end": end} for side in "AB" for start, end in spans[side]]
        prepared = model.prepare_batch([text], list(profile.entities), [marked], labels)
        words = prepared["word_input_spans"][0]
        if len(words) < 2:
            return NOTHING
        batch = model.collate_batch(prepared["input_x"], prepared["entity_types"], model.create_collator(),
                                    prepared["relation_types"])
        # đưa đúng vị trí tên vào model thay cho bước tự dò thực thể
        batch["span_idx"] = torch.tensor([[[word[0], word[1]] for word in words]])
        batch["span_mask"] = torch.ones(1, len(words), dtype=torch.long)
        output = model.run_batch(batch, threshold=0.5, adjacency_threshold=0.0)
        classes = batch["rel_id_to_classes"]
        classes = classes[0] if isinstance(classes, list) else classes
        scores = torch.sigmoid(output.rel_logits[0].float()).cpu()
        chars = [(prepared["start_token_map"][0][word[0]], prepared["end_token_map"][0][word[1]]) for word in words]
        sides = [next((side for side in "AB" for start, end in spans[side] if start < last and first < end), None)
                 for first, last in chars]
        best = NOTHING
        for number, (head, tail) in enumerate(output.rel_idx[0].tolist()):
            if not bool(output.rel_mask[0][number]) or head < 0 or tail < 0:
                continue
            if not (sides[head] and sides[tail]) or sides[head] == sides[tail]:
                continue
            score, label = max((float(scores[number, c]), classes[c + 1]) for c in range(len(labels)))
            if score > best["score"]:
                best = {"score": round(score, 6), "kind": profile.local_labels[label], "source": sides[head]}
        return best

    def score(items):
        try:
            with torch.no_grad():
                return [one(text, spans, found[0] if found else PERSON_PERSON)
                        for text, spans, *found in items]
        except torch.cuda.OutOfMemoryError as error:
            raise LocalError("hết VRAM khi chạy model lọc: tắt tiến trình đang dùng GPU hoặc thêm --device cpu") \
                from error
    return score
