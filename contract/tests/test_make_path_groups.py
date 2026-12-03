import csv
import json
import tempfile
import unittest
from pathlib import Path

from contract import make_path_groups as mpg


def record(path, description=None, attrs_description=None):
    attrs = {}
    if path is not None:
        attrs["path"] = path
    if attrs_description:
        attrs["description"] = attrs_description
    return {"id": "x", "canonical_name": "x", "description": description, "attrs": attrs, "aliases": []}


class BuildPathGroups(unittest.TestCase):
    def test_counts_per_level1_level2_with_both_description_fields(self):
        rows = mpg.build_path_groups([
            record("B › A › a1 › deep", description="d"),
            record("B › A › a1", attrs_description="d"),
            record("B › A › a2 › deep"),
            record(None),
        ])
        got = [(r["level1"], r["level2"], r["record_count"], r["with_description"], r["node_type"]) for r in rows]
        self.assertEqual(got, [
            ("", "", 1, 0, "unknown"),
            ("A", "a1", 2, 2, "unknown"),
            ("A", "a2", 1, 0, "unknown"),
        ])


class RunOnFile(unittest.TestCase):
    def test_rerun_keeps_node_types_filled_by_the_team(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp, "d.jsonl"), Path(tmp, "g.csv")
            data.write_text(json.dumps(record("B › A › a1"), ensure_ascii=False) + "\n", encoding="utf-8")
            mpg.main(data, out)
            out.write_text(out.read_text(encoding="utf-8").replace("unknown", "Person"), encoding="utf-8")
            mpg.main(data, out)
            with out.open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["node_type"] for r in rows], ["Person"])


if __name__ == "__main__":
    unittest.main()
