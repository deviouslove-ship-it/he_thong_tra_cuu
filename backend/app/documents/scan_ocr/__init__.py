"""Optional PDF scan enhancement. Never installed in the API interpreter."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..ocr import TABLE_PAGE_WARNING, OcrResult, TesseractOcr, diagnose
from .runtime import LAYOUT, Models
from .tables import Box, Grid, confirm, ruled_grids, transcribe


def _review(result: OcrResult, code: str, table: bool = False) -> OcrResult:
    data = result.diagnostics.copy()
    data["flags"] = list(dict.fromkeys([*data.get("flags", []), code]))
    if table:
        data.update(table_risk=True, warnings=[TABLE_PAGE_WARNING])
    return OcrResult(result.text, data)


def _text(models: Models, gray: Any, base: TesseractOcr, original: OcrResult) -> OcrResult:
    diag = original.diagnostics
    if not diag.get("flags") or diag.get("table_risk"):
        return original
    lines = models.lines(gray)
    if not lines:
        return original
    # Crop the block without rearranging columns. Keep Tesseract's original ordering
    # when detection is sparse or splits the page into separate columns.
    if any(abs(a[1] - b[1]) < (a[3] - a[1]) * 0.5 and a[2] < b[0] for a in lines for b in lines):
        return original
    left, top, right, bottom = zip(*lines)
    x, y = max(0, min(left) - 15), max(0, min(top) - 15)
    crop = gray[y : max(bottom) + 15, x : max(right) + 15]
    text, words = base._read(models.encode(crop), "6")
    new = diagnose(text, words, ink_share=diag.get("ink_share"))
    if re.findall(r"\d+(?:[.,/:-]\d+)*%?", text) != re.findall(
        r"\d+(?:[.,/:-]\d+)*%?", original.text
    ):
        return _review(original, "OCR_NUMERIC_DISAGREEMENT")
    if (
        not text
        or new["words"] < diag["words"]
        or len(text) < 0.95 * len(original.text)
        or new["mean_confidence"] <= diag["mean_confidence"]
        or len(new["flags"]) > len(diag["flags"])
    ):
        return original
    return OcrResult(text, new | {"languages": base.languages, "engine": "paddle_det+tesseract"})


class ScanOcr:
    def __init__(self, base: TesseractOcr, mode: str, scratch: Path):
        self.base = base
        self.mode = mode
        self.scratch = scratch
        self.models: Models | None = None
        self.disabled = False

    def recognize_png(self, image: bytes) -> str:
        return self.recognize(image).text

    def recognize(self, image: bytes) -> OcrResult:
        original = self.base.recognize(image)
        if self.disabled or original.diagnostics.get("rotation"):
            return original
        table = bool(original.diagnostics.get("table_risk"))
        try:
            if self.models is None:
                self.models = Models(self.scratch)
            models = self.models
            gray = models.decode(image)
            layout = models.predict(LAYOUT, gray)["boxes"]
            candidates: list[tuple[Box, Grid | None]] = []
            if self.mode == "tables":
                candidates.extend((g.bounds, g) for g in ruled_grids(models, gray))
            for box in layout:
                if box["label"] != "table" or not float(box["score"]) >= 0.35:
                    continue
                x, y, right, bottom = map(int, box["coordinate"])
                if not any(
                    t <= (y + bottom) / 2 <= b and left <= (x + right) / 2 <= r
                    for (left, t, r, b), _ in candidates
                ):
                    candidates.append(((x, y, right, bottom), None))
            table = table or bool(candidates)
            if not table:
                return _text(models, gray, self.base, original)
            if self.mode != "tables" or not 1 <= len(candidates) <= 3:
                return _review(original, "OCR_TABLE_REVIEW", True)
            grids = [confirm(models, gray, rect, grid) for rect, grid in candidates]
            return transcribe(models, gray, grids, self.base, original)
        except ValueError as exc:
            if str(exc) in {"OCR_MODULE_UNAVAILABLE", "OCR_MODEL_INVALID"}:
                self.disabled = True
                return _review(original, "OCR_MODULE_UNAVAILABLE", table)
            return _review(original, "OCR_GEOMETRY_UNCERTAIN", table)
        except Exception:
            # Incompatible wheels, missing weights or native inference errors must not
            # result in an import loop or expose document data via exception messages.
            self.disabled = True
            return _review(original, "OCR_MODULE_UNAVAILABLE", table)
