"""Ba model local nhận node người (thiết kế 04/12 mục 3, 5).

torch, transformers, gliner, huggingface_hub chỉ được import khi thật sự tải hoặc chạy model.
"""
import importlib.util
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Spec:
    key: str
    title: str
    repo: str
    revision: str
    kind: str                 # "ner": tìm đoạn tên người; "nli": xét một câu giả thuyết
    files: tuple              # chỉ safetensors và file cấu hình
    batch_size: int
    vram_mb: int              # VRAM cần trống trước khi nạp; đỉnh đo trên RTX 4050 với batch_size mặc định cộng dư
    license: str


MODELS = {spec.key: spec for spec in (
    Spec("nlphust", "NlpHUST (tên riêng tiếng Việt)", "NlpHUST/ner-vietnamese-electra-base",
         "0292941f879af923edf4acf5b082b41f7492b352", "ner",
         ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "vocab.txt",
          "special_tokens_map.json"), 32, 2000, "trang model không ghi giấy phép"),
    Spec("gliner", "GLiNER đa ngôn ngữ", "urchade/gliner_multi-v2.1",
         "443d26d654e0324125a96bebd8e796c14ff2efe6", "ner", ("gliner_config.json", "model.safetensors"),
         8, 4000, "Apache-2.0"),
    Spec("nli", "mDeBERTa (hỏi: đây là một người?)", "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7",
         "b5113eb38ab63efdd7f280f8c144ea8b13f978ce", "nli",
         ("config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
          "spm.model", "added_tokens.json"), 32, 2200, "MIT"),
)}
GLINER_TOKENIZER = ("microsoft/mdeberta-v3-base", "a0484667b22365f84929a935b5e50a51f71f159d")
TOKENIZER_FILES = ["config.json", "spm.model", "tokenizer_config.json"]
GLINER_LABELS = ["person", "organization", "location"]
GLINER_FLOOR = 0.5                         # ngưỡng lúc chạy; điểm được lưu để đọc lại
MIN_SCORE = {"nlphust": 0.0, "gliner": 0.55}
NAME_START = 12                            # đoạn người phải bắt đầu trong 12 ký tự đầu (cho phép chức danh)
NAME_COVER = 0.3                           # và phủ ít nhất 30% tên
HYPOTHESIS = "Đây là một người cụ thể."
NLI_THRESHOLD = 0.5
INSTALL = "pip install -r src/entity/requirements-model.txt"


class ModelError(Exception):
    """Không chạy được model; thông báo nêu cách sửa."""


# ---- đọc kết quả thô (không cần torch) ----

def cache_key(name):
    """Mã của mọi thứ quyết định kết quả thô; đổi thì phải chạy lại model."""
    spec = MODELS[name]
    if spec.kind == "nli":
        asked = HYPOTHESIS
    elif name == "gliner":
        asked = f"{','.join(GLINER_LABELS)}|{GLINER_FLOOR}|{GLINER_TOKENIZER[1]}"
    else:
        asked = "first"
    return f"{spec.repo}@{spec.revision}|{asked}"


def spans(name, raw):
    """[(đầu, cuối)] các đoạn tên người đủ điểm."""
    return [(start, end) for start, end, score in raw["spans"] if score >= MIN_SCORE[name]]


def is_person(name, node_name, raw):
    """raw -> model có cho rằng bản ghi là một người không. Văn bản đưa model bắt đầu bằng node_name."""
    if MODELS[name].kind == "nli":
        return raw["score"] >= NLI_THRESHOLD
    length = len(node_name)
    return any(start <= NAME_START and start < length and min(end, length) - start >= NAME_COVER * length
               for start, end in spans(name, raw))


def segments(name, raw, text):
    """Các đoạn văn bản model nhận là tên người."""
    if MODELS[name].kind == "nli":
        return []
    return [text[start:end] for start, end in spans(name, raw)]


# ---- tải và nạp ----

def _hub_cache():
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"])
    return Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"


def gliner_directory():
    home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    return home / "entity-gliner" / MODELS["gliner"].revision[:12]


def _weights(name):
    spec = MODELS[name]
    if name == "gliner":
        return gliner_directory() / "model.safetensors"
    return _hub_cache() / f"models--{spec.repo.replace('/', '--')}" / "snapshots" / spec.revision / "model.safetensors"


def problem(name):
    """Lý do model này không chạy được trên máy; rỗng nghĩa là chạy được."""
    needed = ("torch", "transformers", "huggingface_hub") + (("gliner",) if name == "gliner" else ())
    if any(importlib.util.find_spec(module) is None for module in needed):
        return f"thiếu thư viện model: {INSTALL}"
    if not _weights(name).exists():
        return f"chưa tải model: chạy python -m src.entity fetch-models --model {name}"
    return ""


def fetch(name):
    """Tải đúng revision đã ghim; trả về thư mục model."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError as error:
        raise ModelError(f"thiếu thư viện model: {INSTALL}") from error
    spec = MODELS[name]
    weights = Path(snapshot_download(spec.repo, revision=spec.revision, allow_patterns=list(spec.files)))
    if name != "gliner":
        return weights
    tokenizer = Path(snapshot_download(GLINER_TOKENIZER[0], revision=GLINER_TOKENIZER[1],
                                       allow_patterns=TOKENIZER_FILES))
    target = gliner_directory()
    target.mkdir(parents=True, exist_ok=True)
    link = target / "model.safetensors"
    link.unlink(missing_ok=True)
    link.symlink_to((weights / "model.safetensors").resolve())
    config = json.loads((weights / "gliner_config.json").read_text(encoding="utf-8"))
    config["model_name"] = str(tokenizer)              # trỏ thẳng revision đã ghim, chạy được khi không có mạng
    (target / "gliner_config.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    return target


def check_memory(spec, free_mb):
    if free_mb < spec.vram_mb:
        raise ModelError(f"VRAM trống {free_mb} MB, {spec.title} cần khoảng {spec.vram_mb} MB: tắt tiến trình đang "
                         "dùng GPU (xem nvidia-smi) hoặc thêm --device cpu")


def _snapshot(spec):
    from huggingface_hub import snapshot_download
    return snapshot_download(spec.repo, revision=spec.revision, allow_patterns=list(spec.files),
                             local_files_only=True)


def _load_nlphust(spec, device, batch_size):
    from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
    folder = _snapshot(spec)
    run = pipeline("token-classification",
                   model=AutoModelForTokenClassification.from_pretrained(folder, use_safetensors=True),
                   tokenizer=AutoTokenizer.from_pretrained(folder), device=device, aggregation_strategy="first")

    def predict(texts):
        found = []
        for text, entities in zip(texts, run(list(texts), batch_size=batch_size), strict=True):
            spans = []
            for item in sorted((e for e in entities if e["entity_group"].endswith("PERSON")), key=lambda e: e["start"]):
                if spans and not text[spans[-1][1]:item["start"]].strip():       # nối họ với tên bị tách
                    spans[-1][1] = int(item["end"])
                    spans[-1][2] = min(spans[-1][2], round(float(item["score"]), 4))
                else:
                    spans.append([int(item["start"]), int(item["end"]), round(float(item["score"]), 4)])
            found.append({"spans": spans})
        return found
    return predict


def _load_gliner(spec, device, batch_size):
    import torch
    from gliner import GLiNER
    # transformers cảnh báo nhầm "incorrect regex pattern" cho tokenizer nạp từ thư mục có config.json
    # không ghi transformers_version (mdeberta không phải Mistral, tokenizer không bị sửa gì).
    log = logging.getLogger("transformers.tokenization_utils_tokenizers")
    quiet = lambda record: "incorrect regex pattern" not in record.getMessage()
    log.addFilter(quiet)
    try:
        net = GLiNER.from_pretrained(str(gliner_directory()), local_files_only=True)
    finally:
        log.removeFilter(quiet)
    net = net.to(device).eval()

    def predict(texts):
        with torch.no_grad():
            found = net.inference(list(texts), GLINER_LABELS, threshold=GLINER_FLOOR, batch_size=batch_size)
        return [{"spans": [[int(e["start"]), int(e["end"]), round(float(e["score"]), 4)]
                           for e in entities if e["label"] == "person"]} for entities in found]
    return predict


def _load_nli(spec, device, batch_size):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    folder = _snapshot(spec)
    tokenizer = AutoTokenizer.from_pretrained(folder)
    net = AutoModelForSequenceClassification.from_pretrained(folder, use_safetensors=True).to(device).eval()
    labels = {value.lower(): int(key) for key, value in net.config.id2label.items()}
    columns = [labels["entailment"], labels["contradiction"]]

    def predict(texts):
        scores = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start:start + batch_size])
            inputs = tokenizer(batch, [HYPOTHESIS] * len(batch), truncation="only_first", max_length=256,
                               padding=True, return_tensors="pt").to(device)
            with torch.no_grad():
                logits = net(**inputs).logits.float()
            scores += torch.softmax(logits[:, columns], dim=1)[:, 0].tolist()
        return [{"score": round(score, 4)} for score in scores]
    return predict


_LOADERS = {"nlphust": _load_nlphust, "gliner": _load_gliner, "nli": _load_nli}


class Backend:
    """Gọi với danh sách văn bản, trả về danh sách kết quả thô."""

    def __init__(self, spec, predict, device, torch):
        self.spec, self.predict, self.device, self._torch = spec, predict, device, torch

    def __call__(self, texts):
        try:
            return self.predict(texts)
        except self._torch.cuda.OutOfMemoryError as error:
            raise ModelError(f"hết VRAM khi chạy {self.spec.title}: giảm --batch-size, tắt tiến trình khác đang dùng "
                             "GPU, hoặc thêm --device cpu") from error

    def peak_mb(self):
        if not str(self.device).startswith("cuda"):
            return None
        return self._torch.cuda.max_memory_reserved() // 2**20


def load(name, device="auto", batch_size=None):
    spec = MODELS[name]
    reason = problem(name)
    if reason:
        raise ModelError(reason)
    import torch
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    elif device == "cuda" and not torch.cuda.is_available():
        raise ModelError("không thấy GPU: dùng --device cpu")
    if device == "cuda":
        check_memory(spec, torch.cuda.mem_get_info()[0] // 2**20)
        torch.cuda.reset_peak_memory_stats()
    try:
        predict = _LOADERS[name](spec, device, batch_size or spec.batch_size)
    except torch.cuda.OutOfMemoryError as error:
        raise ModelError(f"hết VRAM khi nạp {spec.title}: tắt tiến trình khác đang dùng GPU") from error
    except OSError as error:
        raise ModelError(f"không nạp được {spec.title}: {error}") from error
    return Backend(spec, predict, device, torch)
