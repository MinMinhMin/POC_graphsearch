"""Đo latency của luồng hỏi đáp: câu hỏi -> phân tích -> tìm node -> Cypher trên Neo4j.

Một câu hỏi (engine.answer) trả timings, tính bằng ms:
  total_ms        cả câu hỏi, từ lúc nhận tới lúc có kết quả
  parse_ms        phân tích câu hỏi (gồm LLM và tra tên trong database của bộ luật)
  llm_ms          riêng thời gian chờ endpoint LLM (0 khi dùng luật)
  resolve_ms      chọn node xuất phát, tìm người trùng tên gốc, đọc node xuất phát
  cypher_ms       chạy câu Cypher trả lời, đo ở app (gồm mạng và driver)
  neo4j_server_ms phần của cypher_ms do Neo4j server tự báo (lập kế hoạch + chạy + trả kết quả)
  name_lookup_ms  tổng thời gian các lần tra tên trên database (nằm trong parse_ms và resolve_ms)
  db_calls        số lần gọi database
  llm_calls       số lần gọi endpoint LLM

bench() chạy lặp một danh sách câu hỏi và tổng hợp p50, p95, trung bình, lớn nhất theo từng bước.
"""
import math
import statistics
import time
from contextlib import contextmanager

STAGES = ("total_ms", "parse_ms", "llm_ms", "resolve_ms", "cypher_ms", "neo4j_server_ms", "name_lookup_ms")
STAGE_LABELS = {
    "total_ms": "Tổng", "parse_ms": "Phân tích câu hỏi", "llm_ms": "Trong đó LLM",
    "resolve_ms": "Tìm node xuất phát", "cypher_ms": "Chạy Cypher", "neo4j_server_ms": "Trong đó Neo4j server",
    "name_lookup_ms": "Tra tên trên database",
}
NAME_CALLS = {"lookup_names", "search_names"}
DB_CALLS = NAME_CALLS | {"read", "query"}


class Timer:
    """Cộng dồn thời gian (ms) theo tên."""

    def __init__(self):
        self.ms = {}
        self.calls = 0
        self.llm_calls = 0

    def add(self, name, ms):
        self.ms[name] = self.ms.get(name, 0.0) + ms

    @contextmanager
    def stage(self, name):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.add(name, (time.perf_counter() - start) * 1000)

    def result(self):
        out = {name: round(self.ms.get(name, 0.0), 2) for name in STAGES}
        out["db_calls"] = self.calls
        out["llm_calls"] = self.llm_calls
        return out


class TimedStore:
    """Bọc store: đo các lần gọi database, giữ nguyên mọi thuộc tính khác (kể cả hasattr(store, "read"))."""

    def __init__(self, store, timer):
        self._store, self._timer = store, timer
        self.server_stage = None  # tên bước đang cộng thời gian Neo4j server, None thì không cộng

    def __getattr__(self, name):
        value = getattr(self._store, name)
        if name not in DB_CALLS or not callable(value):
            return value

        def call(*args, **kwargs):
            start = time.perf_counter()
            try:
                return value(*args, **kwargs)
            finally:
                self._timer.calls += 1
                if name in NAME_CALLS:
                    self._timer.add("name_lookup_ms", (time.perf_counter() - start) * 1000)
                server = getattr(self._store, "last_server_ms", None)
                if self.server_stage and server is not None:
                    self._timer.add(self.server_stage, server)
        return call


class TimedClient:
    """Bọc client LLM: cộng thời gian chờ endpoint vào llm_ms."""

    def __init__(self, client, timer):
        self._client, self._timer = client, timer

    def complete_json(self, system, user):
        self._timer.llm_calls += 1
        with self._timer.stage("llm_ms"):
            return self._client.complete_json(system, user)

    def complete_json_meta(self, system, user, top_logprobs=5):
        self._timer.llm_calls += 1
        with self._timer.stage("llm_ms"):
            if hasattr(self._client, "complete_json_meta"):
                return self._client.complete_json_meta(system, user, top_logprobs=top_logprobs)
            return self._client.complete_json(system, user), None


def percentile(values, q):
    """Phân vị theo hạng gần nhất (nearest-rank): p95 của 20 lần đo là lần chậm thứ 19."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q / 100 * len(ordered)) - 1)]


def summarize(values):
    if not values:
        return None
    return {"n": len(values), "p50": round(percentile(values, 50), 2), "p95": round(percentile(values, 95), 2),
            "mean": round(statistics.fmean(values), 2), "max": round(max(values), 2)}


def bench(store, ontology, questions, client=None, mode="rank", repeats=5, warmup=1, limit=50, progress=None):
    """Chạy mỗi câu hỏi warmup lần (bỏ qua) rồi repeats lần; tổng hợp theo câu và theo bước.

    Lần chạy đầu thường chậm hơn vì Neo4j phải lập kế hoạch cho câu Cypher mới; warmup tách phần đó ra
    và được báo riêng ở cold_total_ms.
    """
    from src.graph import engine
    per_question, pooled = [], {stage: [] for stage in STAGES}
    for i, question in enumerate(questions):
        runs, cold, status = [], None, None
        for attempt in range(warmup + repeats):
            out = engine.answer(question, store, ontology, client, mode, limit=limit, learn=False)
            status = out["status"]
            if attempt == 0:
                cold = out["timings"]["total_ms"]
            if attempt >= warmup:
                runs.append(out["timings"])
        stages = {stage: summarize([r[stage] for r in runs]) for stage in STAGES}
        for stage in STAGES:
            pooled[stage].extend(r[stage] for r in runs)
        per_question.append({"question": question, "status": status, "cold_total_ms": cold,
                             "db_calls": runs[-1]["db_calls"] if runs else None, "stages": stages,
                             "parser": out["plan"]["parser"] if out.get("plan") else None,
                             "hops": len(out["plan"]["chain"]) if out.get("plan") else None})
        if progress:
            progress(i + 1, len(questions))
    return {"mode": mode, "repeats": repeats, "warmup": warmup, "questions": per_question,
            "overall": {stage: summarize(values) for stage, values in pooled.items()}}
