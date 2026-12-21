# Contributing to Urdu OCR Check

A small example can be more useful than an entire scanned page. Issues in Urdu,
Hinglish or English are welcome.

## Reproduce a problem

- Report the output of `python --version` and `python ocrcheck.py --version`.
- Mention your platform, for example Android with Termux.
- Invent a minimal reference line and prediction that show the difference.
  Include Unicode code points for characters that look alike.
- Show the expected edit count, actual edit count and any options such as
  `--nfc`. A missing line and an empty prediction have different meanings.

GitHub issues and pull requests are public. Leave out private documents,
file paths containing names, email addresses, credentials and screenshots
of personal information.

## Check a change

Run from the project root with Python 3.9 or later.

```sh
python -B -W error -m unittest -v
python ocrcheck.py --demo
python ocrcheck.py examples/reference.txt examples/prediction.txt --json
```

To reproduce the release, run `python build_pyz.py` from a clean source
checkout. It writes a new `urdu-ocr-check.pyz`, refuses to overwrite a file,
and prints a SHA-256 digest. Run `python -I urdu-ocr-check.pyz --demo` to
try it outside the source directory. The archive contains only the two
runtime scripts and the license.

Add a small regression test for a bug fix. Explain changes to scoring with
a worked example. Keep the raw default and never silently fold characters.
Use only the standard library so the tool stays usable offline.

Review the files you stage before committing. Keep private test data outside
the repository. Use a separate branch and open a pull request with the
commands you ran and the results you actually saw.
