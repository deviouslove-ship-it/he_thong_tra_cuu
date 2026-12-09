"""Deterministic legal-reference detection.

The parser detects intent, not law.  A caller must still verify uniqueness,
approval, ACL, and `as_of_date` in the database before bypassing Analyze.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .unicode_norm import canonical_document_number

_ARTICLE_PART = r"\bđiều\s+\d+(?:[a-zđ]|\.\d+)?\b"
_CLAUSE_PART = r"\bkhoản\s+\d+[a-zđ]?\b"
_POINT_PART = r"\bđiểm\s+[a-zà-ỹ\d]+\b"

# Matches both standard Vietnamese drafting order ("điểm a khoản 2 Điều 15", "khoản 3 Điều 12")
# and article-first order ("Điều 15 khoản 2 điểm a").
_REFERENCE_RE = re.compile(
    rf"(?:"
    rf"(?P<rev_point>{_POINT_PART})(?:[,\s]*(?P<rev_clause1>{_CLAUSE_PART}))?"
    rf"[,\s]*(?P<rev_article1>{_ARTICLE_PART})"
    rf"|(?P<rev_clause2>{_CLAUSE_PART})[,\s]*(?P<rev_article2>{_ARTICLE_PART})"
    rf"|(?P<article>{_ARTICLE_PART})"
    rf"(?:[,\s]*(?P<clause>{_CLAUSE_PART}))?"
    rf"(?:[,\s]*(?P<point>{_POINT_PART}))?"
    rf")",
    re.IGNORECASE,
)
_DOCUMENT_RE = re.compile(
    # L23: keep the document-type list in sync with effectivity/extract.TYPE_WORDS,
    # including "công văn" (official_letter); longer words must be tried first.
    r"\b(?P<number>(?:bộ luật|pháp lệnh|nghị quyết|nghị định|thông tư liên tịch|"
    r"thông tư|quyết định|chỉ thị|văn bản hợp nhất|công văn|luật|nđ|nd|tt|qd|qđ)"
    r"(?:\s+số)?\s*[-:]?\s*"
    r"\d+[/\-]\d+(?:/[a-zđ0-9]+(?:-[a-zđ0-9]+)*|-\d{4})?)\b",
    re.IGNORECASE,
)
_DOCUMENT_BODY_RE = re.compile(
    r"\d+[/\-]\d+(?:/[a-zđ0-9]+(?:-[a-zđ0-9]+)*|-\d{4})?", re.IGNORECASE
)
_CALENDAR_DATE_RE = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.]((?:19|20)\d{2})$")


def is_calendar_date(value: str | None) -> bool:
    """True when ``value`` is a valid DD/MM/YYYY, DD-MM-YYYY, or DD.MM.YYYY date."""
    if not value:
        return False
    match = _CALENDAR_DATE_RE.fullmatch(value.strip())
    if match is None:
        return False
    day, month = int(match.group(1)), int(match.group(2))
    return 1 <= day <= 31 and 1 <= month <= 12


@dataclass(frozen=True)
class LegalReference:
    raw: str
    article: str | None
    clause: str | None
    point: str | None
    document_number: str | None

    @property
    def is_complete_local_reference(self) -> bool:
        return bool(self.article)

    @property
    def canonical_document_number(self) -> str | None:
        return canonical_document_number(self.document_number) if self.document_number else None


@dataclass(frozen=True)
class ParsedReferences:
    references: tuple[LegalReference, ...]
    document_numbers: tuple[str, ...]

    @property
    def is_unique_local_reference(self) -> bool:
        return len(self.references) == 1 and self.references[0].is_complete_local_reference


def _number(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r"\s+", " ", value).strip().lower()


def parse_legal_references(text: str) -> ParsedReferences:
    references: list[LegalReference] = []
    document_numbers: list[str] = []
    for match in _REFERENCE_RE.finditer(text):
        article = _number(
            match.group("article")
            or match.group("rev_article1")
            or match.group("rev_article2")
        )
        clause = _number(
            match.group("clause")
            or match.group("rev_clause1")
            or match.group("rev_clause2")
        )
        point = _number(match.group("point") or match.group("rev_point"))
        references.append(
            LegalReference(
                raw=match.group(0),
                article=article,
                clause=clause,
                point=point,
                document_number=None,
            )
        )
    for match in _DOCUMENT_RE.finditer(text):
        raw_doc = match.group("number")
        body = reference_document_number(raw_doc)
        if body and is_calendar_date(body):
            continue
        document_numbers.append(raw_doc)
    return ParsedReferences(tuple(references), tuple(dict.fromkeys(document_numbers)))


def reference_document_number(value: str) -> str | None:
    """Extract the numbered part from a cited type and number."""
    match = _DOCUMENT_BODY_RE.search(value)
    return match.group(0) if match else None
