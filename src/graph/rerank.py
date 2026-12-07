"""Cross-encoder reranker tùy chọn cho tầng 1.5 của bộ xếp hạng đường đi (ranker.py).

Gọi được như hàm: reranker(query, documents) -> list[float] trong [0, 1] (cùng thứ tự với documents) | None.

Cấu hình trong .env (không lùi về CLOUD_*: không cấu hình thì không gửi gì đi đâu):
  RERANK_BASE_URL   endpoint tương thích /rerank (SiliconFlow, Jina, Cohere, vLLM, HuggingFace TEI); thiếu /rerank thì tự thêm
  RERANK_MODEL      ví dụ BAAI/bge-reranker-v2-m3
  RERANK_API_KEY    tùy chọn (vLLM/TEI chạy local không cần)
  RERANK_BACKEND    "local": chạy trên máy. RERANK_MODEL là thư mục có tokenizer.json và file .onnx (cần onnxruntime,
                    tokenizers, numpy), hoặc tên model cho sentence_transformers. Thư viện chỉ nhập khi chọn local.
Thiếu cấu hình hoặc thiếu thư viện: from_env trả None, tầng 1.5 bị bỏ qua và mọi thứ chạy offline như cũ.

Cache ở out/cache/rerank.json theo từng cặp (model, query, document) nên ứng viên dùng chung mô tả không chấm lại. Điểm lưu
là điểm thô; endpoint nào từng trả số ngoài [0, 1] thì coi là logit và mọi điểm của model đó qua sigmoid khi đọc ra.
Lỗi mạng, HTTP, timeout hay câu trả lời sai dạng: đặt failed, trả None, không gọi lại trong tiến trình này.
Chỉ câu hỏi đã che tên thực thể và mô tả bước sinh từ ontology được gửi đi (ranker.mask_entities).
"""
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from src.graph import llm

CACHE = llm.ROOT / "out" / "cache" / "rerank.json"
ENV_KEYS = ("RERANK_BACKEND", "RERANK_BASE_URL", "RERANK_API_KEY", "RERANK_MODEL")
MAX_TOKENS = 512


def _sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def parse_scores(data, n):
    """Điểm theo thứ tự documents từ {"results": [{index, relevance_score}]} (Cohere, Jina, SiliconFlow, vLLM) hoặc
    [{index, score}] (TEI). Thiếu hoặc thừa chỉ số thì ValueError."""
    rows = data["results"] if isinstance(data, dict) else data
    scores = [None] * n
    for row in rows:
        index = int(row["index"])
        if not 0 <= index < n:
            raise ValueError("chỉ số ngoài phạm vi")
        scores[index] = float(row["relevance_score"] if "relevance_score" in row else row["score"])
    if any(s is None for s in scores):
        raise ValueError("thiếu điểm cho một số documents")
    return scores


class Reranker:
    logits = False  # True: điểm thô chắc chắn là logit
    backend = "http"

    def __init__(self, base_url, api_key, model, cache_path=CACHE, timeout=10, retry_after=None):
        url = base_url.rstrip("/")
        self.url = url if url.endswith("/rerank") else url + "/rerank"
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.cache_path = Path(cache_path) if cache_path else None
        self.retry_after = retry_after
        self.calls, self.failed, self._failed_at = 0, False, None
        self._cache = None
        self._tei = False

    def reset(self):
        self.failed, self._failed_at = False, None

    @classmethod
    def from_env(cls, **kwargs):
        llm.load_env()
        model = os.environ.get("RERANK_MODEL")
        if (os.environ.get("RERANK_BACKEND") or "").strip().lower() == "local":
            return LocalReranker.load(model, **kwargs)
        base_url = os.environ.get("RERANK_BASE_URL")
        if not (base_url and model):
            return None
        return cls(base_url, os.environ.get("RERANK_API_KEY") or "", model, **kwargs)

    def _request(self, body):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _score(self, query, documents):
        """Điểm thô cho từng document. TEI dùng khóa "texts" thay vì "documents": bị 400/422 thì đổi dạng một lần."""
        tei_body = {"query": query, "texts": documents, "raw_scores": False}
        if not self._tei:
            try:
                data = self._request({"model": self.model, "query": query, "documents": documents,
                                      "top_n": len(documents)})
                return parse_scores(data, len(documents))
            except urllib.error.HTTPError as error:
                if error.code not in (400, 422):
                    raise
        scores = parse_scores(self._request(tei_body), len(documents))
        self._tei = True
        return scores

    def _namespace(self):
        return f"{self.backend}:{self.model}"

    def _key(self, query, document):
        return hashlib.sha256(f"{self._namespace()}\x00{query}\x00{document}".encode("utf-8")).hexdigest()

    def _load(self):
        if self._cache is None:
            self._cache = {}
            if self.cache_path and self.cache_path.exists():
                try:
                    self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    self._cache = {}
        return self._cache

    def _save(self):
        if not self.cache_path:
            return
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.cache_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._cache), encoding="utf-8")
            temporary.replace(self.cache_path)
        except OSError as error:  # mất cache không được làm mất điểm vừa chấm
            print(f"không ghi được cache reranker ({type(error).__name__})", file=sys.stderr)

    def __call__(self, query, documents):
        if not documents:
            return []
        cache = self._load()
        flag = f"{self._namespace()}\x00logits"
        missing = list(dict.fromkeys(d for d in documents if self._key(query, d) not in cache))
        if missing:
            if self.failed:
                if self.retry_after is None or self._failed_at is None or (time.monotonic() - self._failed_at) < self.retry_after:
                    return None
                self.failed, self._failed_at = False, None
            try:
                raw = self._score(query, missing)
                if len(raw) != len(missing) or not all(math.isfinite(s) for s in raw):
                    raise ValueError("điểm trả về không hợp lệ")
            except Exception as error:  # noqa: BLE001 - mạng, HTTP, timeout, sai dạng, lỗi runtime local
                self.failed, self._failed_at = True, time.monotonic()
                print(f"reranker không dùng được ({type(error).__name__}: {error}), bỏ qua tầng 1.5", file=sys.stderr)
                return None
            self.calls += 1
            if any(not 0.0 <= s <= 1.0 for s in raw):
                cache[flag] = True
            cache.update({self._key(query, d): s for d, s in zip(missing, raw)})
            self._save()
        scores = [cache[self._key(query, d)] for d in documents]
        return [_sigmoid(s) for s in scores] if (self.logits or cache.get(flag)) else scores


def _find_onnx(path):
    if path.is_file() and path.suffix == ".onnx":
        return path
    if not path.is_dir():
        return None
    onnx_dir = path / "onnx"
    candidates = [
        path / "model.onnx",
        onnx_dir / "model.onnx",
        *sorted(path.glob("*.onnx")),
        *(sorted(onnx_dir.glob("*.onnx")) if onnx_dir.is_dir() else ()),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _find_tokenizer(directory, model_file):
    for folder in (directory, model_file.parent, model_file.parent.parent):
        candidate = folder / "tokenizer.json"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"không thấy tokenizer.json trong {directory} hoặc thư mục chứa {model_file.name}")


def _pad_config(tokenizer):
    for token in ("<pad>", "[PAD]", "<|endoftext|>"):
        pad_id = tokenizer.token_to_id(token)
        if pad_id is not None:
            return pad_id, token
    return 0, "[PAD]"


def _onnx_scorer(directory, model_file):
    import numpy
    import onnxruntime
    from tokenizers import Tokenizer

    tokenizer_file = _find_tokenizer(directory, model_file)
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    if hasattr(tokenizer, "enable_truncation"):
        tokenizer.enable_truncation(max_length=MAX_TOKENS)
    if hasattr(tokenizer, "enable_padding"):
        pad_id, pad_token = _pad_config(tokenizer)
        tokenizer.enable_padding(pad_id=pad_id, pad_token=pad_token)
    session = onnxruntime.InferenceSession(str(model_file), providers=["CPUExecutionProvider"])
    wanted = {i.name for i in session.get_inputs()}

    def score(query, documents):
        if not documents:
            return []
        if hasattr(tokenizer, "encode_batch"):
            encodings = tokenizer.encode_batch([(query, document) for document in documents])
            feed = {
                "input_ids": [e.ids for e in encodings],
                "attention_mask": [e.attention_mask for e in encodings],
                "token_type_ids": [e.type_ids for e in encodings],
            }
            feed = {k: numpy.array(v, dtype=numpy.int64) for k, v in feed.items() if k in wanted}
            raw = numpy.asarray(session.run(None, feed)[0])
            if raw.ndim >= 2 and raw.shape[-1] == 2:
                vals = raw[:, 1] - raw[:, 0]
            else:
                vals = raw.reshape(-1)
            return [float(v) for v in vals]
        out = []
        for document in documents:
            encoding = tokenizer.encode(query, document)
            feed = {"input_ids": encoding.ids, "attention_mask": encoding.attention_mask,
                    "token_type_ids": encoding.type_ids}
            feed = {k: numpy.array([v], dtype=numpy.int64) for k, v in feed.items() if k in wanted}
            raw = numpy.asarray(session.run(None, feed)[0])
            val = float(raw.reshape(-1)[1] - raw.reshape(-1)[0]) if raw.size == 2 else float(raw.reshape(-1)[0])
            out.append(val)
        return out

    return score


def _sentence_transformers_scorer(model):
    from sentence_transformers import CrossEncoder

    encoder = CrossEncoder(model)
    return lambda query, documents: [float(s) for s in encoder.predict([(query, d) for d in documents])]


class LocalReranker(Reranker):
    """Cùng cache và fail-fast, chấm điểm bằng model chạy trong tiến trình."""

    def __init__(self, model, scorer, logits=False, cache_path=CACHE, backend="local", retry_after=None):
        super().__init__("", "", model, cache_path, retry_after=retry_after)
        self.url = "local"
        self.backend = backend
        self.logits = logits
        self._score = scorer

    @classmethod
    def load(cls, model, **kwargs):
        if not model:
            print("RERANK_BACKEND=local cần RERANK_MODEL, bỏ qua tầng 1.5", file=sys.stderr)
            return None
        try:
            target = Path(model)
            model_file = _find_onnx(target) if target.exists() else None
            if model_file:
                directory = target if target.is_dir() else target.parent
                scorer, logits, backend = _onnx_scorer(directory, model_file), True, "local:onnx"
            else:
                scorer, logits, backend = _sentence_transformers_scorer(model), False, "local:st"
        except Exception as error:  # noqa: BLE001 - thiếu thư viện, thiếu file, model hỏng
            print(f"reranker local không dùng được ({type(error).__name__}: {error}), bỏ qua tầng 1.5", file=sys.stderr)
            return None
        return cls(model, scorer, logits, cache_path=kwargs.get("cache_path", CACHE), backend=backend,
                   retry_after=kwargs.get("retry_after"))


_DEFAULT = {}


def default_reranker():
    """Một đối tượng cho mỗi cấu hình trong tiến trình: giữ cache, cờ failed và model local giữa các câu hỏi."""
    llm.load_env()
    key = tuple(os.environ.get(k) or "" for k in ENV_KEYS)
    if key not in _DEFAULT:
        _DEFAULT[key] = Reranker.from_env(retry_after=60.0)
    return _DEFAULT[key]
