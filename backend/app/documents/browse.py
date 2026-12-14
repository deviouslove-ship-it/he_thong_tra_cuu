"""ACL-first document browser & related-document discovery for conflict review and comparison."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

from ..auth_acl.policy import Permission, Principal
from ..conflicts.detector import _domain_content_words
from ..effectivity.store import DOC_EFFECTIVE_STATUS_LATERAL, DOC_NOT_EXPIRED_SQL
from ..storage.authorized_search import ALLOWED_DOCUMENTS_SQL
from ..storage.embeddings import EmbeddingIndexError, active_index, vector_type
from ..storage.search_paging import number_key_sql, vi_lower_sql
from ..storage.security_context import set_user_security_context
from ..vietnamese_nlp.unicode_norm import canonical_document_number, fold_text

_VI_FOLD_FROM = (
    "àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩ"
    "òóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
)
_VI_FOLD_TO = (
    "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiii"
    "ooooooooooooooooouuuuuuuuuuuyyyyyd"
)


class BrowseError(Exception):
    """Domain error for document browse / related lookup."""

    def __init__(self, code: str, status_code: int) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code


def _vi_fold_sql(expression: str) -> str:
    return f"translate({vi_lower_sql(expression)}, '{_VI_FOLD_FROM}', '{_VI_FOLD_TO}')"


def _iso_date(value: Any) -> str | None:
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if value is not None else None


def _serialize_doc_row(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "document_number": row["document_number"],
        "title": row["title"] or "",
        "doc_type": row["doc_type"] or "other",
        "issuing_body": row["issuing_body"],
        "publication_date": _iso_date(row["publication_date"]),
        "effective_from": _iso_date(row["effective_from"]),
        "classification_level": row["classification_level"] or "THUONG",
        "classification_rank": int(row["classification_rank"] or 0),
        "category_ids": [str(cid) for cid in (row["category_ids"] or ())],
        "effective_status": row["effective_status"] if "effective_status" in row else "unknown",
    }


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ``documents`` has no publication_date/effective_from: both live on document_versions
# (0001_core.sql + 0011_effectivity.sql).  The list shows the newest approved, non-retired
# version.  ``valid_from`` is version selection, never the effectivity date (L05).
_LATEST_APPROVED_VERSION = """JOIN LATERAL (
              SELECT v.publication_date, v.effective_from
              FROM document_versions v
              WHERE v.document_id = d.id
                AND v.review_status = 'approved' AND v.retired_at IS NULL
              ORDER BY v.version_number DESC LIMIT 1
            ) dv ON TRUE"""


async def browse_authorized_documents(
    pool: Any,
    principal: Principal,
    *,
    q: str | None = None,
    category_ids: Sequence[UUID] = (),
    doc_types: Sequence[str] = (),
    limit: int = 20,
    offset: int = 0,
    include_expired: bool = False,
    as_of_date: date | None = None,
    publication_date_from: date | None = None,
    publication_date_to: date | None = None,
) -> dict[str, Any]:
    """List authorized approved documents with instant metadata/content search and paging."""

    if not principal.has(Permission.QUERY):
        raise BrowseError("QUERY_REQUIRED", 403)

    safe_limit = max(1, min(limit, 100))
    safe_offset = max(0, offset)
    as_of = as_of_date or date.today()
    cat_param = list(category_ids) if category_ids else None
    cleaned_types = sorted({t.strip() for t in doc_types if t and t.strip()})
    type_param = cleaned_types if cleaned_types else None

    raw_q = (q or "").strip()
    folded_q = fold_text(raw_q).strip() if raw_q else ""
    like_raw = f"%{_escape_like(raw_q.lower())}%" if raw_q else None
    like_folded = f"%{_escape_like(folded_q)}%" if folded_q else None
    canon_num = canonical_document_number(raw_q) if raw_q else ""
    canon_like = f"%{_escape_like(canon_num)}%" if canon_num else None

    meta_concat = "concat_ws(' ', d.document_number, d.title, d.issuing_body)"
    meta_lower = vi_lower_sql(meta_concat)
    meta_folded = _vi_fold_sql(meta_concat)
    num_key = number_key_sql("d.document_number")
    expired_filter_meta = (
        ""
        if include_expired
        else f" AND {DOC_NOT_EXPIRED_SQL.format(doc_id='d.id', as_of='$6')}"
    )
    expired_filter_fts = (
        ""
        if include_expired
        else f" AND {DOC_NOT_EXPIRED_SQL.format(doc_id='d.id', as_of='$4')}"
    )
    eff_join_meta = DOC_EFFECTIVE_STATUS_LATERAL.format(doc_id="d.id", as_of="$6")
    eff_join_fts = DOC_EFFECTIVE_STATUS_LATERAL.format(doc_id="d.id", as_of="$4")

    where_sql = f"""
        WHERE ($1::uuid[] IS NULL OR EXISTS (
                SELECT 1 FROM document_categories dc
                WHERE dc.document_id = d.id AND dc.category_id = ANY($1::uuid[])
              ))
          AND ($2::text[] IS NULL OR d.doc_type = ANY($2::text[]))
          AND (
                $3::text IS NULL
                OR {meta_lower} LIKE $3 ESCAPE '\\'
                OR {meta_folded} LIKE $4 ESCAPE '\\'
                OR ($5::text IS NOT NULL AND {num_key} LIKE $5 ESCAPE '\\')
              )
          AND ($6::date IS NOT NULL)
          AND ($7::date IS NULL OR dv.publication_date >= $7::date)
          AND ($8::date IS NULL OR dv.publication_date <= $8::date)
          {expired_filter_meta}
    """

    async with pool.acquire() as conn, conn.transaction():
        await set_user_security_context(
            conn, principal.id, clearance_rank=principal.clearance_rank
        )
        total = int(
            await conn.fetchval(
                f"""SELECT count(*)
                    FROM documents d
                    JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                    {_LATEST_APPROVED_VERSION}
                    {where_sql}""",
                cat_param,
                type_param,
                like_raw,
                like_folded,
                canon_like,
                as_of,
                publication_date_from,
                publication_date_to,
            )
            or 0
        )

        # If metadata search returned 0 rows for a keyword query, fall back to approved node FTS.
        if total == 0 and folded_q:
            fts_where = f"""
                WHERE ($1::uuid[] IS NULL OR EXISTS (
                        SELECT 1 FROM document_categories dc
                        WHERE dc.document_id = d.id AND dc.category_id = ANY($1::uuid[])
                      ))
                  AND ($2::text[] IS NULL OR d.doc_type = ANY($2::text[]))
                  AND ($4::date IS NOT NULL)
                  AND ($5::date IS NULL OR dv.publication_date >= $5::date)
                  AND ($6::date IS NULL OR dv.publication_date <= $6::date)
                  {expired_filter_fts}
                  AND EXISTS (
                        SELECT 1
                        FROM document_nodes n
                        JOIN document_versions dv_n ON dv_n.id = n.document_version_id
                        WHERE n.document_id = d.id
                          AND dv_n.review_status = 'approved'
                          AND dv_n.retired_at IS NULL
                          AND n.review_status = 'approved'
                          AND to_tsvector('simple'::regconfig, n.text_folded)
                              @@ plainto_tsquery('simple'::regconfig, $3::text)
                      )
            """
            total = int(
                await conn.fetchval(
                    f"""SELECT count(*)
                        FROM documents d
                        JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                        {_LATEST_APPROVED_VERSION}
                        {fts_where}""",
                    cat_param,
                    type_param,
                    folded_q,
                    as_of,
                    publication_date_from,
                    publication_date_to,
                )
                or 0
            )
            rows = await conn.fetch(
                f"""SELECT d.id, d.document_number, d.title, d.doc_type, d.issuing_body,
                           dv.publication_date, dv.effective_from,
                           d.classification_level, d.classification_rank,
                           COALESCE(doc_eff.effective_status, 'unknown') AS effective_status,
                           ARRAY(
                             SELECT dc.category_id::text
                             FROM document_categories dc
                             WHERE dc.document_id = d.id
                             ORDER BY dc.category_id
                           ) AS category_ids
                    FROM documents d
                    JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                    {_LATEST_APPROVED_VERSION}
                    {eff_join_fts}
                    {fts_where}
                    ORDER BY dv.publication_date DESC NULLS LAST,
                             d.created_at DESC, d.id ASC
                    LIMIT $7 OFFSET $8""",
                cat_param,
                type_param,
                folded_q,
                as_of,
                publication_date_from,
                publication_date_to,
                safe_limit,
                safe_offset,
            )
            return {"total": total, "items": [_serialize_doc_row(row) for row in rows]}

        rows = await conn.fetch(
            f"""SELECT d.id, d.document_number, d.title, d.doc_type, d.issuing_body,
                       dv.publication_date, dv.effective_from,
                       d.classification_level, d.classification_rank,
                       COALESCE(doc_eff.effective_status, 'unknown') AS effective_status,
                       ARRAY(
                         SELECT dc.category_id::text
                         FROM document_categories dc
                         WHERE dc.document_id = d.id
                         ORDER BY dc.category_id
                       ) AS category_ids
                FROM documents d
                JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                {_LATEST_APPROVED_VERSION}
                {eff_join_meta}
                {where_sql}
                ORDER BY
                    CASE WHEN $5::text IS NOT NULL AND {num_key} LIKE $5 ESCAPE '\\'
                         THEN 0 ELSE 1 END,
                    dv.publication_date DESC NULLS LAST,
                    d.created_at DESC,
                    d.id ASC
                LIMIT $9 OFFSET $10""",
            cat_param,
            type_param,
            like_raw,
            like_folded,
            canon_like,
            as_of,
            publication_date_from,
            publication_date_to,
            safe_limit,
            safe_offset,
        )
        return {"total": total, "items": [_serialize_doc_row(row) for row in rows]}


def _parse_vector_text(raw: Any) -> list[float] | None:
    if isinstance(raw, list | tuple):
        return [float(x) for x in raw]
    if isinstance(raw, str):
        cleaned = raw.strip().lstrip("[").rstrip("]")
        if not cleaned:
            return None
        try:
            return [float(part) for part in cleaned.split(",")]
        except ValueError:
            return None
    return None


def _average_vectors(vectors: Sequence[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    dim = len(vectors[0])
    if dim == 0:
        return None
    sums = [0.0] * dim
    count = 0
    for vec in vectors:
        if len(vec) != dim:
            continue
        for idx, val in enumerate(vec):
            sums[idx] += val
        count += 1
    if count == 0:
        return None
    return [s / count for s in sums]


def _score_title_similarity(words_a: set[str], words_b: set[str]) -> float:
    if not words_a or not words_b:
        return 0.0
    inter = len(words_a & words_b)
    if inter == 0:
        return 0.0
    union = len(words_a | words_b)
    return inter / union


async def list_related_documents(
    pool: Any,
    principal: Principal,
    document_id: UUID,
    *,
    limit: int = 12,
    include_expired: bool = False,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """Recommend authorized documents related to ``document_id`` via refs, vectors, or topic."""

    if not principal.has(Permission.QUERY):
        raise BrowseError("QUERY_REQUIRED", 403)
    safe_limit = max(1, min(limit, 25))
    as_of = as_of_date or date.today()
    expired_filter = (
        ""
        if include_expired
        else f" AND {DOC_NOT_EXPIRED_SQL.format(doc_id='d.id', as_of='$2')}"
    )
    eff_join = DOC_EFFECTIVE_STATUS_LATERAL.format(doc_id="d.id", as_of="$2")

    async with pool.acquire() as conn, conn.transaction():
        await set_user_security_context(conn, principal.id)
        source_row = await conn.fetchrow(
            f"""SELECT d.id, d.document_number, d.title, d.doc_type, d.issuing_body,
                       ARRAY(
                         SELECT dc.category_id::text
                         FROM document_categories dc
                         WHERE dc.document_id = d.id
                       ) AS category_ids
                FROM documents d
                JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                WHERE d.id = $1""",
            document_id,
        )
        if source_row is None:
            raise BrowseError("DOCUMENT_NOT_FOUND", 404)

        linked_rows = await conn.fetch(
            f"""SELECT DISTINCT linked_id
                FROM (
                    SELECT r.target_document_id AS linked_id
                    FROM node_references r
                    JOIN document_nodes n ON n.id = r.source_node_id
                    WHERE n.document_id = $1 AND r.target_document_id IS NOT NULL
                    UNION
                    SELECT n.document_id AS linked_id
                    FROM node_references r
                    JOIN document_nodes n ON n.id = r.source_node_id
                    WHERE r.target_document_id = $1
                    UNION
                    SELECT COALESCE(a.target_document_id, tn.document_id) AS linked_id
                    FROM node_amendments a
                    JOIN document_nodes sn ON sn.id = a.source_node_id
                    LEFT JOIN document_nodes tn ON tn.id = a.target_node_id
                    WHERE COALESCE(a.source_document_id, sn.document_id) = $1
                      AND a.review_status = 'approved'
                    UNION
                    SELECT COALESCE(a.source_document_id, sn.document_id) AS linked_id
                    FROM node_amendments a
                    JOIN document_nodes sn ON sn.id = a.source_node_id
                    LEFT JOIN document_nodes tn ON tn.id = a.target_node_id
                    WHERE COALESCE(a.target_document_id, tn.document_id) = $1
                      AND a.review_status = 'approved'
                ) links
                JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = links.linked_id
                WHERE links.linked_id IS NOT NULL AND links.linked_id <> $1""",
            document_id,
        )
        linked_ids: set[UUID] = {row["linked_id"] for row in linked_rows}

        vector_scores: dict[UUID, float] = {}
        index = await active_index(conn)
        if index is not None:
            dimensions = int(index["dimensions"])
            try:
                cast = f"{vector_type(dimensions)}({dimensions})"
            except EmbeddingIndexError:
                cast = None
            if cast is not None:
                index_id = UUID(str(index["id"]))
                src_emb_rows = await conn.fetch(
                    """SELECT e.embedding::text AS emb_text
                       FROM node_embeddings e
                       JOIN document_nodes n ON n.id = e.document_node_id
                       JOIN document_versions dv ON dv.id = n.document_version_id
                       WHERE e.embedding_index_id = $1
                         AND n.document_id = $2
                         AND dv.review_status = 'approved'
                         AND dv.retired_at IS NULL
                       ORDER BY n.page_start NULLS LAST, n.id
                       LIMIT 20""",
                    index_id,
                    document_id,
                )
                parsed_vecs = [
                    vec
                    for row in src_emb_rows
                    if (vec := _parse_vector_text(row["emb_text"])) is not None
                ]
                centroid = _average_vectors(parsed_vecs)
                if centroid is not None:
                    centroid_literal = "[" + ",".join(f"{v:.6f}" for v in centroid) + "]"
                    vec_rows = await conn.fetch(
                        f"""SELECT n.document_id,
                                   MAX(1 - (e.embedding::{cast} <=> $3::{cast})) AS sim
                            FROM node_embeddings e
                            JOIN document_nodes n ON n.id = e.document_node_id
                            JOIN document_versions dv ON dv.id = n.document_version_id
                            JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed
                              ON allowed.document_id = n.document_id
                            WHERE e.embedding_index_id = $1
                              AND n.document_id <> $2
                              AND dv.review_status = 'approved'
                              AND dv.retired_at IS NULL
                            GROUP BY n.document_id
                            ORDER BY sim DESC
                            LIMIT $4""",
                        index_id,
                        document_id,
                        centroid_literal,
                        safe_limit * 2,
                    )
                    for row in vec_rows:
                        sim_val = float(row["sim"] or 0.0)
                        if sim_val >= 0.45:
                            vector_scores[row["document_id"]] = round(sim_val, 4)

        candidate_rows = await conn.fetch(
            f"""SELECT d.id, d.document_number, d.title, d.doc_type, d.issuing_body,
                       dv.publication_date, dv.effective_from,
                       d.classification_level, d.classification_rank,
                       COALESCE(doc_eff.effective_status, 'unknown') AS effective_status,
                       ARRAY(
                         SELECT dc.category_id::text
                         FROM document_categories dc
                         WHERE dc.document_id = d.id
                         ORDER BY dc.category_id
                       ) AS category_ids
                FROM documents d
                JOIN ({ALLOWED_DOCUMENTS_SQL}) allowed ON allowed.document_id = d.id
                {_LATEST_APPROVED_VERSION}
                {eff_join}
                WHERE d.id <> $1
                  AND ($2::date IS NOT NULL)
                  {expired_filter}
                ORDER BY dv.publication_date DESC NULLS LAST, d.created_at DESC
                LIMIT 400""",
            document_id,
            as_of,
        )

    source_words = set(_domain_content_words(source_row["title"] or ""))
    source_cats = set(source_row["category_ids"] or ())
    source_type = source_row["doc_type"]

    scored: list[tuple[float, dict[str, Any]]] = []
    for row in candidate_rows:
        doc_id = row["id"]
        is_linked = doc_id in linked_ids
        vec_sim = vector_scores.get(doc_id)
        title_sim = _score_title_similarity(
            source_words, set(_domain_content_words(row["title"] or ""))
        )
        shared_cat = bool(source_cats and source_cats.intersection(row["category_ids"] or ()))
        same_type = bool(source_type and row["doc_type"] == source_type)

        score = 0.0
        reasons: list[str] = []
        if is_linked:
            score += 0.55
            reasons.append("Có dẫn chiếu/sửa đổi liên quan")
        if vec_sim is not None:
            score += 0.45 * vec_sim
            if vec_sim >= 0.65:
                reasons.append("Nội dung gần nghĩa")
        if title_sim >= 0.12:
            score += 0.40 * title_sim
            reasons.append("Cùng chủ đề quy định")
        if shared_cat:
            score += 0.08
            if not reasons:
                reasons.append("Cùng danh mục quản lý")
        elif same_type and not reasons:
            score += 0.04
            reasons.append("Cùng loại văn bản")

        if score <= 0.0:
            continue
        item = _serialize_doc_row(row)
        item["similarity_score"] = round(min(1.0, vec_sim if vec_sim is not None else score), 4)
        item["relation_reason"] = "; ".join(reasons) if reasons else "Văn bản liên quan"
        scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return {
        "source_document_id": str(document_id),
        "items": [item for _, item in scored[:safe_limit]],
    }
