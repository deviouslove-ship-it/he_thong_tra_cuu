"""Measure scan OCR on deterministic Vietnamese control pages. No network or database."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import statistics
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from scan_cases import CASES

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.documents.ocr import configured_ocr_engine  # noqa: E402


def sample(font_path, group, n):
    fixture = CASES["benchmark"]
    image = Image.new("L", (1480, 850), 255)
    pen = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), 35 + n % 4)
    if group == "text":
        lines = [line.format(number=n + 1) for line in fixture["lines"]]
        for i, line in enumerate(lines):
            pen.text((95, 90 + 82 * i), line, font=font, fill=0 if n % 2 == 0 else 92)
        expected = [[line] for line in lines]
    else:
        # Numeric seeds vary per image. Strings are exact, including leading zeros.
        expected = [
            [str(cell + n) if isinstance(cell, int) else cell for cell in row]
            for row in fixture["cells"]
        ]
        xs = fixture["columnEdges"]
        assert all(len(row) == len(xs) - 1 for row in expected)
        ys = [155 + 100 * i + n for i in range(len(expected) + 1)]
        if group == "ruled":
            for x in xs:
                pen.line((x, ys[0], x, ys[-1]), 0, 2 + n % 2)
            for y in ys:
                pen.line((xs[0], y, xs[-1], y), 0, 2 + n % 2)
        for y, row in zip(ys, expected):
            for x, cell in zip(xs, row):
                pen.text((x + 35, y + 23), cell, 0, font=font)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue(), expected


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score(group, expected, text):
    text = unicodedata.normalize("NFC", text)
    if group == "text":
        ref = " ".join(r[0] for r in expected)
        return {
            "errors": edit_distance(ref, " ".join(text.split())),
            "characters": len(ref),
        }
    rows = [
        [s.strip() for s in row.strip()[1:-1].split("|")]
        for row in text.splitlines()
        if row.strip().startswith("|")
        and row.strip().endswith("|")
        and set(row) - set("| -")
    ]
    hits = blanks = 0
    for y, row in enumerate(expected):
        for x, value in enumerate(row):
            if y < len(rows) and len(rows[y]) == len(row) and rows[y][x] == value:
                hits += int(bool(value))
                blanks += int(not value)
    return {
        "correct": hits,
        "nonempty": sum(bool(c) for r in expected for c in r),
        "blank_correct": blanks,
        "blank": sum(not c for r in expected for c in r),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument(
        "--mode", choices=("legacy", "text", "tables"), default="legacy"
    )
    args = parser.parse_args()
    engine = configured_ocr_engine()
    if engine is None:
        parser.error("Configure EVIDENCE_OCR_EXECUTABLE first")
    scratch = tempfile.TemporaryDirectory()
    if args.mode != "legacy":
        from app.documents.scan_ocr import ScanOcr

        engine = ScanOcr(engine, args.mode, Path(scratch.name))
    results = []
    for repeat in range(args.repeats):
        for group, count in [("text", 20), ("ruled", 20), ("borderless", 10)]:
            times = []
            for n in range(min(args.limit, count)):
                image, expected = sample(args.font, group, n)
                t = time.perf_counter()
                result = engine.recognize(image)
                times.append(round(time.perf_counter() - t, 4))
                results.append(
                    dict(
                        group=group,
                        sample=n,
                        repeat=repeat,
                        sha256=hashlib.sha256(image).hexdigest(),
                        seconds=times[-1],
                        engine=result.diagnostics.get("engine"),
                        flags=result.diagnostics.get("flags"),
                        **score(group, expected, result.text),
                    )
                )
            print(group, "median", statistics.median(times), flush=True)
            args.output.write_text(
                json.dumps(results, ensure_ascii=False, indent=2), "utf-8"
            )


if __name__ == "__main__":
    main()
