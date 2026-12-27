"""Input files and expected outputs for offline checks only."""

import json
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "fixtures" / "scan_ocr.json"
CASES = json.loads(Path(os.getenv("SCAN_TEST_CASES") or DEFAULT).read_text("utf-8-sig"))


def verify_scan_table(table, expected):
    header, rows = table
    assert len(header) == expected["columns"]
    if "rowLabels" in expected:
        assert [row[0] for row in rows] == expected["rowLabels"]
    if "rows" in expected:
        assert len(rows) == expected["rows"]
    if expected.get("blankAfterFirst"):
        assert not any(any(row[1:]) for row in rows)
