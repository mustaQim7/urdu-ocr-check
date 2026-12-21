"""Build a deterministic, dependency-free Python zip application."""
import argparse
import hashlib
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ("__main__.py", "ocrcheck.py", "LICENSE")


def build(output):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in FILES:
            source = ROOT / name
            if source.is_symlink():
                raise ValueError(f"Refusing to package a symbolic link for {name}")
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, source.read_bytes().replace(b"\r\n", b"\n"))
    payload = data.getvalue()
    with output.open("xb") as stream:
        stream.write(payload)
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("urdu-ocr-check.pyz"))
    args = parser.parse_args()
    try:
        digest = build(args.output)
    except FileExistsError:
        parser.error("Output exists. Choose a new filename.")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"{digest}  {args.output.name}")
