---
name: Benchmark result
about: Share OCR engine comparison results from urdu-ocr-check
title: "[Benchmark]: "
labels: benchmark
---

## Benchmark summary

Briefly describe the OCR engines, language/script, and what you are comparing.

## Environment

- `python --version`:
- `python ocrcheck.py --version`:
- OS/Termux environment:
- Script preset or normalization flags used (for example `--script urdu-arabic`):

## Command used

```sh
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt --format markdown
```

You can also paste output generated with `--format csv`:

```sh
python ocrcheck.py REFERENCE.txt --compare ENGINE1.txt ENGINE2.txt --format csv
```

## Results

Paste the Markdown leaderboard or CSV output here.

```text

```

## Notes

Add any caveats, such as dataset size, preprocessing, fonts, or OCR engine versions.

> **Privacy warning:** GitHub issues are public. Use invented or public test data
> and remove private documents, personal text, credentials, and private paths.
