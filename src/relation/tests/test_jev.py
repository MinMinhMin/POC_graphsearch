"""Hỏi Jev theo lô: khóa, thử lại, cache để không trả tiền hai lần."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from src.entity.cache import JsonlCache
from src.relation import jev


def questions(count, size=0):
    return {f"pair{n}": {"type": "noul", "instructions": f"câu {n}" + "x" * size} for n in range(count)}


class Service:
    """send giả: trả noul = 0.5 cho mọi câu, ghi lại từng lần gọi."""

    def __init__(self, fail_on=()):
        self.bodies, self.fail_on = [], set(fail_on)

    def __call__(self, body):
        self.bodies.append(body)
        if len(self.bodies) in self.fail_on:
            raise jev.JevError("hỏng giữa chừng")
        return {"answers": {key: {"type": "noul", "noul": 0.5} for key in body["questions"]},
                "usage": {"input_tokens": 100 * len(body["questions"])}}


class Asking(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.stores()

    def stores(self):
        self.answers = JsonlCache(self.dir / "answers.jsonl")
        self.calls = JsonlCache(self.dir / "calls.jsonl")

    def ask(self, asked, send):
        return jev.ask(asked, "Quy tắc.", send, self.answers, self.calls, "gate", now=lambda: "2026-12-06T00:00:00")

    def test_questions_go_out_a_hundred_at_a_time_with_the_rule_once_and_without_pair_ids(self):
        service = Service()
        found = self.ask(questions(250), service)
        self.assertEqual(sorted(len(b["questions"]) for b in service.bodies), [50, 100, 100])
        self.assertEqual({(b["model"], b["state"]) for b in service.bodies}, {(jev.MODEL, "Quy tắc.")})
        self.assertNotIn("pair", json.dumps(service.bodies))
        self.assertEqual(len(found), 250)
        self.assertEqual(found["pair7"], ({"type": "noul", "noul": 0.5}, "2026-12-06T00:00:00"))

    def test_long_questions_go_out_in_smaller_batches(self):
        service = Service()
        self.ask(questions(30, size=10_000), service)
        self.assertGreater(len(service.bodies), 3)
        for body in service.bodies:
            self.assertLessEqual(len(json.dumps(body["questions"], ensure_ascii=False)), jev.BATCH_CHARS)

    def test_an_answered_question_is_never_paid_for_again(self):
        self.ask(questions(120), Service())
        self.stores()
        service = Service()
        self.assertEqual(len(self.ask(questions(121), service)), 121)
        self.assertEqual([len(b["questions"]) for b in service.bodies], [1])
        self.assertEqual(jev.spent(self.calls), {"gate": 12100})

    def test_a_failed_batch_keeps_the_answers_of_the_others(self):
        with self.assertRaisesRegex(jev.JevError, "hỏng giữa chừng"):
            self.ask(questions(250), Service(fail_on=[2]))
        self.stores()
        kept = jev.known(questions(250), "Quy tắc.", self.answers)
        self.assertGreaterEqual(len(kept), 100)
        self.assertEqual(sum(jev.spent(self.calls).values()), 100 * len(kept))

    def test_a_reply_missing_an_answer_is_an_error(self):
        with self.assertRaisesRegex(jev.JevError, "thiếu câu trả lời"):
            self.ask(questions(2), lambda body: {"answers": {}, "usage": {"input_tokens": 1}})


class Key(unittest.TestCase):
    def test_the_key_comes_from_the_env_file_and_the_environment_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("# chú thích\nTYPE_SAFE_API_KEY='abc'\n", encoding="utf-8")
            self.assertEqual(jev.load_key(path, {}), "abc")
            self.assertEqual(jev.load_key(path, {"TYPE_SAFE_API_KEY": "xyz"}), "xyz")

    def test_without_a_key_the_error_names_the_variable(self):
        with self.assertRaisesRegex(jev.JevError, "TYPE_SAFE_API_KEY"):
            jev.load_key(Path("/khong/co/.env"), {})


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def refused(code, body=b"", headers=None):
    return urllib.error.HTTPError(jev.URL, code, "x", headers or {}, io.BytesIO(body))


class Transport(unittest.TestCase):
    def send(self, *outcomes):
        """(kết quả, các request, các lần chờ) của một lần gửi, outcomes lần lượt là lỗi hoặc bytes trả lời."""
        seen, slept, left = [], [], list(outcomes)

        def opener(request, timeout):
            seen.append(request)
            found = left.pop(0)
            if isinstance(found, Exception):
                raise found
            return Reply(found)

        send = jev.http_transport("khoa-bi-mat", sleep=slept.append, opener=opener)
        return send({"model": "m"}), seen, slept

    def test_a_busy_service_is_tried_again_after_the_wait_it_asks_for(self):
        reply, seen, slept = self.send(refused(429, headers={"retry-after": "7"}), b'{"answers": {}}')
        self.assertEqual((reply, len(seen), slept), ({"answers": {}}, 2, [7.0]))
        self.assertEqual(seen[0].full_url, jev.URL)
        self.assertEqual(seen[0].get_header("Authorization"), "Bearer khoa-bi-mat")

    def test_a_lost_connection_is_tried_again(self):
        reply, seen, _ = self.send(urllib.error.URLError("mất mạng"), b'{"answers": {}}')
        self.assertEqual(len(seen), 2)

    def test_an_error_never_shows_the_key(self):
        with self.assertRaises(jev.JevError) as caught:
            self.send(refused(401, "sai khóa khoa-bi-mat".encode()))
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("khoa-bi-mat", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
