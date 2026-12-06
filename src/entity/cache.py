"""Cache JSONL dùng chung cho model cục bộ và LLM; chép được giữa hai máy."""
import hashlib
import json
from pathlib import Path


class JsonlCache:
    """Mỗi dòng {"key", "value"}. Dòng hỏng (bị cắt dở) được bỏ qua. path=None: chỉ giữ trong bộ nhớ."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.values = {}
        self._unterminated = False
        if self.path and self.path.is_file():
            text = self.path.read_text(encoding="utf-8", errors="replace")
            self._unterminated = bool(text) and not text.endswith("\n")
            for line in text.split("\n"):
                try:
                    row = json.loads(line)
                    self.values[row["key"]] = row["value"]
                except (ValueError, KeyError, TypeError):
                    continue

    @staticmethod
    def key(*parts):
        text = json.dumps(parts, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, key):
        return self.values.get(key)

    def put(self, entries):
        """{khóa: giá trị}; ghi nối ngay để lần chạy bị ngắt vẫn giữ được phần đã tính."""
        if not entries:
            return
        self.values.update(entries)
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = "".join(json.dumps({"key": k, "value": v}, ensure_ascii=False) + "\n" for k, v in entries.items())
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(("\n" if self._unterminated else "") + lines)
        self._unterminated = False
