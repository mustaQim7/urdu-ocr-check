# Changes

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
