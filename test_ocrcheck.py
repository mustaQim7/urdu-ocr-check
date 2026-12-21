"""Run with python -m unittest -v inside the extracted project."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from itertools import product
from pathlib import Path

from ocrcheck import evaluate, distance, main


class Check(unittest.TestCase):
    def test_matches_small_reference_matrix(self):
        def baseline(a, b):
            d = [[i + j for j in range(len(b)+1)] for i in range(len(a)+1)]
            for i, x in enumerate(a, 1):
                for j, y in enumerate(b, 1):
                    d[i][j] = min(d[i-1][j]+1, d[i][j-1]+1, d[i-1][j-1]+(x != y))
            return d[-1][-1]
        samples = ["".join(row) for n in range(5) for row in product("بپ", repeat=n)]
        for x, y in product(samples, repeat=2):
            self.assertEqual(distance(x, y), baseline(x, y), (x, y))

    def test_urdu_variants_remain_visible(self):
        result = evaluate(["کی"], ["كي"])
        self.assertEqual(result["char_edits"], 2)
        self.assertEqual(result["variant_lines"], [1])
        self.assertEqual(result["exact"], 0)

    def test_diacritics_and_invisible_chars(self):
        result = evaluate(["بِ", "الف"], ["ب", "ا\u200cلف"])
        self.assertEqual(result["char_edits"], 2)
        self.assertEqual(result["format_control_lines"], [2])

    def test_nfc_is_explicit(self):
        self.assertEqual(evaluate(["آ"], ["ا\u0653"])["exact"], 0)
        self.assertEqual(evaluate(["آ"], ["ا\u0653"], nfc=True)["exact"], 1)

    def test_weighted_by_length(self):
        result = evaluate(["a", "123456789"], ["b", "123456789"])
        self.assertEqual(result["cer"], 0.1)
        self.assertEqual(result["wer"], 0.5)

    def test_spaces(self):
        result = evaluate(["a  b"], ["a b"])
        self.assertEqual(result["char_edits"], 1)
        self.assertEqual(result["word_edits"], 0)

    def test_blank_prediction(self):
        result = evaluate(["ہیلو"], [""])
        self.assertEqual((result["cer"], result["wer"], result["blank"]), (1, 1, 1))

    def test_empty_reference(self):
        result = evaluate([""], ["x"])
        self.assertIsNone(result["cer"])
        self.assertIsNone(result["wer"])
        self.assertEqual(result["char_edits"], 1)

    def test_insertions_above_one(self):
        self.assertEqual(evaluate(["a", ""], ["a", "xyz"])["cer"], 3)

    def test_line_mismatch(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            evaluate(["ok", ""], ["ok"])

    def test_empty_batch(self):
        with self.assertRaises(ValueError):
            evaluate([], [])

    def test_cli_bom_and_line_endings_no_text_leak(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder)/"ref", Path(folder)/"pred"
            a.write_bytes(b"\xef\xbb\xbfprivate\r\nhello\r\n")
            b.write_bytes(b"private\n\n")
            output = io.StringIO()
            with redirect_stdout(output):
                main([str(a), str(b), "--json"])
            self.assertNotIn("private", output.getvalue())
            self.assertEqual(json.loads(output.getvalue())["blank"], 1)

    def test_version(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as exit_status:
            main(["--version"])
        self.assertEqual(exit_status.exception.code, 0)
        self.assertTrue(output.getvalue().startswith("Urdu OCR Check "))

    def test_example_files_match_demo(self):
        examples = Path(__file__).resolve().parent / "examples"
        output = io.StringIO()
        with redirect_stdout(output):
            main(["--demo", "--json"])
            main([str(examples / "reference.txt"), str(examples / "prediction.txt"), "--json"])
        demo, sample = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(demo, sample)
        self.assertEqual((sample["cer"], sample["wer"], sample["blank"]), (.375, .75, 1))

    def test_diagnostic_cap_does_not_cap_scores(self):
        result = evaluate(["ی"] * 25, ["ي"] * 25)
        self.assertEqual(result["char_edits"], 25)
        self.assertEqual(result["variant_lines"], list(range(1, 11)))
        self.assertEqual(result["mismatch_lines"], list(range(1, 11)))

    def test_invalid_encoding_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "invalid"
            data.write_bytes(b"\xffprivate")
            errors = io.StringIO()
            with redirect_stderr(errors), self.assertRaises(SystemExit) as exit_status:
                main([str(data), str(data)])
            self.assertEqual(exit_status.exception.code, 2)
            self.assertIn("UTF-8", errors.getvalue())
            self.assertNotIn("private", errors.getvalue())
