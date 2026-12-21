# Urdu OCR Check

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

**Android and Termux** · If needed, install Python and Git with
`pkg install python git`. Then run this in a new directory.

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
These illustrate the calculation. To assess a real system, use held-out data
you have permission to evaluate and record the model, preprocessing, data
split, script and normalization mode.

## Scoring rules

- Supply two aligned UTF-8 files in logical reading order, reference first.
  An initial UTF-8 BOM and line terminators are excluded. Preserve spaces,
  punctuation, diacritics and all other code points. A missing line ends
  the run with an error. An empty final prediction needs a blank line.
- The default is raw text. Add `--nfc` for canonical Unicode normalization
  of both files. This choice is recorded in the report.
- For each line compute Levenshtein distance with unit insert, delete and
  substitute costs. Sum the distances, then divide by total reference units.
  CER uses Unicode code points including spaces. WER splits on whitespace,
  keeping attached punctuation. Exact counts compare full lines in the chosen
  mode. Blank counts include whitespace-only predictions.
- Empty reference lines can contribute insertions. A zero total denominator
  gives `n/a` or JSON `null`. Rates can exceed 100%. JSON uses ratios, so
  0.25 means 25%.
- Diagnostics list the first ten matching line numbers, starting at one.
  Variant-only means unequal lines become equal if Arabic kaf and yeh are
  mapped to Urdu kaf and Farsi yeh. This diagnostic never changes scores.
  Unicode format controls (category Cf) include intentional joiners. Check
  the source before deciding whether to change them.
- Files are streamed in pairs. Each distance calculation uses a single
  previous row of working memory and can take quadratic time. Use line crops
  or short aligned lines for long documents.

## Feedback and privacy

The program reads files locally and omits the input text from the report.
Check any report before sharing. [Report a bug or suggest an improvement](https://github.com/mustaQim7/urdu-ocr-check/issues/new/choose)
with invented examples. Keep private documents outside the project.

See [Contributing](CONTRIBUTING.md) for test commands and safe bug reports.

## License

[MIT](LICENSE)
