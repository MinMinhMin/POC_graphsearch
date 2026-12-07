"""Nhúng (embedding) tùy chọn cho bộ chọn ví dụ (vir2), schema linker và bộ xếp hạng đường đi (ranker), qua endpoint
tương thích OpenAI (<base>/embeddings — gồm OpenAI, Ollama local với bge-m3, vLLM/TEI, Together, SiliconFlow...).

Cấu hình trong .env:
  Ưu tiên bộ biến riêng EMBED_BASE_URL, EMBED_API_KEY (tùy chọn cho Ollama/local), EMBED_MODEL;
  nếu chưa đặt thì dùng lùi về CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_EMBED_MODEL.
  Thiếu URL hoặc model thì from_env trả None và mọi nơi dùng lùi về BM25 + n-gram + khái niệm đồng nghĩa (chạy offline).

Vectơ lưu ở out/cache/embeddings.json theo (model, văn bản): kho ví dụ và lược đồ chỉ nhúng một lần, không nhúng lại mỗi câu hỏi.
Câu hỏi mới (đã che tên thực thể) nhúng một lần rồi cũng vào cache. Lỗi mạng hay endpoint không hỗ trợ: trả None, không dừng
việc trả lời. Chỉ câu hỏi đã che tên, ví dụ giả và mô tả quan hệ được gửi đi; dữ liệu graph không rời database.
"""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from src.graph import llm

CACHE = llm.ROOT / "out" / "cache" / "embeddings.json"
BATCH = 64


class Embedder:
    """Gọi được như hàm: embedder(list[str]) -> list[list[float]] | None."""

    def __init__(self, base_url, api_key, model, cache_path=CACHE, timeout=30):
        url = base_url.rstrip("/")
        if url.endswith("/chat/completions"):
            url = url[:-len("/chat/completions")]
        self.url = url if url.endswith("/embeddings") else url + "/embeddings"
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.cache_path = Path(cache_path) if cache_path else None
        self.calls, self.failed = 0, False
        self._cache = None

    @classmethod
    def from_env(cls, **kwargs):
        llm.load_env()
        base_url = os.environ.get("EMBED_BASE_URL") or os.environ.get("CLOUD_BASE_URL")
        model = os.environ.get("EMBED_MODEL") or os.environ.get("CLOUD_EMBED_MODEL")
        # Cho phép dùng endpoint local (Ollama: http://localhost:11434/v1 với bge-m3) không cần API key
        if os.environ.get("EMBED_BASE_URL"):
            api_key = os.environ.get("EMBED_API_KEY") or ""
        else:
            api_key = os.environ.get("EMBED_API_KEY") or os.environ.get("CLOUD_API_KEY") or ""
            if not api_key:
                return None
        return cls(base_url, api_key, model, **kwargs) if (base_url and model) else None

    def _key(self, text):
        return hashlib.sha256(f"{self.model}\x00{text}".encode("utf-8")).hexdigest()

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
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._cache), encoding="utf-8")
        temporary.replace(self.cache_path)

    def _post(self, texts):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            self.url, data=json.dumps({"model": self.model, "input": texts}).encode("utf-8"), method="POST",
            headers=headers)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))["data"]
        return [row["embedding"] for row in sorted(data, key=lambda r: r.get("index", 0))]

    def __call__(self, texts):
        cache = self._load()
        missing = list(dict.fromkeys(t for t in texts if self._key(t) not in cache))
        if missing:
            if self.failed:
                return None
            try:
                for i in range(0, len(missing), BATCH):
                    batch = missing[i:i + BATCH]
                    vectors = self._post(batch)
                    if len(vectors) != len(batch):
                        raise ValueError("số vectơ trả về không khớp")
                    self.calls += 1
                    cache.update({self._key(t): v for t, v in zip(batch, vectors)})
            except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as error:
                self.failed = True  # không gọi lại trong tiến trình này: tránh làm chậm mọi câu hỏi sau
                print(f"embedding không dùng được ({type(error).__name__}), chuyển sang BM25", file=sys.stderr)
                return None
            self._save()
        return [cache[self._key(t)] for t in texts]
