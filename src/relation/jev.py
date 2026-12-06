"""Hỏi Jev (dịch vụ của TypeSafe AI) theo lô. Khóa chỉ nằm trong .env hoặc biến môi trường, không bao giờ in ra.

Gửi đi chỉ quy tắc, đoạn văn và hai tên; mã câu hỏi là số thứ tự trong lô. Câu trả lời vào cache ngay khi về, nên
chạy lại hoặc bị ngắt giữa chừng không phải trả tiền lần nữa.
"""
import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.entity.cache import JsonlCache

URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.14.0"
USD_PER_TOKEN = 0.042 / 1_000_000       # giá token vào; token ra không tính tiền
KEY = "TYPE_SAFE_API_KEY"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
BATCH = 100                             # số câu mỗi lần gọi: quy tắc chỉ trả tiền một lần mỗi lần gọi
BATCH_CHARS = 90_000                    # giữ mỗi lần gọi dưới giới hạn ngữ cảnh khi đoạn văn dài
WORKERS = 3
TRIES = 6
RETRIED = (429, 500, 502, 503, 504, 529)


class JevError(Exception):
    """Gọi Jev không được; thông báo không chứa khóa."""


def load_key(env_path=None, environ=None):
    """TYPE_SAFE_API_KEY từ .env rồi biến môi trường (biến môi trường thắng)."""
    path = Path(env_path or ENV_FILE)
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, found, value = line.strip().removeprefix("export ").partition("=")
            if found and not name.startswith("#"):
                values[name.strip()] = value.strip().strip("\"'")
    values.update(os.environ if environ is None else environ)
    if not values.get(KEY):
        raise JevError(f"chưa có {KEY} trong {path} hoặc biến môi trường")
    return values[KEY]


def _wait(headers, attempt):
    try:
        return float(headers.get("retry-after"))
    except (TypeError, ValueError):
        return 2 ** attempt


def http_transport(key, timeout=60, sleep=time.sleep, opener=urllib.request.urlopen):
    """(body) -> JSON trả lời; dịch vụ bận hoặc mất mạng thì thử lại."""
    def send(body):
        request = urllib.request.Request(
            URL, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                     "User-Agent": "relation/1"})
        for attempt in range(TRIES):
            last = attempt == TRIES - 1
            try:
                with opener(request, timeout=timeout) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code in RETRIED and not last:
                    sleep(_wait(error.headers, attempt))
                    continue
                detail = error.read().decode("utf-8", "replace")[:300].replace(key, "***")
                raise JevError(f"Jev trả HTTP {error.code}: {detail}") from None
            except (OSError, ValueError) as error:
                if not last:
                    sleep(2 ** attempt)
                    continue
                raise JevError(f"không gọi được Jev: {str(error).replace(key, '***')}") from None
    return send


def _key(state, question):
    return JsonlCache.key(MODEL, state, question)


def known(questions, state, answers):
    """{mã: (câu trả lời, lúc nhận)} của những câu đã có trong cache."""
    found = {name: answers.get(_key(state, question)) for name, question in questions.items()}
    return {name: (value["answer"], value["at"]) for name, value in found.items() if value is not None}


def _batches(todo):
    """todo: {khóa cache: câu hỏi} -> các lô [(khóa, câu hỏi)], không quá BATCH câu và BATCH_CHARS chữ."""
    batch, size = [], 0
    for key, question in todo.items():
        length = len(json.dumps(question, ensure_ascii=False)) + 12             # cộng mã câu và dấu ngăn
        if batch and (len(batch) == BATCH or size + length > BATCH_CHARS):
            yield batch
            batch, size = [], 0
        batch.append((key, question))
        size += length
    if batch:
        yield batch


def spent(calls):
    """{bước: số token vào đã trả tiền}, theo sổ các lần gọi."""
    found = Counter()
    for call in calls.values.values():
        found[call["stage"]] += call["tokens"]
    return dict(found)


def spent_by_profile(calls, unnamed):
    """{hồ sơ: {bước: số token vào đã trả tiền}}; lần gọi không ghi hồ sơ (sổ cũ) tính cho unnamed."""
    found = {}
    for call in calls.values.values():
        steps = found.setdefault(call.get("profile", unnamed), Counter())
        steps[call["stage"]] += call["tokens"]
    return {name: dict(steps) for name, steps in found.items()}


def ask(questions, state, send, answers, calls, stage, now, progress=None, profile=None):
    """{mã: (câu trả lời, lúc nhận)} cho mọi câu trong questions; chỉ gửi những câu chưa có trong answers.

    profile: tên hồ sơ quan hệ, ghi vào sổ để chia tiền theo hồ sơ; None thì sổ giữ nguyên dạng cũ."""
    todo = {}
    for question in questions.values():
        key = _key(state, question)
        if answers.get(key) is None:
            todo[key] = question
    batches = list(_batches(todo))

    def run(batch):
        return send({"model": MODEL, "state": state,
                     "questions": {f"q{number}": question for number, (_, question) in enumerate(batch)}})

    failure, done = None, 0
    with ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(run, batch): batch for batch in batches}
        for future in as_completed(futures):
            if future.cancelled():
                continue
            try:
                reply = future.result()
            except JevError as error:
                failure = failure or error
                for waiting in futures:
                    waiting.cancel()
                continue
            batch, at = futures[future], now()
            found = reply.get("answers") or {}
            received = {key: {"answer": found[f"q{number}"], "at": at}
                        for number, (key, _) in enumerate(batch) if f"q{number}" in found}
            answers.put(received)
            tokens = (reply.get("usage") or {}).get("input_tokens", 0)
            call = {"stage": stage, "tokens": tokens, "questions": len(batch), "at": at}
            if profile:
                call["profile"] = profile
            calls.put({JsonlCache.key(stage, at, sorted(key for key, _ in batch)): call})
            if len(received) < len(batch):
                failure = failure or JevError(f"Jev trả thiếu câu trả lời: {len(batch) - len(received)} câu")
            done += len(received)
            if progress:
                progress(done, len(todo))
    if failure:
        raise failure
    return known(questions, state, answers)
