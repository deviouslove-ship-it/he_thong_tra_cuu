"""Native PDF text extraction with PDF-native page/character geometry."""

from __future__ import annotations

import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from threading import RLock
from typing import Any

from .ocr import (
    TABLE_PAGE_WARNING,
    OcrEngine,
    OcrError,
    split_garbage,
    suspect_tokens,
)

_PDFIUM_LOCK = RLock()
_MAX_PAGE_CHARACTERS = 50_000
# Whole-document text cap; EVIDENCE_MAX_DOCUMENT_CHARACTERS raises it for long books
# (469-page technical regulations reach about 600,000 characters).
_DEFAULT_MAX_DOCUMENT_CHARACTERS = 2_000_000
_MAX_RENDER_PIXELS = 25_000_000
# L24: scanned pages are rendered at 250-300 DPI, the red seal ink is masked out and
# the grayscale contrast is normalized before Tesseract sees the image.
_OCR_RENDER_DPI = 300
_OCR_FALLBACK_DPI = 250


def _preprocess_scan_image(image: Any) -> Any:
    """Mask red seal ink, then normalize the grayscale contrast of a scanned page.

    Uses Pillow channel operations only: numpy is not a runtime dependency here.
    """

    from PIL import Image, ImageChops, ImageOps

    red, green, blue = image.convert("RGB").split()
    # Pixels where red dominates both other channels and is bright enough to be ink.
    red_spread = ImageChops.darker(
        ImageChops.subtract(red, green), ImageChops.subtract(red, blue)
    ).point(lambda value: 255 if value > 35 else 0)
    bright_red = red.point(lambda value: 255 if value > 110 else 0)
    seal_mask = ImageChops.darker(red_spread, bright_red)
    red = ImageChops.lighter(red, seal_mask)
    green = ImageChops.lighter(green, seal_mask)
    blue = ImageChops.lighter(blue, seal_mask)
    gray = Image.merge("RGB", (red, green, blue)).convert("L")
    return ImageOps.autocontrast(gray, cutoff=2)


@dataclass(frozen=True)
class CharacterBox:
    index: int
    left: float
    bottom: float
    right: float
    top: float


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    width: float
    height: float
    rotation: int
    text: str
    character_boxes: tuple[CharacterBox, ...]
    extraction_method: str = "native_text"
    text_quality: str = "unknown"
    extraction_error: str | None = None
    # OCR pages only: confidences, suspect tokens, rotation (documents/ocr.py).
    ocr_diagnostics: dict[str, Any] | None = None


def extract_native_pdf(
    path: Path | bytes,
    ocr_engine: OcrEngine | None = None,
    *,
    max_pages: int | None = None,
    report_layout: bool = False,
) -> tuple[list[ExtractedPage], str]:
    # PDFium forbids simultaneous calls, even for different documents. API
    # intake additionally isolates this code in a bounded child process.
    with _PDFIUM_LOCK:
        return _extract_locked(path, ocr_engine, max_pages=max_pages, report_layout=report_layout)


def _extract_locked(
    path: Path | bytes,
    ocr_engine: OcrEngine | None = None,
    *,
    max_pages: int | None = None,
    report_layout: bool = False,
) -> tuple[list[ExtractedPage], str]:
    """Extract text and character boxes using pypdfium2.

    pypdfium2 is a small Core dependency; OCR is an explicitly configured
    optional worker. A missing PDF runtime never enables an unverifiable parser.
    """

    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - depends on deployment manifest
        raise RuntimeError("PDF_RUNTIME_NOT_CONFIGURED") from exc

    document = pdfium.PdfDocument(path if isinstance(path, bytes) else str(path))
    pages: list[ExtractedPage] = []
    total_characters = 0
    document_limit = max_document_characters()
    try:
        if max_pages is not None and len(document) > max_pages:
            raise ValueError("PDF_PAGE_LIMIT_EXCEEDED")
        for page_index in range(len(document)):
            page = document[page_index]
            try:
                text_page = page.get_textpage()
                try:
                    char_count = text_page.count_chars()
                    total_characters += char_count
                    if (char_count > _MAX_PAGE_CHARACTERS
                            or total_characters > document_limit):
                        raise ValueError("PDF_RESOURCE_LIMIT_EXCEEDED")
                    text = text_page.get_text_range(0, char_count, errors="replace")
                    layout_text = text
                    if report_layout and text.strip() and len(text) == char_count:
                        from .pdf_tables import report_table_text

                        try:
                            layout_text = report_table_text(page, text_page, text)
                        except pdfium.PdfiumError:
                            # A malformed drawing need not discard readable page text.
                            layout_text = text
                    boxes: list[CharacterBox] = []
                    for index in range(0 if isinstance(path, bytes) else char_count):
                        box = text_page.get_charbox(index, loose=False)
                        if box:
                            left, bottom, right, top = box
                            boxes.append(CharacterBox(index, left, bottom, right, top))
                finally:
                    text_page.close()
                quality = diagnose_text_quality(text)
                method = "native_text"
                error = None
                diagnostics: dict[str, Any] | None = None
                if text and len(text) != char_count:
                    quality = "needs_review"
                    error = "TEXT_BOX_INDEX_MISMATCH"
                if quality == "needs_ocr" and ocr_engine is not None:
                    try:
                        width, height = page.get_size()
                        dpi = _OCR_RENDER_DPI
                        while (width * height * (dpi / 72) ** 2 > _MAX_RENDER_PIXELS
                               and dpi > _OCR_FALLBACK_DPI):
                            dpi -= 50
                        if width * height * (dpi / 72) ** 2 > _MAX_RENDER_PIXELS:
                            raise ValueError("PDF_RESOURCE_LIMIT_EXCEEDED")
                        bitmap = page.render(scale=dpi / 72, grayscale=False)
                        try:
                            prepared = _preprocess_scan_image(bitmap.to_pil())
                            output = BytesIO()
                            prepared.save(output, format="PNG")
                        finally:
                            bitmap.close()
                        reader = getattr(ocr_engine, "recognize", None)
                        if callable(reader):
                            result = reader(output.getvalue())
                            recognized, diagnostics = result.text, dict(result.diagnostics)
                        else:
                            recognized = ocr_engine.recognize_png(output.getvalue())
                            diagnostics = {"suspect_tokens": suspect_tokens(recognized)}
                        diagnostics["preprocessing"] = "red_seal_mask,autocontrast"
                        diagnostics["render_dpi"] = dpi
                        # S01: a ruled table page must say so, and the junk lines that
                        # column interleaving produces stay out of the page text.
                        if diagnostics.get("table_risk"):
                            if not diagnostics.get("structured_rows"):
                                recognized, diagnostics["garbage_lines"] = split_garbage(recognized)
                            diagnostics["warnings"] = [TABLE_PAGE_WARNING]
                        if recognized:
                            text = recognized
                            method = "local_ocr"
                            quality = "needs_review"
                        else:
                            error = "OCR_EMPTY"
                    except (ImportError, OcrError) as exc:
                        error = (
                            str(exc) if isinstance(exc, OcrError) else "OCR_IMAGE_RUNTIME_MISSING"
                        )
                width, height = page.get_size()
                pages.append(
                    ExtractedPage(
                        page_number=page_index + 1,
                        width=float(width),
                        height=float(height),
                        rotation=int(page.get_rotation()),
                        text=layout_text if method == "native_text" else text,
                        character_boxes=tuple(boxes) if method == "native_text" else (),
                        extraction_method=method,
                        text_quality=quality,
                        extraction_error=error,
                        ocr_diagnostics=diagnostics,
                    )
                )
            finally:
                page.close()
    finally:
        document.close()
    if isinstance(path, bytes):
        import hashlib

        return pages, hashlib.sha256(path).hexdigest()
    return pages, sha256_file(path)


def max_document_characters() -> int:
    try:
        value = int(os.environ.get("EVIDENCE_MAX_DOCUMENT_CHARACTERS", ""))
    except ValueError:
        return _DEFAULT_MAX_DOCUMENT_CHARACTERS
    return value if 10_000 <= value <= 20_000_000 else _DEFAULT_MAX_DOCUMENT_CHARACTERS


def diagnose_text_quality(text: str) -> str:
    if not text.strip():
        return "needs_ocr"
    replacement_ratio = text.count("�") / max(len(text), 1)
    if replacement_ratio > 0.01:
        return "needs_review"
    return "usable"


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
