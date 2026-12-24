[![CI](https://github.com/mustaQim7/urdu-ocr-check/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mustaQim7/urdu-ocr-check/actions/workflows/ci.yml) [![Live Demo: Interactive HTML Leaderboard](https://img.shields.io/badge/Live%20Demo-Interactive%20HTML%20Leaderboard-blue)](https://mustaqim7.github.io/urdu-ocr-check/) [![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/downloads/) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#why-urdu-ocr-check)

# urdu-ocr-check — Urdu-first & Multilingual Offline OCR Evaluation (CER, WER, Variants, Error Taxonomy)

**Live Demo:** [Interactive HTML Leaderboard](https://mustaqim7.github.io/urdu-ocr-check/) — explore the visually formatted v0.6.0 report in your browser.

**Urdu-first OCR evaluation** for **Nastaliq / Arabic script** with multilingual presets for Arabic, Hindi/Devanagari, English/Latin, and mixed-script documents: measure **Character Error Rate (CER)**, **Word Error Rate (WER)**, **Arabic vs Urdu kaf/yeh variants**, blank predictions, and character-level errors. **Offline, zero-dependency**, runs on **Python 3.9+** with the standard library only — no pip install or API keys — and ships as a **single-file `.pyz`**.

## Why urdu-ocr-check?

- **Zero external dependencies** — Python standard library only; no pip install or API keys.
- **Fully offline, privacy-safe local evaluation** — inputs are read and scored on your device, and reports omit full input lines.
- **Single-file `.pyz` distribution** — download `urdu-ocr-check.pyz` and run it without extraction or installation.
- **Urdu-first with multilingual presets** — start from raw or choose `urdu-arabic`, `arabic`, `devanagari`, `latin`, or `universal`; individual normalization flags can still be added or disabled.
- **Blank-line and variant detection** — finds missing predictions and lines that differ only by Arabic vs Urdu kaf/yeh lookalikes.
- **Configurable normalization flags** — `--strip-kashida`, `--strip-invisible`, `--normalize-presentation-forms`, `--normalize-arabic-urdu`, `--strip-diacritics`, `--normalize-punctuation`, `--normalize-digits`, and `--normalize-devanagari-punctuation` (plus `--nfc`), all opt-in.
- **Character-level error taxonomy** — exact totals for substitutions, deletions, and insertions, plus top mismatched character pairs.
- **Report formats** — plain text (default), JSON, RFC4180-safe CSV, GitHub-flavored Markdown tables, and self-contained HTML5 reports with inline CSS only.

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

### Quickstart options (v0.6.0)

- **Live Demo** — open the [Interactive HTML Leaderboard](https://mustaqim7.github.io/urdu-ocr-check/) directly in your browser.
- **Script presets** — `--script` (alias `--preset`) accepts `raw`, `urdu-arabic`, `arabic`, `devanagari`, `latin`, and `universal`. See [Script presets](#script-presets-urdu-first--multilingual).
- **Visual HTML reports** — `--format html` emits a self-contained HTML5 report with inline CSS only, summary cards, metadata, top character errors, and color-coded compare leaderboards.
- **Batch folder comparison** — `--compare-dir DIR` reads `DIR/reference.txt` and every sorted `*.txt` file in `DIR/predictions/`, forwarding `--format`, `--script`/`--preset`, and normalization flags.

```sh
python ocrcheck.py examples/reference.txt examples/prediction.txt --script urdu-arabic
python ocrcheck.py examples/reference.txt examples/prediction.txt --format html > report.html
python ocrcheck.py --compare-dir benchmark --format html > leaderboard.html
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

## Script presets (Urdu-first & multilingual)

Use `--script` (alias `--preset`) or pass `script=` to `evaluate()` and `compare()`. The default is `raw`, which is identical to v0.5.0 when no flags are passed. Add individual flags to a preset, or use the corresponding `--no-*` switch to disable a preset default.

| Preset | Effective normalization |
| --- | --- |
| `raw` | None (default, v0.5.0-compatible) |
| `urdu-arabic` | Arabic-to-Urdu mapping, diacritics, kashida, invisible marks, presentation forms |
| `arabic` | Diacritics, kashida, invisible marks, presentation forms (no Urdu kaf/yeh remap) |
| `devanagari` | NFC, invisible marks, Devanagari danda/punctuation variants |
| `latin` | NFC, invisible marks, smart quotes/dashes/punctuation to ASCII |
| `universal` | NFC, invisible marks, presentation forms, punctuation normalization |

```sh
python ocrcheck.py reflect_urdu.txt ocr_urdu.txt --script urdu-arabic
python ocrcheck.py reference_hi.txt ocr_hi.txt --script devanagari --json
python ocrcheck.py reference_en.txt ocr_en.txt --script latin --format markdown
python ocrcheck.py mixed_ref.txt --compare engine1.txt engine2.txt --script universal
python ocrcheck.py urdu_ref.txt ocr.txt --script urdu-arabic --no-strip-kashida
```

```python
from ocrcheck import evaluate

report = evaluate(
    ["“Hello” — it’s\u200b…"],
    ['"Hello" - it\'s...'],
    script="latin",
)
assert report["exact"] == 1
assert report["script"] == "latin"
assert report["normalization_options"]["normalize_punctuation"] is True
```

Reports include the active `script` and `normalization_options` (boolean map of effective settings) in text, JSON, CSV, Markdown, and HTML output. The legacy `normalization` mode string and all existing metrics remain unchanged.

## Compare multiple OCR engines

`--compare` scores two or more prediction files against the same reference file and prints a leaderboard sorted by CER (lowest error first). `--json`, `--format`, `--script`, and all normalization flags work in compare mode.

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

Use `--compare-dir DIR` to read `DIR/reference.txt` and automatically discover every `*.txt` file in `DIR/predictions/` (sorted by filename), then print the ranked leaderboard. It supports `--format`, `--script`/`--preset`, and all normalization flags, and cannot be combined with `--compare`, `--generate-benchmark`, `--demo`, or positional files.

```sh
python ocrcheck.py --compare-dir benchmark
python ocrcheck.py --compare-dir benchmark --script urdu-arabic --format html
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

## Report formats

Use `--format text|json|csv|markdown|html` for single evaluations, `--compare` leaderboards, and `--compare-dir` folders. The default remains `text`, and `--json` continues to work as before.

```sh
python ocrcheck.py examples/reference.txt examples/prediction.txt --format markdown
python ocrcheck.py examples/reference.txt examples/prediction.txt --format csv
python ocrcheck.py examples/reference.txt examples/prediction.txt --format html
python ocrcheck.py --demo --format html
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt --format markdown
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt --format csv
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt --format html
python ocrcheck.py --compare-dir benchmark --format html
```

HTML output is a self-contained HTML5 document with inline CSS only, no JavaScript and no external assets. It escapes filenames, labels, and character diagnostics, shows metadata and summary cards plus a top character errors table for single evaluations, and renders the ranked compare leaderboard with color-coded CER badges (green `<5%`, yellow `5%–20%`, red `>=20%`).

Markdown output is a compact GitHub-flavored table. Single-evaluation markdown has `Metric` and `Value` columns; compare markdown has the same ranked leaderboard columns as the text output:

```markdown
| Rank | Engine filename | CER | WER | Exact Lines | Blank Lines | Char Edits | Script | Effective normalization |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| 1 | engine_good.txt | 0.58% | 2.50% | 7 | 0 | 1 | raw | none |
| 2 | engine_medium.txt | 13.37% | 50.00% | 0 | 0 | 23 | raw | none |
| 3 | engine_poor.txt | 91.86% | 97.50% | 0 | 3 | 158 | raw | none |
```

CSV output is RFC4180-safe (quoted fields as needed). Single evaluation columns:

```text
version,normalization,unicode_version,lines,exact,blank,ref_chars,ref_words,char_edits,word_edits,cer,wer,substitutions,deletions,insertions,top_char_errors,script,normalization_options
```

Compare CSV writes one row per ranked engine with columns:

```text
rank,engine,lines,cer,wer,exact,blank,ref_chars,ref_words,char_edits,word_edits,substitutions,deletions,insertions,top_char_errors,script,normalization_options
```

CER and WER cells are raw ratios (`0.375` is 37.50%); `top_char_errors` and `normalization_options` are compact JSON in quoted cells. `--json` cannot be combined with a non-JSON `--format`. `--format json` is equivalent to `--json`.

## Scoring rules

- Supply two aligned UTF-8 files in logical reading order, reference first.
  Use plain text without NUL bytes. CR, LF and CRLF are accepted.
  An initial UTF-8 BOM and line terminators are excluded. Preserve spaces,
  punctuation, diacritics and all other code points. Unequal line counts
  stop the run. The reported line is where one file ends first. It cannot
  identify which earlier line was omitted. A single missing prediction for a
  one-line document needs one blank line, not a zero-byte file.
- The default is raw text (identical to v0.5.0 when no preset/flags are passed).
  Select a multilingual preset with `--script` or opt in to any combination of
  normalization flags, recorded in the report's `normalization` field along
  with `script` and effective `normalization_options`:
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
  - `--strip-kashida` — remove Arabic tatweel/kashida (`U+0640`).
  - `--strip-invisible` — remove bidi controls and invisible formatting
    characters (`U+200B`–`U+200F`, `U+202A`–`U+202E`, `U+2060`,
    `U+2066`–`U+2069`, `U+FEFF`).
  - `--normalize-presentation-forms` — convert Arabic Presentation Forms-A
    (`U+FB50`–`U+FDFF`) and Forms-B (`U+FE70`–`U+FEFF`) to base Unicode using
    standard Unicode NFKC mapping. Combine with the flags above for Nastaliq
    OCR output that mixes presentation glyphs, kashida, diacritics, and
    invisible bidi characters.
  - `--normalize-devanagari-punctuation` — map Devanagari danda (`।`),
    double danda (`॥`), and abbreviation sign (`॰`) to ASCII punctuation.
  - Presets bundle these flags for common scripts: `urdu-arabic` (Urdu-first),
    `arabic` (no Urdu kaf/yeh remap), `devanagari`, `latin`, and `universal`.
    Individual flags still combine with presets; `--no-*` switches disable a
    preset default from the CLI.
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
    ["کتابِ، ۱۲۳"],
    ["كتاب, 123"],
    normalize_arabic_urdu=True,
    normalize_punctuation=True,
    normalize_digits=True,
)
assert normalized["exact"] == 1

deep = evaluate(
    ["\ufedb\u0640\u200c\ufefb"],
    ["کلا"],
    normalize_arabic_urdu=True,
    strip_kashida=True,
    strip_invisible=True,
    normalize_presentation_forms=True,
)
assert deep["exact"] == 1

preset = evaluate(
    ["नमस्ते।\u200c"],
    ["नमस्ते."],
    script="devanagari",
)
assert preset["exact"] == 1
assert preset["normalization_options"]["normalize_devanagari_punctuation"] is True
```

`evaluate` accepts two strings or two iterables of lines. A string is a
document. An empty string represents one blank line. For streamed input,
supply one string per line without its line terminator. An empty list means
zero lines. `script` defaults to `"raw"`; available presets are `raw`,
`urdu-arabic`, `arabic`, `devanagari`, `latin`, and `universal`. Opt-in
keyword arguments default to `None` (inherit the preset; off in raw mode) and
are `nfc`, `normalize_arabic_urdu`, `strip_diacritics`,
`normalize_punctuation`, `normalize_digits`, `strip_kashida`,
`strip_invisible`, `normalize_presentation_forms`, and
`normalize_devanagari_punctuation`; passing `True` or `False` explicitly
enables or disables that option on top of the preset. `compare()` accepts the
same options. The default mode counts Unicode code points, so a visible letter
plus a combining mark can count as two units. The report includes `script`,
`normalization_options`, `char_error_counts` (dict with `substitutions`,
`deletions`, and `insertions`), and `top_char_errors` (up to ten dicts with
`op`, `ref`, `pred`, and `count`).

## Feedback and privacy

The program reads files locally and omits full input lines from the report.
`top_char_errors` reports only individual differing characters (escaped as
`\uXXXX` in JSON and printed as code points or printable ASCII in text output).
Check any report before sharing. [Report a bug or suggest an improvement](https://github.com/mustaQim7/urdu-ocr-check/issues/new/choose)
with invented examples. Keep private documents outside the project.

See [Contributing](CONTRIBUTING.md) for test commands and safe bug reports.

## License

[MIT](LICENSE)
