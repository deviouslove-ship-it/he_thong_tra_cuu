"""Conservative multi-structure document tree parser.

The parser only recognizes explicit headings.  It never creates an Article or
Clause when the source does not contain one.

* Documents with explicit ``Điều N`` headings use the legal hierarchy
  (Chương → Mục → Điều → Khoản → Điểm), keeping behavior unchanged for VBQPPL.
* Documents without ``Điều`` (reports, plans, official letters, proposals,
  notices, guidelines, minutes) use a conservative structured-outline hierarchy
  (Phần / Phụ lục → Mục La Mã I., II. → Mục số 1., 2. / 1.1., 1.2.) with
  embedding-aligned soft chunking and separation of the trailing ``Nơi nhận:``
  recipient block.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .native_pdf import ExtractedPage

# "Điều 3. Tên điều" starts an article; a wrapped line of running text such as
# "Điều 3 của Nghị định này, ..." (PDF/OCR line breaks) does not: there the number is
# followed by a lowercase word or a comma.
# (Case-sensitive on purpose: the lookahead must see lowercase letters only.)
_ARTICLE_RE = re.compile(r"^\s*(?:Điều|ĐIỀU|điều)\s+(\d+[a-zA-ZđĐ]?)\b(?!\s*[,;]|\s+[a-zà-ỹđ])")
_CLAUSE_RE = re.compile(r"^\s*(\d+)[.)]\s+")
_POINT_RE = re.compile(r"^\s*([a-zà-ỹ])\)\s+", re.IGNORECASE)
_HEADING_RE = re.compile(
    r"^\s*(?:(?:Chương|Mục)\s+(?:\d+|[IVXLCDM]+)(?!\w)"
    r"|Phụ\s+lục(?:\s+(?:\d+|[IVXLCDM]+)(?!\w))?(?=\s*(?:[.:–—-]|$)))",
    re.IGNORECASE,
)
# Longer nodes continue in "(phần N)" parts.  About 1% of the clauses in the test
# corpus exceed it; a few whole annexes reach 200,000 characters.
MAX_NODE_CHARACTERS = 4000
# Outline documents (reports/plans/letters) split softly below EMBED_TEXT_CHARS (2000)
# so every part fits inside the vector window together with its parent headings.
OUTLINE_SOFT_MAX_CHARS = 1800
OUTLINE_PREFERRED_BREAK_CHARS = 1350
_HEADING_PARTS_RE = re.compile(
    r"^\s*(Chương|Mục|Phụ\s+lục)(?:\s+(\d+|[IVXLCDM]+)(?!\w))?", re.IGNORECASE
)

# Conservative outline patterns (used only when the document has zero Điều headings).
_TOC_LEADER_RE = re.compile(r"\.{4,}|…{2,}")
_PART_RE = re.compile(
    r"^\s*(?:Phần|PHẦN)\s+(thứ\s+[A-Za-zÀ-ỹ]+|[IVXLCDM]+|\d+)\b(?!\s*[,;])(?:\s*[.:–—-]|\s|$)"
)
_VALID_ROMANS = frozenset({
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
    "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
    "XXI", "XXII", "XXIII", "XXIV", "XXV", "XXVI", "XXVII", "XXVIII", "XXIX", "XXX",
})
_ROMAN_HEADING_RE = re.compile(r"^\s*([IVXLCDM]{1,6})\.\s+([A-ZĐÀ-Ỹ0-9].*)$")
_DECIMAL_SECTION_RE = re.compile(
    r"^\s*(\d{1,2}(?:\.\d{1,2}){1,3})[.)]?\s+([A-ZĐÀ-Ỹ].*)$"
)
_NUMBERED_SECTION_RE = re.compile(r"^\s*(\d{1,2})\.\s+([A-ZĐÀ-Ỹ].*)$")
_RECIPIENT_BLOCK_RE = re.compile(r"^\s*Nơi\s+nhận\s*:", re.IGNORECASE)
_SOFT_BREAK_LEAD_RE = re.compile(r"^\s*(?:[-+•–—]\s+|[a-zà-ỹ]\)\s+)", re.IGNORECASE)
_HEADING_MAX_CHARS = 240


@dataclass(frozen=True)
class ParsedNode:
    node_type: str
    label_original: str
    text_original: str
    page_start: int
    parse_confidence: float
    # (page_number, line) in reading order; text_original is these lines joined by "\n".
    lines: tuple[tuple[int, str], ...] = field(default=(), compare=False)
    parent_index: int | None = None
    path_key: str = ""
    citation_label: str | None = None

    @property
    def page_end(self) -> int:
        return self.lines[-1][0] if self.lines else self.page_start

    def segments(self) -> tuple[tuple[int, str], ...]:
        """The node text split per page, in order: ((page, text), ...)."""
        if not self.lines:
            return ((self.page_start, self.text_original),)
        grouped: list[tuple[int, list[str]]] = []
        for page_number, line in self.lines:
            if grouped and grouped[-1][0] == page_number:
                grouped[-1][1].append(line)
            else:
                grouped.append((page_number, [line]))
        return tuple((page_number, "\n".join(parts)) for page_number, parts in grouped)


def _heading_key(line: str) -> tuple[str, str]:
    match = _HEADING_PARTS_RE.match(line)
    if match is None:
        return "heading", ""
    kind = match.group(1).casefold().replace(" ", "")
    number = (match.group(2) or "").upper()
    return {"chương": "chuong", "mục": "muc", "phụlục": "phuluc"}.get(kind, "heading"), number


def _iter_clean_lines(pages: list[ExtractedPage]) -> list[tuple[ExtractedPage, str]]:
    """Yield ``(page, stripped_line)`` skipping blanks and standalone page-number headers."""

    result: list[tuple[ExtractedPage, str]] = []
    for page in pages:
        first_line = True
        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if first_line and line == str(page.page_number) and page.page_number > 1:
                first_line = False
                continue
            first_line = False
            result.append((page, line))
    return result


def _is_legal_article_document(clean_lines: list[tuple[ExtractedPage, str]]) -> bool:
    return any(_ARTICLE_RE.match(line) for _, line in clean_lines)


def _has_numbered_outline_sequence(clean_lines: list[tuple[ExtractedPage, str]]) -> bool:
    """True when the document contains at least ``1. ...`` followed by ``2. ...``."""

    seen_one = False
    for _, line in clean_lines:
        if _TOC_LEADER_RE.search(line):
            continue
        match = _NUMBERED_SECTION_RE.match(line)
        if not match:
            continue
        num = int(match.group(1))
        if num == 1:
            seen_one = True
        elif num == 2 and seen_one:
            return True
    return False


def _match_roman_heading(line: str) -> str | None:
    if len(line) > _HEADING_MAX_CHARS or _TOC_LEADER_RE.search(line):
        return None
    if line.endswith((",", ";")):
        return None
    match = _ROMAN_HEADING_RE.match(line)
    if not match:
        return None
    roman = match.group(1)
    return roman if roman in _VALID_ROMANS else None


def _match_part_heading(line: str) -> str | None:
    if len(line) > _HEADING_MAX_CHARS or _TOC_LEADER_RE.search(line):
        return None
    if line.endswith((",", ";")):
        return None
    match = _PART_RE.match(line)
    if not match:
        return None
    return re.sub(r"\s+", "_", match.group(1).strip())


def _match_decimal_section(line: str) -> str | None:
    if len(line) > _HEADING_MAX_CHARS or _TOC_LEADER_RE.search(line):
        return None
    match = _DECIMAL_SECTION_RE.match(line)
    return match.group(1) if match else None


def _match_numbered_section(line: str) -> str | None:
    if _TOC_LEADER_RE.search(line):
        return None
    match = _NUMBERED_SECTION_RE.match(line)
    return match.group(1) if match else None


def source_label(label: str, prefix: str | None) -> str:
    """Disambiguate an embedded article on the same approved page.

    Older trees assigned the enclosing article to the clauses inside a quoted
    amendment. Do not alter the reviewed node, offsets, quote or evidence ID.
    """
    if not prefix or not re.fullmatch(
        r"(?:Điểm \w+ khoản|Khoản) \d+ Điều \d+[a-zđ]?", label or ""
    ):
        return label
    opening = max(prefix.rfind("“"), prefix.rfind('«'))
    if opening < 0 or re.search(r'[”»]', prefix[opening:]):
        return label
    nested = _ARTICLE_RE.match(prefix[opening + 1:])
    outer = re.search(r"(?:^|\n)(\d+)[.)]\s+[^\n]{0,350}như sau:\s*\Z", prefix[:opening])
    if not nested or not outer:
        return label
    base, article = label.rsplit(" Điều ", 1)
    return f"{base} Điều {nested[1]} (khoản {outer[1]} Điều {article})"


def parse_legal_tree(pages: list[ExtractedPage]) -> list[ParsedNode]:
    """Parse explicit legal headings when ``Điều N`` is present, else conservative outline."""

    clean_lines = _iter_clean_lines(pages)
    if _is_legal_article_document(clean_lines):
        return _parse_legal_mode(pages)
    return _parse_outline_mode(pages, clean_lines)


parse_document_tree = parse_legal_tree


def _parse_legal_mode(pages: list[ExtractedPage]) -> list[ParsedNode]:
    nodes: list[ParsedNode] = []
    current_index: int | None = None
    current_article_index: int | None = None
    current_clause_index: int | None = None
    current_chapter_index: int | None = None
    current_section_index: int | None = None
    article_number: str | None = None
    clause_number: str | None = None
    part_counts: dict[int | None, int] = {}

    def path_of(index: int | None) -> str:
        return nodes[index].path_key if index is not None else ""

    def joined(parent: str, own: str) -> str:
        return f"{parent}/{own}" if parent else own

    for page in pages:
        confidence_cap = 0.5 if page.text_quality == "needs_review" else 1.0
        first_line = True
        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if first_line and line == str(page.page_number) and page.page_number > 1:
                first_line = False
                continue
            first_line = False
            entry = ((page.page_number, line),)
            heading = _HEADING_RE.match(line)
            article = _ARTICLE_RE.match(line)
            clause = _CLAUSE_RE.match(line)
            point = _POINT_RE.match(line)
            if heading:
                current_article_index = None
                current_clause_index = None
                article_number = clause_number = None
                kind, number = _heading_key(line)
                parent = current_chapter_index if kind == "muc" else None
                nodes.append(
                    ParsedNode(
                        node_type="heading",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.8, confidence_cap),
                        lines=entry,
                        parent_index=parent,
                        path_key=joined(path_of(parent), f"{kind}:{number}"),
                    )
                )
                current_index = len(nodes) - 1
                if kind == "muc":
                    current_section_index = current_index
                else:
                    current_chapter_index = current_index
                    current_section_index = None
            elif article:
                article_number = article.group(1)
                clause_number = None
                parent = (
                    current_section_index if current_section_index is not None
                    else current_chapter_index
                )
                nodes.append(
                    ParsedNode(
                        node_type="article",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.95, confidence_cap),
                        lines=entry,
                        parent_index=parent,
                        path_key=joined(path_of(parent), f"dieu:{article_number}"),
                    )
                )
                current_index = len(nodes) - 1
                current_article_index = current_index
                current_clause_index = None
            elif clause and current_article_index is not None:
                clause_number = clause.group(1)
                nodes.append(
                    ParsedNode(
                        node_type="clause",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.8, confidence_cap),
                        lines=entry,
                        parent_index=current_article_index,
                        path_key=joined(
                            path_of(current_article_index), f"khoan:{clause_number}"
                        ),
                        citation_label=f"Khoản {clause_number} Điều {article_number}",
                    )
                )
                current_index = len(nodes) - 1
                current_clause_index = current_index
            elif point and current_clause_index is not None:
                letter = point.group(1).casefold()
                nodes.append(
                    ParsedNode(
                        node_type="point",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.75, confidence_cap),
                        lines=entry,
                        parent_index=current_clause_index,
                        path_key=joined(path_of(current_clause_index), f"diem:{letter}"),
                        citation_label=(
                            f"Điểm {letter} khoản {clause_number} Điều {article_number}"
                        ),
                    )
                )
                current_index = len(nodes) - 1
            elif current_index is not None and (
                len(nodes[current_index].text_original) + len(line) + 1 > MAX_NODE_CHARACTERS
            ):
                # A very long Điều/Khoản (tables, annexes, whole unstructured parts) is
                # split into "(tiếp theo)" parts so one quote stays readable and a chat
                # turn stays bounded.  Each part is still anchored to its own pages.
                current = nodes[current_index]
                owner_index = current_index if not current.path_key.split("/")[-1].startswith(
                    "tiep:") else current.parent_index
                owner = nodes[owner_index] if owner_index is not None else current
                part = part_counts[owner_index] = part_counts.get(owner_index, 1) + 1
                base_label = owner.citation_label or owner.label_original[:120] or None
                nodes.append(
                    ParsedNode(
                        node_type="paragraph",
                        label_original="",
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(owner.parse_confidence, 0.75, confidence_cap),
                        lines=entry,
                        parent_index=owner_index,
                        path_key=joined(owner.path_key, f"tiep:{part}"),
                        citation_label=f"{base_label} (phần {part})" if base_label else None,
                    )
                )
                current_index = len(nodes) - 1
            elif current_index is not None:
                current = nodes[current_index]
                nodes[current_index] = replace(
                    current,
                    text_original=f"{current.text_original}\n{line}",
                    parse_confidence=min(current.parse_confidence, 0.75, confidence_cap),
                    lines=current.lines + entry,
                )
            else:
                nodes.append(
                    ParsedNode(
                        node_type="paragraph",
                        label_original="",
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.6, confidence_cap),
                        lines=entry,
                        path_key="doan",
                    )
                )
                current_index = len(nodes) - 1
    return nodes


def _parse_outline_mode(
    pages: list[ExtractedPage],
    clean_lines: list[tuple[ExtractedPage, str]],
) -> list[ParsedNode]:
    """Conservative structured-outline parser for reports, plans, letters and notices."""

    nodes: list[ParsedNode] = []
    current_index: int | None = None
    current_part_index: int | None = None
    current_roman_index: int | None = None
    current_major_section_index: int | None = None
    current_roman_label: str | None = None
    current_major_num: str | None = None
    in_recipient_block = False
    part_counts: dict[int | None, int] = {}

    allow_top_level_numbers = _has_numbered_outline_sequence(clean_lines)
    total_pages = max((page.page_number for page in pages), default=1)
    recipient_min_page = max(1, total_pages - 1)

    def path_of(index: int | None) -> str:
        return nodes[index].path_key if index is not None else ""

    def joined(parent: str, own: str) -> str:
        return f"{parent}/{own}" if parent else own

    def should_soft_split(current: ParsedNode, next_line: str) -> bool:
        projected = len(current.text_original) + len(next_line) + 1
        if projected > OUTLINE_SOFT_MAX_CHARS:
            return True
        if (
            len(current.text_original) >= OUTLINE_PREFERRED_BREAK_CHARS
            and projected > OUTLINE_PREFERRED_BREAK_CHARS + 200
            and (_SOFT_BREAK_LEAD_RE.match(next_line)
                 or current.text_original.rstrip().endswith((".", ";", ":")))
        ):
            return True
        return False

    for page, line in clean_lines:
        confidence_cap = 0.5 if page.text_quality == "needs_review" else 1.0
        entry = ((page.page_number, line),)

        if (
            not in_recipient_block
            and page.page_number >= recipient_min_page
            and _RECIPIENT_BLOCK_RE.match(line)
        ):
            in_recipient_block = True
            current_part_index = None
            current_roman_index = None
            current_major_section_index = None
            current_roman_label = None
            current_major_num = None
            nodes.append(
                ParsedNode(
                    node_type="paragraph",
                    label_original="Nơi nhận và chữ ký",
                    text_original=line,
                    page_start=page.page_number,
                    parse_confidence=min(0.65, confidence_cap),
                    lines=entry,
                    path_key="doan",
                    citation_label="Nơi nhận và chữ ký",
                )
            )
            current_index = len(nodes) - 1
            continue

        if not in_recipient_block:
            part_id = _match_part_heading(line)
            heading_match = _HEADING_RE.match(line) if not _TOC_LEADER_RE.search(line) else None
            roman_id = _match_roman_heading(line)
            decimal_id = _match_decimal_section(line)
            numbered_id = _match_numbered_section(line)

            if part_id is not None:
                current_roman_index = None
                current_major_section_index = None
                current_roman_label = None
                current_major_num = None
                display_id = part_id.replace("_", " ")
                nodes.append(
                    ParsedNode(
                        node_type="part",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.85, confidence_cap),
                        lines=entry,
                        parent_index=None,
                        path_key=f"part:{part_id}",
                        citation_label=f"Phần {display_id}",
                    )
                )
                current_index = len(nodes) - 1
                current_part_index = current_index
                continue

            if heading_match is not None:
                kind, number = _heading_key(line)
                parent = current_part_index if kind == "muc" else None
                if kind == "phuluc":
                    current_part_index = None
                    current_roman_index = None
                    current_major_section_index = None
                    current_roman_label = None
                    current_major_num = None
                elif kind == "muc":
                    current_major_section_index = None
                    current_major_num = None
                nodes.append(
                    ParsedNode(
                        node_type="heading",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.8, confidence_cap),
                        lines=entry,
                        parent_index=parent,
                        path_key=joined(path_of(parent), f"{kind}:{number}"),
                        citation_label=(
                            f"Phụ lục {number}".strip() if kind == "phuluc"
                            else (f"Mục {number}" if kind == "muc" and number else None)
                        ),
                    )
                )
                current_index = len(nodes) - 1
                if kind == "muc":
                    current_roman_index = current_index
                    current_roman_label = number or None
                else:
                    current_part_index = current_index
                continue

            if roman_id is not None:
                current_major_section_index = None
                current_major_num = None
                nodes.append(
                    ParsedNode(
                        node_type="heading",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.85, confidence_cap),
                        lines=entry,
                        parent_index=current_part_index,
                        path_key=joined(path_of(current_part_index), f"muc:{roman_id}"),
                        citation_label=f"Mục {roman_id}",
                    )
                )
                current_index = len(nodes) - 1
                current_roman_index = current_index
                current_roman_label = roman_id
                continue

            if decimal_id is not None:
                major_prefix = decimal_id.split(".")[0]
                if (
                    current_major_section_index is not None
                    and current_major_num == major_prefix
                ):
                    parent = current_major_section_index
                elif current_roman_index is not None:
                    parent = current_roman_index
                else:
                    parent = current_part_index
                label = (
                    f"Mục {current_roman_label}.{decimal_id}"
                    if current_roman_label and parent != current_major_section_index
                    else f"Mục {decimal_id}"
                )
                nodes.append(
                    ParsedNode(
                        node_type="section",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.85, confidence_cap),
                        lines=entry,
                        parent_index=parent,
                        path_key=joined(path_of(parent), f"muc:{decimal_id}"),
                        citation_label=label,
                    )
                )
                current_index = len(nodes) - 1
                continue

            if numbered_id is not None and (
                allow_top_level_numbers
                or current_roman_index is not None
                or current_part_index is not None
            ):
                parent = (
                    current_roman_index
                    if current_roman_index is not None
                    else current_part_index
                )
                label = (
                    f"Mục {current_roman_label}.{numbered_id}"
                    if current_roman_label
                    else f"Mục {numbered_id}"
                )
                nodes.append(
                    ParsedNode(
                        node_type="section",
                        label_original=line,
                        text_original=line,
                        page_start=page.page_number,
                        parse_confidence=min(0.8, confidence_cap),
                        lines=entry,
                        parent_index=parent,
                        path_key=joined(path_of(parent), f"muc:{numbered_id}"),
                        citation_label=label,
                    )
                )
                current_index = len(nodes) - 1
                current_major_section_index = current_index
                current_major_num = numbered_id
                continue

        if current_index is not None and should_soft_split(nodes[current_index], line):
            current = nodes[current_index]
            owner_index = (
                current_index
                if not current.path_key.split("/")[-1].startswith("tiep:")
                else current.parent_index
            )
            owner = nodes[owner_index] if owner_index is not None else current
            part = part_counts[owner_index] = part_counts.get(owner_index, 1) + 1
            base_label = owner.citation_label or owner.label_original[:120] or None
            nodes.append(
                ParsedNode(
                    node_type="paragraph",
                    label_original="",
                    text_original=line,
                    page_start=page.page_number,
                    parse_confidence=min(owner.parse_confidence, 0.75, confidence_cap),
                    lines=entry,
                    parent_index=owner_index,
                    path_key=joined(owner.path_key, f"tiep:{part}"),
                    citation_label=f"{base_label} (phần {part})" if base_label else None,
                )
            )
            current_index = len(nodes) - 1
        elif current_index is not None:
            current = nodes[current_index]
            nodes[current_index] = replace(
                current,
                text_original=f"{current.text_original}\n{line}",
                parse_confidence=min(current.parse_confidence, 0.75, confidence_cap),
                lines=current.lines + entry,
            )
        else:
            nodes.append(
                ParsedNode(
                    node_type="paragraph",
                    label_original="",
                    text_original=line,
                    page_start=page.page_number,
                    parse_confidence=min(0.6, confidence_cap),
                    lines=entry,
                    path_key="doan",
                )
            )
            current_index = len(nodes) - 1
    return nodes
