"""Gọi LLM qua endpoint tương thích OpenAI (POST <base>/chat/completions), không cần thư viện ngoài.

Cấu hình bằng biến môi trường hoặc file .env ở gốc repo:
  CLOUD_BASE_URL   ví dụ https://host/v1 (thiếu /chat/completions thì tự thêm)
  CLOUD_API_KEY
  CLOUD_MODEL      tên model endpoint phục vụ
Chỉ câu hỏi và danh sách quan hệ trong ontology được gửi đi; dữ liệu graph không rời database.
"""
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV_KEYS = ("CLOUD_BASE_URL", "CLOUD_API_KEY", "CLOUD_MODEL")


class LLMError(RuntimeError):
    pass


def load_env(path=ROOT / ".env"):
    """Đọc KEY=VALUE từ .env vào os.environ; biến đã đặt sẵn thì giữ nguyên."""
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if key.strip() and value:
            os.environ.setdefault(key.strip(), value)


def config_status():
    """(đủ cấu hình?, danh sách biến còn thiếu)."""
    load_env()
    missing = [k for k in ENV_KEYS if not os.environ.get(k)]
    return not missing, missing


def parse_json(text):
    """Lấy object JSON từ câu trả lời: chấp nhận khối ```json ... ``` hoặc chữ thừa quanh object."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise LLMError(f"LLM không trả JSON: {text[:200]}")


class ChatClient:
    def __init__(self, base_url, api_key, model, timeout=60):
        url = base_url.rstrip("/")
        self.url = url if url.endswith("/chat/completions") else url + "/chat/completions"
        self.api_key, self.model, self.timeout = api_key, model, timeout

    @classmethod
    def from_env(cls):
        """ChatClient nếu đủ ba biến CLOUD_*, ngược lại None."""
        ok, _ = config_status()
        if not ok:
            return None
        return cls(os.environ["CLOUD_BASE_URL"], os.environ["CLOUD_API_KEY"], os.environ["CLOUD_MODEL"])

    def _post(self, body):
        request = urllib.request.Request(
            self.url, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _extract_logprobs(self, choice):
        content = (choice.get("logprobs") or {}).get("content")
        if not isinstance(content, list):
            return None
        out = []
        for item in content:
            if not isinstance(item, dict) or "token" not in item:
                continue
            top = [(t["token"], float(t["logprob"])) for t in (item.get("top_logprobs") or [])
                   if isinstance(t, dict) and "token" in t and "logprob" in t]
            out.append({"token": item["token"], "logprob": float(item.get("logprob", 0.0)), "top": top})
        return out or None

    def _complete(self, system, user, with_logprobs=False, top_logprobs=5):
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"}}
        if with_logprobs:
            body["logprobs"] = True
            body["top_logprobs"] = int(top_logprobs)
        try:
            try:
                data = self._post(body)
            except urllib.error.HTTPError as error:
                if error.code != 400:
                    raise
                if with_logprobs and "logprobs" in body:
                    body.pop("logprobs", None)
                    body.pop("top_logprobs", None)
                    try:
                        data = self._post(body)
                    except urllib.error.HTTPError as retry_error:
                        if retry_error.code != 400 or "response_format" not in body:
                            raise
                        body.pop("response_format", None)
                        data = self._post(body)
                else:
                    body.pop("response_format", None)  # endpoint không hỗ trợ chế độ JSON: hỏi lại không có nó
                    data = self._post(body)
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"endpoint trả HTTP {error.code}: {detail}") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise LLMError(f"không gọi được endpoint {self.url}: {error}") from error
        except (KeyError, IndexError, json.JSONDecodeError) as error:
            raise LLMError("câu trả lời của endpoint không đúng dạng chat completions") from error
        return parse_json(content or ""), (self._extract_logprobs(choice) if with_logprobs else None)

    def complete_json(self, system, user):
        data, _ = self._complete(system, user, with_logprobs=False)
        return data

    def complete_json_meta(self, system, user, top_logprobs=5):
        """Như complete_json nhưng bật logprobs của endpoint (nếu hỗ trợ) -> (data, token_logprobs | None)."""
        return self._complete(system, user, with_logprobs=True, top_logprobs=top_logprobs)
