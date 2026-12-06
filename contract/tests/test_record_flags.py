import csv
import unittest
from pathlib import Path

from contract.make_path_groups import read_jsonl

ROOT = Path(__file__).resolve().parents[2]
FLAGS_FILE = ROOT / "contract" / "record_flags.csv"
DATA = ROOT / "data" / "branch_B.jsonl"

FLAGS = {"name_description_mismatch", "name_noise", "test_record", "composite_name"}
NODE_TYPES = {"", "Other"}          # bản ghi đã kiểm tay là không phải một người cụ thể


class RecordFlagsFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(FLAGS_FILE, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            cls.rows = list(reader)
            cls.columns = reader.fieldnames

    def test_columns(self):
        self.assertEqual(self.columns, ["record_id", "flags", "node_type", "reason"])

    def test_ids_unique_and_sorted(self):
        found = [row["record_id"] for row in self.rows]
        self.assertTrue(all(found))
        self.assertEqual(found, sorted(set(found)))

    def test_allowed_values(self):
        for row in self.rows:
            with self.subTest(record_id=row["record_id"]):
                flags = row["flags"].split("|") if row["flags"] else []
                self.assertLessEqual(set(flags), FLAGS)
                self.assertEqual(len(flags), len(set(flags)))
                self.assertIn(row["node_type"], NODE_TYPES)
                self.assertTrue(flags or row["node_type"])
                self.assertTrue(row["reason"].strip())

    @unittest.skipUnless(DATA.is_file(), "không có data/branch_B.jsonl")
    def test_ids_exist_in_data(self):
        known = {record["id"] for record in read_jsonl(DATA)}
        self.assertEqual({row["record_id"] for row in self.rows} - known, set())


if __name__ == "__main__":
    unittest.main()
