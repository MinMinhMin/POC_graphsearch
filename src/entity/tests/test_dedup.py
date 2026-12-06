import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.entity import dedup
from src.entity.__main__ import main


def record(key, name="Lê Văn Tiết", description="Lê Văn Tiết là tuyển thủ bóng bàn.", aliases=(), **attrs):
    return {"id": key, "canonical_name": name, "description": description,
            "attrs": {"path": "B › A › a", **attrs}, "aliases": list(aliases)}


def held(source):
    return {"g500k_hold": {"source_entity_id": source}, "refresh": {"frozen": True}}


class FindCopies(unittest.TestCase):
    def test_copy_with_hold_marks_is_removed_and_the_original_kept(self):
        self.assertEqual(dedup.find_copies([record("a", **held("b")), record("b")]), {"a": "b"})

    def test_spacing_html_entities_and_empty_values_do_not_make_records_differ(self):
        records = [record("a", brand=None, aka=[]),
                   record("b", name="Lê Văn Tiết ", description="Lê Văn Tiết là tuyển thủ bóng&#32;bàn. ")]
        self.assertEqual(dedup.find_copies(records), {"b": "a"})

    def test_a_different_description_path_or_alias_is_not_a_copy_even_with_a_pointer(self):
        singer = "Ca sĩ Thanh Lan."
        records = [record("a", description="Đảo Thanh Lân.", **held("b")), record("b", description=singer),
                   record("c", description=singer, path="B › A › khác"),
                   record("d", description=singer, aliases=["Lan"])]
        self.assertEqual(dedup.find_copies(records), {})

    def test_without_a_pointer_the_smallest_id_is_kept(self):
        self.assertEqual(dedup.find_copies([record("c"), record("a"), record("b")]), {"b": "a", "c": "a"})

    def test_records_without_description_are_copies_when_everything_else_matches(self):
        self.assertEqual(dedup.find_copies([record("a", description=None), record("b", description="")]), {"b": "a"})

    def test_a_protected_id_is_never_removed(self):
        records = [record("a"), record("b", **held("a"))]
        self.assertEqual(dedup.find_copies(records, protected={"b"}), {"a": "b"})
        self.assertEqual(dedup.find_copies(records, protected={"a", "b"}), {})


class Command(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.data, self.original = root / "data.jsonl", root / "data.original.jsonl"
        self.map, self.keep = root / "duplicates.csv", root / "fixtures.jsonl"
        other = record("c", name="Người khác", description="Người khác hẳn.")
        # khoảng trắng riêng trong JSON để thấy dòng giữ lại được chép nguyên văn
        self.lines = [json.dumps(record("b", **held("a")), ensure_ascii=False),
                      json.dumps(record("a"), ensure_ascii=False, separators=(",", ":")),
                      json.dumps(other, ensure_ascii=False)]
        self.text = "".join(line + "\n" for line in self.lines)
        self.data.write_text(self.text, encoding="utf-8")

    def run_dedup(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(["dedup", "--data", str(self.data), "--original", str(self.original),
                         "--map", str(self.map), "--keep", str(self.keep)])
        return code, output.getvalue()

    def test_writes_a_backup_the_filtered_data_and_the_map(self):
        code, output = self.run_dedup()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.original.read_text(encoding="utf-8"), self.text)
        self.assertEqual(self.data.read_text(encoding="utf-8"), self.lines[1] + "\n" + self.lines[2] + "\n")
        self.assertEqual(self.map.read_text(encoding="utf-8"), "removed_id,kept_id\nb,a\n")

    def test_a_second_run_reads_the_original_and_gives_the_same_files(self):
        self.run_dedup()
        first = self.data.read_bytes(), self.map.read_bytes(), self.original.read_bytes()
        code, output = self.run_dedup()
        self.assertEqual(code, 0, output)
        self.assertEqual((self.data.read_bytes(), self.map.read_bytes(), self.original.read_bytes()), first)

    def test_ids_used_by_the_keep_file_stay(self):
        self.keep.write_text(json.dumps(record("b")) + "\n", encoding="utf-8")
        self.run_dedup()
        self.assertEqual(self.map.read_text(encoding="utf-8"), "removed_id,kept_id\na,b\n")

    def test_data_without_copies_is_left_alone(self):
        self.data.write_text(self.lines[2] + "\n", encoding="utf-8")
        code, output = self.run_dedup()
        self.assertEqual(code, 0, output)
        self.assertFalse(self.original.exists())
        self.assertFalse(self.map.exists())

    def test_new_data_next_to_an_old_backup_is_not_overwritten(self):
        self.run_dedup()
        newer = self.text + json.dumps(record("d", name="Bản mới"), ensure_ascii=False) + "\n"
        self.data.write_text(newer, encoding="utf-8")
        code, output = self.run_dedup()
        self.assertEqual(code, 1, output)
        self.assertEqual(self.data.read_text(encoding="utf-8"), newer)


if __name__ == "__main__":
    unittest.main()
