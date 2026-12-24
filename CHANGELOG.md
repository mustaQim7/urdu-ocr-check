# Changes

## 0.6.0 (2026-12-24)

- Add `--format html` for single evaluations (including `--demo`), `--compare`, and `--compare-dir`. Reports are self-contained HTML5 with inline CSS only, escaped filenames and diagnostics, summary cards, metadata, a top character errors table, and a ranked compare leaderboard with green/yellow/red CER badges.
- Add `--compare-dir DIR` to read `DIR/reference.txt` and every sorted `*.txt` file in `DIR/predictions/`, forwarding `--format`, `--script`/`--preset`, and normalization flags to the existing comparison logic while rejecting incompatible options.
- Add multilingual script presets via `--script`/`--preset` and `script=` on `evaluate()` and `compare()`: `raw` (default, v0.5.0-compatible), `urdu-arabic` (Urdu-first default bundle), `arabic` (safe Arabic normalization without Urdu kaf/yeh remapping), `devanagari`, `latin`, and `universal`. Individual normalization flags combine with presets, Python flags accept `None`/`True`/`False` overrides, and CLI `--no-*` switches disable preset defaults.
- Add Devanagari danda/double-danda and abbreviation-sign punctuation normalization (`--normalize-devanagari-punctuation`).
- Report active `script` and effective `normalization_options` in text, JSON, CSV, Markdown, and HTML output while preserving legacy raw-mode metrics and fields.

## 0.5.0 (2026-12-24)

- Add opt-in deep Urdu normalization flags `--strip-kashida` (`strip_kashida`), `--strip-invisible` (`strip_invisible`), and `--normalize-presentation-forms` (`normalize_presentation_forms`) to the CLI, `evaluate()`, and `compare()`. Default raw scoring remains identical to v0.4.0.
- Add `--format text|json|csv|markdown` for single evaluations and `--compare` leaderboards. Text remains the default and `--json` continues to work; CSV uses RFC4180-safe quoting with summary metrics, error breakdown, and ranked engine rows, while Markdown emits compact GitHub-flavored tables.

## 0.4.0 (2026-12-24)

- Add `--compare` and `compare(reference_lines, engines)` for ranked multi-engine comparison against one reference, with a CER-sorted text leaderboard and structured JSON report containing per-engine metrics, `winner`, and `ranking`. `--json` and all normalization flags work in compare mode.
- Add `--generate-benchmark DIR` to write a deterministic frozen Urdu/Arabic-script benchmark with good, medium (Arabic variants and diacritics), and poor (heavy errors and blank lines) prediction files.

## 0.3.0

- Add opt-in Urdu/Arabic normalization to the CLI and `evaluate()`: `--normalize-arabic-urdu` (`normalize_arabic_urdu`), `--strip-diacritics` (`strip_diacritics`), `--normalize-punctuation` (`normalize_punctuation`), and `--normalize-digits` (`normalize_digits`). Default raw scoring remains unchanged from v0.2.0.
- Add character-level error taxonomy to text and JSON reports: exact `substitutions`, `deletions`, and `insertions` totals (`char_error_counts`), plus up to ten top mismatched character pairs (`top_char_errors`).
- Record active normalization flags in the report's `normalization` field and expand documentation and tests for the new options and error breakdown.

## 0.2.0

- Score a Python string as a document, preserving line order and intentional blank predictions.
- Accept CLI options between filenames and preserve literal filenames after `--`.
- Distinguish invalid UTF-8, NUL bytes, missing files and unequal line counts. Identify the input by role.
- Keep command help readable when the Windows console cannot display the installation path.
- List up to ten blank prediction line numbers in both output formats. Existing rate definitions are unchanged.
- Skip matching ends and use exact bit-vector edit distance for the remaining text.
- Build a standalone Python archive with repeatable contents and test it outside the source directory.

## 0.1.0

- First release with CER, WER, exact lines, blank counts, Urdu letter diagnostics and opt-in NFC.
