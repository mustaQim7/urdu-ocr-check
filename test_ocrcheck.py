"""Run with python -m unittest -v inside the extracted project."""
import io
import json
import os
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from itertools import product
from pathlib import Path

from ocrcheck import (
    _cer_badge_class,
    _compare_dir_inputs,
    compare,
    distance,
    evaluate,
    main,
)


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
        self.assertEqual(output.getvalue().strip(), "Urdu OCR Check 0.6.0")

    def test_example_files_match_demo(self):
        examples = Path(__file__).resolve().parent / "examples"
        output = io.StringIO()
        with redirect_stdout(output):
            main(["--demo", "--json"])
            main([str(examples / "reference.txt"), str(examples / "prediction.txt"), "--json"])
        demo, sample = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(demo, sample)
        self.assertEqual((sample["cer"], sample["wer"], sample["blank"]), (.375, .75, 1))

    def test_html_single_and_demo_structure_and_escaping(self):
        with tempfile.TemporaryDirectory() as folder:
            ref, pred = Path(folder) / "ref.txt", Path(folder) / "pred.txt"
            ref.write_text("cat\n", encoding="utf-8")
            pred.write_text("cut\n", encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                main([str(ref), str(pred), "--format", "html"])
            html_out = output.getvalue()
        self.assertTrue(html_out.startswith("<!DOCTYPE html>"))
        self.assertIn('<html lang="en">', html_out)
        self.assertIn("<style>", html_out)
        self.assertIn("</style>", html_out)
        self.assertIn("</html>", html_out)
        self.assertNotIn("<script", html_out.lower())
        self.assertNotIn("<link", html_out.lower())
        self.assertNotIn("http://", html_out)
        self.assertNotIn("https://", html_out)
        self.assertIn("Metadata", html_out)
        self.assertIn("Version", html_out)
        self.assertIn("0.6.0", html_out)
        self.assertIn("Script / preset", html_out)
        self.assertIn("Normalization options", html_out)
        self.assertIn("Summary", html_out)
        for label in ("CER", "WER", "Exact Lines", "Blank Lines",
                      "Substitutions", "Deletions", "Insertions"):
            self.assertIn(label, html_out)
        self.assertIn("Top Character Errors", html_out)
        self.assertIn("&#x27;a&#x27;", html_out)
        self.assertIn("&#x27;u&#x27;", html_out)

        demo = io.StringIO()
        with redirect_stdout(demo):
            main(["--demo", "--format", "html"])
        demo_html = demo.getvalue()
        self.assertTrue(demo_html.startswith("<!DOCTYPE html>"))
        self.assertIn("37.50%", demo_html)
        self.assertIn("&lt;empty&gt;", demo_html)
        self.assertNotIn("<empty>", demo_html)

    def test_html_badge_thresholds_and_compare_escaping(self):
        self.assertEqual(_cer_badge_class(None), "badge-neutral")
        self.assertEqual(_cer_badge_class(0), "badge-green")
        self.assertEqual(_cer_badge_class(0.0499), "badge-green")
        self.assertEqual(_cer_badge_class(0.05), "badge-yellow")
        self.assertEqual(_cer_badge_class(0.1999), "badge-yellow")
        self.assertEqual(_cer_badge_class(0.20), "badge-red")
        self.assertEqual(_cer_badge_class(1), "badge-red")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ref = root / "ref.txt"
            ref.write_text("abcdefghijklmnopqrstu\n", encoding="utf-8")
            raw_tag = "<&>" if os.name != "nt" else "&"
            escaped_tag = "&lt;&amp;&gt;" if os.name != "nt" else "&amp;"
            green = root / f"a_{raw_tag}.txt"
            yellow = root / f"b_{raw_tag}.txt"
            red = root / f"c_{raw_tag}.txt"
            green.write_text("abcdefghijklmnopqrstX\n", encoding="utf-8")
            yellow.write_text("abcdefghijklmnopqrsXY\n", encoding="utf-8")
            red.write_text("abcdefghijklmnopXXXXX\n", encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                main([
                    str(ref), "--compare", str(green), str(yellow), str(red),
                    "--script", "urdu-arabic", "--format", "html",
                ])
            html_out = output.getvalue()
        self.assertIn("OCR Engine Comparison", html_out)
        self.assertIn("Leaderboard", html_out)
        self.assertIn("urdu-arabic", html_out)
        self.assertIn("strip_kashida", html_out)
        self.assertIn(f"a_{escaped_tag}.txt", html_out)
        self.assertIn(f"b_{escaped_tag}.txt", html_out)
        self.assertIn(f"c_{escaped_tag}.txt", html_out)
        self.assertNotIn(f"a_{raw_tag}.txt", html_out)
        self.assertIn('class="badge badge-green">4.76%</span>', html_out)
        self.assertIn('class="badge badge-yellow">9.52%</span>', html_out)
        self.assertIn('class="badge badge-red">23.81%</span>', html_out)

    def test_compare_dir_inputs_sorted_and_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "case"
            predictions = root / "predictions"
            predictions.mkdir(parents=True)
            (root / "reference.txt").write_text("line\n", encoding="utf-8")
            for name in ("zeta.txt", "alpha.txt", "middle.txt"):
                (predictions / name).write_text("line\n", encoding="utf-8")
            (predictions / "ignore.md").write_text("ignored\n", encoding="utf-8")
            (predictions / "folder.txt").mkdir()
            reference, paths = _compare_dir_inputs(root)
            self.assertEqual(reference, root / "reference.txt")
            self.assertEqual([path.name for path in paths],
                             ["alpha.txt", "middle.txt", "zeta.txt"])

            with self.assertRaisesRegex(ValueError, "does not exist"):
                _compare_dir_inputs(Path(folder) / "missing")

            no_ref = Path(folder) / "no_ref"
            (no_ref / "predictions").mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "reference.txt"):
                _compare_dir_inputs(no_ref)

            no_predictions = Path(folder) / "no_predictions"
            no_predictions.mkdir()
            (no_predictions / "reference.txt").write_text("line\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "predictions"):
                _compare_dir_inputs(no_predictions)

            empty = Path(folder) / "empty"
            (empty / "predictions").mkdir(parents=True)
            (empty / "reference.txt").write_text("line\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no \\.txt prediction"):
                _compare_dir_inputs(empty)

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

    def test_default_normalization_unchanged(self):
        result = evaluate(["کتاب", "میرا نام", "پانی"], ["كتاب", "میرا کام", ""])
        self.assertEqual(result["normalization"], "raw")
        self.assertEqual((result["cer"], result["wer"], result["char_edits"]), (.375, .75, 6))
        self.assertEqual(result["char_error_counts"],
                         {"substitutions": 2, "deletions": 4, "insertions": 0})
        nfc_only = evaluate(["آ"], ["ا\u0653"], nfc=True)
        self.assertEqual(nfc_only["normalization"], "NFC")

    def test_normalize_arabic_urdu_flag(self):
        ref = ["کتاب", "یہ", "ہے"]
        pred = ["كتاب", "يه", "هے"]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["exact"], 0)
        self.assertEqual(raw["char_edits"], 4)
        result = evaluate(ref, pred, normalize_arabic_urdu=True)
        self.assertEqual(result["normalization"], "raw+arabic_urdu")
        self.assertEqual((result["exact"], result["char_edits"]), (3, 0))
        arabic_ref = evaluate(["كتاب"], ["کتاب"], normalize_arabic_urdu=True)
        self.assertEqual(arabic_ref["exact"], 1)

    def test_strip_diacritics_flag(self):
        ref = ["سَلام", "کِتاب", "مُحَمَّد", "\u08e4\u0628"]
        pred = ["سلام", "کتاب", "محمد", "ب"]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["exact"], 0)
        result = evaluate(ref, pred, strip_diacritics=True)
        self.assertEqual(result["normalization"], "raw+strip_diacritics")
        self.assertEqual((result["exact"], result["char_edits"]), (4, 0))
        # Only Arabic/Urdu combining marks are removed; other marks remain.
        other = evaluate(["e\u0301"], ["e"], strip_diacritics=True)
        self.assertEqual(other["char_edits"], 1)

    def test_normalize_punctuation_flag(self):
        ref = ["کیا حال ہے؟", "الف، ب؛ ج۔", "«سلام»", "“ٹھیک”…"]
        pred = ["کیا حال ہے?", "الف, ب; ج.", "\"سلام\"", "\"ٹھیک\"..."]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["exact"], 0)
        result = evaluate(ref, pred, normalize_punctuation=True)
        self.assertEqual(result["normalization"], "raw+punctuation")
        self.assertEqual((result["exact"], result["char_edits"]), (4, 0))

    def test_normalize_digits_flag(self):
        ref = ["۱۲۳۴۵۶۷۸۹۰", "٠١٢٣٤٥٦٧٨٩"]
        pred = ["1234567890", "0123456789"]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["exact"], 0)
        self.assertEqual(raw["char_edits"], 20)
        result = evaluate(ref, pred, normalize_digits=True)
        self.assertEqual(result["normalization"], "raw+digits")
        self.assertEqual((result["exact"], result["char_edits"]), (2, 0))

    def test_all_normalization_flags_combine(self):
        ref = ["كتابِ، ۱۲۳؟"]
        pred = ["کتاب, 123?"]
        result = evaluate(
            ref, pred,
            strip_diacritics=True, normalize_arabic_urdu=True,
            normalize_punctuation=True, normalize_digits=True,
        )
        self.assertEqual(result["normalization"],
                         "raw+arabic_urdu+strip_diacritics+punctuation+digits")
        self.assertEqual((result["exact"], result["char_edits"]), (1, 0))

    def test_strip_kashida_flag(self):
        raw = evaluate(["کـتاب"], ["کتاب"])
        self.assertEqual((raw["exact"], raw["char_edits"]), (0, 1))
        stripped = evaluate(["کـتاب"], ["کتاب"], strip_kashida=True)
        self.assertEqual(stripped["normalization"], "raw+strip_kashida")
        self.assertEqual((stripped["exact"], stripped["char_edits"]), (1, 0))

    def test_strip_invisible_flag(self):
        chars = "".join(chr(cp) for cp in (
            0x200B, 0x200C, 0x200D, 0x200E, 0x200F,
            0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
            0x2060, 0x2066, 0x2067, 0x2068, 0x2069, 0xFEFF,
        ))
        raw = evaluate(["ب" + chars + "الف"], ["بالف"])
        self.assertEqual(raw["exact"], 0)
        self.assertEqual(raw["char_edits"], len(chars))
        clean = evaluate(["ب" + chars + "الف"], ["بالف"], strip_invisible=True)
        self.assertEqual(clean["normalization"], "raw+strip_invisible")
        self.assertEqual((clean["exact"], clean["char_edits"]), (1, 0))
        # Only the specified invisible characters are removed.
        other = evaluate(["ب\u061c"], ["ب"], strip_invisible=True)
        self.assertEqual(other["char_edits"], 1)
        self.assertEqual(other["normalization"], "raw+strip_invisible")

    def test_normalize_presentation_forms_flag(self):
        ref = ["\ufdf2 \ufedb\ufefb\ufe8e"]
        pred = ["الله كلاا"]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["exact"], 0)
        self.assertGreater(raw["char_edits"], 0)
        result = evaluate(ref, pred, normalize_presentation_forms=True)
        self.assertEqual(result["normalization"], "raw+presentation_forms")
        self.assertEqual((result["exact"], result["char_edits"]), (1, 0))
        arabic = evaluate(
            ["\ufedb\ufefb\ufe8e"], ["کلاا"],
            normalize_presentation_forms=True, normalize_arabic_urdu=True,
        )
        self.assertEqual(arabic["normalization"],
                         "raw+arabic_urdu+presentation_forms")
        self.assertEqual((arabic["exact"], arabic["char_edits"]), (1, 0))

    def test_new_normalization_flags_combine_and_defaults_unchanged(self):
        ref = ["\ufedb\u0640\u200c\ufefb"]
        pred = ["کلا"]
        raw = evaluate(ref, pred)
        self.assertEqual(raw["normalization"], "raw")
        self.assertGreater(raw["char_edits"], 0)
        result = evaluate(
            ref, pred,
            normalize_arabic_urdu=True, strip_kashida=True,
            strip_invisible=True, normalize_presentation_forms=True,
        )
        self.assertEqual(
            result["normalization"],
            "raw+arabic_urdu+strip_kashida+strip_invisible+presentation_forms",
        )
        self.assertEqual((result["exact"], result["char_edits"]), (1, 0))

    def test_compare_forwards_new_normalization_flags(self):
        ref = ["\ufedb\u0640\u200c\ufefb"]
        engines = {"clean": ["کلا"], "dirty": ["کبا"]}
        raw = compare(ref, engines)
        self.assertEqual(raw["normalization"], "raw")
        self.assertGreater(raw["engines"][0]["char_edits"], 0)
        normalized = compare(
            ref, engines,
            normalize_arabic_urdu=True, strip_kashida=True,
            strip_invisible=True, normalize_presentation_forms=True,
        )
        self.assertEqual(
            normalized["normalization"],
            "raw+arabic_urdu+strip_kashida+strip_invisible+presentation_forms",
        )
        self.assertEqual(normalized["ranking"], ["clean", "dirty"])
        self.assertEqual(normalized["engines"][0]["cer"], 0)
        self.assertGreater(normalized["engines"][1]["char_edits"], 0)

    def test_character_error_taxonomy(self):
        substitution = evaluate(["abc"], ["axc"])
        self.assertEqual(substitution["char_error_counts"],
                         {"substitutions": 1, "deletions": 0, "insertions": 0})
        self.assertEqual(substitution["top_char_errors"],
                         [{"op": "sub", "ref": "b", "pred": "x", "count": 1}])
        deletion = evaluate(["abc"], ["ac"])
        self.assertEqual(deletion["char_error_counts"],
                         {"substitutions": 0, "deletions": 1, "insertions": 0})
        self.assertEqual(deletion["top_char_errors"],
                         [{"op": "del", "ref": "b", "pred": "", "count": 1}])
        insertion = evaluate(["ac"], ["abc"])
        self.assertEqual(insertion["char_error_counts"],
                         {"substitutions": 0, "deletions": 0, "insertions": 1})
        self.assertEqual(insertion["top_char_errors"],
                         [{"op": "ins", "ref": "", "pred": "b", "count": 1}])

    def test_taxonomy_aggregates_across_mismatched_lines_only(self):
        result = evaluate(["abcd", "xyz", ""], ["abXd", "xz", "12"])
        self.assertEqual(result["char_error_counts"],
                         {"substitutions": 1, "deletions": 1, "insertions": 2})
        self.assertEqual(result["char_edits"], 4)
        self.assertEqual(sum(result["char_error_counts"].values()), result["char_edits"])
        matched = evaluate(["سلام", "کتاب"], ["سلام", "کتاب"])
        self.assertEqual(matched["char_error_counts"],
                         {"substitutions": 0, "deletions": 0, "insertions": 0})
        self.assertEqual(matched["top_char_errors"], [])

    def test_taxonomy_uses_normalized_text(self):
        raw = evaluate(["بِ"], ["ب"])
        self.assertEqual(raw["char_error_counts"],
                         {"substitutions": 0, "deletions": 1, "insertions": 0})
        normalized = evaluate(["بِ"], ["ب"], strip_diacritics=True)
        self.assertEqual(normalized["char_error_counts"],
                         {"substitutions": 0, "deletions": 0, "insertions": 0})
        self.assertEqual(normalized["top_char_errors"], [])

    def test_taxonomy_top_pairs_sorted_and_capped(self):
        result = evaluate(["ی"] * 25, ["ي"] * 25)
        self.assertEqual(result["char_error_counts"],
                         {"substitutions": 25, "deletions": 0, "insertions": 0})
        self.assertEqual(result["top_char_errors"],
                         [{"op": "sub", "ref": "ی", "pred": "ي", "count": 25}])
        many = evaluate([chr(0x0627 + i) for i in range(12)],
                        [chr(0x0627 + i + 40) for i in range(12)])
        self.assertEqual(many["char_error_counts"]["substitutions"], 12)
        self.assertEqual(len(many["top_char_errors"]), 10)
        ordered = evaluate(["aa", "b"], ["bb", "x"])
        self.assertEqual(ordered["top_char_errors"], [
            {"op": "sub", "ref": "a", "pred": "b", "count": 2},
            {"op": "sub", "ref": "b", "pred": "x", "count": 1},
        ])

    def test_taxonomy_matches_distance_on_long_hirschberg_inputs(self):
        a = "ا" * 70
        b = "ب" * 70
        result = evaluate([a], [b])
        self.assertEqual(distance(a, b), 70)
        self.assertEqual(result["char_edits"], 70)
        self.assertEqual(result["char_error_counts"],
                         {"substitutions": 70, "deletions": 0, "insertions": 0})
        self.assertEqual(result["top_char_errors"],
                         [{"op": "sub", "ref": "ا", "pred": "ب", "count": 70}])
        rng = random.Random(7)
        alphabet = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
        for _ in range(10):
            x = "".join(rng.choices(alphabet, k=rng.randint(65, 90)))
            y = "".join(rng.choices(alphabet, k=rng.randint(65, 90)))
            report = evaluate([x], [y])
            self.assertEqual(sum(report["char_error_counts"].values()), distance(x, y))
            self.assertEqual(report["char_edits"], distance(x, y))

    def test_compare_python_api_ranks_by_cer(self):
        ref = ["abc", "def"]
        engines = {
            "poor": ["xyz", "uvw"],
            "good": ["abc", "def"],
            "medium": ["abd", "def"],
        }
        report = compare(ref, engines)
        self.assertEqual(report["mode"], "compare")
        self.assertEqual(report["normalization"], "raw")
        self.assertEqual(report["winner"], "good")
        self.assertEqual(report["ranking"], ["good", "medium", "poor"])
        self.assertEqual([e["rank"] for e in report["engines"]], [1, 2, 3])
        self.assertEqual([e["engine"] for e in report["engines"]], ["good", "medium", "poor"])
        self.assertEqual([e["name"] for e in report["engines"]], ["good", "medium", "poor"])
        self.assertEqual(report["engines"][0]["cer"], 0)
        self.assertAlmostEqual(report["engines"][1]["cer"], 1 / 6)
        self.assertAlmostEqual(report["engines"][2]["cer"], 1.0)
        self.assertEqual(report["engines"][1]["exact"], 1)
        self.assertEqual(report["engines"][1]["char_edits"], 1)
        self.assertEqual(report["lines"], 2)

    def test_compare_accepts_list_pairs_and_tie_breaks(self):
        report = compare(["ab"], [("zeta", ["ax"]), ("alpha", ["ay"])])
        self.assertEqual(report["ranking"], ["alpha", "zeta"])
        self.assertEqual([e["rank"] for e in report["engines"]], [1, 2])
        self.assertEqual(report["engines"][0]["cer"], .5)

    def test_compare_forwards_normalization_to_every_engine(self):
        ref = ["کتابِ، ۱۲۳"]
        engines = {"arabic": ["كتاب, 123"], "urdu": ["کتاب, 123"]}
        raw = compare(ref, engines)
        self.assertGreater(raw["engines"][0]["char_edits"], 0)
        self.assertGreater(raw["engines"][1]["char_edits"], 0)
        normalized = compare(
            ref, engines,
            normalize_arabic_urdu=True,
            strip_diacritics=True,
            normalize_punctuation=True,
            normalize_digits=True,
        )
        self.assertEqual(normalized["normalization"],
                         "raw+arabic_urdu+strip_diacritics+punctuation+digits")
        self.assertTrue(all(e["cer"] == 0 for e in normalized["engines"]))
        self.assertEqual(normalized["ranking"], ["arabic", "urdu"])

    def test_compare_rejects_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "At least one engine"):
            compare(["a"], {})
        with self.assertRaisesRegex(ValueError, "Duplicate engine"):
            compare(["a"], [("same", ["a"]), ("same", ["a"])])
        with self.assertRaisesRegex(ValueError, "Engine 'bad'"):
            compare(["a", "b"], {"bad": ["a"]})
        with self.assertRaises(ValueError):
            compare(["a"], {1: ["a"]})
        with self.assertRaises(TypeError):
            compare(["a"], [1])

    def test_default_raw_script_is_backward_compatible(self):
        default = evaluate(["کتاب"], ["كتاب"])
        explicit = evaluate(["کتاب"], ["كتاب"], script="raw")
        self.assertEqual(default, explicit)
        self.assertEqual(default["script"], "raw")
        self.assertEqual(default["normalization"], "raw")
        self.assertFalse(any(default["normalization_options"].values()))
        comparison = compare(["a"], {"x": ["a"]})
        self.assertEqual(comparison["script"], "raw")
        self.assertFalse(any(comparison["normalization_options"].values()))

    def test_script_presets_cover_languages_and_metadata(self):
        cases = (
            (
                "urdu-arabic",
                ["\ufedb\u0650\u0640\u200cتاب"],
                ["کتاب"],
                "raw+arabic_urdu+strip_diacritics+strip_kashida+"
                "strip_invisible+presentation_forms",
                ("normalize_arabic_urdu", "strip_diacritics", "strip_kashida",
                 "strip_invisible", "normalize_presentation_forms"),
                ("nfc", "normalize_punctuation", "normalize_digits",
                 "normalize_devanagari_punctuation"),
            ),
            (
                "arabic",
                ["\ufedb\u0650\u0640\u200cتاب"],
                ["كتاب"],
                "raw+strip_diacritics+strip_kashida+strip_invisible+"
                "presentation_forms",
                ("strip_diacritics", "strip_kashida", "strip_invisible",
                 "normalize_presentation_forms"),
                ("nfc", "normalize_arabic_urdu", "normalize_punctuation",
                 "normalize_digits", "normalize_devanagari_punctuation"),
            ),
            (
                "devanagari",
                ["नमस्ते।\u200c"],
                ["नमस्ते."],
                "NFC+punctuation+strip_invisible+devanagari_punctuation",
                ("nfc", "normalize_punctuation", "strip_invisible",
                 "normalize_devanagari_punctuation"),
                ("normalize_arabic_urdu", "strip_diacritics",
                 "normalize_digits", "strip_kashida",
                 "normalize_presentation_forms"),
            ),
            (
                "latin",
                ["“Hello” — it’s\u200b…"],
                ['"Hello" - it\'s...'],
                "NFC+punctuation+strip_invisible",
                ("nfc", "normalize_punctuation", "strip_invisible"),
                ("normalize_arabic_urdu", "strip_diacritics",
                 "normalize_digits", "strip_kashida",
                 "normalize_presentation_forms",
                 "normalize_devanagari_punctuation"),
            ),
            (
                "universal",
                ["\ufedb\u200c“Hello”"],
                ['ك"Hello"'],
                "NFC+punctuation+strip_invisible+presentation_forms",
                ("nfc", "normalize_punctuation", "strip_invisible",
                 "normalize_presentation_forms"),
                ("normalize_arabic_urdu", "strip_diacritics",
                 "normalize_digits", "strip_kashida",
                 "normalize_devanagari_punctuation"),
            ),
        )
        for script, ref, pred, mode, enabled, disabled in cases:
            with self.subTest(script=script):
                raw = evaluate(ref, pred)
                self.assertEqual(raw["exact"], 0)
                self.assertEqual(raw["script"], "raw")
                self.assertFalse(any(raw["normalization_options"].values()))
                result = evaluate(ref, pred, script=script)
                self.assertEqual(result["script"], script)
                self.assertEqual(result["normalization"], mode)
                self.assertEqual((result["exact"], result["char_edits"]), (1, 0))
                self.assertTrue(all(isinstance(value, bool)
                                    for value in result["normalization_options"].values()))
                for key in enabled:
                    self.assertTrue(result["normalization_options"][key], key)
                for key in disabled:
                    self.assertFalse(result["normalization_options"][key], key)
        # Devanagari double danda and Latin NFC/Devanagari double danda checks.
        self.assertEqual(
            evaluate(["समाप्त॥"], ["समाप्त.."], script="devanagari")["exact"], 1
        )
        self.assertEqual(evaluate(["café"], ["cafe\u0301"], script="latin")["exact"], 1)
        # Universal is intentionally safe: no Urdu remap, diacritic strip or kashida strip.
        self.assertEqual(evaluate(["كتاب"], ["کتاب"], script="universal")["exact"], 0)
        self.assertEqual(evaluate(["بِ"], ["ب"], script="universal")["exact"], 0)
        self.assertEqual(evaluate(["کـتاب"], ["کتاب"], script="universal")["exact"], 0)

    def test_script_preset_overrides_and_combinations(self):
        urdu = evaluate(["كتاب"], ["کتاب"], script="urdu-arabic")
        self.assertEqual(urdu["exact"], 1)
        no_urdu_map = evaluate(
            ["كتاب"], ["کتاب"], script="urdu-arabic",
            normalize_arabic_urdu=False,
        )
        self.assertEqual(no_urdu_map["exact"], 0)
        self.assertFalse(no_urdu_map["normalization_options"]["normalize_arabic_urdu"])
        self.assertTrue(no_urdu_map["normalization_options"]["strip_kashida"])
        self.assertEqual(
            no_urdu_map["normalization"],
            "raw+strip_diacritics+strip_kashida+strip_invisible+presentation_forms",
        )
        self.assertEqual(evaluate(["بِ"], ["ب"], script="urdu-arabic")["exact"], 1)
        no_diacritics = evaluate(
            ["بِ"], ["ب"], script="urdu-arabic", strip_diacritics=False,
        )
        self.assertEqual(no_diacritics["exact"], 0)
        self.assertFalse(no_diacritics["normalization_options"]["strip_diacritics"])
        self.assertTrue(no_diacritics["normalization_options"]["strip_kashida"])

        legacy = evaluate(["کـتاب"], ["کتاب"], strip_kashida=True)
        explicit_raw = evaluate(
            ["کـتاب"], ["کتاب"], script="raw", strip_kashida=True,
        )
        self.assertEqual(legacy["exact"], 1)
        self.assertEqual(explicit_raw["normalization"], "raw+strip_kashida")
        self.assertEqual(explicit_raw["script"], "raw")
        self.assertEqual(explicit_raw["normalization_options"],
                         legacy["normalization_options"])
        self.assertEqual(explicit_raw["exact"], legacy["exact"])

        arabic_plus = evaluate(
            ["كتاب"], ["کتاب"], script="arabic", normalize_arabic_urdu=True,
        )
        self.assertEqual(arabic_plus["exact"], 1)
        self.assertEqual(
            arabic_plus["normalization"],
            "raw+arabic_urdu+strip_diacritics+strip_kashida+strip_invisible+"
            "presentation_forms",
        )
        self.assertTrue(arabic_plus["normalization_options"]["normalize_arabic_urdu"])

        latin_plus = evaluate(
            ["“۱۲۳”"], ['"123"'], script="latin", normalize_digits=True,
        )
        self.assertEqual(latin_plus["exact"], 1)
        self.assertTrue(latin_plus["normalization_options"]["normalize_digits"])
        self.assertIn("digits", latin_plus["normalization"])

        devanagari_override = evaluate(
            ["नमस्ते।\u200c"], ["नमस्ते."], script="devanagari",
            strip_invisible=False,
        )
        self.assertEqual(devanagari_override["exact"], 0)
        self.assertFalse(
            devanagari_override["normalization_options"]["strip_invisible"]
        )
        self.assertEqual(
            devanagari_override["normalization"],
            "NFC+punctuation+devanagari_punctuation",
        )

    def test_compare_script_forwarding_and_invalid_preset(self):
        ref = ["كتاب"]
        engines = {"arabic": ["كتاب"], "urdu": ["کتاب"]}
        urdu = compare(ref, engines, script="urdu-arabic")
        self.assertEqual(urdu["script"], "urdu-arabic")
        self.assertEqual(
            urdu["normalization"],
            "raw+arabic_urdu+strip_diacritics+strip_kashida+strip_invisible+"
            "presentation_forms",
        )
        self.assertTrue(urdu["normalization_options"]["normalize_arabic_urdu"])
        self.assertTrue(all(engine["cer"] == 0 for engine in urdu["engines"]))
        arabic = compare(ref, engines, script="arabic")
        self.assertEqual(arabic["script"], "arabic")
        self.assertFalse(arabic["normalization_options"]["normalize_arabic_urdu"])
        self.assertEqual(arabic["winner"], "arabic")
        self.assertEqual(arabic["engines"][0]["cer"], 0)
        self.assertGreater(arabic["engines"][1]["char_edits"], 0)
        overridden = compare(
            ref, engines, script="urdu-arabic", normalize_arabic_urdu=False,
        )
        self.assertEqual(overridden["winner"], "arabic")
        self.assertFalse(overridden["normalization_options"]["normalize_arabic_urdu"])
        with self.assertRaisesRegex(ValueError, "Unknown script preset"):
            evaluate(["a"], ["a"], script="klingon")
        with self.assertRaisesRegex(ValueError, "Unknown script preset"):
            compare(["a"], {"x": ["a"]}, script="klingon")
