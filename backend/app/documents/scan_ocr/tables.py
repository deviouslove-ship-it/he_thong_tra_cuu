"""Validate local table geometry before transcribing any cell. All coordinates are pixels."""

from __future__ import annotations

import re
import statistics
import unicodedata
from dataclasses import dataclass, replace
from typing import Any

from ..ocr import OcrResult, TesseractOcr, diagnose, split_garbage
from .runtime import STRUCTURE, Models

Box = tuple[int, int, int, int]
Words = list[tuple[str, float]]


@dataclass
class Grid:
    x: list[int]
    y: list[int]
    ruled: bool

    @property
    def bounds(self) -> Box:
        return self.x[0], self.y[0], self.x[-1], self.y[-1]


def _centres(indices: list[int]) -> list[int]:
    groups: list[list[int]] = []
    for i in indices:
        if not groups or i - groups[-1][-1] > 3:
            groups.append([])
        groups[-1].append(i)
    return [int(statistics.median(group)) for group in groups]


def ruled_grids(models: Models, gray: Any) -> list[Grid]:
    cv, np = models.cv, models.np
    h, w = gray.shape
    mask = cv.threshold(gray, 165, 255, cv.THRESH_BINARY_INV)[1]
    horizontal = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((1, max(w // 8, 20)), np.uint8))
    vertical = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((max(h // 20, 20), 1), np.uint8))
    contours, _ = cv.findContours(horizontal | vertical, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    found = []
    for contour in contours:
        x, y, width, height = cv.boundingRect(contour)
        if width < w * 0.25 or height < h * 0.04:
            continue
        area = np.s_[y : y + height, x : x + width]
        cols = np.count_nonzero(vertical[area], axis=0)
        rows = np.count_nonzero(horizontal[area], axis=1)
        xs = _centres((np.flatnonzero(cols > height * 0.77) + x).tolist())
        ys = _centres((np.flatnonzero(rows > width * 0.77) + y).tolist())
        if len(xs) >= 3 and len(ys) >= 3:
            found.append(Grid(xs, ys, True))
    return sorted(found, key=lambda g: g.y[0])


def shape(tokens: list[str]) -> tuple[int, int]:
    # No model markup is rendered or persisted. Ambiguous spans stay on manual review.
    html = "".join(tokens)
    rows = re.findall(r"<tr>(.*?)</tr>", html)
    counts = [row.count("<td></td>") for row in rows]
    if (
        len(rows) < 2
        or len(set(counts)) != 1
        or not 2 <= counts[0] <= 30
        or len(rows) * counts[0] > 300
        or any(row != "<td></td>" * counts[0] for row in rows)
    ):
        raise ValueError("AMBIGUOUS_GRID")
    return len(rows), counts[0]


def _edges(
    boxes: list[list[int]], count: int, cols: int, axis: int, origin: int, limit: int
) -> list[int]:
    starts: list[list[int]] = [[] for _ in range(count)]
    ends: list[list[int]] = [[] for _ in range(count)]
    for i, box in enumerate(boxes):
        k = i % cols if axis == 0 else i // cols
        values = box[axis::2]
        if len(values) != 4 or max(values) <= min(values):
            raise ValueError("INVALID_CELL")
        starts[k].append(min(values))
        ends[k].append(max(values))
    cuts = [
        origin + int((statistics.median(ends[i - 1]) + statistics.median(starts[i])) / 2)
        for i in range(1, count)
    ]
    return [origin, *cuts, limit]


def _check_lines(grid: Grid, boxes: list[Box]) -> None:
    occupied: set[tuple[int, int]] = set()
    for x, y, right, bottom in boxes:
        col = next(
            (i for i, (a, b) in enumerate(zip(grid.x, grid.x[1:])) if a <= (x + right) / 2 < b),
            None,
        )
        row = next(
            (i for i, (a, b) in enumerate(zip(grid.y, grid.y[1:])) if a <= (y + bottom) / 2 < b),
            None,
        )
        if (
            row is None
            or col is None
            or x < grid.x[col] - 5
            or right > grid.x[col + 1] + 5
            or y < grid.y[row] - 5
            or bottom > grid.y[row + 1] + 5
        ):
            raise ValueError("LINE_CROSSES_CELL")
        occupied.add((row, col))
    if (
        len({r for r, c in occupied}) != len(grid.y) - 1
        or len({c for r, c in occupied}) != len(grid.x) - 1
    ):
        raise ValueError("INCOMPLETE_GRID")


def confirm(models: Models, gray: Any, bounds: Box, ruled: Grid | None) -> Grid:
    height, width = gray.shape
    x, y, right, bottom = bounds
    pad = max(10, (right - x) // (70 if ruled else 30))
    left, top = max(0, x - pad), max(0, y - pad)
    end, base = min(width, right + pad), min(height, bottom + pad)
    crop = gray[top:base, left:end]
    prediction = models.predict(STRUCTURE, crop)
    rows, cols = shape(prediction["structure"])
    if not 0.85 <= float(prediction["structure_score"]) <= 1:
        raise ValueError("WEAK_STRUCTURE")
    if ruled:
        if (rows, cols) != (len(ruled.y) - 1, len(ruled.x) - 1):
            raise ValueError("CONFLICTING_GRID")
        grid = ruled
    else:
        boxes = prediction["bbox"]
        if len(boxes) != rows * cols:
            raise ValueError("MISSING_CELL")
        grid = Grid(
            _edges(boxes, cols, cols, 0, left, end), _edges(boxes, rows, cols, 1, top, base), False
        )
        _check_lines(
            grid, [(a + left, b + top, c + left, d + top) for a, b, c, d in models.lines(crop)]
        )
    for cuts in (grid.x, grid.y):
        if any(b - a < 18 for a, b in zip(cuts, cuts[1:])):
            raise ValueError("OVERLAPPING_CELLS")
    return grid


def _read_stack(
    models: Models,
    reader: TesseractOcr,
    canvas: Any,
    stack: list[tuple[int, int, Any]],
    scale: int,
) -> dict[int, Words]:
    tsv = reader._run(models.encode(canvas), "-l", reader.languages, "--psm", "6", "tsv")
    result: dict[int, Words] = {}
    for line in tsv.splitlines():
        fields = line.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5" or not fields[11].strip():
            continue
        mid = (int(fields[7]) + int(fields[9]) / 2) / scale
        index = next((i for i, start, img in stack if start <= mid < start + img.shape[0]), None)
        if index is None:
            raise ValueError("UNASSIGNED_WORD")
        word = unicodedata.normalize("NFC", fields[11].strip())
        result.setdefault(index, []).append((word, float(fields[10])))
    return result


def _cells(
    models: Models, gray: Any, grid: Grid, reader: TesseractOcr
) -> tuple[list[str], Words, bool]:
    # Stack non-empty cells vertically. TSV y-coordinates map words to the original
    # cell, so a missing word never shifts neighbouring values into empty cells.
    np, cv = models.np, models.cv
    cols = len(grid.x) - 1
    values: list[list[str]] = [[] for _ in range(cols * (len(grid.y) - 1))]
    stack: list[tuple[int, int, Any]] = []
    height = width = 0
    inset = min(10, min(b - a for a, b in zip(grid.y, grid.y[1:])) // 6) if grid.ruled else 0
    for row, (y, bottom) in enumerate(zip(grid.y, grid.y[1:])):
        for col, (x, right) in enumerate(zip(grid.x, grid.x[1:])):
            cell = gray[y + inset : bottom - inset, x + inset : right - inset]
            a, b, w, h = cv.boundingRect(cv.threshold(cell, 165, 255, cv.THRESH_BINARY_INV)[1])
            if w * h < 6:
                continue
            patch = cell[max(0, b - 4) : b + h + 4, max(0, a - 4) : a + w + 4]
            stack.append((row * cols + col, height + 14, patch))
            height += patch.shape[0] + 28
            width = max(width, patch.shape[1] + 40)
    if not stack or height > 30000 or width * height > 24_000_000:
        raise ValueError("CELL_BATCH_LIMIT")
    canvas = np.full((height, width), 255, np.uint8)
    for _, offset, patch in stack:
        canvas[offset : offset + patch.shape[0], 20 : 20 + patch.shape[1]] = patch
    # Small diacritics often touch adjacent letters. Enlarge short lines without
    # exceeding the same memory and Tesseract dimension limits as the input batch.
    readings = _read_stack(models, reader, canvas, stack, 1)
    disagreement = False
    if (
        statistics.median(p.shape[0] for _, _, p in stack) < 52
        and height <= 15000
        and width * height <= 6_000_000
    ):
        enlarged = cv.resize(canvas, None, fx=2, fy=2, interpolation=cv.INTER_CUBIC)
        for index, alternative in _read_stack(models, reader, enlarged, stack, 2).items():
            before = " ".join(w for w, _ in readings.get(index, []))
            after = " ".join(w for w, _ in alternative)
            if before and before != after and re.search(r"\d", before + after):
                disagreement = True
                continue
            readings[index] = alternative
    words: Words = []
    for index, entries in readings.items():
        values[index] = [word for word, _ in entries]
        words.extend(entries)
    retries = 0
    for i, _, patch in stack:
        if values[i]:
            continue
        if retries >= 4:
            raise ValueError("UNCERTAIN_CELLS")
        retries += 1
        padded = cv.copyMakeBorder(patch, 15, 15, 15, 15, cv.BORDER_CONSTANT, value=255)
        text, extra = reader._read(models.encode(padded), "7")
        if not text.strip():
            raise ValueError("UNREAD_CELL")
        values[i].append(" ".join(text.split()))
        words.extend(extra)
    strings = [" ".join(items).replace("|", r"\|") for items in values]
    return (
        ["| " + " | ".join(strings[i : i + cols]) + " |" for i in range(0, len(strings), cols)],
        words,
        disagreement,
    )


def transcribe(
    models: Models, gray: Any, grids: list[Grid], base: TesseractOcr, original: OcrResult
) -> OcrResult:
    reader = replace(base, languages="vie") if "vie" in base.languages.split("+") else base
    parts: list[str] = []
    words: Words = []
    cursor = 0
    disagreement = False

    def prose(strip: Any) -> None:
        if strip.size and models.np.count_nonzero(strip < 165) > 15:
            text, extra = base._read(models.encode(strip))
            clean, _ = split_garbage(text)
            if clean:
                parts.append(clean)
                words.extend(extra)

    for grid in sorted(grids, key=lambda g: g.y[0]):
        x, y, right, bottom = grid.bounds
        if y < cursor:
            raise ValueError("OVERLAPPING_TABLES")
        # Do not discard annotations or a neighbouring column alongside a table.
        for side in (gray[y:bottom, : max(0, x - 10)], gray[y:bottom, right + 10 :]):
            if side.size and models.np.count_nonzero(side < 150) > 30:
                mask = models.cv.threshold(side, 150, 255, models.cv.THRESH_BINARY_INV)[1]
                components = models.cv.connectedComponentsWithStats(mask)[2][1:]
                if len(components) > 8 or any(c[3] > 7 or c[4] > 30 for c in components):
                    raise ValueError("ADJACENT_CONTENT")
        prose(gray[cursor : max(cursor, y - 6)])
        rows, entries, conflict = _cells(models, gray, grid, reader)
        disagreement |= conflict
        # A header delimiter keeps adjacent tables separate even when the legal
        # parser removes blank lines between pages. No model HTML enters the draft.
        rows.insert(1, "| " + " | ".join(["---"] * (len(grid.x) - 1)) + " |")
        parts.append("\n".join(rows))
        words.extend(entries)
        cursor = bottom + 6
    prose(gray[cursor:])
    text = "\n\n".join(parts)
    # Separators and empty placeholder cells are formatting, not OCR noise.
    diag = diagnose(
        " ".join(w for w, _ in words),
        words,
        ink_share=original.diagnostics.get("ink_share"),
        table_risk=True,
    )
    diag.update(
        engine="slanet+tesseract",
        languages=reader.languages,
        tables=len(grids),
        structured_rows=True,
    )
    if disagreement:
        diag["flags"].append("OCR_NUMERIC_DISAGREEMENT")
    return OcrResult(text, diag)
