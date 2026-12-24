"""Offline OCR evaluation on aligned lines of UTF-8 text."""
import argparse
import csv
import html
import io
import json
import sys
import unicodedata as ud
from collections import Counter, defaultdict
from collections.abc import Mapping
from contextlib import ExitStack
from functools import lru_cache
from itertools import chain, zip_longest
from pathlib import Path

__version__ = "0.6.0"

# For diagnostics only. Do not use these mappings to compute default error rates.
VARIANTS = str.maketrans({"ك": "ک", "ي": "ی"})
ARABIC_URDU_MAP = str.maketrans({
    "\u0643": "\u06a9",  # Arabic kaf -> Urdu kaf
    "\u064a": "\u06cc",  # Arabic yeh -> Urdu yeh
    "\u0647": "\u06c1",  # Arabic heh -> Urdu heh goal
})
DIACRITICS_MAP = str.maketrans({
    cp: None
    for start, stop in ((0x0600, 0x0700), (0x08A0, 0x0900))
    for cp in range(start, stop)
    if ud.category(chr(cp)) == "Mn"
})
PUNCTUATION_MAP = str.maketrans({
    "\u060c": ",",    # Arabic comma
    "\u061b": ";",    # Arabic semicolon
    "\u061f": "?",    # Arabic question mark
    "\u06d4": ".",    # Arabic/Urdu full stop
    "\u066a": "%",    # Arabic percent sign
    "\u066b": ".",    # Arabic decimal separator
    "\u066c": ",",    # Arabic thousands separator
    "\u2018": "'",    # Left single quotation mark
    "\u2019": "'",    # Right single quotation mark
    "\u201c": '"',    # Left double quotation mark
    "\u201d": '"',    # Right double quotation mark
    "\u2013": "-",    # En dash
    "\u2014": "-",    # Em dash
    "\u2026": "...",  # Horizontal ellipsis
    "\u00ab": '"',    # Left double angle quotation mark
    "\u00bb": '"',    # Right double angle quotation mark
})
DIGITS_MAP = str.maketrans({
    **{ord("\u06f0") + i: str(i) for i in range(10)},  # Urdu/Persian digits
    **{ord("\u0660") + i: str(i) for i in range(10)},  # Arabic-Indic digits
})
KASHIDA_MAP = str.maketrans({
    "\u0640": None,  # Arabic tatweel / kashida
})
INVISIBLE_MAP = str.maketrans({
    cp: None
    for cp in (
        0x200B, 0x200C, 0x200D, 0x200E, 0x200F,
        0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
        0x2060, 0x2066, 0x2067, 0x2068, 0x2069,
        0xFEFF,
    )
})


def _build_presentation_map():
    mapping = {}
    for start, stop in ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF)):
        for cp in range(start, stop + 1):
            char = chr(cp)
            normalized = ud.normalize("NFKC", char)
            if normalized != char:
                mapping[char] = normalized
    return str.maketrans(mapping)


PRESENTATION_MAP = _build_presentation_map()
DEVANAGARI_PUNCTUATION_MAP = str.maketrans({
    "\u0964": ".",   # Devanagari danda
    "\u0965": "..",  # Devanagari double danda
    "\u0970": ".",   # Devanagari abbreviation sign
})
NORMALIZATION_KEYS = (
    "nfc",
    "normalize_arabic_urdu",
    "strip_diacritics",
    "normalize_punctuation",
    "normalize_digits",
    "strip_kashida",
    "strip_invisible",
    "normalize_presentation_forms",
    "normalize_devanagari_punctuation",
)
_RAW_NORMALIZATION = {key: False for key in NORMALIZATION_KEYS}
SCRIPT_PRESETS = {
    "raw": {},
    "urdu-arabic": {
        "normalize_arabic_urdu": True,
        "strip_diacritics": True,
        "strip_kashida": True,
        "strip_invisible": True,
        "normalize_presentation_forms": True,
    },
    "arabic": {
        "strip_diacritics": True,
        "strip_kashida": True,
        "strip_invisible": True,
        "normalize_presentation_forms": True,
    },
    "devanagari": {
        "nfc": True,
        "normalize_punctuation": True,
        "normalize_devanagari_punctuation": True,
        "strip_invisible": True,
    },
    "latin": {
        "nfc": True,
        "normalize_punctuation": True,
        "strip_invisible": True,
    },
    "universal": {
        "nfc": True,
        "normalize_punctuation": True,
        "strip_invisible": True,
        "normalize_presentation_forms": True,
    },
}


def _resolve_normalization(script, options):
    if not isinstance(script, str) or script not in SCRIPT_PRESETS:
        supported = ", ".join(SCRIPT_PRESETS)
        raise ValueError(
            f"Unknown script preset: {script!r}. Supported presets: {supported}."
        )
    resolved = dict(_RAW_NORMALIZATION)
    resolved.update(SCRIPT_PRESETS[script])
    for key in NORMALIZATION_KEYS:
        value = options.get(key)
        if value is not None:
            resolved[key] = bool(value)
    return resolved


DEMO = (["کتاب", "میرا نام", "پانی"], ["كتاب", "میرا کام", ""])
LIMIT = 10
_DP_CELL_LIMIT = 4096

BENCHMARK_REFERENCE = (
    "کتاب میں علم ہے",
    "پانی زندگی کی بنیاد ہے",
    "یہ ایک سادہ جملہ ہے",
    "ہم روز صبح مطالعہ کرتے ہیں",
    "اسکول میں بچے پڑھتے ہیں",
    "دوستی ایک قیمتی تحفہ ہے",
    "سورج مشرق سے نکلتا ہے",
    "محنت کامیابی کی کنجی ہے",
)
BENCHMARK_GOOD = (
    "کتاب میں علم ہے",
    "پانی زندگی کی بنیاد ہے",
    "یہ ایک سادہ جملہ ہے",
    "ہم روز صبح مطالعہ کرتے ھیں",
    "اسکول میں بچے پڑھتے ہیں",
    "دوستی ایک قیمتی تحفہ ہے",
    "سورج مشرق سے نکلتا ہے",
    "محنت کامیابی کی کنجی ہے",
)
BENCHMARK_MEDIUM = (
    "كتاب میں عِلم هے",
    "پانی زندگى كی بنیاد هے",
    "یہ ایك سادہ جمل ہے",
    "ہم روز صبح مطالعہ كرتے ہيں",
    "اسكول میں بچے پڑھتے هيں",
    "دوستی ایك قیمتی تحفہ هَے",
    "سورج مشرق سے نكلتا هے",
    "محنت كامیاب كی كنجی هے",
)
BENCHMARK_POOR = (
    "کباب",
    "",
    "غلط جملہ",
    "سال",
    "",
    "دوست",
    "",
    "غلط",
)
BENCHMARK_NAMES = (
    "reference.txt",
    "predictions/engine_good.txt",
    "predictions/engine_medium.txt",
    "predictions/engine_poor.txt",
)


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


def _normalize_text(
    text,
    *,
    nfc=False,
    normalize_arabic_urdu=False,
    strip_diacritics=False,
    normalize_punctuation=False,
    normalize_digits=False,
    strip_kashida=False,
    strip_invisible=False,
    normalize_presentation_forms=False,
    normalize_devanagari_punctuation=False,
):
    if normalize_presentation_forms:
        text = text.translate(PRESENTATION_MAP)
    if nfc:
        text = ud.normalize("NFC", text)
    if strip_kashida:
        text = text.translate(KASHIDA_MAP)
    if strip_invisible:
        text = text.translate(INVISIBLE_MAP)
    if strip_diacritics:
        text = text.translate(DIACRITICS_MAP)
    if normalize_arabic_urdu:
        text = text.translate(ARABIC_URDU_MAP)
    if normalize_punctuation:
        text = text.translate(PUNCTUATION_MAP)
    if normalize_devanagari_punctuation:
        text = text.translate(DEVANAGARI_PUNCTUATION_MAP)
    if normalize_digits:
        text = text.translate(DIGITS_MAP)
    return text


def _normalization_mode(
    *,
    nfc=False,
    normalize_arabic_urdu=False,
    strip_diacritics=False,
    normalize_punctuation=False,
    normalize_digits=False,
    strip_kashida=False,
    strip_invisible=False,
    normalize_presentation_forms=False,
    normalize_devanagari_punctuation=False,
):
    base = "NFC" if nfc else "raw"
    extras = []
    if normalize_arabic_urdu:
        extras.append("arabic_urdu")
    if strip_diacritics:
        extras.append("strip_diacritics")
    if normalize_punctuation:
        extras.append("punctuation")
    if normalize_digits:
        extras.append("digits")
    if strip_kashida:
        extras.append("strip_kashida")
    if strip_invisible:
        extras.append("strip_invisible")
    if normalize_presentation_forms:
        extras.append("presentation_forms")
    if normalize_devanagari_punctuation:
        extras.append("devanagari_punctuation")
    return "+".join([base, *extras])


def _edit_scores_row(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            sub = prev[j - 1] + (ca != cb)
            dele = prev[j] + 1
            ins = curr[j - 1] + 1
            curr[j] = sub if sub <= dele and sub <= ins else (dele if dele <= ins else ins)
        prev = curr
    return prev


def _align_dp(a, b):
    n, m = len(a), len(b)
    table = [list(range(m + 1))]
    for i, ca in enumerate(a, 1):
        prev = table[-1]
        row = [i] + [0] * m
        for j, cb in enumerate(b, 1):
            sub = prev[j - 1] + (ca != cb)
            dele = prev[j] + 1
            ins = row[j - 1] + 1
            row[j] = sub if sub <= dele and sub <= ins else (dele if dele <= ins else ins)
        table.append(row)
    edits = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and table[i][j] == table[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            if a[i - 1] != b[j - 1]:
                edits.append(("sub", a[i - 1], b[j - 1]))
            i -= 1
            j -= 1
        elif i > 0 and table[i][j] == table[i - 1][j] + 1:
            edits.append(("del", a[i - 1], ""))
            i -= 1
        else:
            edits.append(("ins", "", b[j - 1]))
            j -= 1
    edits.reverse()
    return edits


def _align_hirschberg(a, b):
    if not a:
        return [("ins", "", ch) for ch in b]
    if not b:
        return [("del", ch, "") for ch in a]
    if len(a) == 1:
        ch = a[0]
        idx = b.find(ch)
        if idx >= 0:
            return [("ins", "", x) for x in b[:idx]] + [("ins", "", x) for x in b[idx + 1:]]
        return [("sub", ch, b[0])] + [("ins", "", x) for x in b[1:]]
    if len(b) == 1:
        ch = b[0]
        idx = a.find(ch)
        if idx >= 0:
            return [("del", x, "") for x in a[:idx]] + [("del", x, "") for x in a[idx + 1:]]
        return [("sub", a[0], ch)] + [("del", x, "") for x in a[1:]]
    if len(a) * len(b) <= _DP_CELL_LIMIT:
        return _align_dp(a, b)
    mid = len(a) // 2
    left = _edit_scores_row(a[:mid], b)
    right = _edit_scores_row(a[mid:][::-1], b[::-1])[::-1]
    split = min(range(len(b) + 1), key=lambda j: left[j] + right[j])
    return _align_hirschberg(a[:mid], b[:split]) + _align_hirschberg(a[mid:], b[split:])


def _align_edits(a, b):
    """Exact optimal character-level edit operations after trimming shared ends."""
    start, end = 0, min(len(a), len(b))
    while start < end and a[start] == b[start]:
        start += 1
    end_a, end_b = len(a), len(b)
    while end_a > start and end_b > start and a[end_a - 1] == b[end_b - 1]:
        end_a -= 1
        end_b -= 1
    return _align_hirschberg(a[start:end_a], b[start:end_b])


def _format_char(ch):
    if not ch:
        return "<empty>"
    code = ord(ch)
    if 0x21 <= code <= 0x7E and ch != "'":
        return f"'{ch}'"
    return f"U+{code:04X}"


def evaluate(
    ref,
    pred,
    *,
    script="raw",
    nfc=None,
    normalize_arabic_urdu=None,
    strip_diacritics=None,
    normalize_punctuation=None,
    normalize_digits=None,
    strip_kashida=None,
    strip_invisible=None,
    normalize_presentation_forms=None,
    normalize_devanagari_punctuation=None,
):
    """Score two text strings or iterables of lines without line terminators."""
    chars = words = ce = we = exact = blank = count = 0
    substitutions = deletions = insertions = 0
    pair_counts = Counter()
    variants, controls, errors, blanks = [], [], [], []
    norm_opts = _resolve_normalization(script, {
        "nfc": nfc,
        "normalize_arabic_urdu": normalize_arabic_urdu,
        "strip_diacritics": strip_diacritics,
        "normalize_punctuation": normalize_punctuation,
        "normalize_digits": normalize_digits,
        "strip_kashida": strip_kashida,
        "strip_invisible": strip_invisible,
        "normalize_presentation_forms": normalize_presentation_forms,
        "normalize_devanagari_punctuation": normalize_devanagari_punctuation,
    })
    any_norm = any(norm_opts.values())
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
        if any_norm:
            a = _normalize_text(a, **norm_opts)
            b = _normalize_text(b, **norm_opts)
        aa, bb = a.split(), b.split()
        chars += len(a)
        words += len(aa)
        we += distance(aa, bb)
        exact += a == b
        if not bb:
            blank += 1
            if len(blanks) < LIMIT:
                blanks.append(count)
        if a != b:
            edits = _align_edits(a, b)
            ce += len(edits)
            for op, ref_ch, pred_ch in edits:
                if op == "sub":
                    substitutions += 1
                elif op == "del":
                    deletions += 1
                else:
                    insertions += 1
                pair_counts[(op, ref_ch, pred_ch)] += 1
            if len(errors) < LIMIT:
                errors.append(count)
            if len(variants) < LIMIT and a.translate(VARIANTS) == b.translate(VARIANTS):
                variants.append(count)
        if len(controls) < LIMIT and any(ud.category(c) == "Cf" for c in chain(a, b)):
            controls.append(count)
    if not count:
        raise ValueError("No lines to score.")
    top_pairs = [
        {"op": op, "ref": ref_ch, "pred": pred_ch, "count": n}
        for (op, ref_ch, pred_ch), n in sorted(
            pair_counts.items(), key=lambda item: (-item[1], item[0])
        )[:LIMIT]
    ]
    return {
        "version": __version__, "normalization": _normalization_mode(**norm_opts),
        "script": script, "normalization_options": dict(norm_opts),
        "unicode_version": ud.unidata_version,
        "lines": count, "exact": exact, "blank": blank,
        "ref_chars": chars, "ref_words": words, "char_edits": ce, "word_edits": we,
        "cer": ce / chars if chars else None, "wer": we / words if words else None,
        "char_error_counts": {
            "substitutions": substitutions,
            "deletions": deletions,
            "insertions": insertions,
        },
        "top_char_errors": top_pairs,
        "mismatch_lines": errors, "blank_lines": blanks,
        "variant_lines": variants, "format_control_lines": controls,
    }


def compare(
    reference_lines,
    engines,
    *,
    script="raw",
    nfc=None,
    normalize_arabic_urdu=None,
    strip_diacritics=None,
    normalize_punctuation=None,
    normalize_digits=None,
    strip_kashida=None,
    strip_invisible=None,
    normalize_presentation_forms=None,
    normalize_devanagari_punctuation=None,
):
    """Rank multiple OCR engines against one reference by ascending CER."""
    norm_opts = _resolve_normalization(script, {
        "nfc": nfc,
        "normalize_arabic_urdu": normalize_arabic_urdu,
        "strip_diacritics": strip_diacritics,
        "normalize_punctuation": normalize_punctuation,
        "normalize_digits": normalize_digits,
        "strip_kashida": strip_kashida,
        "strip_invisible": strip_invisible,
        "normalize_presentation_forms": normalize_presentation_forms,
        "normalize_devanagari_punctuation": normalize_devanagari_punctuation,
    })
    if isinstance(engines, Mapping):
        items = list(engines.items())
    else:
        items = []
        try:
            iterator = iter(engines)
        except TypeError:
            raise TypeError("Engines must be a mapping or (name, prediction) pairs.") from None
        for item in iterator:
            try:
                name, prediction = item
            except (TypeError, ValueError):
                raise TypeError("Each engine must be a (name, prediction) pair.") from None
            items.append((name, prediction))
    if not items:
        raise ValueError("At least one engine is required.")
    seen = set()
    for name, _ in items:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Engine names must be non-empty strings.")
        if name in seen:
            raise ValueError(f"Duplicate engine name: {name!r}.")
        seen.add(name)
    ref = list(_as_lines(reference_lines))
    entries = []
    for name, prediction in items:
        try:
            report = evaluate(ref, prediction, script=script, **norm_opts)
        except ValueError as error:
            raise ValueError(f"Engine {name!r}: {error}") from None
        except TypeError as error:
            raise TypeError(f"Engine {name!r}: {error}") from None
        entry = {"rank": 0, "engine": name, "name": name}
        for key in (
            "lines", "exact", "blank", "ref_chars", "ref_words",
            "char_edits", "word_edits", "cer", "wer",
            "char_error_counts", "top_char_errors", "mismatch_lines",
            "blank_lines", "variant_lines", "format_control_lines",
        ):
            entry[key] = report[key]
        entries.append(entry)
    entries.sort(key=lambda item: (
        item["cer"] is None,
        item["cer"] if item["cer"] is not None else 0.0,
        item["wer"] is None,
        item["wer"] if item["wer"] is not None else 0.0,
        item["engine"],
    ))
    for rank, entry in enumerate(entries, 1):
        entry["rank"] = rank
    ranking = [entry["engine"] for entry in entries]
    return {
        "version": __version__,
        "mode": "compare",
        "normalization": _normalization_mode(**norm_opts),
        "script": script,
        "normalization_options": dict(norm_opts),
        "unicode_version": ud.unidata_version,
        "lines": entries[0]["lines"],
        "winner": ranking[0],
        "ranking": ranking,
        "engines": entries,
    }


def generate_benchmark(directory):
    """Write a deterministic synthetic Urdu OCR benchmark and return relative names."""
    if not isinstance(directory, (str, Path)) or str(directory) == "":
        raise ValueError("Benchmark directory must not be empty.")
    root = Path(directory)
    targets = (
        (root / BENCHMARK_NAMES[0], BENCHMARK_REFERENCE),
        (root / BENCHMARK_NAMES[1], BENCHMARK_GOOD),
        (root / BENCHMARK_NAMES[2], BENCHMARK_MEDIUM),
        (root / BENCHMARK_NAMES[3], BENCHMARK_POOR),
    )
    for path, _ in targets:
        if path.exists():
            raise ValueError(f"Benchmark file already exists: {path.name}.")
    try:
        (root / "predictions").mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ValueError(f"Cannot create benchmark directory ({error.strerror}).") from None
    created = []
    try:
        for path, text in targets:
            try:
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write("\n".join(text) + "\n")
            except FileExistsError:
                raise ValueError(f"Benchmark file already exists: {path.name}.") from None
            except OSError as error:
                raise ValueError(f"Cannot write benchmark file ({error.strerror}).") from None
            created.append(path)
    except ValueError:
        for path in created:
            try:
                path.unlink()
            except OSError:
                pass
        raise
    return list(BENCHMARK_NAMES)


def _file_lines(stack, path, label):
    try:
        stream = stack.enter_context(open(path, encoding="utf-8"))
        yield from lines(stream)
    except UnicodeDecodeError:
        raise ValueError(f"The {label} file is not valid UTF-8 text.") from None
    except OSError as error:
        raise ValueError(f"Cannot read {label} file ({error.strerror}).") from None


def _compare_dir_inputs(directory):
    """Return reference.txt and sorted prediction paths from a benchmark folder."""
    root = Path(directory)
    if not root.is_dir():
        raise ValueError("Comparison directory does not exist or is not a directory.")
    reference = root / "reference.txt"
    if not reference.is_file():
        raise ValueError("Comparison directory is missing reference.txt.")
    predictions = root / "predictions"
    if not predictions.is_dir():
        raise ValueError("Comparison directory is missing the predictions directory.")
    paths = sorted(
        (path for path in predictions.glob("*.txt") if path.is_file()),
        key=lambda path: path.name,
    )
    if not paths:
        raise ValueError("Comparison directory has no .txt prediction files in predictions directory.")
    return reference, paths


def percentage(value):
    return "n/a" if value is None else f"{value:.2%}"


def _normalization_options_text(options):
    enabled = [key for key in NORMALIZATION_KEYS if options.get(key)]
    return ", ".join(enabled) if enabled else "none"


def _normalization_options_json(options):
    return json.dumps(options, ensure_ascii=True, separators=(",", ":"))


def _top_char_errors_text(items):
    return ", ".join(
        f"{_format_char(item['ref'])}->{_format_char(item['pred'])} ({item['count']})"
        for item in items
    )


def _print_compare_csv(report):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    options_json = _normalization_options_json(report["normalization_options"])
    writer.writerow([
        "rank", "engine", "lines", "cer", "wer", "exact", "blank",
        "ref_chars", "ref_words", "char_edits", "word_edits",
        "substitutions", "deletions", "insertions", "top_char_errors",
        "script", "normalization_options",
    ])
    for engine in report["engines"]:
        counts = engine["char_error_counts"]
        writer.writerow([
            engine["rank"], engine["engine"], engine["lines"],
            engine["cer"], engine["wer"], engine["exact"], engine["blank"],
            engine["ref_chars"], engine["ref_words"],
            engine["char_edits"], engine["word_edits"],
            counts["substitutions"], counts["deletions"], counts["insertions"],
            json.dumps(engine["top_char_errors"], ensure_ascii=True,
                       separators=(",", ":")),
            report["script"], options_json,
        ])
    sys.stdout.write(buffer.getvalue())


def _print_report_csv(report):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    counts = report["char_error_counts"]
    writer.writerow([
        "version", "normalization", "unicode_version", "lines", "exact", "blank",
        "ref_chars", "ref_words", "char_edits", "word_edits", "cer", "wer",
        "substitutions", "deletions", "insertions", "top_char_errors",
        "script", "normalization_options",
    ])
    writer.writerow([
        report["version"], report["normalization"], report["unicode_version"],
        report["lines"], report["exact"], report["blank"],
        report["ref_chars"], report["ref_words"],
        report["char_edits"], report["word_edits"], report["cer"], report["wer"],
        counts["substitutions"], counts["deletions"], counts["insertions"],
        json.dumps(report["top_char_errors"], ensure_ascii=True,
                   separators=(",", ":")),
        report["script"], _normalization_options_json(report["normalization_options"]),
    ])
    sys.stdout.write(buffer.getvalue())


def _markdown_cell(value):
    return (
        str(value).replace("\\", "\\\\").replace("|", "\\|")
        .replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
    )


def _print_report_markdown(report):
    counts = report["char_error_counts"]
    rows = (
        ("Version", report["version"]),
        ("Script", report["script"]),
        ("Normalization", report["normalization"]),
        ("Effective normalization",
         _normalization_options_text(report["normalization_options"])),
        ("Unicode version", report["unicode_version"]),
        ("Lines", report["lines"]),
        ("Exact lines", report["exact"]),
        ("Blank lines", report["blank"]),
        ("Reference chars", report["ref_chars"]),
        ("Reference words", report["ref_words"]),
        ("Char edits", report["char_edits"]),
        ("Word edits", report["word_edits"]),
        ("CER", percentage(report["cer"])),
        ("WER", percentage(report["wer"])),
        ("Substitutions", counts["substitutions"]),
        ("Deletions", counts["deletions"]),
        ("Insertions", counts["insertions"]),
        ("Top char errors", _top_char_errors_text(report["top_char_errors"]) or "none"),
    )
    print("| Metric | Value |")
    print("| --- | --- |")
    for label, value in rows:
        print(f"| {_markdown_cell(label)} | {_markdown_cell(value)} |")


def _print_compare_markdown(report):
    headers = (
        "Rank", "Engine filename", "CER", "WER",
        "Exact Lines", "Blank Lines", "Char Edits",
        "Script", "Effective normalization",
    )
    options_text = _normalization_options_text(report["normalization_options"])
    print("| " + " | ".join(headers) + " |")
    print("| ---: | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |")
    for engine in report["engines"]:
        cells = (
            engine["rank"], engine["engine"], percentage(engine["cer"]),
            percentage(engine["wer"]), engine["exact"], engine["blank"],
            engine["char_edits"], report["script"], options_text,
        )
        print("| " + " | ".join(_markdown_cell(cell) for cell in cells) + " |")


def _html_escape(value):
    return html.escape(str(value), quote=True)


def _cer_badge_class(cer):
    if cer is None:
        return "badge-neutral"
    if cer < 0.05:
        return "badge-green"
    if cer < 0.20:
        return "badge-yellow"
    return "badge-red"


_HTML_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 24px;
  background: #f3f4f6;
  color: #111827;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
  line-height: 1.5;
}
main.report { max-width: 1080px; margin: 0 auto; }
header { margin-bottom: 20px; }
h1 { margin: 0 0 4px; font-size: 1.8rem; }
h2 { margin: 0 0 12px; font-size: 1.15rem; }
.subtitle { margin: 0; color: #4b5563; }
section {
  margin: 0 0 20px;
  padding: 18px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
}
dl {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 6px 18px;
  margin: 0;
}
dt { color: #4b5563; font-weight: 600; }
dd { margin: 0; overflow-wrap: anywhere; }
.card-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
  gap: 12px;
}
.card {
  padding: 14px;
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}
.card-label { color: #4b5563; font-size: 0.82rem; font-weight: 600; }
.card-value { margin-top: 4px; font-size: 1.35rem; font-weight: 700; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 0.94rem; }
th, td {
  padding: 9px 11px;
  border-bottom: 1px solid #e5e7eb;
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}
th { background: #f9fafb; color: #374151; font-weight: 700; }
tbody tr:last-child td { border-bottom: 0; }
.badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-weight: 700;
  white-space: nowrap;
}
.badge-green { background: #dcfce7; color: #166534; }
.badge-yellow { background: #fef9c3; color: #854d0e; }
.badge-red { background: #fee2e2; color: #991b1b; }
.badge-neutral { background: #e5e7eb; color: #374151; }
""".strip()


def _html_document(title, body):
    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{_html_escape(title)}</title>\n"
        "<style>\n"
        f"{_HTML_CSS}\n"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<main class=\"report\">\n"
        f"{body}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )


def _html_metadata(rows):
    items = "\n".join(
        f"<dt>{_html_escape(label)}</dt><dd>{_html_escape(value)}</dd>"
        for label, value in rows
    )
    return (
        "<section class=\"metadata\" aria-label=\"Metadata\">\n"
        "<h2>Metadata</h2>\n"
        f"<dl>\n{items}\n</dl>\n"
        "</section>\n"
    )


def _html_cards(cards):
    items = "\n".join(
        "<div class=\"card\">"
        f"<div class=\"card-label\">{_html_escape(label)}</div>"
        f"<div class=\"card-value\">{_html_escape(value)}</div>"
        "</div>"
        for label, value in cards
    )
    return (
        "<section class=\"summary\" aria-label=\"Summary\">\n"
        "<h2>Summary</h2>\n"
        f"<div class=\"card-grid\">\n{items}\n</div>\n"
        "</section>\n"
    )


def _html_report_metadata(report):
    return (
        ("Version", report["version"]),
        ("Script / preset", report["script"]),
        ("Normalization mode", report["normalization"]),
        ("Effective normalization",
         _normalization_options_text(report["normalization_options"])),
        ("Normalization options", _normalization_options_json(report["normalization_options"])),
        ("Unicode version", report["unicode_version"]),
    )


def _print_report_html(report):
    counts = report["char_error_counts"]
    cards = (
        ("CER", percentage(report["cer"])),
        ("WER", percentage(report["wer"])),
        ("Exact Lines", report["exact"]),
        ("Blank Lines", report["blank"]),
        ("Substitutions", counts["substitutions"]),
        ("Deletions", counts["deletions"]),
        ("Insertions", counts["insertions"]),
    )
    if report["top_char_errors"]:
        error_rows = "\n".join(
            "<tr>"
            f"<td>{_html_escape(item['op'])}</td>"
            f"<td>{_html_escape(_format_char(item['ref']))}</td>"
            f"<td>{_html_escape(_format_char(item['pred']))}</td>"
            f"<td>{_html_escape(item['count'])}</td>"
            "</tr>"
            for item in report["top_char_errors"]
        )
    else:
        error_rows = "<tr><td colspan=\"4\">No character errors.</td></tr>"
    body = (
        "<header>\n"
        "<h1>OCR Evaluation Report</h1>\n"
        "<p class=\"subtitle\">Offline Urdu-first and multilingual OCR evaluation</p>\n"
        "</header>\n"
        + _html_metadata(_html_report_metadata(report))
        + _html_cards(cards)
        + "<section class=\"errors\" aria-label=\"Top character errors\">\n"
        "<h2>Top Character Errors</h2>\n"
        "<div class=\"table-wrap\">\n"
        "<table>\n"
        "<thead><tr><th>Operation</th><th>Reference</th>"
        "<th>Prediction</th><th>Count</th></tr></thead>\n"
        f"<tbody>\n{error_rows}\n</tbody>\n"
        "</table>\n"
        "</div>\n"
        "</section>"
    )
    title = f"Urdu OCR Check {report['version']} - OCR Evaluation Report"
    sys.stdout.write(_html_document(title, body))


def _print_compare_html(report):
    metadata = list(_html_report_metadata(report)) + [
        ("Lines", report["lines"]),
        ("Winner", report["winner"]),
    ]
    rows = []
    for engine in report["engines"]:
        counts = engine["char_error_counts"]
        badge = _cer_badge_class(engine["cer"])
        rows.append(
            "<tr>"
            f"<td>{_html_escape(engine['rank'])}</td>"
            f"<td>{_html_escape(engine['engine'])}</td>"
            f"<td><span class=\"badge {badge}\">"
            f"{_html_escape(percentage(engine['cer']))}</span></td>"
            f"<td>{_html_escape(percentage(engine['wer']))}</td>"
            f"<td>{_html_escape(engine['exact'])}</td>"
            f"<td>{_html_escape(engine['blank'])}</td>"
            f"<td>{_html_escape(engine['char_edits'])}</td>"
            f"<td>{_html_escape(counts['substitutions'])}</td>"
            f"<td>{_html_escape(counts['deletions'])}</td>"
            f"<td>{_html_escape(counts['insertions'])}</td>"
            "</tr>"
        )
    body = (
        "<header>\n"
        "<h1>OCR Engine Comparison</h1>\n"
        "<p class=\"subtitle\">Ranked leaderboard by character error rate</p>\n"
        "</header>\n"
        + _html_metadata(metadata)
        + "<section class=\"leaderboard\" aria-label=\"Leaderboard\">\n"
        "<h2>Leaderboard</h2>\n"
        "<div class=\"table-wrap\">\n"
        "<table>\n"
        "<thead><tr><th>Rank</th><th>Engine filename</th><th>CER</th><th>WER</th>"
        "<th>Exact Lines</th><th>Blank Lines</th><th>Char Edits</th>"
        "<th>Substitutions</th><th>Deletions</th><th>Insertions</th></tr></thead>\n"
        f"<tbody>\n{chr(10).join(rows)}\n</tbody>\n"
        "</table>\n"
        "</div>\n"
        "</section>"
    )
    title = f"Urdu OCR Check {report['version']} - OCR Engine Comparison"
    sys.stdout.write(_html_document(title, body))


def _print_compare_output(report, output_format):
    if output_format == "json":
        print(json.dumps(report, ensure_ascii=True, allow_nan=False))
    elif output_format == "csv":
        _print_compare_csv(report)
    elif output_format == "markdown":
        _print_compare_markdown(report)
    elif output_format == "html":
        _print_compare_html(report)
    else:
        _print_leaderboard(report)


def _print_leaderboard(report):
    headers = (
        "Rank", "Engine filename", "CER", "WER",
        "Exact Lines", "Blank Lines", "Char Edits",
    )
    rows = [
        (
            str(engine["rank"]), engine["engine"], percentage(engine["cer"]),
            percentage(engine["wer"]), str(engine["exact"]), str(engine["blank"]),
            str(engine["char_edits"]),
        )
        for engine in report["engines"]
    ]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in rows))
        for index in range(len(headers))
    ]

    def format_row(cells):
        return "  ".join(
            cell.ljust(widths[index]) if index == 1 else cell.rjust(widths[index])
            for index, cell in enumerate(cells)
        ).rstrip()

    if report["script"] != "raw":
        print(
            f"Script {report['script']} | Effective normalization: "
            f"{_normalization_options_text(report['normalization_options'])}"
        )
    print(f"Comparison | Mode {report['normalization']} | Lines {report['lines']}")
    print(format_row(headers))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print(format_row(row))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="urdu-ocr-check", description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"Urdu OCR Check {__version__}")
    parser.add_argument("files", nargs="*", metavar="FILE", help="Reference file then OCR file")
    parser.add_argument("--demo", action="store_true", help="Try three invented Urdu lines")
    parser.add_argument(
        "--compare", action="store_true",
        help="Compare prediction engines against one reference file",
    )
    parser.add_argument(
        "--compare-dir", metavar="DIR",
        help=(
            "Compare all .txt files in DIR/predictions against DIR/reference.txt"
        ),
    )
    parser.add_argument(
        "--generate-benchmark", metavar="DIR",
        help="Write deterministic synthetic benchmark files into DIR",
    )
    parser.add_argument(
        "--script", "--preset", dest="script", choices=tuple(SCRIPT_PRESETS),
        default=None,
        help=(
            "Normalization preset: raw, urdu-arabic, arabic, devanagari, "
            "latin, universal (default: raw)"
        ),
    )

    def add_normalization_switch(flag, dest, help_text):
        parser.add_argument(
            flag, dest=dest, action="store_true", default=None, help=help_text,
        )
        parser.add_argument(
            "--no-" + flag[2:], dest=dest, action="store_false",
            help="Disable " + dest.replace("_", " ") + " (overrides preset)",
        )

    add_normalization_switch(
        "--nfc", "nfc", "Apply Unicode NFC to both inputs",
    )
    add_normalization_switch(
        "--normalize-arabic-urdu", "normalize_arabic_urdu",
        "Map Arabic kaf/yeh/heh (U+0643/U+064A/U+0647) to Urdu (U+06A9/U+06CC/U+06C1)",
    )
    add_normalization_switch(
        "--strip-diacritics", "strip_diacritics",
        "Remove Arabic/Urdu harakat and combining diacritics (U+0600-U+06FF, U+08A0-U+08FF Mn)",
    )
    add_normalization_switch(
        "--normalize-punctuation", "normalize_punctuation",
        "Map Arabic/Urdu punctuation and curly quotes/dashes to ASCII equivalents",
    )
    add_normalization_switch(
        "--normalize-digits", "normalize_digits",
        "Map Urdu/Arabic digits (U+06F0-U+06F9, U+0660-U+0669) to ASCII 0-9",
    )
    add_normalization_switch(
        "--strip-kashida", "strip_kashida",
        "Remove Arabic tatweel/kashida (U+0640)",
    )
    add_normalization_switch(
        "--strip-invisible", "strip_invisible",
        "Remove bidi controls and invisible formatting characters",
    )
    add_normalization_switch(
        "--normalize-presentation-forms", "normalize_presentation_forms",
        "Convert Arabic Presentation Forms-A/B to base Unicode via NFKC",
    )
    add_normalization_switch(
        "--normalize-devanagari-punctuation", "normalize_devanagari_punctuation",
        "Map Devanagari danda/double danda and abbreviation sign to ASCII punctuation",
    )
    parser.add_argument(
        "--format", choices=("text", "json", "csv", "markdown", "html"), default=None,
        help="Report format: text, json, csv, markdown, or html (default: text)",
    )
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
    if args.json and args.format not in (None, "json"):
        parser.error("--json cannot be combined with --format " + args.format)
    output_format = args.format or ("json" if args.json else "text")
    if args.generate_benchmark is not None:
        if (args.demo or args.compare or args.compare_dir is not None
                or args.files or args.script is not None):
            parser.error(
                "--generate-benchmark cannot be combined with files, --demo, "
                "--compare, --compare-dir, or --script"
            )
        if output_format not in ("text", "json"):
            parser.error("--generate-benchmark supports only text or JSON output")
        try:
            written = generate_benchmark(args.generate_benchmark)
        except ValueError as error:
            parser.error(str(error))
        if output_format == "json":
            print(json.dumps(
                {"version": __version__, "mode": "generate-benchmark", "files": written},
                ensure_ascii=True, allow_nan=False,
            ))
        else:
            print("Benchmark generated:")
            for name in written:
                print(name)
        return
    if args.demo and args.files:
        parser.error("--demo does not take files")
    if args.compare_dir is not None:
        if args.compare:
            parser.error("--compare-dir cannot be combined with --compare")
        if args.demo:
            parser.error("--compare-dir cannot be combined with --demo")
        if args.files:
            parser.error("--compare-dir does not take positional files")
    norm_kwargs = {
        "script": args.script or "raw",
        "nfc": args.nfc,
        "normalize_arabic_urdu": args.normalize_arabic_urdu,
        "strip_diacritics": args.strip_diacritics,
        "normalize_punctuation": args.normalize_punctuation,
        "normalize_digits": args.normalize_digits,
        "strip_kashida": args.strip_kashida,
        "strip_invisible": args.strip_invisible,
        "normalize_presentation_forms": args.normalize_presentation_forms,
        "normalize_devanagari_punctuation": args.normalize_devanagari_punctuation,
    }
    if args.compare_dir is not None:
        try:
            reference_path, prediction_paths = _compare_dir_inputs(args.compare_dir)
            with ExitStack() as stack:
                ref = list(_file_lines(stack, reference_path, "reference"))
                engines = [
                    (path.name, _file_lines(stack, path, "prediction"))
                    for path in prediction_paths
                ]
                report = compare(ref, engines, **norm_kwargs)
        except (TypeError, ValueError) as error:
            parser.error(str(error))
        _print_compare_output(report, output_format)
        return
    if args.compare:
        if args.demo:
            parser.error("--compare does not take --demo")
        if len(args.files) < 3:
            parser.error("--compare needs a reference file and at least two prediction files.")
        try:
            with ExitStack() as stack:
                ref = list(_file_lines(stack, args.files[0], "reference"))
                paths = args.files[1:]
                names = [Path(path).name for path in paths]
                if len(set(names)) != len(names):
                    names = paths
                engines = [
                    (name, _file_lines(stack, path, "prediction"))
                    for name, path in zip(names, paths)
                ]
                report = compare(ref, engines, **norm_kwargs)
        except (TypeError, ValueError) as error:
            parser.error(str(error))
        _print_compare_output(report, output_format)
        return
    if args.demo:
        report = evaluate(*DEMO, **norm_kwargs)
    elif len(args.files) == 2:
        try:
            with ExitStack() as stack:
                ref = _file_lines(stack, args.files[0], "reference")
                pred = _file_lines(stack, args.files[1], "prediction")
                report = evaluate(ref, pred, **norm_kwargs)
        except ValueError as error:
            parser.error(str(error))
    else:
        parser.error(
            "Use --demo, --compare, --compare-dir DIR, --generate-benchmark DIR, "
            "or give two files in order (reference, prediction)."
        )
    if output_format == "json":
        print(json.dumps(report, ensure_ascii=True, allow_nan=False))
        return
    if output_format == "csv":
        _print_report_csv(report)
        return
    if output_format == "markdown":
        _print_report_markdown(report)
        return
    if output_format == "html":
        _print_report_html(report)
        return
    if args.demo:
        print("Demo | invented text pairs")
    r = report
    counts = r["char_error_counts"]
    if r["script"] != "raw":
        print(
            f"Script {r['script']} | Effective normalization: "
            f"{_normalization_options_text(r['normalization_options'])}"
        )
    print(f"Mode {r['normalization']} | Lines {r['lines']} | Exact {r['exact']} | Blank {r['blank']}")
    print(f"CER {percentage(r['cer'])} ({r['char_edits']}/{r['ref_chars']})")
    print(f"WER {percentage(r['wer'])} ({r['word_edits']}/{r['ref_words']})")
    print(
        f"Char errors | Substitutions {counts['substitutions']} | "
        f"Deletions {counts['deletions']} | Insertions {counts['insertions']}"
    )
    if r["top_char_errors"]:
        print(f"Top char errors (top {LIMIT}) {_top_char_errors_text(r['top_char_errors'])}")
    for key, label in (("mismatch_lines", "Mismatches"), ("blank_lines", "Blank predictions"),
                       ("variant_lines", "Kaf/yeh variants only"),
                       ("format_control_lines", "Unicode format controls")):
        if r[key]:
            print(f"{label} (first {LIMIT} lines) {', '.join(map(str, r[key]))}")


if __name__ == "__main__":
    main()
