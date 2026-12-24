"""Regression tests for real CLI input, scoring, and the public Python API."""
import io
import json
import csv
import os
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

    def test_cli_normalization_flags_and_json_report(self):
        self.ref.write_bytes("كتابِ، ۱۲۳؟\n".encode())
        self.pred.write_bytes("کتاب, 123?\n".encode())
        raw = json.loads(self.call(self.ref, self.pred, "--json"))
        self.assertEqual(raw["normalization"], "raw")
        self.assertEqual(raw["exact"], 0)
        self.assertGreater(raw["char_edits"], 0)
        report = json.loads(self.call(
            self.ref, self.pred, "--json", "--strip-diacritics",
            "--normalize-arabic-urdu", "--normalize-punctuation", "--normalize-digits",
        ))
        self.assertEqual(report["normalization"],
                         "raw+arabic_urdu+strip_diacritics+punctuation+digits")
        self.assertEqual((report["exact"], report["char_edits"]), (1, 0))
        self.assertEqual(report["char_error_counts"],
                         {"substitutions": 0, "deletions": 0, "insertions": 0})
        self.assertEqual(report["top_char_errors"], [])
        interleaved = json.loads(self.call(
            "--normalize-digits", self.ref, "--json", "--strip-diacritics",
            self.pred, "--normalize-arabic-urdu", "--normalize-punctuation",
        ))
        self.assertEqual(report, interleaved)

    def test_cli_human_output_error_breakdown(self):
        self.ref.write_bytes(b"cat\n")
        self.pred.write_bytes(b"cut\n")
        out = self.call(self.ref, self.pred)
        self.assertIn("CER 33.33% (1/3)", out)
        self.assertIn("Char errors | Substitutions 1 | Deletions 0 | Insertions 0", out)
        self.assertIn("Top char errors (top 10) 'a'->'u' (1)", out)
        self.pred.write_bytes(b"\n")
        out = self.call(self.ref, self.pred)
        self.assertIn("Char errors | Substitutions 0 | Deletions 3 | Insertions 0", out)
        self.assertIn("'a'-><empty> (1), 'c'-><empty> (1), 't'-><empty> (1)", out)

    def test_cli_demo_accepts_new_normalization_flags(self):
        report = json.loads(self.call("--demo", "--json", "--normalize-arabic-urdu"))
        self.assertEqual(report["normalization"], "raw+arabic_urdu")
        self.assertEqual(report["char_edits"], 5)
        self.assertEqual(report["cer"], 5 / 16)
        self.assertEqual(report["wer"], 0.5)
        self.assertEqual(report["char_error_counts"],
                         {"substitutions": 1, "deletions": 4, "insertions": 0})

    def test_cli_compare_text_and_json_leaderboard(self):
        self.ref.write_text("کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8")
        good = self.ref.parent / "engine_good.txt"
        medium = self.ref.parent / "engine_medium.txt"
        poor = self.ref.parent / "engine_poor.txt"
        good.write_text("کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8")
        medium.write_text("كتاب میں علم ہے\nپانی زندگی كی بنیاد ہے\n", encoding="utf-8")
        poor.write_text("\nپانی\n", encoding="utf-8")
        out = self.call(self.ref, "--compare", poor, medium, good)
        self.assertIn("Comparison | Mode raw | Lines 2", out)
        for heading in ("Rank", "Engine", "CER", "WER", "Exact Lines", "Blank Lines", "Char Edits"):
            self.assertIn(heading, out)
        rows = [line for line in out.splitlines()
                if any(name in line for name in ("engine_good.txt", "engine_medium.txt", "engine_poor.txt"))]
        self.assertEqual(len(rows), 3)
        self.assertEqual([row.strip().split()[0] for row in rows], ["1", "2", "3"])
        self.assertIn("engine_good.txt", rows[0])
        self.assertIn("engine_medium.txt", rows[1])
        self.assertIn("engine_poor.txt", rows[2])
        report = json.loads(self.call("--json", "--compare", self.ref, poor, medium, good))
        self.assertEqual(report["mode"], "compare")
        self.assertEqual(report["winner"], "engine_good.txt")
        self.assertEqual(report["ranking"], ["engine_good.txt", "engine_medium.txt", "engine_poor.txt"])
        self.assertEqual([e["rank"] for e in report["engines"]], [1, 2, 3])
        self.assertEqual([e["cer"] for e in report["engines"]],
                         sorted(e["cer"] for e in report["engines"]))
        self.assertEqual(report["engines"][0]["char_edits"], 0)
        self.assertGreater(report["engines"][1]["char_edits"], 0)
        self.assertGreater(report["engines"][2]["char_edits"], report["engines"][1]["char_edits"])
        self.assertEqual(report["engines"][2]["blank"], 1)

    def test_cli_compare_normalization_flags_and_interleaving(self):
        self.ref.write_text("کتابِ، ۱۲۳؟\n", encoding="utf-8")
        normalized = self.ref.parent / "engine_normalized.txt"
        exact = self.ref.parent / "engine_exact.txt"
        normalized.write_text("كتاب, 123?\n", encoding="utf-8")
        exact.write_text("کتابِ، ۱۲۳؟\n", encoding="utf-8")
        raw = json.loads(self.call("--compare", self.ref, normalized, exact, "--json"))
        self.assertEqual(raw["engines"][0]["engine"], "engine_exact.txt")
        self.assertGreater(raw["engines"][1]["char_edits"], 0)
        report = json.loads(self.call(
            self.ref, "--compare", normalized, exact, "--json",
            "--normalize-arabic-urdu", "--strip-diacritics",
            "--normalize-punctuation", "--normalize-digits",
        ))
        self.assertEqual(report["normalization"],
                         "raw+arabic_urdu+strip_diacritics+punctuation+digits")
        self.assertTrue(all(e["cer"] == 0 for e in report["engines"]))
        interleaved = json.loads(self.call(
            self.ref, "--compare", normalized, "--json", "--strip-diacritics",
            exact, "--normalize-arabic-urdu", "--normalize-punctuation",
            "--normalize-digits",
        ))
        self.assertEqual(report, interleaved)

    def test_generate_benchmark_is_deterministic_and_compares(self):
        folder1 = self.ref.parent / "bench one"
        folder2 = self.ref.parent / "bench two"
        out = self.call("--generate-benchmark", folder1)
        self.assertIn("Benchmark generated", out)
        self.assertIn("reference.txt", out)
        self.assertIn("predictions/engine_good.txt", out)
        self.call("--generate-benchmark", folder2)
        names = (
            "reference.txt",
            "predictions/engine_good.txt",
            "predictions/engine_medium.txt",
            "predictions/engine_poor.txt",
        )
        for name in names:
            first, second = folder1 / name, folder2 / name
            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())
            self.assertEqual(first.read_bytes(), second.read_bytes())
        ref = folder1 / "reference.txt"
        good = folder1 / "predictions/engine_good.txt"
        medium = folder1 / "predictions/engine_medium.txt"
        poor = folder1 / "predictions/engine_poor.txt"
        report = json.loads(self.call(ref, "--compare", poor, medium, good, "--json"))
        self.assertEqual(report["ranking"], ["engine_good.txt", "engine_medium.txt", "engine_poor.txt"])
        self.assertEqual(report["winner"], "engine_good.txt")
        good_entry, medium_entry, poor_entry = report["engines"]
        self.assertLess(good_entry["cer"], medium_entry["cer"])
        self.assertLess(medium_entry["cer"], poor_entry["cer"])
        self.assertGreater(poor_entry["blank"], 0)
        normalized = json.loads(self.call(
            ref, "--compare", good, medium, poor, "--json",
            "--normalize-arabic-urdu", "--strip-diacritics",
        ))
        self.assertEqual(normalized["ranking"], report["ranking"])
        self.assertLess(normalized["engines"][1]["char_edits"], medium_entry["char_edits"])
        out = self.call(ref, "--compare", poor, good, medium)
        self.assertIn("engine_good.txt", out)
        self.assertIn("Exact Lines", out)
        error = self.call("--generate-benchmark", folder1, code=2)
        self.assertIn("already exists", error)

    def test_compare_and_generate_bad_arguments(self):
        for args in (
            ("--compare", self.ref, self.pred),
            (self.ref, "--compare"),
            ("--generate-benchmark", self.ref.parent / "unused", "--demo"),
            ("--generate-benchmark", self.ref.parent / "unused", self.ref),
            ("--generate-benchmark", self.ref.parent / "unused", "--compare"),
        ):
            self.call(*args, code=2)

    def test_cli_deep_normalization_flags(self):
        self.ref.write_text("کـتاب\n", encoding="utf-8")
        self.pred.write_text("کتاب\n", encoding="utf-8")
        raw = json.loads(self.call(self.ref, self.pred, "--json"))
        self.assertEqual(raw["normalization"], "raw")
        self.assertEqual(raw["exact"], 0)
        kashida = json.loads(self.call(self.ref, self.pred, "--json", "--strip-kashida"))
        self.assertEqual(kashida["normalization"], "raw+strip_kashida")
        self.assertEqual((kashida["exact"], kashida["char_edits"]), (1, 0))

        self.ref.write_text("ب\u200c\u200fالف\n", encoding="utf-8")
        self.pred.write_text("بالف\n", encoding="utf-8")
        raw = json.loads(self.call(self.ref, self.pred, "--json"))
        self.assertEqual(raw["normalization"], "raw")
        self.assertEqual(raw["exact"], 0)
        invisible = json.loads(
            self.call(self.ref, self.pred, "--json", "--strip-invisible")
        )
        self.assertEqual(invisible["normalization"], "raw+strip_invisible")
        self.assertEqual((invisible["exact"], invisible["char_edits"]), (1, 0))

        self.ref.write_text("\ufedb\ufefb\ufe8e\n", encoding="utf-8")
        self.pred.write_text("كلاا\n", encoding="utf-8")
        forms = json.loads(self.call(
            self.ref, self.pred, "--json", "--normalize-presentation-forms",
        ))
        self.assertEqual(forms["normalization"], "raw+presentation_forms")
        self.assertEqual((forms["exact"], forms["char_edits"]), (1, 0))

        self.ref.write_text("\ufedb\u0640\u200c\ufefb\n", encoding="utf-8")
        self.pred.write_text("کلا\n", encoding="utf-8")
        raw = json.loads(self.call(self.ref, self.pred, "--json"))
        self.assertEqual(raw["normalization"], "raw")
        self.assertGreater(raw["char_edits"], 0)
        combined = json.loads(self.call(
            self.ref, self.pred, "--json",
            "--normalize-arabic-urdu", "--strip-kashida",
            "--strip-invisible", "--normalize-presentation-forms",
        ))
        self.assertEqual(
            combined["normalization"],
            "raw+arabic_urdu+strip_kashida+strip_invisible+presentation_forms",
        )
        self.assertEqual((combined["exact"], combined["char_edits"]), (1, 0))
        interleaved = json.loads(self.call(
            self.ref, "--strip-invisible", self.pred, "--json",
            "--normalize-presentation-forms", "--strip-kashida",
            "--normalize-arabic-urdu",
        ))
        self.assertEqual(combined, interleaved)

    def test_cli_format_csv_single(self):
        self.ref.write_text("cat, dog\n", encoding="utf-8")
        self.pred.write_text("cot, dig\n", encoding="utf-8")
        out = self.call(self.ref, self.pred, "--format", "csv")
        rows = list(csv.reader(io.StringIO(out)))
        self.assertEqual(len(rows), 2)
        report = dict(zip(rows[0], rows[1]))
        self.assertEqual(report["version"], "0.6.0")
        self.assertEqual(report["normalization"], "raw")
        self.assertEqual(report["script"], "raw")
        self.assertFalse(any(json.loads(report["normalization_options"]).values()))
        self.assertEqual(report["lines"], "1")
        self.assertEqual(report["ref_chars"], "8")
        self.assertEqual(report["char_edits"], "2")
        self.assertEqual(report["substitutions"], "2")
        self.assertEqual(report["deletions"], "0")
        self.assertEqual(report["insertions"], "0")
        self.assertEqual(report["cer"], "0.25")
        self.assertEqual(report["wer"], "1.0")
        top = json.loads(report["top_char_errors"])
        self.assertEqual(len(top), 2)
        self.assertEqual(len(rows[1]), len(rows[0]))
        # JSON top errors contain quotes and commas, requiring RFC4180 quoting.
        self.assertIn('"', out)

    def test_cli_format_csv_compare_ranked_rows(self):
        self.ref.write_text(
            "کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8"
        )
        good = self.ref.parent / "engine, good.txt"
        medium = self.ref.parent / "engine_medium.txt"
        poor = self.ref.parent / "engine_poor.txt"
        good.write_text(
            "کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8"
        )
        medium.write_text(
            "كتاب میں علم ہے\nپانی زندگی كی بنیاد ہے\n", encoding="utf-8"
        )
        poor.write_text("\nپانی\n", encoding="utf-8")
        out = self.call(self.ref, "--compare", poor, medium, good, "--format", "csv")
        rows = list(csv.reader(io.StringIO(out)))
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            rows[0],
            [
                "rank", "engine", "lines", "cer", "wer", "exact", "blank",
                "ref_chars", "ref_words", "char_edits", "word_edits",
                "substitutions", "deletions", "insertions", "top_char_errors",
                "script", "normalization_options",
            ],
        )
        parsed = [dict(zip(rows[0], row)) for row in rows[1:]]
        self.assertTrue(all(r["script"] == "raw" for r in parsed))
        self.assertTrue(all(not any(json.loads(r["normalization_options"]).values())
                            for r in parsed))
        self.assertEqual([r["rank"] for r in parsed], ["1", "2", "3"])
        self.assertEqual(
            [r["engine"] for r in parsed],
            ["engine, good.txt", "engine_medium.txt", "engine_poor.txt"],
        )
        self.assertEqual([float(r["cer"]) for r in parsed],
                         sorted(float(r["cer"]) for r in parsed))
        self.assertEqual(parsed[0]["char_edits"], "0")
        self.assertEqual(parsed[0]["exact"], "2")
        self.assertGreater(int(parsed[1]["char_edits"]), 0)
        self.assertGreater(int(parsed[2]["char_edits"]),
                           int(parsed[1]["char_edits"]))
        self.assertEqual(parsed[2]["blank"], "1")
        for entry in parsed:
            json.loads(entry["top_char_errors"])
        # Comma in engine filename and JSON in top errors are safely quoted.
        self.assertIn('"engine, good.txt"', out)

    def test_cli_format_markdown_single_and_compare(self):
        self.ref.write_text("cat, dog\n", encoding="utf-8")
        self.pred.write_text("cot, dig\n", encoding="utf-8")
        out = self.call(self.ref, self.pred, "--format", "markdown")
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "| Metric | Value |")
        self.assertEqual(lines[1], "| --- | --- |")
        self.assertTrue(all(line.startswith("| ") and line.endswith(" |")
                            for line in lines))
        cells = {
            line.split("|")[1].strip(): line.split("|")[2].strip()
            for line in lines[2:]
        }
        self.assertEqual(cells["Version"], "0.6.0")
        self.assertEqual(cells["Script"], "raw")
        self.assertEqual(cells["Normalization"], "raw")
        self.assertEqual(cells["Effective normalization"], "none")
        self.assertEqual(cells["Lines"], "1")
        self.assertEqual(cells["CER"], "25.00%")
        self.assertEqual(cells["WER"], "100.00%")
        self.assertEqual(cells["Substitutions"], "2")
        self.assertEqual(cells["Deletions"], "0")
        self.assertEqual(cells["Insertions"], "0")
        self.assertIn("'a'->'o' (1)", cells["Top char errors"])

        self.ref.write_text(
            "کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8"
        )
        good = self.ref.parent / "engine_good.txt"
        medium = self.ref.parent / "engine_medium.txt"
        poor = self.ref.parent / "engine_poor.txt"
        good.write_text(
            "کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8"
        )
        medium.write_text(
            "كتاب میں علم ہے\nپانی زندگی كی بنیاد ہے\n", encoding="utf-8"
        )
        poor.write_text("\nپانی\n", encoding="utf-8")
        out = self.call(self.ref, "--compare", poor, medium, good,
                        "--format", "markdown")
        lines = out.strip().splitlines()
        self.assertEqual(
            lines[0],
            "| Rank | Engine filename | CER | WER | Exact Lines | Blank Lines | "
            "Char Edits | Script | Effective normalization |",
        )
        self.assertTrue(all(line.startswith("| ") and line.endswith(" |")
                            for line in lines))
        table = [
            [cell.strip() for cell in line.strip("|").split("|")]
            for line in lines[2:]
        ]
        self.assertEqual([row[0] for row in table], ["1", "2", "3"])
        self.assertEqual(
            [row[1] for row in table],
            ["engine_good.txt", "engine_medium.txt", "engine_poor.txt"],
        )
        self.assertEqual(table[0][4:], ["2", "0", "0", "raw", "none"])
        self.assertTrue(all(row[7] == "raw" and row[8] == "none"
                            for row in table))
        self.assertGreater(int(table[1][6]), 0)
        self.assertGreater(int(table[2][6]), int(table[1][6]))
        if os.name != "nt":
            pipe = self.ref.parent / "engine|pipe.txt"
            pipe.write_text(
                "کتاب میں علم ہے\nپانی زندگی کی بنیاد ہے\n", encoding="utf-8"
            )
            out = self.call(self.ref, "--compare", pipe, poor, good,
                            "--format", "markdown")
            self.assertIn("engine\\|pipe.txt", out)

    def test_cli_format_json_and_conflicts(self):
        self.ref.write_text("کتاب\n", encoding="utf-8")
        self.pred.write_text("كتاب\n", encoding="utf-8")
        json_flag = json.loads(self.call(self.ref, self.pred, "--json"))
        explicit = json.loads(self.call(self.ref, self.pred, "--format", "json"))
        self.assertEqual(json_flag, explicit)
        both = json.loads(self.call(
            self.ref, self.pred, "--json", "--format", "json"
        ))
        self.assertEqual(json_flag, both)
        self.call(self.ref, self.pred, "--json", "--format", "csv", code=2)
        self.call(self.ref, self.pred, "--json", "--format", "markdown", code=2)
        self.call(self.ref, self.pred, "--format", "xml", code=2)
        self.call("--generate-benchmark", self.ref.parent / "unused",
                  "--format", "csv", code=2)
        self.call("--generate-benchmark", self.ref.parent / "unused",
                  "--format", "markdown", code=2)

    def test_cli_script_presets_and_reports(self):
        self.ref.write_text("کتاب\n", encoding="utf-8")
        self.pred.write_text("كتاب\n", encoding="utf-8")
        raw_text = self.call(self.ref, self.pred)
        self.assertNotIn("Script ", raw_text)
        self.assertIn("Mode raw |", raw_text)
        self.assertEqual(self.call(self.ref, self.pred, "--script", "raw"), raw_text)

        cases = (
            (
                "urdu-arabic",
                "\ufedb\u0650\u0640\u200cتاب",
                "کتاب",
                "raw+arabic_urdu+strip_diacritics+strip_kashida+"
                "strip_invisible+presentation_forms",
            ),
            (
                "arabic",
                "\ufedb\u0650\u0640\u200cتاب",
                "كتاب",
                "raw+strip_diacritics+strip_kashida+strip_invisible+"
                "presentation_forms",
            ),
            (
                "devanagari",
                "नमस्ते।\u200c",
                "नमस्ते.",
                "NFC+punctuation+strip_invisible+devanagari_punctuation",
            ),
            (
                "latin",
                "“Hello” — it’s\u200b…",
                '"Hello" - it\'s...',
                "NFC+punctuation+strip_invisible",
            ),
            (
                "universal",
                "\ufedb\u200c“Hello”",
                'ك"Hello"',
                "NFC+punctuation+strip_invisible+presentation_forms",
            ),
        )
        for script, ref_text, pred_text, mode in cases:
            with self.subTest(script=script):
                self.ref.write_text(ref_text + "\n", encoding="utf-8")
                self.pred.write_text(pred_text + "\n", encoding="utf-8")
                raw = json.loads(self.call(self.ref, self.pred, "--json"))
                self.assertEqual(raw["script"], "raw")
                self.assertFalse(any(raw["normalization_options"].values()))
                self.assertEqual(raw["exact"], 0)
                report = json.loads(self.call(
                    self.ref, self.pred, "--script", script, "--json",
                ))
                self.assertEqual(report["script"], script)
                self.assertEqual(report["normalization"], mode)
                self.assertEqual((report["exact"], report["char_edits"]), (1, 0))
                text = self.call(self.ref, self.pred, "--preset", script)
                self.assertIn(f"Script {script}", text)
                self.assertIn("Effective normalization:", text)
                self.assertIn("Mode " + mode, text)

    def test_cli_script_overrides_and_combinations(self):
        self.ref.write_text("كتاب\n", encoding="utf-8")
        self.pred.write_text("کتاب\n", encoding="utf-8")
        base = json.loads(self.call(
            self.ref, self.pred, "--script", "urdu-arabic", "--json",
        ))
        self.assertEqual(base["exact"], 1)
        override = json.loads(self.call(
            self.ref, self.pred, "--script", "urdu-arabic",
            "--no-normalize-arabic-urdu", "--json",
        ))
        self.assertEqual(override["exact"], 0)
        self.assertFalse(
            override["normalization_options"]["normalize_arabic_urdu"]
        )
        self.assertTrue(override["normalization_options"]["strip_kashida"])
        self.assertEqual(
            override["normalization"],
            "raw+strip_diacritics+strip_kashida+strip_invisible+presentation_forms",
        )
        interleaved = json.loads(self.call(
            "--no-normalize-arabic-urdu", self.ref, "--preset", "urdu-arabic",
            self.pred, "--json",
        ))
        self.assertEqual(override, interleaved)

        self.ref.write_text("“۱۲۳”\n", encoding="utf-8")
        self.pred.write_text('"123"\n', encoding="utf-8")
        latin_digits = json.loads(self.call(
            self.ref, self.pred, "--script", "latin",
            "--normalize-digits", "--json",
        ))
        self.assertEqual(latin_digits["exact"], 1)
        self.assertTrue(latin_digits["normalization_options"]["normalize_digits"])
        self.assertEqual(
            latin_digits["normalization"], "NFC+punctuation+digits+strip_invisible"
        )

        self.ref.write_text("کـتاب\n", encoding="utf-8")
        self.pred.write_text("کتاب\n", encoding="utf-8")
        raw_flags = json.loads(self.call(
            self.ref, self.pred, "--strip-kashida", "--json",
        ))
        self.assertEqual(raw_flags["script"], "raw")
        self.assertEqual(raw_flags["normalization"], "raw+strip_kashida")
        self.assertEqual(raw_flags["exact"], 1)
        raw_script_flags = json.loads(self.call(
            self.ref, self.pred, "--script", "raw", "--strip-kashida", "--json",
        ))
        self.assertEqual(raw_flags, raw_script_flags)

        self.ref.write_text("नमस्ते।\u200c\n", encoding="utf-8")
        self.pred.write_text("नमस्ते.\n", encoding="utf-8")
        dev = json.loads(self.call(
            self.ref, self.pred, "--script", "devanagari",
            "--no-strip-invisible", "--json",
        ))
        self.assertEqual(dev["exact"], 0)
        self.assertFalse(dev["normalization_options"]["strip_invisible"])
        self.assertEqual(
            dev["normalization"], "NFC+punctuation+devanagari_punctuation"
        )

        self.call(self.ref, self.pred, "--script", "klingon", code=2)
        self.call("--generate-benchmark", self.ref.parent / "unused script",
                  "--script", "raw", code=2)

    def test_cli_script_metadata_in_json_csv_and_markdown(self):
        self.ref.write_text("\ufedb\u0650\u0640\u200cتاب\n", encoding="utf-8")
        self.pred.write_text("کتاب\n", encoding="utf-8")
        mode = (
            "raw+arabic_urdu+strip_diacritics+strip_kashida+"
            "strip_invisible+presentation_forms"
        )
        report = json.loads(self.call(
            self.ref, self.pred, "--script", "urdu-arabic", "--json",
        ))
        self.assertEqual(report["script"], "urdu-arabic")
        self.assertTrue(report["normalization_options"]["strip_kashida"])
        self.assertTrue(report["normalization_options"]["normalize_presentation_forms"])

        csv_out = self.call(
            self.ref, self.pred, "--script", "urdu-arabic", "--format", "csv",
        )
        rows = list(csv.reader(io.StringIO(csv_out)))
        parsed = dict(zip(rows[0], rows[1]))
        self.assertEqual(parsed["script"], "urdu-arabic")
        self.assertEqual(parsed["normalization"], mode)
        options = json.loads(parsed["normalization_options"])
        self.assertTrue(options["strip_kashida"])
        self.assertTrue(options["normalize_presentation_forms"])
        self.assertFalse(options["normalize_digits"])

        md_lines = self.call(
            self.ref, self.pred, "--script", "urdu-arabic", "--format", "markdown",
        ).strip().splitlines()
        cells = {
            line.split("|")[1].strip(): line.split("|")[2].strip()
            for line in md_lines[2:]
        }
        self.assertEqual(cells["Script"], "urdu-arabic")
        self.assertEqual(cells["Normalization"], mode)
        self.assertIn("strip_kashida", cells["Effective normalization"])
        self.assertIn("normalize_presentation_forms",
                      cells["Effective normalization"])

        engine1 = self.ref.parent / "engine_one.txt"
        engine2 = self.ref.parent / "engine_two.txt"
        engine1.write_text("کتاب\n", encoding="utf-8")
        engine2.write_text("غلط\n", encoding="utf-8")
        comp = json.loads(self.call(
            self.ref, "--compare", engine1, engine2,
            "--script", "urdu-arabic", "--json",
        ))
        self.assertEqual(comp["script"], "urdu-arabic")
        self.assertTrue(comp["normalization_options"]["strip_kashida"])
        self.assertEqual(comp["winner"], "engine_one.txt")
        comp_csv = self.call(
            self.ref, "--compare", engine1, engine2,
            "--script", "urdu-arabic", "--format", "csv",
        )
        comp_rows = list(csv.reader(io.StringIO(comp_csv)))
        self.assertIn("script", comp_rows[0])
        self.assertIn("normalization_options", comp_rows[0])
        for row in comp_rows[1:]:
            values = dict(zip(comp_rows[0], row))
            self.assertEqual(values["script"], "urdu-arabic")
            self.assertTrue(
                json.loads(values["normalization_options"])["strip_kashida"]
            )
        comp_md = self.call(
            self.ref, "--compare", engine1, engine2,
            "--script", "urdu-arabic", "--format", "markdown",
        ).strip().splitlines()
        self.assertEqual(
            comp_md[0],
            "| Rank | Engine filename | CER | WER | Exact Lines | Blank Lines | "
            "Char Edits | Script | Effective normalization |",
        )
        rows_md = [
            [cell.strip() for cell in line.strip("|").split("|")]
            for line in comp_md[2:]
        ]
        self.assertEqual(rows_md[0][1], "engine_one.txt")
        self.assertEqual(rows_md[0][7], "urdu-arabic")
        self.assertIn("strip_kashida", rows_md[0][8])

    def test_cli_format_html_single_and_demo(self):
        self.ref.write_text("cat\n", encoding="utf-8")
        self.pred.write_text("\n", encoding="utf-8")
        out = self.call(self.ref, self.pred, "--format", "html")
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertIn('<html lang="en">', out)
        self.assertIn('<meta charset="utf-8">', out)
        self.assertIn("<style>", out)
        self.assertIn("</style>", out)
        self.assertIn("</html>", out)
        self.assertNotIn("<script", out.lower())
        self.assertNotIn("<link", out.lower())
        self.assertNotIn("http://", out)
        self.assertNotIn("https://", out)
        self.assertIn("<h1>OCR Evaluation Report</h1>", out)
        self.assertIn("Version</dt><dd>0.6.0</dd>", out)
        self.assertIn("Script / preset</dt><dd>raw</dd>", out)
        self.assertIn("Normalization options</dt><dd>", out)
        for label in ("CER", "WER", "Exact Lines", "Blank Lines",
                      "Substitutions", "Deletions", "Insertions"):
            self.assertIn(f'<div class="card-label">{label}</div>', out)
        self.assertIn("100.00%", out)
        self.assertIn("<h2>Top Character Errors</h2>", out)
        self.assertIn("&lt;empty&gt;", out)
        self.assertNotIn("<empty>", out)

        demo = self.call("--demo", "--format", "html")
        self.assertTrue(demo.startswith("<!DOCTYPE html>"))
        self.assertIn("37.50%", demo)
        self.assertIn("&lt;empty&gt;", demo)

    def test_cli_format_html_compare_escaping_badges_metadata(self):
        self.ref.write_text("abcdefghijklmnopqrstu\n", encoding="utf-8")
        raw_tag = "<script>&" if os.name != "nt" else "&"
        escaped_tag = "&lt;script&gt;&amp;" if os.name != "nt" else "&amp;"
        green = self.ref.parent / f"a_{raw_tag}.txt"
        yellow = self.ref.parent / f"b_{raw_tag}.txt"
        red = self.ref.parent / f"c_{raw_tag}.txt"
        green.write_text("abcdefghijklmnopqrstX\n", encoding="utf-8")
        yellow.write_text("abcdefghijklmnopqrsXY\n", encoding="utf-8")
        red.write_text("abcdefghijklmnopXXXXX\n", encoding="utf-8")
        out = self.call(
            self.ref, "--compare", green, yellow, red,
            "--script", "urdu-arabic", "--format", "html",
        )
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertIn("<h1>OCR Engine Comparison</h1>", out)
        self.assertIn("Leaderboard", out)
        self.assertIn("Version</dt><dd>0.6.0</dd>", out)
        self.assertIn("Script / preset</dt><dd>urdu-arabic</dd>", out)
        self.assertIn("strip_kashida", out)
        self.assertIn("Normalization options", out)
        self.assertNotIn("<script", out.lower())
        self.assertIn(f"<td>a_{escaped_tag}.txt</td>", out)
        self.assertIn(f"<td>b_{escaped_tag}.txt</td>", out)
        self.assertIn(f"<td>c_{escaped_tag}.txt</td>", out)
        self.assertNotIn(f"<td>a_{raw_tag}.txt</td>", out)
        self.assertIn(
            f'<td>a_{escaped_tag}.txt</td>'
            '<td><span class="badge badge-green">4.76%</span></td>',
            out,
        )
        self.assertIn(
            f'<td>b_{escaped_tag}.txt</td>'
            '<td><span class="badge badge-yellow">9.52%</span></td>',
            out,
        )
        self.assertIn(
            f'<td>c_{escaped_tag}.txt</td>'
            '<td><span class="badge badge-red">23.81%</span></td>',
            out,
        )

    def test_cli_compare_dir_valid_sorted_formats_and_normalization(self):
        folder = self.ref.parent / "compare-dir"
        predictions = folder / "predictions"
        predictions.mkdir(parents=True)
        (folder / "reference.txt").write_text("same\n", encoding="utf-8")
        for name, content in (
            ("zeta.txt", "same\n"),
            ("middle.txt", "diff\n"),
            ("alpha.txt", "same\n"),
        ):
            (predictions / name).write_text(content, encoding="utf-8")

        first_json = self.call("--compare-dir", folder, "--json")
        second_json = self.call("--compare-dir", folder, "--json")
        self.assertEqual(first_json, second_json)
        report = json.loads(first_json)
        self.assertEqual(report["mode"], "compare")
        self.assertEqual(report["version"], "0.6.0")
        self.assertEqual(report["script"], "raw")
        self.assertEqual(report["winner"], "alpha.txt")
        self.assertEqual(report["ranking"], ["alpha.txt", "zeta.txt", "middle.txt"])
        explicit_format = json.loads(
            self.call("--compare-dir", folder, "--format", "json")
        )
        self.assertEqual(report, explicit_format)

        text = self.call("--compare-dir", folder, "--format", "text")
        self.assertIn("Comparison | Mode raw | Lines 1", text)
        self.assertIn("alpha.txt", text)
        self.assertIn("zeta.txt", text)
        self.assertIn("middle.txt", text)

        csv_out = self.call("--compare-dir", folder, "--format", "csv")
        rows = list(csv.reader(io.StringIO(csv_out)))
        self.assertEqual(rows[0][0], "rank")
        self.assertEqual(rows[0][1], "engine")
        self.assertEqual(len(rows), 4)
        self.assertEqual([row[1] for row in rows[1:]],
                         ["alpha.txt", "zeta.txt", "middle.txt"])

        markdown = self.call("--compare-dir", folder, "--format", "markdown")
        self.assertTrue(markdown.startswith(
            "| Rank | Engine filename | CER | WER | Exact Lines | Blank Lines | "
            "Char Edits | Script | Effective normalization |"
        ))
        self.assertIn("| alpha.txt |", markdown)
        self.assertIn("| middle.txt |", markdown)

        html_out = self.call("--compare-dir", folder, "--format", "html")
        self.assertTrue(html_out.startswith("<!DOCTYPE html>"))
        self.assertIn("OCR Engine Comparison", html_out)
        self.assertIn("badge-green", html_out)
        self.assertIn("badge-red", html_out)
        self.assertIn("alpha.txt", html_out)

        norm = self.ref.parent / "compare-dir-norm"
        norm_predictions = norm / "predictions"
        norm_predictions.mkdir(parents=True)
        (norm / "reference.txt").write_text("کتاب\n", encoding="utf-8")
        (norm_predictions / "urdu.txt").write_text("کتاب\n", encoding="utf-8")
        (norm_predictions / "arabic.txt").write_text("كتاب\n", encoding="utf-8")
        raw = json.loads(self.call("--compare-dir", norm, "--json"))
        raw_by_name = {entry["engine"]: entry for entry in raw["engines"]}
        self.assertEqual(raw["script"], "raw")
        self.assertEqual(raw_by_name["urdu.txt"]["cer"], 0)
        self.assertGreater(raw_by_name["arabic.txt"]["cer"], 0)

        preset = json.loads(self.call(
            "--compare-dir", norm, "--preset", "urdu-arabic", "--json",
        ))
        self.assertEqual(preset["script"], "urdu-arabic")
        self.assertTrue(preset["normalization_options"]["normalize_arabic_urdu"])
        self.assertTrue(preset["normalization_options"]["strip_kashida"])
        self.assertTrue(all(entry["cer"] == 0 for entry in preset["engines"]))
        self.assertEqual(preset["ranking"], ["arabic.txt", "urdu.txt"])

        override = json.loads(self.call(
            "--compare-dir", norm, "--script", "urdu-arabic",
            "--no-normalize-arabic-urdu", "--json",
        ))
        self.assertFalse(override["normalization_options"]["normalize_arabic_urdu"])
        self.assertTrue(override["normalization_options"]["strip_kashida"])
        override_by_name = {entry["engine"]: entry for entry in override["engines"]}
        self.assertGreater(override_by_name["arabic.txt"]["cer"], 0)

        flag = json.loads(self.call(
            "--compare-dir", norm, "--strip-kashida", "--json",
        ))
        self.assertEqual(flag["script"], "raw")
        self.assertTrue(flag["normalization_options"]["strip_kashida"])
        self.assertEqual(flag["normalization"], "raw+strip_kashida")

        html_preset = self.call(
            "--compare-dir", norm, "--script", "urdu-arabic", "--format", "html",
        )
        self.assertIn("Script / preset</dt><dd>urdu-arabic</dd>", html_preset)
        self.assertIn("strip_kashida", html_preset)

    def test_cli_compare_dir_errors_and_conflicts(self):
        base = self.ref.parent / "compare-dir-errors"
        base.mkdir()

        error = self.call("--compare-dir", base / "missing", code=2)
        self.assertIn("does not exist", error)
        error.encode("cp1252")

        no_reference = base / "no-reference"
        (no_reference / "predictions").mkdir(parents=True)
        error = self.call("--compare-dir", no_reference, code=2)
        self.assertIn("reference.txt", error)
        error.encode("cp1252")

        no_predictions = base / "no-predictions"
        no_predictions.mkdir()
        (no_predictions / "reference.txt").write_text("x\n", encoding="utf-8")
        error = self.call("--compare-dir", no_predictions, code=2)
        self.assertIn("predictions", error)

        empty = base / "empty"
        (empty / "predictions").mkdir(parents=True)
        (empty / "reference.txt").write_text("x\n", encoding="utf-8")
        (empty / "predictions" / "ignore.md").write_text("x\n", encoding="utf-8")
        error = self.call("--compare-dir", empty, code=2)
        self.assertIn("no .txt prediction", error)

        invalid = base / "invalid"
        (invalid / "predictions").mkdir(parents=True)
        (invalid / "reference.txt").write_text("x\n", encoding="utf-8")
        (invalid / "predictions" / "bad.txt").write_bytes(b"\xff")
        error = self.call("--compare-dir", invalid, code=2)
        self.assertIn("UTF-8", error)
        self.assertNotIn(str(invalid), error)

        error = self.call("--compare-dir", base, "--compare", code=2)
        self.assertIn("--compare-dir", error)
        self.assertIn("--compare", error)
        error = self.call(
            "--compare-dir", base, "--generate-benchmark", base / "out", code=2,
        )
        self.assertIn("--compare-dir", error)
        self.assertIn("--generate-benchmark", error)
        error = self.call("--compare-dir", base, "--demo", code=2)
        self.assertIn("--compare-dir", error)
        error = self.call("--compare-dir", base, self.ref, code=2)
        self.assertIn("--compare-dir", error)
        error = self.call(
            "--compare-dir", base, "--json", "--format", "html", code=2,
        )
        self.assertIn("--json", error)

    def test_help_is_safe_with_non_ascii_program_path(self):
        from unittest.mock import patch
        with patch("sys.argv", ["C:/Private/اردو/آزمائش.pyz"]):
            help_text = self.call("--help")
            self.assertNotIn("Private", help_text)
            self.assertNotIn("آزمائش", help_text)
            self.assertIn("urdu-ocr-check", help_text)
            for flag in ("--normalize-arabic-urdu", "--strip-diacritics",
                         "--normalize-punctuation", "--normalize-digits",
                         "--strip-kashida", "--strip-invisible",
                         "--normalize-presentation-forms",
                         "--normalize-devanagari-punctuation", "--format",
                         "--script", "--preset", "--no-strip-kashida",
                         "--compare", "--compare-dir", "--generate-benchmark",
                         "text,json,csv,markdown,html"):
                self.assertIn(flag, help_text)
            help_text.encode("cp1252")
