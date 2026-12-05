"""Bộ mã hóa node người: multilingual-e5-base (thiết kế gom node người, mục 8.2 và 13.2).

torch, transformers, huggingface_hub chỉ được import khi thật sự tải hoặc chạy.
"""
import re
from dataclasses import replace
from pathlib import Path

import numpy as np

from src.entity.grouping import inputs

REPO = "intfloat/multilingual-e5-base"
REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
FILES = ("config.json", "model.safetensors", "sentencepiece.bpe.model", "special_tokens_map.json",
         "tokenizer.json", "tokenizer_config.json")
MODES = ("mean", "span", "marked")      # A, B, C của thiết kế mục 13.2
POOLINGS = ("mean", "mark")             # cách lấy vector của C: cả đoạn, hoặc tại dấu [M]
PREFIX = "query: "                      # trang mô hình yêu cầu tiền tố này, kể cả khi so hai đoạn với nhau
_MARKED = re.compile(re.escape(inputs.OPEN) + " (.*?) " + re.escape(inputs.CLOSE), re.S)


class EncoderError(Exception):
    """Không chạy được bộ mã hóa; thông báo nêu cách sửa."""


def _download(**options):
    from huggingface_hub import snapshot_download
    return Path(snapshot_download(REPO, revision=REVISION, allow_patterns=list(FILES), **options))


def fetch():
    """Tải đúng revision đã ghim, chỉ safetensors và file tokenizer."""
    try:
        return _download()
    except ImportError as error:
        raise EncoderError("thiếu thư viện model: pip install -r src/entity/requirements-model.txt") from error


def directory():
    """Thư mục mô hình đã tải; không dùng mạng."""
    try:
        return _download(local_files_only=True)
    except (ImportError, OSError) as error:
        raise EncoderError("chưa tải bộ mã hóa: chạy python -m src.entity fetch-models --model encoder") from error


# ---- viết đoạn đưa vào mô hình ----

def unmarked(rendered):
    return _MARKED.sub(r"\1", rendered)


def written(item, markers):
    """(đoạn đưa vào mô hình, vị trí các lần xuất hiện của tên trong đoạn)."""
    rendered = inputs.render(item)
    pieces, spans, last, length = [], [], 0, 0
    for found in _MARKED.finditer(rendered):
        before, name = rendered[last:found.start()], found.group(1)
        kept = found.group() if markers else name
        start = length + len(before) + (len(inputs.OPEN) + 1 if markers else 0)
        spans.append((start, start + len(name)))
        pieces += [before, kept]
        length += len(before) + len(kept)
        last = found.end()
    pieces.append(rendered[last:])
    return "".join(pieces), spans


def _narrow(marked):
    """Cắt bớt một câu ở phía còn nhiều chữ hơn quanh chỗ đánh dấu đầu tiên; hết chữ thừa thì giữ nguyên."""
    sentence, spans = marked
    start, end = spans[0]
    left = [found.start() for found in re.finditer(r"\S+", sentence[:start])]
    right = [end + found.end() for found in re.finditer(r"\S+", sentence[end:])]
    if not left and not right:
        return marked
    low, high = 0, len(sentence)
    if len(left) >= len(right):
        drop = max(1, len(left) // 4)
        low = left[drop] if drop < len(left) else start
    else:
        keep = len(right) - max(1, len(right) // 4)
        high = right[keep - 1] if keep else end
    return sentence[low:high], tuple((a - low, b - low) for a, b in spans if a >= low and b <= high)


def fit(item, count, limit):
    """Item cắt để count(đoạn viết ra) không quá limit: bỏ câu cuối, rồi tên cùng dòng, cuối cùng cắt câu đầu
    quanh chỗ đánh dấu."""
    while count(inputs.render(item)) > limit:
        if len(item.sentences) > 1:
            item = replace(item, sentences=item.sentences[:-1])
        elif item.others:
            item = replace(item, others=item.others[:len(item.others) // 2])
        elif item.sentences and _narrow(item.sentences[0]) != item.sentences[0]:
            item = replace(item, sentences=(_narrow(item.sentences[0]),))
        else:
            break
    return item


def name_tokens(offsets, spans):
    """Token nào chồng lên một lần xuất hiện của tên; token đặc biệt (rỗng) thì không."""
    return [end > start and any(start < b and end > a for a, b in spans) for start, end in offsets]


# ---- mô hình ----

class Encoder:
    """Item thành vector độ dài 1. mode: "mean" (A, trung bình cả đoạn, bỏ dấu đánh dấu), "span" (B, trung bình
    token của tên), "marked" (C, giữ dấu đánh dấu). half=False giữ trọng số 32 bit trên GPU (để dạy)."""

    def __init__(self, mode, directory, device="auto", max_length=256, batch=64, pooling="mean", half=True):
        import torch
        from transformers import AutoModel, AutoTokenizer
        from transformers.utils import logging as hub_logging
        if mode not in MODES or pooling not in POOLINGS:
            raise ValueError(f"không có cách mã hóa {mode}/{pooling}")
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.mode, self.pooling, self.device = mode, pooling, device
        self.max_length, self.batch = max_length, batch
        hub_logging.disable_progress_bar()
        self.tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
        verbosity = hub_logging.get_verbosity()
        hub_logging.set_verbosity_error()              # trọng số pooler có trong file nhưng không dùng
        try:
            self.net = AutoModel.from_pretrained(directory, local_files_only=True, trust_remote_code=False,
                                                 use_safetensors=True, add_pooling_layer=False)
            if mode == "marked" and self.tokenizer.add_tokens([inputs.OPEN, inputs.CLOSE], special_tokens=True):
                torch.manual_seed(0)                   # hàng mới của bảng embedding khởi tạo như nhau mỗi lần
                self.net.resize_token_embeddings(len(self.tokenizer))
        finally:
            hub_logging.set_verbosity(verbosity)
        self.net.to(device).eval()
        if str(device).startswith("cuda") and half:
            self.net.half()

    def _count(self, value):
        value = value if self.mode == "marked" else unmarked(value)
        return len(self.tokenizer(PREFIX + value, verbose=False)["input_ids"])

    def prepare(self, items):
        """[(đoạn có tiền tố, vị trí tên, số token)]; đoạn quá dài đã được cắt giữ chỗ đánh dấu."""
        if not items:
            return []
        markers = self.mode == "marked"
        found = [written(item, markers) for item in items]
        lengths = [len(row) for row in self.tokenizer([PREFIX + value for value, _ in found],
                                                      verbose=False)["input_ids"]]
        for index, length in enumerate(lengths):
            if length > self.max_length:
                shorter = fit(items[index], self._count, self.max_length)
                found[index] = written(shorter, markers)
                lengths[index] = min(self._count(inputs.render(shorter)), self.max_length)
        shift = len(PREFIX)
        return [(PREFIX + value, [(a + shift, b + shift) for a, b in spans], length)
                for (value, spans), length in zip(found, lengths)]

    def vectors(self, prepared):
        """Tensor (n, d) đã chuẩn hóa của một lô; giữ gradient để dạy."""
        import torch
        encoded = self.tokenizer([value for value, _, _ in prepared], padding=True, truncation=True,
                                 max_length=self.max_length, return_tensors="pt",
                                 return_offsets_mapping=self.mode == "span")
        offsets = encoded.pop("offset_mapping", None)
        encoded = encoded.to(self.device)
        hidden = self.net(**encoded).last_hidden_state.float()
        every = encoded["attention_mask"].bool()
        if self.mode == "span":
            chosen = torch.tensor([name_tokens(row, spans) for row, (_, spans, _) in zip(offsets.tolist(), prepared)],
                                  device=every.device)
        elif self.mode == "marked" and self.pooling == "mark":
            chosen = encoded["input_ids"] == self.tokenizer.convert_tokens_to_ids(inputs.OPEN)
        else:
            chosen = every
        chosen = torch.where(chosen.any(dim=1, keepdim=True), chosen, every).float()    # mất hết thì lấy cả đoạn
        pooled = (hidden * chosen[..., None]).sum(dim=1) / chosen.sum(dim=1, keepdim=True)
        return torch.nn.functional.normalize(pooled, dim=1)

    def encode(self, items, progress=None):
        """Mảng float32 (n, d) theo thứ tự items."""
        import torch
        found = np.zeros((len(items), self.net.config.hidden_size), dtype=np.float32)
        prepared = self.prepare(items)
        order = sorted(range(len(items)), key=lambda i: (prepared[i][2], i))   # đoạn dài gần nhau chung một lô
        self.net.eval()
        with torch.inference_mode():
            for start in range(0, len(order), self.batch):
                chosen = order[start:start + self.batch]
                found[chosen] = self.vectors([prepared[i] for i in chosen]).cpu().numpy()
                if progress and start // self.batch % 100 == 99:
                    progress(f"  mã hóa {start + len(chosen)}/{len(order)}")
        return found
