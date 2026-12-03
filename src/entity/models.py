"""Tín hiệu từ model cục bộ GLiNER (thiết kế mục 6.4, 6.8).

torch, gliner, huggingface_hub chỉ được import khi thật sự chạy model.
"""
import json
import logging
import os
import time
from pathlib import Path

from src.entity.signals import signal

GLINER = ("urchade/gliner_multi-v2.1", "443d26d654e0324125a96bebd8e796c14ff2efe6")
TOKENIZER = ("microsoft/mdeberta-v3-base", "a0484667b22365f84929a935b5e50a51f71f159d")
GLINER_FILES = ["gliner_config.json", "model.safetensors"]
TOKENIZER_FILES = ["config.json", "spm.model", "tokenizer_config.json"]
THRESHOLD = 0.5
MARGIN = 0.05                      # điểm sát ngưỡng coi như không có tín hiệu, giảm lệch CPU/GPU
COVERAGE = 0.8                     # thực thể phải phủ từ 80% tên
NER_LABELS = ("person", "organization", "location")
NER_TYPES = {"person": ("Person",), "organization": ("School", "Organization", "Company"), "location": ("Place",)}
CLS_LABELS = {
    "người": "Person", "nhóm người": "PeopleGroup", "trường học": "School", "tổ chức": "Organization",
    "công ty": "Company", "sự kiện": "Event", "hoạt động": "Activity", "đồ vật": "Artifact",
    "tác phẩm nghệ thuật": "Work", "địa điểm": "Place",
}
CHUNK = 512


class ModelError(Exception):
    """Không chạy được model; thông báo nêu cách sửa."""


def _best(name, entities):
    """Thực thể điểm cao nhất phủ đủ phần tên (tên nằm ở đầu văn bản đưa vào)."""
    found = None
    for item in entities:
        overlap = min(item["end"], len(name)) - max(item["start"], 0)
        if overlap < COVERAGE * len(name) or item["score"] < round(THRESHOLD + MARGIN, 6):
            continue
        if found is None or (item["score"], item["label"]) > (found["score"], found["label"]):
            found = item
    return found


def ner_signal(name, entities):
    best = _best(name, entities)
    if best is None or best["label"] not in NER_TYPES:
        return None
    return signal("ner", *NER_TYPES[best["label"]], score=best["score"])


def cls_signal(name, entities):
    best = _best(name, entities)
    if best is None or best["label"] not in CLS_LABELS:
        return None
    return signal("cls", CLS_LABELS[best["label"]], score=best["score"])


def cls_text(name, sentence):
    return f"{name}. {sentence}" if sentence else name


def model_key():
    return "|".join([
        f"{GLINER[0]}@{GLINER[1]}", TOKENIZER[1], f"t={THRESHOLD}", f"m={MARGIN}", f"c={COVERAGE}",
        "ner=" + ",".join(NER_LABELS), "cls=" + ",".join(f"{k}:{v}" for k, v in CLS_LABELS.items())])


def model_directory():
    home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    return home / "entity-gliner" / GLINER[1][:12]


def fetch_models():
    """Tải đúng hai revision đã ghim, chỉ safetensors và file cấu hình; trả về thư mục model."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError as error:
        raise ModelError("thiếu thư viện model: pip install -r src/entity/requirements-model.txt") from error
    weights = Path(snapshot_download(GLINER[0], revision=GLINER[1], allow_patterns=GLINER_FILES))
    tokenizer = Path(snapshot_download(TOKENIZER[0], revision=TOKENIZER[1], allow_patterns=TOKENIZER_FILES))
    target = model_directory()
    target.mkdir(parents=True, exist_ok=True)
    link = target / "model.safetensors"
    link.unlink(missing_ok=True)
    link.symlink_to((weights / "model.safetensors").resolve())
    config = json.loads((weights / "gliner_config.json").read_text(encoding="utf-8"))
    config["model_name"] = str(tokenizer)              # trỏ thẳng revision đã ghim, chạy được khi không có mạng
    (target / "gliner_config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    return target


class GlinerPredictor:
    """(texts, labels) -> [[{start, end, text, label, score}]]. Nạp model ở lần gọi đầu."""

    def __init__(self, device="auto", batch_size=32):
        self.device, self.batch_size = device, batch_size
        self._model = None

    def load(self):
        if self._model is not None:
            return self._model
        directory = model_directory()
        if not (directory / "model.safetensors").exists():
            raise ModelError("chưa có model: chạy python -m src.entity fetch-models (hoặc dùng --no-model)")
        try:
            import torch
            from gliner import GLiNER
        except ImportError as error:
            raise ModelError("thiếu thư viện model: pip install -r src/entity/requirements-model.txt "
                             "(hoặc dùng --no-model)") from error
        if self.device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        elif self.device == "cuda" and not torch.cuda.is_available():
            raise ModelError("không thấy GPU: dùng --device cpu")
        # transformers cảnh báo nhầm "incorrect regex pattern" cho tokenizer nạp từ thư mục có config.json
        # không ghi transformers_version (mdeberta không phải Mistral, tokenizer không bị sửa gì).
        tokenizer_log = logging.getLogger("transformers.tokenization_utils_tokenizers")
        quiet = lambda record: "incorrect regex pattern" not in record.getMessage()
        tokenizer_log.addFilter(quiet)
        try:
            model = GLiNER.from_pretrained(str(directory), local_files_only=True)
        finally:
            tokenizer_log.removeFilter(quiet)
        self._model = model.to(self.device).eval()
        return self._model

    def __call__(self, texts, labels):
        model = self.load()
        import torch
        with torch.no_grad():
            found = model.inference(list(texts), list(labels), threshold=THRESHOLD, batch_size=self.batch_size)
        return [[{"start": int(e["start"]), "end": int(e["end"]), "text": e["text"], "label": e["label"],
                  "score": round(float(e["score"]), 6)} for e in entities] for entities in found]

    def peak_memory_mb(self):
        if self._model is None or self.device != "cuda":
            return None
        import torch
        return torch.cuda.max_memory_allocated() // 2**20


class Runner:
    """Chạy hai tác vụ ner, cls qua cache. predictor=None: chỉ dùng kết quả đã lưu."""

    def __init__(self, predictor, store):
        self.predictor, self.store = predictor, store
        self.stats = {"predicted": 0, "cached": 0, "seconds": 0.0}

    def _entities(self, task, labels, texts, progress):
        unique = list(dict.fromkeys(texts))
        keys = {text: self.store.key(GLINER[0], GLINER[1], task, labels, THRESHOLD, text) for text in unique}
        missing = [text for text in unique if self.store.get(keys[text]) is None]
        self.stats["cached"] += len(unique) - len(missing)
        if self.predictor is not None:
            missing.sort(key=len)                               # lô gồm câu dài gần nhau, đỡ đệm
            for start in range(0, len(missing), CHUNK):
                chunk = missing[start:start + CHUNK]
                began = time.perf_counter()
                found = self.predictor(chunk, list(labels))
                self.stats["seconds"] += time.perf_counter() - began
                self.stats["predicted"] += len(chunk)
                self.store.put({keys[text]: entities for text, entities in zip(chunk, found, strict=True)})
                if progress:
                    progress(task, start + len(chunk), len(missing))
        return {text: self.store.get(keys[text]) or [] for text in unique}

    def run(self, inputs, progress=None):
        """[(tên, câu đầu mô tả)] -> [[Signal]] cùng thứ tự."""
        if not inputs:
            return []
        names_found = self._entities("ner", NER_LABELS, [name for name, _ in inputs], progress)
        texts = [cls_text(name, sentence) for name, sentence in inputs]
        classes = self._entities("cls", tuple(CLS_LABELS), texts, progress)
        results = []
        for (name, _), text in zip(inputs, texts):
            found = (ner_signal(name, names_found[name]), cls_signal(name, classes[text]))
            results.append([s for s in found if s])
        return results
