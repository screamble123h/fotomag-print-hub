"""Neutral acceptance-fixture layout, no HTTP or production files."""
from pathlib import Path
import hashlib
import tempfile
import unittest

from probe_delivery import inspect_delivery


class DeliveryLayoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name)
        self.originals = self.target / "Исходники"
        self.processed = self.target / "Обработанные JPEG"
        self.originals.mkdir()
        self.processed.mkdir()
        for name in ("order.json", "ЗАКАЗ.txt"):
            (self.target / name).write_text("{}", encoding="utf-8")
        self.payload = b"neutral"
        self.expected = [{"name": "test.pdf", "size": len(self.payload),
                          "sha256": hashlib.sha256(self.payload).hexdigest()}]
        self.original = self.originals / "01_test.pdf"
        self.original.write_bytes(self.payload)

    def check(self):
        return inspect_delivery(self.target, self.expected, "NEUTRAL")["ok"]

    def test_one_correct_original(self):
        self.assertTrue(self.check())

    def test_only_in_root_fails(self):
        self.original.rename(self.target / self.original.name)
        self.assertFalse(self.check())

    def test_duplicate_in_root_or_processed_fails(self):
        for folder in (self.target, self.processed):
            with self.subTest(folder=folder.name):
                duplicate = folder / self.original.name
                duplicate.write_bytes(self.payload)
                self.assertFalse(self.check())
                duplicate.unlink()

    def test_renamed_duplicate_in_originals_fails(self):
        (self.originals / "renamed").write_bytes(self.payload)
        self.assertFalse(self.check())


if __name__ == "__main__":
    unittest.main()
