"""Readable audit names and hierarchy-rule diffs, without a database."""

from datetime import date

from app.admin_services import _document_label, _vn_bounds
from app.conflicts.store import authority_rule_field_changes


def test_authority_rule_diff_keeps_only_changed_fields() -> None:
    before = {
        "issuing_body_pattern": None,
        "authority_rank": 10,
        "authority_tier_label": "Bộ luật (Quốc hội)",
        "is_ambiguous_without_issuer": False,
        "match_priority": 100,
        "note": "Bộ luật do Quốc hội ban hành",
        "is_active": True,
    }
    after = {**before, "note": "Bộ luật do Quốc hội ban hành (đã sửa)"}
    assert authority_rule_field_changes(before, after) == [{
        "field": "note",
        "from": "Bộ luật do Quốc hội ban hành",
        "to": "Bộ luật do Quốc hội ban hành (đã sửa)",
    }]


def test_document_label_uses_number_and_title() -> None:
    assert _document_label("46/2026/TT-BYT", "Bản thử") == "46/2026/TT-BYT · Bản thử"
    assert _document_label(None, "Chỉ tiêu đề") == "Chỉ tiêu đề"
    assert _document_label("  ", None) == ""


def test_audit_date_filter_uses_vietnam_calendar_days() -> None:
    start, end = _vn_bounds(date(2026, 11, 30), date(2026, 11, 30))
    assert start is not None and end is not None
    assert start.isoformat().startswith("2026-11-30")
    assert (end - start).days == 1
    assert start.utcoffset() is not None and start.utcoffset().total_seconds() == 7 * 3600
