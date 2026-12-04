import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.entity import cache, llm, verify
from src.entity.tests import support

RECORD = support.record("secret-id-1", "NSND Mỹ Uyên", "Mỹ Uyên tên đầy đủ Đặng Thụy Mỹ Uyên. Học sinh yêu quý bà.",
                        aliases=["Uyên Mỹ"], dang="Danh nhân", aka=["M. Uyên"])


def person(name, *others, kind="real"):
    return {"name": name, "other_names": list(others), "kind": kind}


def reply(*items):
    content = {"items": [{"i": i, "unsure": False, "note": "", "persons": persons} for i, persons in enumerate(items)]}
    return {"output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(content)}]}]}


def echo(people_of):
    """Transport giả: trả người theo tên bản ghi trong câu hỏi; ghi lại câu hỏi."""
    sent = []

    def send(body):
        sent.append(body)
        lines = [json.loads(line) for line in body["input"][1]["content"].splitlines()]
        return reply(*[people_of.get(line["name"], []) for line in lines])
    send.sent = sent
    return send


class Question(unittest.TestCase):
    def test_full_context_is_sent_but_not_the_record_id_or_model_output(self):
        body = verify.request_body("cx/m", "medium", [verify.payload(RECORD, frozenset())])
        question = body["input"][1]["content"]
        for value in ("NSND Mỹ Uyên", "Đặng Thụy Mỹ Uyên", "Uyên Mỹ", "M. Uyên", "Danh nhân", "B › Nhóm › Con"):
            self.assertIn(value, question)
        self.assertNotIn("secret-id-1", json.dumps(body, ensure_ascii=False))
        self.assertEqual((body["model"], body["reasoning"]["effort"], body["text"]["format"]["strict"]),
                         ("cx/m", "medium", True))

    def test_a_mismatched_description_is_not_sent(self):
        found = verify.payload(RECORD, frozenset({"name_description_mismatch"}))
        self.assertEqual(found["description"], "")


class Answer(unittest.TestCase):
    def test_names_that_are_not_in_the_text_are_dropped(self):
        payloads = [verify.payload(RECORD, frozenset())]
        found = verify.parse_reply(reply([person("Đặng Thụy Mỹ Uyên", "Mỹ Uyên", "Người Bịa"), person("Ai Đó")]),
                                   payloads)[0]
        self.assertEqual([(p["name"], p["other_names"], p["in_record_name"]) for p in found["persons"]],
                         [("Đặng Thụy Mỹ Uyên", ["Mỹ Uyên"], True)])
        self.assertEqual(found["dropped"], ["Người Bịa", "Ai Đó"])

    def test_answers_are_cached_and_a_failed_call_is_retried_then_left_unanswered(self):
        records = [RECORD, support.record("b", "Trấn Thành hát")]
        send = echo({"Trấn Thành hát": [person("Trấn Thành")]})
        store = cache.JsonlCache()
        found, stats = verify.ask(records, {}, store, "cx/m", "medium", send, batch=1, workers=2)
        self.assertEqual((sorted(found), stats["calls"], found["b"]["persons"][0]["name"]),
                         (["b", "secret-id-1"], 2, "Trấn Thành"))
        again, stats = verify.ask(records, {}, store, "cx/m", "medium", send, batch=1, workers=2)
        self.assertEqual((again, stats["calls"], stats["cached"]), (found, 0, 2))

        def broken(body):
            raise llm.LlmError("HTTP 500")
        found, stats = verify.ask(records, {}, cache.JsonlCache(), "cx/m", "medium", broken, batch=2, workers=1)
        self.assertEqual((found, stats["calls"], stats["unanswered"]), ({}, verify.ATTEMPTS, 2))
        self.assertIn("HTTP 500", stats["error"])


class Scoring(unittest.TestCase):
    PEOPLE = [{"name": "Đặng Thụy Mỹ Uyên", "other_names": ["Mỹ Uyên"]}, {"name": "Trần Hiếu", "other_names": []},
              {"name": "Lê An", "other_names": []}]

    def test_each_node_is_correct_extra_cut_wrong_or_a_person_is_missed(self):
        found = verify.judge(self.PEOPLE, ["NSND Mỹ Uyên", "Đặng Thụy Mỹ Uyên", "Đặng Thụy", "Học sinh", "Trần Hiếu"])
        self.assertEqual(found["correct"], ["NSND Mỹ Uyên", "Trần Hiếu"])
        self.assertEqual(found["duplicate"], ["Đặng Thụy Mỹ Uyên"])
        self.assertEqual(found["boundary"], ["Đặng Thụy"])
        self.assertEqual(found["wrong"], ["Học sinh"])
        self.assertEqual(found["missed"], ["Lê An"])

    def test_totals_use_the_random_part_and_skip_unsure_records(self):
        answers = {"a": {"persons": [{"name": "Lê An", "other_names": [], "in_record_name": True}], "unsure": False},
                   "b": {"persons": [], "unsure": False}, "c": {"persons": [], "unsure": True},
                   "d": {"persons": [{"name": "Lê Bá", "other_names": [], "in_record_name": False}], "unsure": False}}
        manifest = {"random": ["a", "b", "c"], "disagreement": ["d"]}
        outputs = {"m": {"a": {"names": ["Lê An", "Mẹ"], "is_person_record": True},
                         "b": {"names": [], "is_person_record": True},
                         "c": {"names": ["Rác"], "is_person_record": False},
                         "d": {"names": ["Lê Bá"], "is_person_record": False}}}
        [row], errors = verify.score(manifest, answers, outputs)
        self.assertEqual((row["records"], row["unsure"], row["nodes"], row["correct"], row["wrong"]), (2, 1, 2, 1, 1))
        self.assertEqual((row["persons"], row["found"], row["precision"], row["recall"]), (1, 1, 0.5, 1.0))
        self.assertEqual((row["type_correct"], row["hard_exact"], row["hard_total"]), (1, 1, 1))
        self.assertIn({"variant": "m", "record_id": "a", "wrong": ["Mẹ"]},
                      [{k: e[k] for k in ("variant", "record_id", "wrong")} for e in errors])


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        support.fake_models(self)
        self.ws = support.Workspace(tmp.name)
        for model, publish in (("nlphust", "--no-publish"), ("gliner", "--no-publish"), ("combined", "--no-publish")):
            self.assertEqual(self.ws.run("build", "--model", model, publish)[0], 0)
        self.assertEqual(self.ws.run("sample-labels", "--random", "4", "--disagreement", "2")[0], 0)
        people = {"Nguyễn Văn An": [person("Nguyễn Văn An"), person("Lê Lợi")], "Trường THPT Ví Dụ": [person("Lê Lợi")],
                  "Đám cưới Trấn Thành và Hari Won": [person("Trấn Thành"), person("Hari Won")],
                  "Bà Cụ Lan tập yoga": [person("Cụ Lan", "Bà Cụ Lan")]}
        self.send = echo(people)
        settings = llm.Settings("http://router.invalid/v1", "khóa-bí-mật")
        for target, name, value in ((verify, "transport_for", lambda s: self.send), (llm, "load_settings", lambda: settings)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_llm_answers_score_every_version_and_never_become_human_labels(self):
        code, text = self.ws.run("verify", "--llm-model", "cx/a", "--second", "cx/b")
        self.assertEqual(code, 0, text)
        summary = json.loads((self.ws.out / "entity" / "verify" / "cx-a.summary.json").read_text(encoding="utf-8"))
        self.assertEqual([r["variant"] for r in summary["variants"]],
                         ["nlphust", "gliner", "combined", "combined_filtered"])
        self.assertEqual(summary["second"]["model"], "cx/b")
        self.assertEqual(summary["second"]["agreement"]["recall"], 1.0)
        self.assertTrue((self.ws.out / "entity" / "verify" / "cx-a.answers.jsonl").is_file())
        for name in ("labels.jsonl", "person_names.jsonl", "unsure.jsonl"):
            self.assertFalse((self.ws.eval / name).exists())
        self.assertNotIn("khóa-bí-mật", text)

    def test_without_router_settings_the_command_says_what_is_missing(self):
        with mock.patch.object(llm, "load_settings", lambda: llm.Settings()):
            code, text = self.ws.run("verify")
        self.assertEqual(code, 1)
        self.assertIn("CLOUD_BASE_URL", text)


if __name__ == "__main__":
    unittest.main()
