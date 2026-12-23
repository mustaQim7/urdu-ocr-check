[![CI](https://github.com/mustaQim7/urdu-ocr-check/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mustaQim7/urdu-ocr-check/actions/workflows/ci.yml) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/downloads/) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#why-urdu-ocr-check)

# urdu-ocr-check — Offline Urdu OCR Evaluation (CER, WER, Variants & Error Taxonomy)

**Urdu OCR evaluation** for **Nastaliq / Arabic script**: measure **Character Error Rate (CER)**, **Word Error Rate (WER)**, **Arabic vs Urdu kaf/yeh variants**, blank predictions, and character-level errors. **Offline, zero-dependency**, runs on **Python 3.9+** with the standard library only — no pip install or API keys — and ships as a **single-file `.pyz`**.

## Why urdu-ocr-check?

- **Zero external dependencies** — Python standard library only; no pip install or API keys.
- **Fully offline, privacy-safe local evaluation** — inputs are read and scored on your device, and reports omit full input lines.
- **Single-file `.pyz` distribution** — download `urdu-ocr-check.pyz` and run it without extraction or installation.
- **Blank-line and variant detection** — finds missing predictions and lines that differ only by Arabic vs Urdu kaf/yeh lookalikes.
- **Configurable normalization flags** — `--normalize-arabic-urdu`, `--strip-diacritics`, `--normalize-punctuation`, and `--normalize-digits` (plus `--nfc`), all opt-in.
- **Character-level error taxonomy** — exact totals for substitutions, deletions, and insertions, plus top mismatched character pairs.

## Quickstart

Run the offline demo or compare aligned UTF-8 files (reference first, prediction second). Replace `ocrcheck.py` with `urdu-ocr-check.pyz` when using the single-file download.

```sh
python ocrcheck.py --demo
python ocrcheck.py examples/reference.txt examples/prediction.txt \
  --normalize-arabic-urdu --strip-diacritics \
  --normalize-punctuation --normalize-digits
python ocrcheck.py examples/reference.txt examples/prediction.txt --json
```

Short sample report output from the normalized comparison:

```text
Mode raw+arabic_urdu+strip_diacritics+punctuation+digits | Lines 3 | Exact 1 | Blank 1
CER 31.25% (5/16)
WER 50.00% (2/4)
Char errors | Substitutions 1 | Deletions 4 | Insertions 0
Top char errors (top 10) U+0627-><empty> (1), U+0646-><empty> (1), U+067E-><empty> (1), U+06CC-><empty> (1), U+0646->U+06A9 (1)
```

Python API:

```python
from ocrcheck import evaluate

report = evaluate(
    ["کتاب، ۱۲۳"],
    ["كتاب, 123"],
    normalize_arabic_urdu=True,
    normalize_punctuation=True,
    normalize_digits=True,
)
assert report["exact"] == 1
assert report["char_error_counts"] == {
    "substitutions": 0, "deletions": 0, "insertions": 0
}
```

**ک or ك?** Two letters can look almost identical and still change the score.

Compare OCR output with a human transcription, one line at a time. Find blank
predictions, review character and word errors, and spot Urdu text differences
that can be hard to see on a phone. Works offline with Python 3.9+ and its
standard library. Takes text files as input. Image recognition is outside its scope.

**Urdu** · اصل متن اور او سی آر کا نتیجہ دو الگ فائلوں میں رکھیں۔ دونوں فائلوں میں سطروں کی ترتیب ایک جیسی ہونی چاہیے۔ اگر کوئی سطر پڑھی نہ جا سکے تو اس کی جگہ خالی سطر چھوڑیں۔

**Hinglish** · Ek file mein sahi text rakho aur doosri mein OCR ka result.
Dono files ki line ka order ek jaisa rakho. Agar OCR ne kuch nahi padha toh
uski line khaali rakho. CER aksharon ki galti ka rate hai aur WER lafzon ka.
Dono mein kam score behtar hai.

## Try it

The demo runs entirely on your device. No account, API key or pip packages
are needed. Use Python 3.9 or later.

**Single-file download** · Get `urdu-ocr-check.pyz` from [Releases](https://github.com/mustaQim7/urdu-ocr-check/releases/latest).
In its folder, run `python urdu-ocr-check.pyz --demo`. No extraction is needed.
With Python installed in Termux and access to Android Downloads already set up, try

```sh
python "$HOME/storage/downloads/urdu-ocr-check.pyz" --demo
```

**From source on Android** · If needed, install Python and Git in Termux with
`pkg install python git`. Run the following from a directory without an existing
`urdu-ocr-check` folder.

```sh
git clone --depth 1 https://github.com/mustaQim7/urdu-ocr-check.git &&
cd urdu-ocr-check &&
python ocrcheck.py --demo
```

**Without Git** · Download and extract the [source ZIP](https://github.com/mustaQim7/urdu-ocr-check/archive/refs/heads/main.zip).
In the folder containing `ocrcheck.py`, run `python ocrcheck.py --demo`.
On systems where the interpreter is called `python3`, use that name instead.

**Your own files** · Save the correct transcription and the OCR predictions
as separate UTF-8 text files. Give the correct file first. For example, use
the two sample files to get a text report or a JSON report.

```sh
python ocrcheck.py examples/reference.txt examples/prediction.txt
python ocrcheck.py examples/reference.txt examples/prediction.txt --json
```

Flags also work before or between the two files. Use `--` before names beginning
with a dash. A successful run exits with status 0 even when the text contains
errors. Invalid input exits with status 2 and sends an explanation to stderr.

## Read the result

The three invented example pairs illustrate distinct problems.

| Line | Reference | OCR | What to inspect |
| --- | --- | --- | --- |
| 1 | کتاب | كتاب | Urdu kaf U+06A9 became Arabic kaf U+0643 |
| 2 | میرا نام | میرا کام | One letter changed in the second word |
| 3 | پانی | *(empty)* | No prediction for the line |

The demo reports **37.50% character error rate (CER)** and **75.00% word
error rate (WER)**. The first two lines contain one character error each.
The empty prediction costs four more character edits. That gives six edits
across 16 reference characters. Three of the four reference words differ.
Line 3 is also listed in `blank_lines`, so you can find the missed line without
printing its text. The scores describe the included examples. To assess a real system, use held-out data
you have permission to evaluate and record the model, preprocessing, data
split, script and normalization mode.

## Compare multiple OCR engines

`--compare` scores two or more prediction files against the same reference file and prints a leaderboard sorted by CER (lowest error first). `--json` and all normalization flags work in compare mode.

```sh
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt [ENGINE3.txt ...]
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt \
  --normalize-arabic-urdu --strip-diacritics --json
```

Generate a deterministic synthetic benchmark (no randomness) to try compare mode offline. `--generate-benchmark DIR` writes `reference.txt`, `predictions/engine_good.txt`, `predictions/engine_medium.txt` (with Arabic kaf/yeh variants and diacritics), and `predictions/engine_poor.txt` (heavy errors and blank lines). Existing benchmark files are not overwritten.

```sh
python ocrcheck.py --generate-benchmark benchmark
python ocrcheck.py benchmark/reference.txt --compare \
  benchmark/predictions/engine_good.txt \
  benchmark/predictions/engine_medium.txt \
  benchmark/predictions/engine_poor.txt
```

Sample leaderboard from the generated benchmark:

```text
Comparison | Mode raw | Lines 8
Rank  Engine filename       CER     WER  Exact Lines  Blank Lines  Char Edits
----  -----------------  ------  ------  -----------  -----------  ----------
   1  engine_good.txt     0.58%   2.50%            7            0           1
   2  engine_medium.txt  13.37%  50.00%            0            0          23
   3  engine_poor.txt    91.86%  97.50%            0            3         158
```

The JSON report includes `engines` (ranked per-engine metrics plus `rank`, `engine`, and character error taxonomy fields), `winner`, and `ranking`. From Python, `compare(reference_lines, engines)` accepts a dict or list of `(name, prediction_lines)` pairs, applies the same normalization options as `evaluate()`, and returns the same structured data.

## Scoring rules

- Supply two aligned UTF-8 files in logical reading order, reference first.
  Use plain text without NUL bytes. CR, LF and CRLF are accepted.
  An initial UTF-8 BOM and line terminators are excluded. Preserve spaces,
  punctuation, diacritics and all other code points. Unequal line counts
  stop the run. The reported line is where one file ends first. It cannot
  identify which earlier line was omitted. A single missing prediction for a
  one-line document needs one blank line, not a zero-byte file.
- The default is raw text (identical to v0.2.0). Opt in to any combination of
  normalization flags, recorded in the report's `normalization` field:
  - `--nfc` — canonical Unicode normalization (NFC) of both inputs.
  - `--normalize-arabic-urdu` — map Arabic kaf `ك` (`U+0643`) to Urdu `ک`
    (`U+06A9`), Arabic yeh `ي` (`U+064A`) to Urdu `ی` (`U+06CC`), and Arabic
    heh `ه` (`U+0647`) to Urdu `ہ` (`U+06C1`).
  - `--strip-diacritics` — remove Arabic/Urdu harakat and combining
    diacritics (category `Mn` in the Arabic blocks `U+0600`–`U+06FF` and
    `U+08A0`–`U+08FF`).
  - `--normalize-punctuation` — map Arabic/Urdu punctuation (`،`, `؛`, `؟`,
    `۔`, `٪`, `٫`, `٬`) and curly quotes, dashes, guillemets and ellipsis to
    ASCII equivalents.
  - `--normalize-digits` — map Urdu/Extended Arabic-Indic (`۰`–`۹`) and
    Arabic-Indic (`٠`–`٩`) digits to ASCII `0`–`9`.
- For each line compute Levenshtein distance with unit insert, delete and
  substitute costs. Sum the distances, then divide by total reference units.
  CER uses Unicode code points including spaces. WER splits on whitespace,
  keeping attached punctuation. Exact counts compare full lines in the chosen
  mode. Blank counts include whitespace-only predictions.
- Across all mismatched lines, character-level edits are broken down into exact
  totals of **substitutions**, **deletions**, and **insertions** (summing to
  `char_edits`), along with the top ten mismatched character pairs (`ref` ->
  `pred`, using `<empty>` for deletions/insertions and Unicode code points for
  non-ASCII characters in text output).
- Empty reference lines can contribute insertions. A zero total denominator
  gives `n/a` or JSON `null`. Rates can exceed 100%. JSON uses ratios, so
  0.25 means 25%.
- Diagnostics list the first ten matching line numbers, starting at one.
  Variant-only means unequal lines become equal if Arabic kaf and yeh are
  mapped to Urdu kaf and Farsi yeh. This diagnostic never changes scores.
  Unicode format controls (category Cf) include intentional joiners. Check
  the source before deciding whether to change them.
- Files are streamed in pairs. Equal prefixes and suffixes are skipped
  before exact scoring with the Myers bit-vector algorithm. Use aligned
  lines for long documents. A single very long, heavily changed line may
  still require significant processing time and memory.

Example commands and a `--demo` report showing the new error breakdown:

```sh
python ocrcheck.py --demo --normalize-arabic-urdu
python ocrcheck.py examples/reference.txt examples/prediction.txt \
  --nfc --normalize-arabic-urdu --strip-diacritics \
  --normalize-punctuation --normalize-digits
```

```text
Demo | invented text pairs
Mode raw | Lines 3 | Exact 0 | Blank 1
CER 37.50% (6/16)
WER 75.00% (3/4)
Char errors | Substitutions 2 | Deletions 4 | Insertions 0
Top char errors (top 10) U+0627-><empty> (1), U+0646-><empty> (1), U+067E-><empty> (1), U+06CC-><empty> (1), U+0646->U+06A9 (1), U+06A9->U+0643 (1)
Mismatches (first 10 lines) 1, 2, 3
Blank predictions (first 10 lines) 3
Kaf/yeh variants only (first 10 lines) 1
```

## Python API

From a source checkout, run Python in the project directory.

```python
from ocrcheck import evaluate

report = evaluate(["کتاب", "پانی"], ["كتاب", ""])
assert report["char_edits"] == 5
assert report["char_error_counts"] == {"substitutions": 1, "deletions": 4, "insertions": 0}
assert report["blank_lines"] == [2]

normalized = evaluate(
    ["کتاب، ۱۲۳"],
    ["كتاب, 123"],
    normalize_arabic_urdu=True,
    normalize_punctuation=True,
    normalize_digits=True,
)
assert normalized["exact"] == 1
```

`evaluate` accepts two strings or two iterables of lines. A string is a
document. An empty string represents one blank line. For streamed input,
supply one string per line without its line terminator. An empty list means
zero lines. Opt-in keyword arguments are `nfc=False`,
`normalize_arabic_urdu=False`, `strip_diacritics=False`,
`normalize_punctuation=False`, and `normalize_digits=False`. The default mode
counts Unicode code points, so a visible letter plus a combining mark can count
as two units. The report includes `char_error_counts` (dict with
`substitutions`, `deletions`, and `insertions`) and `top_char_errors` (up to ten
dicts with `op`, `ref`, `pred`, and `count`).

## Feedback and privacy

The program reads files locally and omits full input lines from the report.
`top_char_errors` reports only individual differing characters (escaped as
`\uXXXX` in JSON and printed as code points or printable ASCII in text output).
Check any report before sharing. [Report a bug or suggest an improvement](https://github.com/mustaQim7/urdu-ocr-check/issues/new/choose)
with invented examples. Keep private documents outside the project.

See [Contributing](CONTRIBUTING.md) for test commands and safe bug reports.

## License

[MIT](LICENSE)
