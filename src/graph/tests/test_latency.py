"""Test đo latency (không cần database)."""
import unittest

from src.graph import latency


class FakeStore:
    last_server_ms = 2.0

    def read(self, cypher, params=None):
        return [cypher]

    def lookup_names(self, keys, types):
        return []

    def stats(self):
        return "stats"


class NoCypherStore:
    def query(self, cypher, params=None):
        return []


class LatencyTest(unittest.TestCase):
    def test_percentile_nearest_rank(self):
        values = list(range(1, 21))  # 1..20
        self.assertEqual(latency.percentile(values, 50), 10)
        self.assertEqual(latency.percentile(values, 95), 19)
        self.assertEqual(latency.percentile([7.0], 95), 7.0)

    def test_summarize(self):
        self.assertIsNone(latency.summarize([]))
        self.assertEqual(latency.summarize([1.0, 3.0, 2.0]), {"n": 3, "p50": 2.0, "p95": 3.0, "mean": 2.0, "max": 3.0})

    def test_timed_store_counts_calls_and_server_time(self):
        timer = latency.Timer()
        store = latency.TimedStore(FakeStore(), timer)
        store.lookup_names([], [])
        self.assertEqual(timer.result()["neo4j_server_ms"], 0.0)  # ngoài bước Cypher: không cộng
        store.server_stage = "neo4j_server_ms"
        self.assertEqual(store.read("RETURN 1"), ["RETURN 1"])
        self.assertEqual(store.stats(), "stats")  # không phải lần gọi được đo
        result = timer.result()
        self.assertEqual(result["db_calls"], 2)
        self.assertEqual(result["neo4j_server_ms"], 2.0)
        self.assertGreaterEqual(result["name_lookup_ms"], 0.0)
        self.assertEqual(set(latency.STAGES) | {"db_calls", "llm_calls"}, set(result))

    def test_timed_store_keeps_missing_methods_missing(self):
        store = latency.TimedStore(NoCypherStore(), latency.Timer())
        self.assertFalse(hasattr(store, "read"))  # engine dựa vào đây để báo backend không chạy Cypher

    def test_timed_client(self):
        timer = latency.Timer()

        class Client:
            def complete_json(self, system, user):
                return {"ok": True}

        self.assertEqual(latency.TimedClient(Client(), timer).complete_json("s", "u"), {"ok": True})
        self.assertIn("llm_ms", timer.ms)


if __name__ == "__main__":
    unittest.main()
