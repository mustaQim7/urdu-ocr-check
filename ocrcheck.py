"""Offline OCR evaluation on aligned lines of UTF-8 text."""
import argparse
import json
import unicodedata as ud
from contextlib import ExitStack
from itertools import zip_longest

__version__ = "0.1.0"

# For diagnostics only. Do not use these mappings to compute error rates.
VARIANTS = str.maketrans({"ك": "ک", "ي": "ی"})
DEMO = (["کتاب", "میرا نام", "پانی"], ["كتاب", "میرا کام", ""])


def distance(a, b):
    """Levenshtein distance in O(min(len(a), len(b))) auxiliary space."""
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev = row
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j-1] + (x != y)))
    return row[-1]


def evaluate(ref, pred, *, nfc=False):
    """Return corpus totals and up to ten line numbers per diagnostic."""
    chars = words = ce = we = exact = blank = count = 0
    variants, controls, errors = [], [], []
    for count, (a, b) in enumerate(zip_longest(ref, pred), 1):
        if a is None or b is None:
            raise ValueError(f"Files differ in length at line {count}. Keep blank predictions.")
        if nfc:
            a, b = ud.normalize("NFC", a), ud.normalize("NFC", b)
        aa, bb = a.split(), b.split()
        chars += len(a)
        words += len(aa)
        ce += distance(a, b)
        we += distance(aa, bb)
        exact += a == b
        blank += not bb
        if a != b:
            if len(errors) < 10:
                errors.append(count)
            if len(variants) < 10 and a.translate(VARIANTS) == b.translate(VARIANTS):
                variants.append(count)
        if len(controls) < 10 and any(ud.category(c) == "Cf" for c in a + b):
            controls.append(count)
    if not count:
        raise ValueError("No lines to score.")
    return dict(version=__version__, normalization="NFC" if nfc else "raw", unicode_version=ud.unidata_version,
                lines=count, exact=exact, blank=blank, ref_chars=chars, ref_words=words,
                char_edits=ce, word_edits=we, cer=ce/chars if chars else None,
                wer=we/words if words else None, mismatch_lines=errors,
                variant_lines=variants, format_control_lines=controls)


def lines(stream):
    for row in stream:
        yield row.removesuffix("\n")


def percentage(value):
    return "n/a" if value is None else f"{value:.2%}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"Urdu OCR Check {__version__}")
    parser.add_argument("files", nargs="*", metavar="FILE", help="Reference file then OCR file")
    parser.add_argument("--demo", action="store_true", help="Try three invented Urdu lines")
    parser.add_argument("--nfc", action="store_true", help="Apply Unicode NFC to both inputs")
    parser.add_argument("--json", action="store_true", help="Return JSON with rates as ratios")
    args = parser.parse_args(argv)
    if args.demo and args.files:
        parser.error("--demo does not take files")
    if args.demo:
        print_demo = not args.json
        report = evaluate(*DEMO, nfc=args.nfc)
    elif len(args.files) == 2:
        print_demo = False
        try:
            with ExitStack() as stack:
                streams = [stack.enter_context(open(p, encoding="utf-8-sig")) for p in args.files]
                report = evaluate(lines(streams[0]), lines(streams[1]), nfc=args.nfc)
        except UnicodeDecodeError:
            parser.error("Both inputs must be UTF-8 text.")
        except OSError as error:
            parser.error(f"Cannot read input file ({error.strerror}).")
        except ValueError as error:
            parser.error(str(error))
    else:
        parser.error("Use --demo or give two files in order (reference, prediction).")
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
        return
    if print_demo:
        print("Demo | invented text pairs")
    r = report
    print(f"Mode {r['normalization']} | Lines {r['lines']} | Exact {r['exact']} | Blank {r['blank']}")
    print(f"CER {percentage(r['cer'])} ({r['char_edits']}/{r['ref_chars']})")
    print(f"WER {percentage(r['wer'])} ({r['word_edits']}/{r['ref_words']})")
    for key, label in (("mismatch_lines", "Mismatches"), ("variant_lines", "Kaf/yeh variants only"),
                       ("format_control_lines", "Unicode format controls")):
        if r[key]:
            print(f"{label} (first 10 lines) {', '.join(map(str, r[key]))}")


if __name__ == "__main__":
    main()
