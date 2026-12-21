"""Regression tests for real CLI input, scoring, and the public Python API."""
import io
import json
import random
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from ocrcheck import distance, evaluate, main


class ScoringTests(unittest.TestCase):
    def test_text_is_one_line_not_one_line_per_character(self):
        self.assertEqual(evaluate("کل", "کم"), evaluate(["کل"], ["کم"]))
        self.assertEqual(evaluate("پانی", "")["blank"], 1)

    def test_multiline_strings(self):
        self.assertEqual(evaluate("سلام\r\nدنیا\r\n", "سلام\n\n"),
                         evaluate(["سلام", "دنیا"], ["سلام", ""]))

    def test_blank_lines_and_all_diagnostics(self):
        report = evaluate(["خ", "ب", "ا", "ک", "ت"], ["", " \t", "ا\u200c", "ك", "ت"])
        self.assertEqual(report["blank_lines"], [1, 2])
        self.assertEqual(report["variant_lines"], [4])
        self.assertEqual(report["format_control_lines"], [3])
        self.assertEqual(report["mismatch_lines"], [1, 2, 3, 4])
        self.assertEqual(report["blank"], 2)

    def test_aggregate_counts_are_not_truncated(self):
        report = evaluate(("م" for _ in range(2000)), ("" for _ in range(2000)))
        self.assertEqual(report["blank_lines"], list(range(1, 11)))
        self.assertEqual(report["blank"], 2000)
        self.assertEqual((report["char_edits"], report["word_edits"]), (2000, 2000))

    def test_mixed_scripts_logical_order(self):
        ref = ["گھر १२", "سَلام", "🐈! سلام", "book کتاب"]
        pred = ["گھر ۱۳", "سلام", "🐈 سلام", "کتاب book"]
        r = evaluate(ref, pred)
        self.assertEqual((r["word_edits"], r["ref_words"]), (5, 7))
        self.assertEqual(r["mismatch_lines"], [1, 2, 3, 4])

    def test_distinct_tokens(self):
        a = [f"word-{i}" for i in range(410)]
        b = a[1:] + ["آخر"]
        self.assertEqual(distance(a, b), 2)
        self.assertEqual(distance(b, a), 2)

    def test_random_against_independent_matrix(self):
        def reference(a, b):
            d = [[i + j for j in range(len(b) + 1)] for i in range(len(a) + 1)]
            for i, x in enumerate(a, 1):
                for j, y in enumerate(b, 1):
                    d[i][j] = min(d[i-1][j]+1, d[i][j-1]+1, d[i-1][j-1]+(x != y))
            return d[-1][-1]

        rng = random.Random(20261221)
        alphabet = "اَُکكیيپ \u200c🚀aAन"
        for length in (0, 1, 2, 7, 29, 30, 31, 32, 63, 64, 65, 127, 128, 129):
            a = "".join(rng.choices(alphabet, k=length))
            for n in (1, 23, 66, 131):
                b = "".join(rng.choices(alphabet, k=n))
                expected = reference(a, b)
                self.assertEqual(distance(a, b), expected)
                self.assertEqual(distance(b, a), expected)
                self.assertEqual(distance(list(a), list(b)), expected)

    def test_large_shared_ends(self):
        start, end = "اردو " * 200, "اردو " * 200
        self.assertEqual(distance(start + "تم" + end, start + "ہم" + end), 1)

    def test_empty_and_whitespace_references(self):
        r = evaluate(["", "\t"], [" ", ""])
        self.assertIsNone(r["wer"])
        self.assertEqual(r["cer"], 2)
        self.assertEqual(r["blank"], 2)


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ref = Path(tmp.name) / "حوالہ file.txt"
        self.pred = Path(tmp.name) / "private name.txt"
        self.ref.write_bytes("کتاب\n".encode())
        self.pred.write_bytes("كتاب\n".encode())

    def call(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        status = 0
        with redirect_stdout(out), redirect_stderr(err):
            try:
                main([str(a) for a in args])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, code, err.getvalue())
        self.assertNotIn("private name", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        if code:
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_interleaved_switches(self):
        a = self.call(self.ref, "--json", self.pred, "--nfc")
        b = self.call("--json", "--nfc", self.ref, self.pred)
        self.assertEqual(json.loads(a), json.loads(b))

    def test_incomplete_bom_is_invalid_utf8(self):
        for suffix in (b"\xef", b"\xef\xbb"):
            with self.subTest(suffix=suffix):
                self.pred.write_bytes(suffix)
                self.assertIn("UTF-8", self.call(self.ref, self.pred, code=2))

    def test_nul_bytes_are_reported(self):
        self.pred.write_bytes(b"a\x00b\x00")
        self.assertIn("NUL", self.call(self.ref, self.pred, code=2))

    def test_plain_and_bom_only_empty_files(self):
        for content in (b"", b"\xef\xbb\xbf"):
            self.ref.write_bytes(content)
            self.pred.write_bytes(b"")
            self.assertIn("No lines", self.call(self.ref, self.pred, code=2))

    def test_one_bom_only_and_cr(self):
        self.ref.write_bytes("\ufeffword\rnext\r\ufefflast\r".encode())
        self.pred.write_bytes(b"word\r\nnext\r\nlast")
        r = json.loads(self.call(self.ref, self.pred, "--json"))
        self.assertEqual((r["lines"], r["exact"], r["char_edits"]), (3, 2, 1))
        self.assertEqual(r["format_control_lines"], [3])

    def test_mismatch_identifies_shorter_input(self):
        self.pred.write_bytes(b"x\n\n")
        self.assertIn("reference", self.call(self.ref, self.pred, code=2).lower())
        self.assertIn("prediction", self.call(self.pred, self.ref, code=2).lower())

    def test_errors_are_actionable_and_keep_paths_private(self):
        self.pred.unlink()
        self.assertIn("prediction", self.call(self.ref, self.pred, code=2).lower())
        self.assertIn("reference", self.call(self.ref.parent, self.ref, code=2).lower())

    def test_bad_arguments(self):
        for args in ((), ("--demo", self.ref), (self.ref,), (self.ref, self.pred, self.ref),
                     ("--unknown", self.ref, self.pred)):
            self.call(*args, code=2)

    def test_empty_reference_json_is_strict(self):
        self.ref.write_bytes(b"\n")
        r = json.loads(self.call("--json", "--", self.ref, self.pred))
        self.assertIsNone(r["cer"])
        self.assertIsNone(r["wer"])
        self.assertEqual(r["word_edits"], 1)

    def test_cli_nfc_only_when_requested(self):
        self.ref.write_bytes("آ".encode())
        self.pred.write_bytes("ا\u0653".encode())
        self.assertIn("Exact 0", self.call(self.ref, self.pred))
        self.assertIn("Exact 1", self.call(self.ref, self.pred, "--nfc"))

    def test_blank_line_number_in_human_output(self):
        self.pred.write_bytes(b"\n")
        self.assertIn("Blank predictions (first 10 lines) 1", self.call(self.ref, self.pred))

    def test_help_is_safe_with_non_ascii_program_path(self):
        from unittest.mock import patch
        with patch("sys.argv", ["C:/Private/اردو/آزمائش.pyz"]):
            help_text = self.call("--help")
            self.assertNotIn("Private", help_text)
            self.assertNotIn("آزمائش", help_text)
            self.assertIn("urdu-ocr-check", help_text)
            help_text.encode("cp1252")
