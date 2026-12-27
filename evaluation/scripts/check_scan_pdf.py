"""Verify opt-in OCR and rollback against a mixed PDF without touching a real store."""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from scan_cases import CASES, verify_scan_table

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.documents.draft import prepare_draft  # noqa: E402
from app.documents.ocr import configured_ocr_engine  # noqa: E402
from app.documents.preview import inspect_pdf_preview  # noqa: E402
from app.reports.extractors import recover_node_table_segments  # noqa: E402
from app.reports.facts import _parse_markdown_table  # noqa: E402


def mixed_pdf() -> bytes:
    corpus = ROOT / "evaluation" / "corpus_public_real"
    manifest = json.loads((corpus / "manifest.json").read_text("utf-8-sig"))[
        "documents"
    ]
    writer = PdfWriter()
    mixed = CASES["mixedPdf"]
    for sample in [mixed["native"], *mixed["scans"]]:
        case = next(c for c in manifest if c["document_number"] == sample["document"])
        content = (corpus / case["local_file"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == case["sha256"]
        reader = PdfReader(io.BytesIO(content))
        writer.add_page(reader.pages[sample["page"] - 1])
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def main() -> None:
    reader = configured_ocr_engine()
    if not reader:
        raise SystemExit("Set EVIDENCE_OCR_EXECUTABLE")
    data = mixed_pdf()
    expected = CASES["mixedPdf"]["scans"]
    total = 1 + len(expected)
    digest = hashlib.sha256(data).hexdigest()
    os.environ["EVIDENCE_OCR_AI_ENABLED"] = "false"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        os.environ["EVIDENCE_SCAN_OCR_MODE"] = "tables"
        preview = inspect_pdf_preview(
            data, max_pages=total, ocr_engine=reader, temporary_root=root, isolate=True
        )
        assert preview.sha256 == digest and preview.review_required_pages == len(expected)
        assert not list(root.iterdir())
        native = None
        for mode in ("tables", "legacy"):
            os.environ["EVIDENCE_SCAN_OCR_MODE"] = mode
            start = time.monotonic()
            draft = prepare_draft(
                data, max_pages=total, ocr_engine=reader, temporary_root=root, isolate=True
            )
            print(mode, round(time.monotonic() - start, 3), "seconds", flush=True)
            assert draft.sha256 == digest and not list(root.iterdir())
            assert (
                len(draft.pages) == total
                and draft.pages[0].extraction_method == "native_text"
            )
            assert all(
                p.text_quality == "needs_review" and p.ocr_diagnostics
                for p in draft.pages[1:]
            )
            if mode == "legacy":
                assert draft.pages[0] == native
                assert all(
                    p.ocr_diagnostics["engine"] == "tesseract" for p in draft.pages[1:]
                )
                continue
            native = draft.pages[0]
            assert all(p.ocr_diagnostics["structured_rows"] for p in draft.pages[1:])
            tables = [
                _parse_markdown_table(t, reviewed_pdf=True)
                for n in draft.nodes
                for ok, t in recover_node_table_segments(n.text_original)
                if ok
            ]
            for table, sample in zip(tables, expected, strict=True):
                verify_scan_table(table, sample)
    print("Preview, draft, table alignment, source hash and rollback OK")


if __name__ == "__main__":
    main()
