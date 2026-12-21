"""Offline OCR evaluation on aligned lines of UTF-8 text."""
import argparse
import io
import json
import sys
import unicodedata as ud
from collections import defaultdict
from contextlib import ExitStack
from functools import lru_cache
from itertools import chain, zip_longest

__version__ = "0.2.0"

# For diagnostics only. Do not use these mappings to compute error rates.
VARIANTS = str.maketrans({"ك": "ک", "ي": "ی"})
DEMO = (["کتاب", "میرا نام", "پانی"], ["كتاب", "میرا کام", ""])
LIMIT = 10


def distance(a, b):
    """Exact Levenshtein distance for strings or sequences of word tokens."""
    if a == b:
        return 0
    if len(a) > len(b):
        a, b = b, a

    # Equal ends can be retained in an optimal alignment. Index the shorter
    # middle only, so a small edit in a long line costs very little memory.
    start, end = 0, len(a)
    while start < end and a[start] == b[start]:
        start += 1
    stop = len(b)
    while end > start and a[end - 1] == b[stop - 1]:
        end -= 1
        stop -= 1
    size = end - start
    if not size:
        return stop - start

    positions = defaultdict(list)
    for index in range(start, end):
        positions[a[index]].append(index - start)

    # Bound the mask cache even when each word is different. Store every
    # pattern position only once. Build dense masks in linear time.
    @lru_cache(maxsize=128)
    def mask(token):
        indexes = positions.get(token)
        if not indexes:
            return 0
        if len(indexes) < 32:
            return sum(1 << i for i in indexes)
        data = bytearray(size // 8 + 1)
        for i in indexes:
            data[i // 8] |= 1 << (i % 8)
        return int.from_bytes(data, "little")

    # Myers' bit-vector recurrence for global unit-cost edit distance.
    # Bits represent +1 and -1 steps in a column of the edit matrix.
    last = 1 << (size - 1)
    full = (last << 1) - 1
    positive, negative, score = full, 0, size
    for j in range(start, stop):
        equal = mask(b[j])
        vertical = equal | negative
        horizontal = (((equal & positive) + positive) ^ positive) | equal
        increase = negative | ~(horizontal | positive)
        decrease = positive & horizontal
        if increase & last:
            score += 1
        elif decrease & last:
            score -= 1
        # The leading 1 charges for insertions before the first match.
        increase = (increase << 1) | 1
        positive = ((decrease << 1) | ~(vertical | increase)) & full
        negative = vertical & increase
    return score


def lines(stream):
    """Read logical lines, removing only a file-initial BOM and line endings."""
    for number, row in enumerate(stream, 1):
        if number == 1 and row.startswith("\ufeff"):
            row = row[1:]
            if not row:  # A BOM with no line terminator is an empty file.
                return
        yield row.removesuffix("\n")


def _as_lines(value):
    if isinstance(value, str):
        # A literal empty prediction represents one missed line.
        if value == "":
            return ("",)
        return lines(io.StringIO(value, newline=None))
    return value


def evaluate(ref, pred, *, nfc=False):
    """Score two text strings or iterables of lines without line terminators."""
    chars = words = ce = we = exact = blank = count = 0
    variants, controls, errors, blanks = [], [], [], []
    missing = object()
    pairs = zip_longest(_as_lines(ref), _as_lines(pred), fillvalue=missing)
    for count, (a, b) in enumerate(pairs, 1):
        if a is missing or b is missing:
            shorter = "reference" if a is missing else "prediction"
            raise ValueError(
                f"Files differ in length at line {count}. The {shorter} input "
                "ended first. Keep blank predictions as empty lines."
            )
        for label, text in (("reference", a), ("prediction", b)):
            if not isinstance(text, str):
                raise TypeError(f"Expected text in {label} at line {count}.")
            if "\x00" in text:
                raise ValueError(
                    f"NUL in {label} at line {count}. Check for binary data or UTF-16. "
                    "Use UTF-8 text."
                )
        if nfc:
            a, b = ud.normalize("NFC", a), ud.normalize("NFC", b)
        aa, bb = a.split(), b.split()
        chars += len(a)
        words += len(aa)
        ce += distance(a, b)
        we += distance(aa, bb)
        exact += a == b
        if not bb:
            blank += 1
            if len(blanks) < LIMIT:
                blanks.append(count)
        if a != b:
            if len(errors) < LIMIT:
                errors.append(count)
            if len(variants) < LIMIT and a.translate(VARIANTS) == b.translate(VARIANTS):
                variants.append(count)
        if len(controls) < LIMIT and any(ud.category(c) == "Cf" for c in chain(a, b)):
            controls.append(count)
    if not count:
        raise ValueError("No lines to score.")
    return {
        "version": __version__, "normalization": "NFC" if nfc else "raw",
        "unicode_version": ud.unidata_version,
        "lines": count, "exact": exact, "blank": blank,
        "ref_chars": chars, "ref_words": words, "char_edits": ce, "word_edits": we,
        "cer": ce / chars if chars else None, "wer": we / words if words else None,
        "mismatch_lines": errors, "blank_lines": blanks,
        "variant_lines": variants, "format_control_lines": controls,
    }


def _file_lines(stack, path, label):
    try:
        stream = stack.enter_context(open(path, encoding="utf-8"))
        yield from lines(stream)
    except UnicodeDecodeError:
        raise ValueError(f"The {label} file is not valid UTF-8 text.") from None
    except OSError as error:
        raise ValueError(f"Cannot read {label} file ({error.strerror}).") from None


def percentage(value):
    return "n/a" if value is None else f"{value:.2%}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="urdu-ocr-check", description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"Urdu OCR Check {__version__}")
    parser.add_argument("files", nargs="*", metavar="FILE", help="Reference file then OCR file")
    parser.add_argument("--demo", action="store_true", help="Try three invented Urdu lines")
    parser.add_argument("--nfc", action="store_true", help="Apply Unicode NFC to both inputs")
    parser.add_argument("--json", action="store_true", help="Return JSON with rates as ratios")
    argv = list(sys.argv[1:] if argv is None else argv)
    # Keep everything after -- literal, including a filename such as --demo.
    if "--" in argv:
        stop = argv.index("--")
        remaining = argv[stop + 1:]
        argv = argv[:stop]
    else:
        remaining = []
    args, unknown = parser.parse_known_intermixed_args(argv)
    if unknown:
        parser.error("Unknown option. See --help. Put -- before filenames starting with a dash.")
    args.files.extend(remaining)
    if args.demo and args.files:
        parser.error("--demo does not take files")
    if args.demo:
        report = evaluate(*DEMO, nfc=args.nfc)
    elif len(args.files) == 2:
        try:
            with ExitStack() as stack:
                ref = _file_lines(stack, args.files[0], "reference")
                pred = _file_lines(stack, args.files[1], "prediction")
                report = evaluate(ref, pred, nfc=args.nfc)
        except ValueError as error:
            parser.error(str(error))
    else:
        parser.error("Use --demo or give two files in order (reference, prediction).")
    if args.json:
        print(json.dumps(report, ensure_ascii=True, allow_nan=False))
        return
    if args.demo:
        print("Demo | invented text pairs")
    r = report
    print(f"Mode {r['normalization']} | Lines {r['lines']} | Exact {r['exact']} | Blank {r['blank']}")
    print(f"CER {percentage(r['cer'])} ({r['char_edits']}/{r['ref_chars']})")
    print(f"WER {percentage(r['wer'])} ({r['word_edits']}/{r['ref_words']})")
    for key, label in (("mismatch_lines", "Mismatches"), ("blank_lines", "Blank predictions"),
                       ("variant_lines", "Kaf/yeh variants only"),
                       ("format_control_lines", "Unicode format controls")):
        if r[key]:
            print(f"{label} (first {LIMIT} lines) {', '.join(map(str, r[key]))}")


if __name__ == "__main__":
    main()
