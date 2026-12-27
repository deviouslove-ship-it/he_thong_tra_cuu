"""Regression tests for the optional scan worker. Do not import native ML code in pytest."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.documents.isolated import extract_isolated
from app.documents.native_pdf import ExtractedPage
from app.documents.ocr import OcrResult, TesseractOcr
from app.documents.scan_ocr import ScanOcr, _text
from app.documents.scan_ocr.resources import _scan_mask
from app.documents.scan_ocr.runtime import LAYOUT, validate_weights
from app.documents.scan_ocr.tables import Grid, _check_lines, shape
from app.documents.tree_parser import parse_legal_tree
from app.reports.engine import _extract_markdown_table_data
from app.reports.extractors import pipe_cells, recover_node_table_segments
from app.reports.facts import _extract_table_facts, _parse_markdown_table

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n"
TABLE = """| Đơn vị | Kỳ trước | Kỳ này |
| --- | --- | --- |
| Tỉnh A |  | 125 |
|  | 48 | 63 |
| Tỉnh B | 0 |  |
| Tỉnh C | 0012 | 12,5% |"""


@pytest.mark.parametrize(
    "mode,enabled,expected",
    [
        ("legacy", True, "ocr"),
        ("unknown", True, "ocr"),
        ("tables", False, "native"),
        ("text", True, "text"),
        ("tables", True, "tables"),
    ],
)
def test_only_explicit_scan_jobs(monkeypatch, tmp_path, mode, enabled, expected):
    monkeypatch.setenv("EVIDENCE_SCAN_OCR_MODE", mode)
    monkeypatch.setenv("EVIDENCE_OCR_EXECUTABLE", "configured")
    seen = []

    def run(cmd, **kwargs):
        seen.append(cmd[-1])
        if os.name == "nt":
            flags = kwargs["creationflags"]
            assert not flags & subprocess.IDLE_PRIORITY_CLASS
            assert bool(flags & subprocess.BELOW_NORMAL_PRIORITY_CLASS) == (
                expected in {"text", "tables"}
            )
        Path(cmd[-3]).write_text(json.dumps(dict(sha256=hashlib.sha256(PDF).hexdigest(), pages=[])))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    extract_isolated(PDF, max_pages=1, enable_ocr=enabled, temporary_root=tmp_path)
    assert seen == [expected]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("timeout", [True, False])
def test_one_fallback_after_native_crash_or_timeout(monkeypatch, tmp_path, timeout):
    monkeypatch.setenv("EVIDENCE_SCAN_OCR_MODE", "tables")
    monkeypatch.setenv("EVIDENCE_OCR_EXECUTABLE", "configured")
    seen = []

    def run(cmd, **kwargs):
        seen.append(cmd[-1])
        if os.name == "nt":
            assert bool(kwargs["creationflags"] & subprocess.BELOW_NORMAL_PRIORITY_CLASS) == (
                len(seen) == 1
            )
        if len(seen) == 1:
            assert 0 < kwargs["timeout"] < 120
            Path(cmd[-3]).write_text("bad")
            if timeout:
                raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            return SimpleNamespace(returncode=139)
        assert not Path(cmd[-3]).exists()
        assert kwargs["timeout"] <= 120
        Path(cmd[-3]).write_text(json.dumps(dict(sha256=hashlib.sha256(PDF).hexdigest(), pages=[])))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    extract_isolated(PDF, max_pages=2, enable_ocr=True, temporary_root=tmp_path)
    assert seen == ["tables", "ocr"]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "value,code",
    [
        ({"sha256": "bad", "pages": []}, "PDF_HASH_CHANGED"),
        ({"error": "PDF_RESOURCE_LIMIT_EXCEEDED"}, "PDF_RESOURCE_LIMIT_EXCEEDED"),
    ],
)
def test_no_retry_on_failed_integrity(monkeypatch, value, code):
    monkeypatch.setenv("EVIDENCE_SCAN_OCR_MODE", "tables")
    monkeypatch.setenv("EVIDENCE_OCR_EXECUTABLE", "configured")
    seen = []

    def run(cmd, **kwargs):
        seen.append(cmd[-1])
        Path(cmd[-3]).write_text(json.dumps(value))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ValueError, match=code):
        extract_isolated(PDF, max_pages=2, enable_ocr=True)
    assert seen == ["tables"]


def test_missing_runtime_and_bad_weights(monkeypatch, tmp_path):
    monkeypatch.setenv("EVIDENCE_SCAN_OCR_ROOT", str(tmp_path))
    reader = TesseractOcr(tmp_path / "missing")
    monkeypatch.setattr(
        TesseractOcr, "recognize", lambda *_: OcrResult("Gốc", {"flags": ["LOW_CONFIDENCE"]})
    )
    result = ScanOcr(reader, "tables", tmp_path).recognize(b"")
    assert result.text == "Gốc"
    assert "LOW_CONFIDENCE" in result.diagnostics["flags"]
    folder = tmp_path / "models" / LAYOUT
    folder.mkdir(parents=True)
    (folder / "config.json").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="OCR_MODEL_INVALID"):
        validate_weights(tmp_path, LAYOUT)


def test_text_disagreement_preserves_original_numbers_and_dates():
    models = SimpleNamespace(lines=lambda g: [(1, 1, 100, 20)], encode=lambda g: b"")
    base = SimpleNamespace(_read=lambda *_: ("Số 12,5%", [("12,5%", 99)]))
    original = OcrResult("Số 125%", {"flags": ["LOW_CONFIDENCE"]})

    class Image:
        def __getitem__(self, key):
            return self

    result = _text(models, Image(), base, original)
    assert result.text == original.text
    assert "OCR_NUMERIC_DISAGREEMENT" in result.diagnostics["flags"]


def test_only_rectangular_structure_and_non_crossing_words():
    row = "<tr><td></td><td></td></tr>"
    assert shape([row, row]) == (2, 2)
    for bad in [row.replace("<td>", '<td colspan="2">'), "<tr><td></td></tr>"]:
        with pytest.raises(ValueError, match="AMBIGUOUS_GRID"):
            shape([row, bad])
    grid = Grid([0, 100, 200], [0, 60, 120], False)
    _check_lines(grid, [(5, 5, 50, 25), (120, 65, 170, 85)])
    with pytest.raises(ValueError, match="LINE_CROSSES_CELL"):
        _check_lines(grid, [(5, 5, 120, 25), (120, 65, 170, 85)])


@pytest.mark.parametrize(
    "allowed,expected",
    [
        (0, 0), (0b101, 0b101), (0b1010101, 0b1000000),
        (0xFFFF, 0x8080), (0xFF << 32, 0x88 << 32), (0xF00F, 0x8008),
    ],
)
def test_scan_cpu_budget_obeys_existing_limits(allowed, expected):
    assert _scan_mask(allowed) == expected


def test_worker_limits_are_private_to_table_process(monkeypatch, tmp_path):
    from app.documents import pdf_worker

    monkeypatch.setenv("OMP_THREAD_LIMIT", "6")
    monkeypatch.setenv("EVIDENCE_OCR_EXECUTABLE", str(tmp_path / "ocr"))
    for mode in ("native", "ocr", "text", "tables"):
        marker = []

        def setup():
            marker.append("limited")

        def extract(*args, **kwargs):
            marker.append("extract")
            return [], "digest"

        monkeypatch.setattr("app.documents.scan_ocr.resources.configure_scan_process", setup)
        monkeypatch.setattr(pdf_worker, "extract_native_pdf", extract)
        monkeypatch.setattr(sys, "argv", ["pdf_worker", "input", str(tmp_path / mode), "1", mode])
        pdf_worker.main()
        assert marker == (["limited", "extract"] if mode == "tables" else ["extract"])
    assert os.environ["OMP_THREAD_LIMIT"] == "6"


@pytest.mark.parametrize("corrected", ["125", "126"])
def test_reviewed_pdf_round_trip_to_facts(corrected):
    text = TABLE.replace("125", corrected)
    page = ExtractedPage(
        10, 595, 842, 0, text, (), extraction_method="local_ocr", text_quality="needs_review"
    )
    nodes = parse_legal_tree([page])
    assert len(nodes) == 1 and nodes[0].segments() == ((10, text),)
    segments = recover_node_table_segments(nodes[0].text_original)
    assert len(segments) == 1 and segments[0][0]
    md = segments[0][1]
    parsed = _extract_markdown_table_data(md, reviewed_pdf=True)
    assert parsed == _parse_markdown_table(md, reviewed_pdf=True)
    assert parsed[1] == [
        ["Tỉnh A", "", corrected],
        ["", "48", "63"],
        ["Tỉnh B", "0", ""],
        ["Tỉnh C", "0012", "12,5%"],
    ]
    source = SimpleNamespace(origin="system", source_id="pdf", label="Biểu")
    chunk = SimpleNamespace(
        heading="", text=md, source_format="pdf", chunk_id="1", location="trang 10", viewer_url=None
    )
    facts = _extract_table_facts(source, chunk, "", None, 0)
    assert [(f.entity, f.metric, f.value) for f in facts] == [
        ("Tỉnh A", "Kỳ này", int(corrected)),
        ("Tỉnh B", "Kỳ trước", 0),
        ("Tỉnh C", "Kỳ này", 12.5),
    ]


def test_adjacent_tables_sparse_rows_escaped_pipes_and_manual_edit():
    second = "| Mã | Mô tả |\n| --- | --- |\n| 01 | A " + r"\|" + " B |\n|  |  |"
    tables = recover_node_table_segments(TABLE + "\n" + second)
    assert len(tables) == 2 and all(t[0] for t in tables)
    assert _parse_markdown_table(tables[1][1], reviewed_pdf=True)[1] == [["01", "A | B"], ["", ""]]
    assert pipe_cells("|| 0 ||") == ["", "0", ""]
    assert not recover_node_table_segments("| A | B |\n| 1 | 2 | 3 |")[0][0]
