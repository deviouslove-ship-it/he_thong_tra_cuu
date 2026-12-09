"""Regression tests for expired-document separation and the 7 audited search/admin bugs."""

from __future__ import annotations

import inspect
from datetime import date

from app.admin_services import create_category
from app.effectivity.resolver import (
    EXPIRED_STATUSES,
    Attestation,
    Relation,
    at_date,
    resolve_intervals,
)
from app.storage.authorized_search import (
    query_document_number_key,
    query_publication_date_hint,
    query_short_document_number,
)
from app.storage.relevance import analyze_terms, date_index_tokens, normalize_query_dates
from app.storage.search import MAX_TERMS, parse_search_query
from app.vietnamese_nlp.legal_citation_parser import is_calendar_date, parse_legal_references


def test_open_ended_expired_attestation_stays_expired_forever() -> None:
    """Open-ended repealed/replaced attestation (valid_for_to=None) stays expired forever."""
    att = Attestation(
        id="att-1",
        result="repealed",
        valid_for_from=date(2026, 6, 1),
        valid_for_to=None,
        status="valid",
        attested_by="reviewer-1",
        attested_at="2026-06-01T00:00:00Z",
        source_note="Bãi bỏ toàn bộ theo Nghị định mới.",
    )
    intervals = resolve_intervals(
        effective_from=date(2020, 1, 1),
        relations=(),
        attestations=[att],
    )
    before = at_date(intervals, date(2026, 5, 31))
    on_day = at_date(intervals, date(2026, 6, 1))
    future = at_date(intervals, date(2030, 12, 31))
    assert before is not None and before.status == "unknown"
    assert on_day is not None and on_day.status == "repealed" and on_day.verification == "verified"
    assert future is not None and future.status == "repealed" and future.verification == "verified"


def test_suspended_and_partially_modified_are_not_in_expired_statuses() -> None:
    """Only wholly repealed/replaced are excluded; suspended and modified stay visible."""
    assert EXPIRED_STATUSES == frozenset({"repealed", "replaced"})
    assert "suspended" not in EXPIRED_STATUSES
    assert "modified" not in EXPIRED_STATUSES

    partial_rel = Relation(
        id="rel-partial",
        action="repeal_partial",
        valid_from=date(2025, 1, 1),
        approved=True,
        scope="node",
        target_path="Điều 5",
        source_label="01/2025/TT-BCA",
    )
    intervals = resolve_intervals(
        effective_from=date(2020, 1, 1),
        relations=[partial_rel],
    )
    current = at_date(intervals, date(2026, 1, 1))
    assert current is not None
    assert current.status == "modified"
    assert current.status not in EXPIRED_STATUSES


def test_bug1_conversational_prefixes_do_not_pollute_terms() -> None:
    base = analyze_terms("phụ cấp công vụ")
    for prefixed in (
        "Cho tôi biết phụ cấp công vụ",
        "Cho tôi biết quy định về phụ cấp công vụ",
        "tìm quy định phụ cấp công vụ",
        "Cho em hỏi quy định về phụ cấp công vụ",
        "Tra cứu thông tin về phụ cấp công vụ",
    ):
        analyzed = analyze_terms(prefixed)
        assert analyzed.phrases == base.phrases, prefixed
        parsed = parse_search_query(prefixed, mode="keywords")
        assert parsed.terms == ("phụ", "cấp", "công", "vụ"), (prefixed, parsed.terms)


def test_bug2_short_doc_number_without_body_suffix_is_recognized() -> None:
    assert query_short_document_number("Luật 59/2014") == ("59/2014", "law")
    assert query_short_document_number("thông tư 56/2024") == ("56/2024", "circular")
    assert query_short_document_number("Nghị định 381/2026") == ("381/2026", "decree")
    assert query_short_document_number("Văn bản hợp nhất 06/2026") == ("6/2026", "consolidated")
    # Full number with issuing-body suffix still uses the exact document_number path.
    assert query_document_number_key("Thông tư 56/2024/TT-BCA") == "56/2024/tt-bca"
    assert query_short_document_number("Thông tư 56/2024/TT-BCA") is None

    parsed = parse_search_query("thông tư 56/2024")
    assert parsed.document_number is None
    assert parsed.short_document_number == "56/2024"
    assert parsed.inferred_doc_type == "circular"
    assert analyze_terms("thông tư 56/2024").empty is True


def test_bug3_over_20_word_query_is_smart_trimmed_instead_of_rejected() -> None:
    long_q = (
        "Cho tôi biết quy định về điều kiện tiêu chuẩn bổ nhiệm miễn nhiệm cán bộ công chức "
        "viên chức giữ chức vụ lãnh đạo quản lý trong cơ quan hành chính nhà nước hiện nay"
    )
    parsed = parse_search_query(long_q)
    assert len(parsed.terms) <= MAX_TERMS
    assert "tôi" not in parsed.terms
    assert "biết" not in parsed.terms


def test_bug4_hyphenated_dates_normalize_to_slash_dates() -> None:
    assert normalize_query_dates("25-10-2009") == "25/10/2009"
    assert normalize_query_dates("ngày 09-11-2022 về công vụ") == "ngày 09/11/2022 về công vụ"
    # Non-dates are preserved untouched.
    assert normalize_query_dates("99-99-2025") == "99-99-2025"

    assert analyze_terms("25-10-2009").phrases == analyze_terms("25/10/2009").phrases
    assert analyze_terms("25-10-2009").phrases == ["25/10/2009"]

    p_hyphen = parse_search_query('"25-10-2009"', mode="auto")
    p_slash = parse_search_query('"25/10/2009"', mode="auto")
    assert p_hyphen.phrase == "25/10/2009" == p_slash.phrase
    assert p_hyphen.terms == p_slash.terms


def test_bug7_import_official_corpus_matches_create_category_signature() -> None:
    sig = inspect.signature(create_category)
    assert "remote_processing_allowed" not in sig.parameters
    import importlib.util
    from pathlib import Path

    script_path = Path(__file__).resolve().parents[2] / "scripts" / "import_official_corpus.py"
    spec = importlib.util.spec_from_file_location("import_official_corpus", script_path)
    assert spec is not None and spec.loader is not None
    source = script_path.read_text(encoding="utf-8")
    assert "remote_processing_allowed" not in source


def test_audit_bug1_date_with_doctype_not_misparsed_as_doc_number() -> None:
    assert is_calendar_date("15/10/2024") is True
    assert is_calendar_date("22-11-2024") is True
    assert is_calendar_date("15/2024/NĐ-CP") is False
    for q, exp_date, exp_type in (
        ("Nghị định 15/10/2024", date(2024, 10, 15), "decree"),
        ("Nghị định ngày 05/07/2024", date(2024, 7, 5), "decree"),
        ("Quyết định 22-11-2024", date(2024, 11, 22), "decision"),
        ("Thông tư 10-08-2024", date(2024, 8, 10), "circular"),
        ("22-11-2024", date(2024, 11, 22), None),
    ):
        assert parse_legal_references(q).document_numbers == (), q
        assert query_document_number_key(q) is None, q
        assert query_publication_date_hint(q) == (exp_date, exp_type), q
        parsed = parse_search_query(q)
        assert parsed.document_number is None
        assert parsed.date_hint == exp_date
        assert parsed.date_doc_type == exp_type

    tokens = date_index_tokens("Hà Nội, ngày 22-11-2024", publication_date=date(2024, 11, 22))
    assert "22/11/2024" in tokens
    assert "2024" in tokens


def test_audit_bug2_and_3_filler_words_trailing_khong_and_openers() -> None:
    clean = analyze_terms("quản lý vũ khí vật liệu nổ")
    assert "ban" not in " ".join(
        analyze_terms("Thông tư ban hành quản lý vũ khí vật liệu nổ").phrases
    )
    # Trailing interrogative "không" is stripped; mid-sentence negation is preserved.
    q_yesno = parse_search_query(
        "chế độ trợ cấp lưu trú công tác có áp dụng cho cán bộ biệt phái không",
        mode="keywords",
    )
    assert "không" not in q_yesno.terms
    q_neg = parse_search_query("hành vi không được phép thực hiện", mode="keywords")
    assert "không" in q_neg.terms

    # Filler "năm" before a 4-digit year is stripped while keeping the year token.
    q_year = parse_search_query("Thông tư của Bộ Công an năm 2024 về vũ khí", mode="keywords")
    assert "năm" not in q_year.terms
    assert "2024" in q_year.terms

    # Conversational openers are stripped before exact title.
    title = "Nghị định quy định chi tiết chế độ trợ cấp lưu trú công tác cho cán bộ biệt phái"
    base_phrases = analyze_terms(title).phrases
    for opener in ("Hãy cho tôi xem ", "Vui lòng tóm tắt ", "Mở giúp tôi "):
        assert analyze_terms(opener + title).phrases == base_phrases
    assert clean.phrases == ["quản lý vũ khí vật liệu nổ"]
