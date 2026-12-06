"""Gọi LLM qua 9router (API kiểu /responses). Khóa chỉ nằm trong .env hoặc biến môi trường, không bao giờ in ra."""
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class LlmError(Exception):
    """Gọi LLM không được; thông báo không chứa khóa."""


@dataclass(frozen=True)
class Settings:
    base_url: str = ""
    api_key: str = field(default="", repr=False)

    @property
    def configured(self):
        return bool(self.base_url and self.api_key)


def load_settings(env_path=None, environ=None):
    """CLOUD_BASE_URL, CLOUD_API_KEY từ .env rồi biến môi trường (biến môi trường thắng)."""
    path = Path(env_path or ENV_FILE)
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, found, value = line.strip().partition("=")
            if found and not key.startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    values.update(os.environ if environ is None else environ)
    return Settings(values.get("CLOUD_BASE_URL", "").rstrip("/"), values.get("CLOUD_API_KEY", ""))


def http_transport(settings, timeout=600):
    """(body) -> JSON của POST {base_url}/responses."""
    def send(body):
        request = urllib.request.Request(
            f"{settings.base_url}/responses", data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:200].replace(settings.api_key, "***")
            raise LlmError(f"HTTP {error.code} từ {settings.base_url}: {detail}") from error
        except (OSError, ValueError) as error:
            raise LlmError(f"không gọi được {settings.base_url}: {error}") from error
    return send


def reply_text(reply):
    """Phần chữ trả lời trong kết quả /responses."""
    return "".join(part["text"] for output in reply["output"] if output.get("type") == "message"
                   for part in output["content"] if part.get("type") == "output_text")
