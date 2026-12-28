"""Chat retrieval on top of G2 comprehensive search, composed into documents and an answer.

* A question without an explicit legal reference runs the four G2 channels (exact,
  semantic, concept, relation; RRF; no rerank) as one fixed result set, the same set
  the "Tìm kiếm văn bản" page shows.  Only clauses in the ``direct``/``related`` tiers
  (storage/relevance.py) become evidence; weak matches are counted, never cited.
* A question that names a document number or an Điều keeps the deterministic legal
  reference lookup (SRS §5.1 step 2) and is composed the same way.
* Every evidence item is a hydrated, ACL-checked row; quotes are ``text_original``.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

from ..documents.provenance import verify_immutable_pdf
from ..effectivity.node_paths import parse_target_path
from ..schemas import DocumentRelation, EvidenceRef, Scope, ScopeMode
from ..synthesis.land_use import LandUseQuestion
from ..workflow.chat_answer import Composition, Rule, compose
from .authorized_search import ALLOWED_DOCUMENTS_SQL, query_short_document_number
from .comprehensive import (
    _HYDRATE_SQL,
    CHANNELS,
    ComprehensiveRequest,
    ComprehensiveSearch,
    _span_page_list,
    heading_of,
    resolve_focus_page,
)
from .relevance import analyze_terms, assess, unit_weights, word_plan
from .search import MAX_QUERY_CHARS, MAX_TERMS, SearchQueryError, _quoted_phrase
from .security_context import set_user_security_context

_TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ỹĐđ]+")
_RULES_TTL_SECONDS = 300.0
_ACTION_LABELS = {
    "modify": "Sửa đổi, bổ sung", "add": "Bổ sung", "repeal": "Bãi bỏ",
    "repeal_partial": "Bãi bỏ một phần", "replace": "Thay thế", "suspend": "Tạm ngưng",
}


@dataclass
class ChatRetrievalResult:
    composition: Composition
    result_set_id: str | None
    phrases: list[str]

    @property
    def evidence(self) -> list[EvidenceRef]:
        return self.composition.evidence


def _outside_quoted_blocks(keys: set[str], siblings: Sequence[Any]) -> set[str]:
    """Legacy trees can number the clauses of a quoted amendment as siblings."""
    closing = ""
    nested: set[str] = set()
    for row in siblings:
        text = row["text_original"].strip()
        if closing:
            nested.add(row["node_id"])
            if text.endswith(closing):
                closing = ""
        elif opening := re.search(r':\s*(["“«])\s*\d+[.)]\s', text):
            mark = {'"': '"', '“': '”', '«': '»'}[opening[1]]
            if mark not in text[opening.end():]:
                closing = mark
    # An unmatched quotation is not enough to discard a competing citation.
    return keys if closing else (keys - nested or keys)


def keyword_query(question: str) -> str:
    """Bounded keyword form of a question for the exact channel (≤ 20 terms, 500 chars)."""

    terms = analyze_terms(question)
    words: list[str] = []
    for segment in terms.segments:
        for token in segment:
            if token not in words:
                words.append(token)
    if not words:
        words = list(dict.fromkeys(token.casefold() for token in _TOKEN_RE.findall(question)))
    return " ".join(words[:MAX_TERMS])[:MAX_QUERY_CHARS].strip()


class ChatRetrieval:
    def __init__(
        self, comprehensive: ComprehensiveSearch, *, max_documents: int = 8,
        max_clauses: int = 4, rerank_enabled: bool = False,
        store_root: Path | None = None, max_bytes: int = 0,
    ) -> None:
        self.store_root = store_root
        self.max_bytes = max_bytes
        self.comprehensive = comprehensive
        self.max_documents = max_documents
        self.max_clauses = max_clauses
        self.rerank_enabled = rerank_enabled
        self._rules: tuple[float, list[Rule]] | None = None

    @property
    def _pool(self) -> Any:
        return self.comprehensive.search._pool

    async def available_rows(self, rows: dict[str, Any]) -> dict[str, Any]:
        """Keep only backed, authorized rows. Replay still rechecks each citation."""
        root = self.store_root
        if root is None or not rows:
            return rows

        def verified() -> dict[str, Any]:
            checked: dict[tuple[str, str], bool] = {}
            kept = {}
            for node_id, row in rows.items():
                key = row["original_file_path"], row["source_hash"]
                if key not in checked:
                    try:
                        verify_immutable_pdf(root, *key, max_bytes=self.max_bytes)
                    except ValueError:
                        checked[key] = False
                    else:
                        checked[key] = True
                if checked[key]:
                    kept[node_id] = row
            return kept

        return await asyncio.to_thread(verified)

    @staticmethod
    def _warn_incomplete(composition: Composition) -> None:
        if composition.answer:
            note = "Một số nguồn không thể đối chiếu với tệp gốc nên đã được loại khỏi câu trả lời."
            summary = composition.answer.summary + " " if composition.evidence else ""
            composition.answer.summary = summary + note

    async def run(
        self, *, principal_id: UUID, scope: Scope, question: str,
    ) -> ChatRetrievalResult:
        phrase = _quoted_phrase(question)
        land = None if phrase else LandUseQuestion.parse(question)
        query = phrase or (land.keywords if land else question.strip())
        # Keep short references (e.g. type + number/year) when reducing long questions.
        if not phrase and (len(query) > MAX_QUERY_CHARS or (
            len(_TOKEN_RE.findall(query)) > MAX_TERMS and not query_short_document_number(query)
        )):
            query = keyword_query(question)
        result = await self.comprehensive.run(principal_id, ComprehensiveRequest(
            query=query or question[:MAX_QUERY_CHARS],
            category_ids=(list(scope.category_ids) or None)
            if scope.scope_mode == ScopeMode.SELECTED else None,
            doc_types=list(scope.document_types) or None,
            as_of_date=scope.as_of_date, display="default", rerank=self.rerank_enabled,
            mode="phrase" if phrase else "auto",
            channels=("exact",) if phrase else CHANNELS,
            semantic_query=question, terms_query=query if land or phrase else question,
            classification_levels=tuple(getattr(scope, "classification_levels", ()) or ()),
            include_expired=bool(getattr(scope, "include_expired", False)),
        ))
        relevant = self.comprehensive.filtered(result, tiers=("direct", "related"))
        channels_info = result.summary.get("channels") or {}
        if not relevant and any(
            isinstance(ch, dict) and ch.get("enabled") and ch.get("timed_out")
            for ch in channels_info.values()
        ):
            raise SearchQueryError("SEARCH_TIMEOUT", 504)
        weak = sum(1 for item in result.candidates if item.tier == "weak")
        counts: dict[str, int] = {}
        for item in relevant:
            counts[item.document_id] = counts.get(item.document_id, 0) + 1
        # Date ranges and the qualifying article heading can rank far apart.
        selected = (relevant[:120] if land or query_short_document_number(question)
                    else self._select(relevant))
        hydrated = await self.comprehensive.hydrate(principal_id, result, selected)
        rows = await self.available_rows(hydrated)
        items = [self.comprehensive.item_view(result, item, rows[item.node_id], position)
                 for position, item in enumerate(selected, start=1) if item.node_id in rows]
        if land:
            for view in items:
                view["parent_id"] = str(rows[view["node_id"]]["parent_id"])
        composition = compose(
            question=question, phrases=result.summary.get("understood", {}).get("phrases", []),
            items=items, rules=await self.rules(), as_of=result.as_of,
            result_set_id=result.id,
            verified_relations=await self.relations(
                principal_id, {item["document_id"] for item in items}, result.as_of),
            max_documents=self.max_documents, max_clauses=self.max_clauses,
            weak_count=weak,
            documents_in_scope=result.summary.get("scope", {}).get("documents_in_scope"),
            document_counts=counts,
        )
        empty = result.summary.get("empty_message")
        if (not items and empty and composition.answer is not None
                and composition.answer.outcome == "not_found"):
            composition.answer = composition.answer.model_copy(update={"summary": empty})
        if len(rows) < len(hydrated):
            self._warn_incomplete(composition)
        return ChatRetrievalResult(composition, result.id, list(
            result.summary.get("understood", {}).get("phrases", [])))

    def _select(self, relevant: list[Any]) -> list[Any]:
        """Enough clauses for ``max_documents`` documents, in result-set order."""

        per_document: dict[str, int] = {}
        chosen: list[Any] = []
        for item in relevant:
            count = per_document.get(item.document_id, 0)
            if count == 0 and len(per_document) >= self.max_documents * 2:
                continue
            if count >= self.max_clauses * 4:
                continue
            per_document[item.document_id] = count + 1
            chosen.append(item)
        return chosen

    async def for_evidence(
        self, *, principal_id: UUID, question: str, evidence: list[EvidenceRef],
        direct_nodes: set[str], as_of: Any,
    ) -> ChatRetrievalResult:
        """Compose evidence found by the legal-reference lookup (number / Điều)."""

        terms = analyze_terms(question)
        versions = list(dict.fromkeys(item.document_version_id for item in evidence))
        async with self._pool.acquire() as connection, connection.transaction():
            await set_user_security_context(connection, principal_id)
            rows = {row["node_id"]: row for row in await connection.fetch(
                _HYDRATE_SQL, [item.node_id for item in evidence], versions)}
            weights = await unit_weights(connection, versions, terms) if not terms.empty else {}
        before = len(rows)
        rows = await self.available_rows(rows)
        # A point cites its parent clause in its label. If the clause itself
        # was retrieved, do not let one of its points stand in for that clause.
        paths = parse_target_path(question)
        ambiguous_reference = False
        appendix_only = False
        page_filter = re.search(r"\btrang\s+(\d{1,6})\b", question, re.IGNORECASE)
        if len(paths) == 1 and "/khoan:" in paths[0]:
            exact = {key for key, row in rows.items() if re.search(paths[0], row["path"] or "")}
            if exact & direct_nodes:
                exact &= direct_nodes
                main = {key for key in exact if "phuluc:" not in rows[key]["path"]}
                if page_filter:
                    page = int(page_filter[1])
                    exact = {key for key in exact if page in (
                        _span_page_list(rows[key].get("span_pages")) or (rows[key]["page_number"],)
                    )}
                elif main:
                    exact = main
                    parents = {rows[key]["parent_id"] for key in main}
                    if len(main) > 1 and len(parents) == 1 and None not in parents:
                        # Only inspect siblings from the same authorized parent.
                        async with self._pool.acquire() as conn, conn.transaction():
                            await set_user_security_context(conn, principal_id)
                            siblings = await conn.fetch(
                                """
                                SELECT n.id::text AS node_id, n.text_original
                                FROM document_nodes n
                                JOIN document_versions v ON v.id = n.document_version_id
                                JOIN documents d ON d.id = n.document_id
                                WHERE n.parent_id = $1 AND v.id = $2
                                  AND n.review_status = 'approved' AND v.review_status = 'approved'
                                  AND v.retired_at IS NULL AND d.suspended_at IS NULL
                                  AND d.deleted_at IS NULL AND node_source_text_valid(n.id)
                                  AND EXISTS (SELECT 1 FROM source_provenance pr
                                      WHERE pr.document_version_id = v.id
                                        AND pr.verified_at IS NOT NULL)
                                ORDER BY n.path, n.id
                                """, next(iter(parents)),
                                rows[next(iter(main))]["document_version_id"],
                            )
                        exact = _outside_quoted_blocks(main, siblings)
                appendix_only = bool(exact) and exact.isdisjoint(main)
                ambiguous_reference = len(exact) > 1 or (appendix_only and not page_filter)
                evidence = [ref for ref in evidence if str(ref.node_id) in exact]
        plan = word_plan(terms, weights)
        items: list[dict[str, Any]] = []
        for position, ref in enumerate(evidence, start=1):
            row = rows.get(str(ref.node_id))
            if row is None:
                continue
            headings = [value for value in (row["parent1"], row["parent2"]) if value]
            found = assess(terms, plan, text=row["text_original"], headings=headings,
                           title=row["title"] or "", ranks={"exact": position})
            tier = found.tier
            match = found.match
            if str(ref.node_id) in direct_nodes:
                tier, match = ("related" if ambiguous_reference else "direct"), "article"
            elif plan.total <= 0:
                tier = "related"
            text = row["text_original"]
            start, end = found.excerpt_start, found.excerpt_end
            if not (0 <= start < end <= len(text)):
                start, end = 0, min(len(text), 520)
            first_span_len = row.get("first_span_len") if hasattr(row, "get") else None
            span_pages = _span_page_list(
                row.get("span_pages") if hasattr(row, "get") else None
            )
            in_excerpt_hl = [s for s, e in found.highlights if start <= s and e <= end]
            focus_offset = in_excerpt_hl[0] if in_excerpt_hl else (start if start > 0 else None)
            focus_page = resolve_focus_page(
                row["page_number"], row["page_end"], len(text), first_span_len, focus_offset,
                span_pages,
            )
            items.append({
                "rank": position, "node_id": str(ref.node_id),
                "document_id": str(ref.document_id),
                "document_version_id": str(ref.document_version_id),
                "document_number": row["document_number"], "title": row["title"],
                "doc_type": row["doc_type"], "issuing_body": row["issuing_body"],
                "publication_date": row["publication_date"],
                "source_format": row["source_format"],
                "original_filename": row["original_filename"],
                "extraction_method": row.get("extraction_method"),
                "label": row["label"], "heading": heading_of(row),
                "classification_level": row.get("classification_level") or "THUONG",
                "classification_rank": int(row.get("classification_rank") or 0),
                "node_type": row["node_type"], "path": row["path"],
                "page": focus_page, "page_start": row["page_number"],
                "page_end": row["page_end"], "first_span_len": first_span_len,
                "span_pages": span_pages,
                "quote_exact": text, "source_hash": row["source_hash"],
                "viewer_url": ref.viewer_url,
                "original_url": (f"/api/v1/citations/{ref.evidence_id}/original"
                                 f"?as_of_date={ref.as_of_date.isoformat()}"),
                "effectivity": ref.effectivity,
                "tier": tier, "match": match, "matched_terms": found.matched,
                "listing": found.listing, "relevance": found.score,
                "excerpt": {
                    "start": start, "end": end, "text": text[start:end],
                    "truncated_before": start > 0, "truncated_after": end < len(text),
                    "highlights": [{"start": s - start, "end": e - start}
                                   for s, e in found.highlights if start <= s and e <= end],
                },
            })
        composition = compose(
            question=question, phrases=terms.phrases, items=items, rules=await self.rules(),
            as_of=as_of, verified_relations=await self.relations(
                principal_id, {item["document_id"] for item in items}, as_of),
            max_documents=self.max_documents, max_clauses=self.max_clauses,
        )
        if ambiguous_reference and composition.answer and composition.evidence:
            pages = sorted({item["page"] for item in items if item["page"]})
            location = " tại trang " + ", ".join(map(str, pages)) if pages else ""
            detail = ("Chỉ tìm thấy mục mang số này trong phụ lục. "
                      "Chưa có căn cứ để trích điều khoản trong phần chính của văn bản."
                      if appendix_only else "Có nhiều mục trùng số điều, khoản.")
            composition.answer.summary = (
                f"{detail} Tìm thấy {len(items)} mục{location}. "
                "Vui lòng bổ sung số trang hoặc nội dung cần tra cứu để phân biệt."
            )
        elif appendix_only and page_filter and composition.answer and composition.evidence:
            ref = composition.evidence[0]
            excerpt = " ".join(ref.quote_exact.split())
            composition.answer.summary = (
                f"Trong phụ lục, trang {ref.page}, {ref.label} ghi “"
                + excerpt[:240].rstrip()
                + ("…" if len(excerpt) > 240 else "")
                + "”."
            )
        if len(rows) < before:
            self._warn_incomplete(composition)
        return ChatRetrievalResult(composition, None, terms.phrases)

    async def rules(self) -> list[Rule]:
        """Content-group phrase rules (G4), read from the database and cached briefly."""

        now = time.monotonic()
        if self._rules is not None and now - self._rules[0] < _RULES_TTL_SECONDS:
            return self._rules[1]
        try:
            async with self._pool.acquire() as connection:
                rows = await connection.fetch(
                    """SELECT t.code, t.name, t.sort_order, r.phrase_folded, r.scope
                       FROM labeling_rules r JOIN content_taxonomy t ON t.id = r.taxonomy_id
                       WHERE r.active AND t.active ORDER BY t.sort_order, r.id""")
        except Exception:  # grouping is optional; never fail an answer for it
            return []
        rules = [Rule(row["name"], int(row["sort_order"]), row["phrase_folded"], row["scope"],
                      row["code"]) for row in rows]
        self._rules = (now, rules)
        return rules

    async def relations(
        self, principal_id: UUID, document_ids: set[str], as_of: date,
    ) -> dict[str, list[DocumentRelation]]:
        """Approved (reviewed) document-level relations only; proposals are not shown."""

        if not document_ids:
            return {}
        try:
            async with self._pool.acquire() as connection, connection.transaction():
                await set_user_security_context(connection, principal_id)
                rows = await connection.fetch(
                    "WITH allowed AS (" + ALLOWED_DOCUMENTS_SQL + """)
                       SELECT a.source_document_id::text AS source, a.target_document_id::text
                              AS target, a.action, a.target_number, a.target_path,
                              sd.document_number AS source_number,
                              td.document_number AS target_doc_number
                       FROM node_amendments a
                       JOIN authorized_nodes n ON n.id = a.source_node_id
                       JOIN documents sd ON sd.id = a.source_document_id
                       JOIN allowed td_allowed ON td_allowed.document_id = a.target_document_id
                       JOIN documents td ON td.id = td_allowed.document_id
                       WHERE a.review_status = 'approved' AND a.superseded_by IS NULL
                         AND a.valid_from <= $2 AND (a.valid_to IS NULL OR $2 < a.valid_to)
                         AND (a.action NOT IN ('replace', 'suspend', 'repeal')
                              OR (a.condition_text IS NULL AND a.target_path IS NULL))
                         AND (a.scope = 'document'
                              OR a.action IN ('modify', 'repeal_partial'))
                         AND (a.source_document_id = ANY($1::uuid[])
                              OR a.target_document_id = ANY($1::uuid[]))
                       LIMIT 200""",
                    [UUID(item) for item in document_ids], as_of,
                )
        except Exception:
            return {}
        found: dict[str, list[DocumentRelation]] = {}
        for row in rows:
            action_key = (
                "repeal_partial"
                if row["action"] == "repeal" and row.get("target_path")
                else row["action"]
            )
            label = _ACTION_LABELS.get(action_key, action_key)
            if row["source"] in document_ids:
                number = row["target_doc_number"] or row["target_number"]
                found.setdefault(row["source"], []).append(DocumentRelation(
                    kind=action_key, label=f"{label} {number or 'văn bản khác'}",
                    target_number=number, verified=True, source="Đã xác minh"))
            if row["target"] in document_ids and row["source_number"]:
                found.setdefault(row["target"], []).append(DocumentRelation(
                    kind=f"{action_key}_by",
                    label=f"Bị {label.lower()} bởi {row['source_number']}",
                    target_number=row["source_number"], verified=True, source="Đã xác minh"))
        for key, values in found.items():
            unique: dict[str, DocumentRelation] = {}
            for value in values:
                unique.setdefault(value.label, value)
            found[key] = list(unique.values())[:6]
        return found
