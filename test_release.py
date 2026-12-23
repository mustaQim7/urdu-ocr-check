"""Exercise the actual single-file download in a clean directory."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from ocrcheck import __version__

ROOT = Path(__file__).resolve().parent


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "آزمائش sample"
        cls.folder.mkdir()
        cls.bundle = cls.folder / "urdu-ocr-check.pyz"
        cls.build(cls.bundle)

    @classmethod
    def build(cls, path):
        subprocess.run([sys.executable, "-I", str(ROOT / "build_pyz.py"), str(path)],
                       cwd=cls.folder, stdout=subprocess.PIPE, check=True, timeout=30)

    def run_app(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-I", str(self.bundle), *args], cwd=self.folder,
            capture_output=True, timeout=30, encoding="utf-8"
        )
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_release_has_only_expected_files(self):
        with zipfile.ZipFile(self.bundle) as archive:
            self.assertIsNone(archive.testzip())
            self.assertCountEqual(archive.namelist(), ["ocrcheck.py", "__main__.py", "LICENSE"])
            for name in archive.namelist():
                self.assertEqual(archive.read(name), (ROOT / name).read_bytes())

    def test_repeated_build_is_identical(self):
        other = self.folder / "copy.pyz"
        self.build(other)
        self.assertEqual(hashlib.sha256(other.read_bytes()).digest(),
                         hashlib.sha256(self.bundle.read_bytes()).digest())

    def test_help_and_version(self):
        self.assertEqual(__version__, "0.5.0")
        self.assertIn("--json", self.run_app("--help").stdout)
        self.assertEqual(self.run_app("--version").stdout.strip(), "Urdu OCR Check 0.5.0")

    def test_demo_without_source_directory(self):
        result = self.run_app("--json", "--demo")
        self.assertEqual(result.stderr, "")
        demo = json.loads(result.stdout)
        self.assertEqual((demo["cer"], demo["wer"], demo["blank_lines"]), (.375, .75, [3]))

    def test_literal_option_filenames(self):
        (self.folder / "--demo").write_bytes(b"abc")
        (self.folder / "--json").write_bytes(b"abd")
        result = self.run_app("--json", "--", "--demo", "--json")
        self.assertEqual(json.loads(result.stdout)["char_edits"], 1)

    def test_readonly_inputs(self):
        ref, pred = self.folder / "ریفرنس.txt", self.folder / "نتیجہ.txt"
        for p, word in ((ref, "کتاب"), (pred, "كتاب")):
            p.write_text(word, encoding="utf-8")
        before = [p.read_bytes() for p in (ref, pred)]
        result = self.run_app(str(ref), "--json", str(pred))
        self.assertEqual(json.loads(result.stdout)["variant_lines"], [1])
        self.assertEqual(before, [p.read_bytes() for p in (ref, pred)])

    def test_reject_invalid_input(self):
        result = self.run_app("a-secret-name", "b-secret-name", "--json", code=2)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("secret", result.stderr)
        self.assertIn("reference", result.stderr)
