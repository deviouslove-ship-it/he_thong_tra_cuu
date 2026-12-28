"""Recover ruled tables for temporary reports while PDFium still has the page."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

Rect = tuple[float, float, float, float]
Grid = tuple[list[float], list[float]]


def _grids(paths: list[Rect]) -> list[Grid]:
    # Some writers stroke one rectangle per cell, others draw full grid lines.
    rectangles: dict[tuple[float, float], set[tuple[float, float]]] = defaultdict(set)
    vertical: list[Rect] = []
    horizontal: list[Rect] = []
    for lft, low, right, high in paths:
        width, height = right - lft, high - low
        if width >= 8 and height >= 6:
            rectangles[high, low].add((lft, right))
        elif width <= 4 and height >= 12:
            vertical.append((lft, low, right, high))
        elif height <= 5 and width >= 16:
            horizontal.append((lft, low, right, high))

    grids: list[Grid] = []
    for high, low in {(round(top), round(bottom)) for _, bottom, _, top in vertical}:
        xs = sorted({(lft + right) / 2 for lft, bottom, right, top in vertical
                     if abs(top - high) <= 2 and abs(bottom - low) <= 2})
        if not 3 <= len(xs) <= 65:
            continue
        ys = sorted({(top + bottom) / 2 for lft, bottom, right, top in horizontal
                     if abs(lft - xs[0]) < 4 and abs(right - xs[-1]) < 4
                     and low - 2 <= (top + bottom) / 2 <= high + 2}, reverse=True)
        if len(ys) >= 3 and (xs, ys) not in grids:
            grids.append((xs, ys))

    for (top, bottom), cells in sorted(rectangles.items(), reverse=True):
        ordered = sorted(cells)
        if not 2 <= len(ordered) <= 64 or any(
            abs(a[1] - b[0]) > 2 for a, b in zip(ordered, ordered[1:])
        ):
            continue
        if any(ys[0] >= top - 2 and ys[-1] <= bottom + 2 and len(ys) > 2
               and abs(xs[0] - ordered[0][0]) < 3 and abs(xs[-1] - ordered[-1][1]) < 3
               for xs, ys in grids):
            continue
        xs = [ordered[0][0], *((a[1] + b[0]) / 2 for a, b in zip(ordered, ordered[1:])),
              ordered[-1][1]]
        if grids and grids[-1][0] == xs and abs(grids[-1][1][-1] - top) <= 2:
            grids[-1][1].append(bottom)
        else:
            grids.append((xs, [top, bottom]))
    return [(xs, ys) for xs, ys in grids if len(ys) >= 3]


def report_table_text(page: Any, text_page: Any, text: str) -> str:
    """Replace only self-contained rectangular blocks. Leave ambiguous layouts alone."""
    import pypdfium2 as pdfium

    paths: list[Rect] = []
    for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_PATH]):
        if len(paths) >= 2000:
            return text
        paths.append(obj.get_pos())
    grids = _grids(paths)
    if not grids or len(grids) > 32:
        return text
    words = []
    for m in re.finditer(r"\S+", text):
        left, bottom, right, top = text_page.get_charbox(m.start())
        words.append((m, (left + right) / 2, (bottom + top) / 2))
    replacements: list[tuple[int, int, str]] = []
    for xs, ys in grids:
        rows: list[list[list[str]]] = [[[] for _ in xs[1:]] for _ in ys[1:]]
        indices = []
        for i, (word, x, y) in enumerate(words):
            if xs[0] <= x < xs[-1] and ys[-1] < y <= ys[0]:
                col = next(k for k, edge in enumerate(xs[1:]) if x < edge)
                row = next(k for k, edge in enumerate(ys[1:]) if y > edge)
                rows[row][col].append(word[0])
                indices.append(i)
        if not indices or len(indices) != indices[-1] - indices[0] + 1:
            continue
        if not all(rows[0]) or any(not any(row) for row in rows):
            continue
        start, end = words[indices[0]][0].start(), words[indices[-1]][0].end()
        table = "\n".join("| " + " | ".join(" ".join(c).replace("|", r"\|") for c in row)
                          + " |" for row in rows)
        replacements.append((start, end, table))
    limit = len(text)
    for start, end, table in sorted(replacements, reverse=True):
        if end > limit:
            continue
        text = text[:start] + table + text[end:]
        limit = start
    return text
