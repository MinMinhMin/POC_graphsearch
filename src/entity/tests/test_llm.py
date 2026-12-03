import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import cache, llm
from src.entity.tests import support

SETTINGS = llm.Settings("http://llm.invalid/v1", "khóa-bí-mật")


def reply(items):
    text = json.dumps({"items": items}, ensure_ascii=False)
    return {"output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": text}]}]}


def asked(body):
    """Các dòng dữ liệu trong một yêu cầu."""
    return [json.loads(line) for line in body["input"][-1]["content"].splitlines() if line.startswith("{")]


class Transport:
    def __init__(self, answer=None):
        self.bodies = []
        self.answer = answer or (lambda rows: [
            {"i": r["i"], "type": "Person", "certain": True, "reason": r["name"]} for r in reversed(rows)])

    def __call__(self, body):
        self.bodies.append(body)
        return reply(self.answer(asked(body)))


def items(count, prefix="rec"):
    return [{"id": f"{prefix}-{i}", "name": f"Tên {i}", "path": "B › x › y", "dang": "", "description": ""}
            for i in range(count)]


class Classify(unittest.TestCase):
    def setUp(self):
        self.store = cache.JsonlCache(None)

    def adjudicator(self, transport, **options):
        return llm.Adjudicator(SETTINGS, self.store, transport, **options)

    def test_verdicts_follow_the_index_not_the_order(self):
        found = self.adjudicator(Transport()).classify(items(3))
        self.assertEqual({k: v["reason"] for k, v in found.items()},
                         {"rec-0": "Tên 0", "rec-1": "Tên 1", "rec-2": "Tên 2"})

    def test_request_body(self):
        transport = Transport()
        self.adjudicator(transport).classify(items(2))
        body = transport.bodies[0]
        self.assertNotIn("rec-", json.dumps(body))
        self.assertNotIn(SETTINGS.api_key, json.dumps(body))
        self.assertEqual(body["model"], "cx/gpt-6.1-terra")
        self.assertEqual(body["reasoning"], {"effort": "medium"})
        self.assertEqual(body["text"]["format"]["type"], "json_schema")

    def test_uncertain_verdict_gives_no_signal(self):
        self.assertIsNone(llm.llm_signal({"type": "Person", "certain": False}))
        self.assertIsNone(llm.llm_signal(None))
        self.assertEqual(set(llm.llm_signal({"type": "Person", "certain": True}).types), {"Person"})

    def test_bad_replies_give_no_verdict_and_are_not_cached(self):
        def boom(body):
            raise OSError("9router tắt")
        cases = {
            "lỗi mạng": boom,
            "không phải JSON": lambda body: {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "xin lỗi"}]}]},
            "thiếu mục": lambda body: reply([]),
            "chỉ số ngoài khoảng": lambda body: reply([{"i": 9, "type": "Person", "certain": True, "reason": ""}]),
            "loại lạ": lambda body: reply([{"i": 0, "type": "Admin", "certain": True, "reason": ""}]),
            "certain không phải bool": lambda body: reply([{"i": 0, "type": "Person", "certain": "yes", "reason": ""}]),
        }
        for name, transport in cases.items():
            with self.subTest(name):
                adjudicator = self.adjudicator(transport)
                self.assertEqual(adjudicator.classify(items(1)), {})
                self.assertEqual(adjudicator.stats["failed"], 1)
                self.assertEqual(self.store.values, {})

    def test_cached_answers_are_not_asked_again(self):
        self.adjudicator(Transport()).classify(items(2))
        transport = Transport()
        self.assertEqual(len(self.adjudicator(transport).classify(items(2))), 2)
        self.assertEqual(transport.bodies, [])
        self.assertEqual(len(self.adjudicator(None).classify(items(3))), 2)      # chỉ đọc cache

    def test_call_budget(self):
        transport = Transport()
        adjudicator = self.adjudicator(transport, max_calls=1)
        found = adjudicator.classify(items(llm.TYPE_BATCH + 4))
        self.assertEqual(len(found), llm.TYPE_BATCH)
        self.assertEqual((adjudicator.stats["calls"], adjudicator.stats["over_budget"]), (1, 4))

    def test_stops_after_repeated_failures(self):
        calls = []

        def boom(body):
            calls.append(1)
            raise OSError("tắt")
        adjudicator = self.adjudicator(boom, max_calls=100)
        adjudicator.classify(items(llm.TYPE_BATCH * 6))
        self.assertEqual(len(calls), 3)
        self.assertIn("tắt", adjudicator.last_error)

    def test_identical_questions_are_asked_once_and_replayed_alike(self):
        first = items(1)[0]
        others = [dict(row, name=f"Khác {row['id']}") for row in items(llm.TYPE_BATCH, "other")]
        questions = [first, dict(first, id="twin"), *others, dict(first, id="late")]
        transport = Transport(lambda rows: [
            {"i": r["i"], "type": "Person", "certain": True, "reason": f"mục {r['i']}"} for r in rows])
        online = self.adjudicator(transport, max_calls=1).classify(questions)
        sent = [row["name"] for body in transport.bodies for row in asked(body)]
        self.assertEqual(len(sent), len(set(sent)))
        self.assertEqual([online[key]["reason"] for key in ("rec-0", "twin", "late")], ["mục 0"] * 3)
        self.assertEqual(llm.Adjudicator(SETTINGS, self.store, None).classify(questions), online)

    def test_pairs(self):
        transport = Transport(lambda rows: [{"i": 0, "verdict": "same", "reason": "cùng năm sinh"}])
        pair = {"id": "p1", "a": {"name": "A", "path": "", "description": "x"},
                "b": {"name": "A", "path": "", "description": "y"}}
        found = self.adjudicator(transport).same_entity([pair])
        self.assertEqual(found["p1"]["verdict"], "same")
        self.assertEqual(transport.bodies[0]["reasoning"], {"effort": "high"})


class Settings(unittest.TestCase):
    def test_env_file_without_trailing_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("# x\nCLOUD_BASE_URL=http://localhost:20128/v1\nCLOUD_API_KEY='abc'", encoding="utf-8")
            found = llm.load_settings(path, {})
            self.assertEqual((found.base_url, found.api_key, found.configured),
                             ("http://localhost:20128/v1", "abc", True))
            self.assertNotIn("abc", repr(found))
            override = llm.load_settings(path, {"ENTITY_LLM_MODEL": "cx/other", "ENTITY_LLM_TYPE_EFFORT": "low"})
            self.assertEqual((override.model, override.type_effort), ("cx/other", "low"))

    def test_missing_key_is_not_configured(self):
        self.assertFalse(llm.load_settings(Path("/không/có/.env"), {}).configured)


class BuildWithLlm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        extra = support.record("g7", "Phơi lúa Ví Dụ", dang="Danh thức")        # C không liên quan người
        records = (support.record("a0", "Phơi ngô", support.HOME, dang="Danh thức"), *support.RECORDS, extra)
        self.ws = support.Workspace(tmp.name, records=records)
        self.env = Path(tmp.name) / ".env"
        self.env.write_text("CLOUD_BASE_URL=http://llm.invalid/v1\nCLOUD_API_KEY=k\n", encoding="utf-8")
        self.transport = Transport(lambda rows: [
            {"i": r["i"], "type": "Organization" if "Ban nhạc" in r["name"] else "Activity", "certain": True,
             "reason": "thử"} for r in rows])
        patcher = mock.patch.object(llm, "http_transport", lambda *a, **k: self.transport)
        patcher.start()
        self.addCleanup(patcher.stop)

    def build(self, mode, *extra):
        code, text = self.ws.run("build", "--no-model", "--llm", mode, "--env", str(self.env), *extra)
        self.assertEqual(code, 0, text)
        return text

    def levels(self):
        return {r["record_id"]: (r["node_type"], r["type_level"]) for r in self.ws.rows("out/entity/records.jsonl")}

    def test_only_conflicts_are_asked_people_first(self):
        self.build("on")
        names = [row["name"] for body in self.transport.bodies for row in asked(body)]
        self.assertEqual(names, ["Ban nhạc Ví Dụ", "Phơi lúa Ví Dụ", "Phơi ngô"])
        self.assertEqual(self.levels()["c3"], ("Organization", "L"))
        self.assertEqual(self.levels()["a0"], ("Activity", "L"))       # LLM đứng về phía group
        self.assertEqual(self.levels()["g7"], ("Person", "C"))         # LLM chọn loại không ai khác nêu
        self.assertEqual(self.levels()["a1"], ("Person", "E2"))

    def sample(self, *extra):
        return self.ws.run("sample", "--eval", str(self.ws.eval), *extra)

    def test_level_l_is_sampled_only_after_every_question_is_answered(self):
        self.build("on")
        self.ws.write_records((*support.RECORDS, support.record("a0", "Phơi ngô", support.HOME, dang="Danh thức"),
                               support.record("h8", "Phơi sắn", support.HOME, dang="Danh thức")))
        self.build("cache")                                            # h8 chưa được hỏi
        code, text = self.sample("--stratum", "Activity/L")
        self.assertEqual(code, 1, text)
        self.assertIn("chưa trả lời", text)
        self.assertFalse((self.ws.eval / "samples").exists())
        code, text = self.sample("--stratum", "Activity/L", "--dev")
        self.assertEqual(code, 0, text)
        code, text = self.sample("--stratum", "Person/E2")             # tầng không phụ thuộc LLM
        self.assertEqual(code, 0, text)
        self.build("on")
        code, text = self.sample("--stratum", "Activity/L")
        self.assertEqual(code, 0, text)

    def test_cache_mode_reproduces_the_online_run_without_calls(self):
        self.build("on")
        first = {n: (self.ws.out / n).read_bytes() for n in ("nodes.jsonl", "id_map.jsonl")}
        self.transport.bodies.clear()
        self.build("cache")
        self.assertEqual(self.transport.bodies, [])
        self.assertEqual({n: (self.ws.out / n).read_bytes() for n in first}, first)

    def test_build_survives_a_dead_router(self):
        def dead(body):
            raise OSError("connection refused")
        self.transport = dead
        text = self.build("on")
        self.assertIn("connection refused", text)
        self.assertEqual(self.levels()["c3"], ("Person", "C"))

    def test_llm_on_needs_settings(self):
        self.env.write_text("", encoding="utf-8")
        with mock.patch.dict("os.environ", {}, clear=True):
            code, text = self.ws.run("build", "--no-model", "--llm", "on", "--env", str(self.env))
        self.assertEqual(code, 1)
        self.assertIn("CLOUD_API_KEY", text)


if __name__ == "__main__":
    unittest.main()
