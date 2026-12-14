"""Deterministic cross-document candidate pairing & conflict signal detector (Phase 2, D3).

Pure-Python candidate pairing, normative signal comparison, and deterministic
classification for ``contradiction``, ``overlap``, ``exception_refinement``, and
``superseded_already`` findings.  Also provides an optional async pgvector helper
``fetch_pgvector_candidate_similarities`` for Channel 2 when PostgreSQL embeddings exist;
when embeddings are unavailable it smoothly falls back to Channel 1 + lexical bigrams.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from uuid import UUID

from app.analysis.signals import (
    DeadlineSpan,
    LogicalNode,
    NodeRecord,
    NormativeSignals,
    QuantitySpan,
    extract_normative_signals,
    normalize_structural_key,
    stitch_logical_nodes,
)
from app.conflicts.precedence import (
    AMENDMENT_PRECEDENCE_ACTIONS,
    INACTIVE_STATUSES,
    _normalize_status,
    normalize_issuing_authority,
)
from app.schemas import AmendmentStatus
from app.storage.embeddings import EmbeddingIndexError, active_index, vector_type
from app.synthesis.checks import _DOC_NUMBER, _bigrams, _content, _fold_words
from app.vietnamese_nlp.unicode_norm import (
    canonical_document_number,
    fold_text,
    normalize_text,
)

FindingType = Literal[
    "contradiction",
    "overlap",
    "exception_refinement",
    "superseded_already",
]
Severity = Literal["high", "medium", "low"]

MIN_STRUCTURAL_HEADING_CHARS = 40
STRUCTURAL_HEADING_TYPES: frozenset[str] = frozenset(
    {"part", "chapter", "section", "heading"}
)
EXCLUDED_INACTIVE_STATUSES: frozenset[str] = frozenset(
    {
        AmendmentStatus.REPEALED.value,
        AmendmentStatus.REPLACED.value,
        AmendmentStatus.NOT_YET_EFFECTIVE.value,
    }
)

TAXONOMY_SUBJECT_OVERLAP_THRESHOLD = 0.22
SEMANTIC_SIMILARITY_THRESHOLD = 0.58
OVERLAP_SIMILARITY_THRESHOLD = 0.88
OVERLAP_SUBJECT_THRESHOLD = 0.62
OVERLAP_BIGRAM_THRESHOLD = 0.40
LEXICAL_FALLBACK_SUBJECT_THRESHOLD = 0.30
LEXICAL_FALLBACK_BIGRAM_THRESHOLD = 0.18

DIVERGENCE_SUBJECT_OVERLAP_THRESHOLD = 0.28
AUTHORITY_SUBJECT_OVERLAP_THRESHOLD = 0.25
# L17 Stage 1: four generic channels and the IDF/TF-IDF signal they share.
HYBRID_SIMILARITY_THRESHOLD = 0.45
HYBRID_SUBJECT_THRESHOLD = 0.18
TFIDF_COSINE_THRESHOLD = 0.30
NORMATIVE_SUBJECT_THRESHOLD = 0.18

DEFAULT_MAX_PAIRS = 120
DEFAULT_MAX_PAIRS_PER_NODE = 3

_LEGAL_GENERIC_STOPWORDS: frozenset[str] = frozenset(
    {
        "nghi",
        "dinh",
        "thong",
        "tu",
        "luat",
        "quyet",
        "chi",
        "thi",
        "phap",
        "lenh",
        "chinh",
        "phu",
        "bo",
        "truong",
        "quy",
        "hieu",
        "luc",
        "hanh",
        "ngay",
        "thang",
        "nam",
        "so",
        "dieu",
        "khoan",
        "diem",
        "chuong",
        "muc",
        "ban",
        "van",
        "nay",
        "viet",
        "cong",
        "hoa",
        "xa",
        "hoi",
        "chu",
        "nghia",
        "doc",
        "lap",
        "do",
        "phuc",
        "can",
        "cu",
        "sua",
        "doi",
        "sung",
        "bai",
        "thay",
        "the",
        "ap",
        "dung",
        "huong",
        "dan",
        "hop",
        "khac",
        "lien",
        "quan",
        "phoi",
        "trach",
        "nhiem",
        "thuc",
        "hien",
        "chuc",
        "nhan",
        "nha",
        "nuoc",
        "nd",
        "cp",
        "tt",
        "qd",
        "ttg",
        "vbhn",
        "qh",
        "ubtvqh",
    }
)

_BOILERPLATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*can cu\b"),
    re.compile(r"^\s*theo de nghi cua\b"),
    re.compile(r"^\s*xac thuc van ban hop nhat\b"),
    re.compile(r"^\s*noi nhan\s*:"),
    re.compile(
        r"\bcong hoa xa hoi chu nghia viet nam\b"
        r".{0,40}\bdoc lap\b.{0,20}\btu do\b.{0,20}\bhanh phuc\b",
        re.DOTALL,
    ),
    re.compile(r"\bvan ban hop nhat\b.*\bduoc hop nhat\b", re.DOTALL),
    re.compile(r"\bduoc sua doi,\s*bo sung boi\b"),
    re.compile(
        r"^\s*(?:nghi dinh|thong tu|quyet dinh|luat|phap lenh)\s+so\s+\S+"
        r".{0,400}\bco hieu luc(?:\s+thi hanh)?\s+ke tu ngay\b",
        re.DOTALL,
    ),
    re.compile(
        r"\b(?:nghi dinh|thong tu|quyet dinh|chi thi|luat|phap lenh)\s+nay\s+"
        r"co hieu luc(?:\s+thi hanh)?\s+ke tu ngay\b"
    ),
    re.compile(
        r"\b(?:chiu trach nhiem thi hanh|to chuc thuc hien)\s+"
        r"(?:nghi dinh|thong tu|quyet dinh|chi thi|luat|phap lenh)\s+nay\b"
    ),
    re.compile(r"\.{4,}|_{4,}|…{2,}"),
)

_BOILERPLATE_HEADING_RE = re.compile(
    r"^(?:dieu\s+\d+[\.:]?\s*)?(?:hieu luc thi hanh|trach nhiem thi hanh|to chuc thuc hien)\b"
)
# L12: a "Nơi nhận:" block lists the receiving agencies of the whole document.  Those
# agency names are addressees, never the subject of a normative clause, so authority
# extraction must not read them.  Matching is line based and accent-insensitive.
_RECIPIENT_HEADER_FOLDED = frozenset({"noi nhan", "noi gui", "noi nhan / noi gui"})
# Standard closing lines that end the block ("Chính phủ", "Thủ tướng Chính phủ", ...).
_RECIPIENT_FOOTER_FOLDED = re.compile(
    r"^(?:chinh\s+phu|thu\s+tuong(?:\s+chinh\s+phu)?|ban\s+chi\s+dao)$"
)
_BARE_ARTICLE_TITLE_RE = re.compile(r"^dieu\s+\d+[a-z]?[\.:]?\s*")
# L17: a short article is substantive only when it states a rule cue (number/deadline/
# obligation); otherwise it is a bare heading and must not become a candidate.
_ARTICLE_RULE_CUE_RE = re.compile(
    r"\d|\b(?:la|phai|duoc|khong|co trach nhiem|co hieu luc|trong thoi han)\b"
)

_MONEY_MULTIPLIERS: dict[str, float] = {
    "dong": 1.0,
    "trieu_dong": 1_000_000.0,
    "ty_dong": 1_000_000_000.0,
}

_COORDINATION_RE = re.compile(
    r"huong dan|phoi hop|chu tri|to chuc thuc hien|kiem tra viec",
    re.IGNORECASE,
)
_AUTHORITY_VERBS_RE = re.compile(
    r"\b(?:quyet dinh|co tham quyen cap|"
    r"cap\s+(?:phep|giay|chung\s+nhan|bang|the|moi|lai|doi|so)|"
    r"phe duyet|tham dinh|thu hoi|kiem tra|ban hanh|thanh tra)\b"
)

_FIXED_AUTHORITY_PATTERNS: tuple[tuple[re.Pattern[str], str | None], ...] = (
    (re.compile(r"\b(?:uy ban thuong vu quoc hoi|ubtvqh)\b"), "Ủy ban Thường vụ Quốc hội"),
    (re.compile(r"(?<!uy ban thuong vu )\bquoc hoi\b"), "Quốc hội"),
    (re.compile(r"\bchu tich nuoc\b"), "Chủ tịch nước"),
    (re.compile(r"\bthu tuong(?:\s+chinh phu)?\b"), "Thủ tướng Chính phủ"),
    (re.compile(r"(?<!thu tuong )\bchinh phu\b"), "Chính phủ"),
    (
        re.compile(
            r"\b(?:chu tich\s+)?(?:uy ban nhan dan|ubnd)"
            r"(?:\s+(?:cap\s+)?(?:tinh|thanh pho|huyen|quan|thi xa|xa|phuong|thi tran))?\b"
        ),
        None,
    ),
    (
        re.compile(
            r"\b(?:hoi dong nhan dan|hdnd)"
            r"(?:\s+(?:cap\s+)?(?:tinh|thanh pho|huyen|quan|thi xa|xa|phuong|thi tran))?\b"
        ),
        None,
    ),
    (re.compile(r"\bngan hang nha nuoc\b"), "Ngân hàng Nhà nước"),
)

_LOCAL_LEVEL_VI: tuple[tuple[str, str], ...] = (
    ("thanh pho", "thành phố"),
    ("thi tran", "thị trấn"),
    ("thi xa", "thị xã"),
    ("phuong", "phường"),
    ("huyen", "huyện"),
    ("tinh", "tỉnh"),
    ("quan", "quận"),
    ("xa", "xã"),
)

_AGENCY_TITLE_RE = re.compile(
    r"(?:(?:Bộ\s+trưởng\s+|Thứ\s+trưởng\s+)?Bộ|(?:Giám\s+đốc\s+)?Sở"
    r"|(?:Tổng\s+cục\s+trưởng\s+)?Tổng\s+[Cc]ục|(?:Cục\s+trưởng\s+)?Cục"
    r"|(?:Chi\s+cục\s+trưởng\s+)?Chi\s+cục)[ \t]+"
    r"[A-ZĐÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ]"
    r"[A-Za-zÀ-ỹĐđ0-9 \t\-–&]{1,75}"
)
_AGENCY_STOP_SPLIT_RE = re.compile(
    r"(?<!\w)(?:"
    r"quyết định|cấp phép|cấp|phê duyệt|thẩm định|thu hồi|kiểm tra|ban\s+hành|ban\s+bố|thanh tra|"
    r"thực hiện|quy định|hướng dẫn|có trách nhiệm|chịu trách nhiệm|chủ trì|phối hợp|báo cáo|"
    r"tổ chức|xem xét|giải quyết|tiếp nhận|quản lý|nộp|gửi|thuộc|trực\s+thuộc|"
    r"tại|theo|của|cho|đối với|là|phải|được|không|trên|trong|về|và các|hoặc|"
    r"thì|nếu|khi|sẽ|đã|đang|có|cần|chỉ|còn|nhưng|mà|bằng|bởi|từ|đến|với|như|"
    r"sau|trước|để|do|vì|nên|hay|cũng|đều|này|đó|"
    r"hồ sơ|trường hợp|thời hạn|kết quả|văn bản|đề nghị|thông báo|xác nhận|trả lời|"
    r"yêu cầu|chuyển|ký|công bố|cung cấp|đăng ký|phân cấp|ủy quyền|áp dụng|sử dụng|"
    r"bảo đảm|căn cứ|tiến hành|thành lập|rà soát|tổng hợp|thống kê|công khai|niêm yết|"
    r"duyệt|xét|giao|nhận|trả|thu|chi|đổi|mở|đóng|ngưng|tạm|dừng|hủy|chấm dứt|"
    r"gia hạn|điều chỉnh|sửa đổi|bổ sung|thay thế|bãi bỏ|giám sát|đánh giá|xử lý|"
    r"giải trình|thống nhất|kiến nghị|trình|phân công|chỉ đạo|điều hành|theo dõi|"
    r"đôn đốc|khai thác|vận hành|quản trị|bảo vệ|kiểm soát|xác minh|đối chiếu|"
    r"lưu giữ|lưu trữ|cập nhật|tích hợp|kết nối|chia sẻ|chứng thực|công chứng|"
    r"giám định|kiểm định|thử nghiệm|chứng nhận|tước|phạt|cưỡng chế|"
    r"cơ quan|đơn vị|cá nhân|người|các"
    r")(?!\w)"
)
_AGENCY_TRAILING_NOISE_RE = re.compile(
    r"(?i)(?:\s+(?:và|hoặc|của|về|tại|trong|cho|với|là|có|thì|để|do|"
    r"từ|đến|khi|nếu|theo|này|đó|(?<!ủy )(?<!Ủy )ban))+$"
)


@dataclass(frozen=True)
class DocumentNodesInput:
    """Raw ordered ``NodeRecord`` rows of one document entering conflict screening."""

    document_id: UUID
    records: Sequence[NodeRecord]
    effective_status_at_date: AmendmentStatus | str = AmendmentStatus.UNKNOWN
    document_number: str | None = None
    document_title: str | None = None


@dataclass(frozen=True)
class ScopedLogicalNode:
    """One stitched normative node eligible for cross-document conflict pairing."""

    document_id: UUID
    node: LogicalNode
    effective_status_at_date: str = AmendmentStatus.UNKNOWN.value
    document_number: str | None = None
    document_title: str | None = None


@dataclass(frozen=True)
class ApprovedNodeAmendment:
    """One approved ``node_amendments`` relation between nodes or document paths."""

    source_document_id: UUID
    target_document_id: UUID | None
    source_node_id: UUID
    target_node_id: UUID | None = None
    target_path: str | None = None
    action: str = "modify"
    amendment_id: UUID | None = None
    valid_from: date | None = None
    approved: bool = True


@dataclass(frozen=True)
class ApprovedNodeReference:
    """One verified/resolved ``node_references`` relation linking clauses or documents."""

    source_node_id: UUID
    target_node_id: UUID | None = None
    target_document_id: UUID | None = None
    target_expression: str = ""
    verified: bool = True


@dataclass(frozen=True)
class CandidatePair:
    """One cross-document candidate node pair in canonical ``node_a < node_b`` order."""

    node_a: ScopedLogicalNode
    node_b: ScopedLogicalNode
    shared_labels: tuple[str, ...]
    subject_overlap: float
    lexical_bigram: float
    similarity_score: float | None
    channels: tuple[str, ...]
    priority_score: float


@dataclass(frozen=True)
class ConflictCandidateFinding:
    """Deterministic conflict/overlap/refinement finding ready for worker persistence."""

    document_a_id: UUID
    document_b_id: UUID
    node_a_id: UUID
    node_b_id: UUID
    finding_type: FindingType
    severity: Severity
    similarity_score: float | None
    shared_labels: tuple[str, ...]
    signals_json: dict[str, Any]
    explanation: str


def _domain_content_words(text: str) -> list[str]:
    """Filter both Vietnamese function words and generic legislative boilerplate terms."""

    words = _content(_fold_words(text))
    filtered = [w for w in words if w not in _LEGAL_GENERIC_STOPWORDS]
    return filtered if filtered else words


def is_boilerplate_normative_node(node: LogicalNode) -> bool:
    """Return True for non-substantive legal preambles, VBHN headers, or closing clauses."""

    stripped = _strip_recipient_block(node.text_original).strip()
    folded = re.sub(r"\s+", " ", fold_text(stripped)).strip()
    if not folded:
        return True
    if (
        node.node_type.strip().lower() == "article"
        and "\n" not in stripped
        and _BARE_ARTICLE_TITLE_RE.match(folded)
    ):
        # L17 precision: only a bare title ("Điều 5. Thẩm quyền") is boilerplate;
        # a short article that already states a rule/deadline must stay scannable.
        remainder = _BARE_ARTICLE_TITLE_RE.sub("", folded, count=1).strip()
        if len(remainder) < 12 or not _ARTICLE_RULE_CUE_RE.search(remainder):
            return True
    if _BOILERPLATE_HEADING_RE.search(folded) and len(folded) < 420:
        return True
    if (
        re.match(
            r"^(?:mau\s+so\s+[0-9a-z]+|ban\s+ke\s+khai|giay\s+de\s+nghi|don\s+de\s+nghi)\b",
            folded,
        )
        and not _ARTICLE_RULE_CUE_RE.search(folded)
    ):
        return True
    if len(re.findall(r"\.{4,}|_{4,}|…{2,}", stripped)) >= 3:
        return True
    return any(pattern.search(folded) for pattern in _BOILERPLATE_PATTERNS)


def filter_nodes_by_topic(
    scoped_nodes: Sequence[ScopedLogicalNode],
    topic_query: str | None,
) -> list[ScopedLogicalNode]:
    """Restrict candidate nodes to clauses relevant to an optional user ``topic_query``."""

    if not topic_query or not topic_query.strip():
        return list(scoped_nodes)
    topic_words = set(_domain_content_words(topic_query))
    if not topic_words:
        return list(scoped_nodes)
    folded_topic = " ".join(_fold_words(topic_query))

    strong: list[ScopedLogicalNode] = []
    weak: list[ScopedLogicalNode] = []
    min_strong = 2 if len(topic_words) >= 3 else 1
    for item in scoped_nodes:
        clause_words = set(_domain_content_words(item.node.text_original))
        hits = len(clause_words & topic_words)
        phrase_hit = bool(folded_topic and folded_topic in item.node.text_folded)
        if phrase_hit or hits >= min_strong:
            strong.append(item)
        elif hits >= 1:
            weak.append(item)
    if len(strong) >= 2:
        return strong
    return strong + weak


def filter_normative_nodes(
    documents: Sequence[DocumentNodesInput],
    *,
    include_expired: bool = False,
) -> list[ScopedLogicalNode]:
    """Stitch ``tiep:N`` segments, drop boilerplate/short headings, and filter inactive docs.

    When ``include_expired=False`` (default), documents whose ``effective_status_at_date``
    is in ``{"repealed", "replaced", "not_yet_effective"}`` are excluded (Ruling P3),
    while ``active``, ``modified``, ``suspended``, and ``unknown`` are retained.
    """

    scoped: list[ScopedLogicalNode] = []
    for doc in documents:
        status = _normalize_status(doc.effective_status_at_date)
        if not include_expired and status in EXCLUDED_INACTIVE_STATUSES:
            continue
        for logical in stitch_logical_nodes(doc.records):
            stripped = logical.text_original.strip()
            if not stripped:
                continue
            if (
                logical.node_type.strip().lower() in STRUCTURAL_HEADING_TYPES
                and len(stripped) < MIN_STRUCTURAL_HEADING_CHARS
            ):
                continue
            if is_boilerplate_normative_node(logical):
                continue
            scoped.append(
                ScopedLogicalNode(
                    document_id=doc.document_id,
                    node=logical,
                    effective_status_at_date=status,
                    document_number=doc.document_number,
                    document_title=doc.document_title,
                )
            )
    return scoped


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norm if norm else 0.0


def _jaccard(
    left: frozenset[str] | set[tuple[str, str]],
    right: frozenset[str] | set[tuple[str, str]],
) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _idf_weighted_overlap(
    words_a: set[str],
    words_b: set[str],
    idf_map: dict[str, float],
) -> float:
    """L17: IDF-weighted subject similarity with containment and coverage.

    Containment (intersection / smaller side) keeps a short clause comparable to a
    longer one; coverage (intersection / larger side) stops one shared generic word
    from looking like a full overlap.  Domain-free: weights come from the scoped set.
    """

    union = words_a | words_b
    if not union:
        return 0.0
    intersection = words_a & words_b
    if not intersection:
        return 0.0

    def mass(words: set[str]) -> float:
        return sum(idf_map.get(word, 1.0) for word in words)

    shared = mass(intersection)
    containment = shared / max(1e-9, min(mass(words_a), mass(words_b)))
    coverage = shared / max(1e-9, mass(union))
    return min(1.0, 0.7 * containment + 0.3 * coverage)


def _tfidf_cosine(
    tf_a: Counter[str], tf_b: Counter[str], idf_map: dict[str, float]
) -> float:
    """Cosine over IDF-weighted term frequencies (L17 Stage 1)."""

    shared = set(tf_a) & set(tf_b)
    if not shared:
        return 0.0

    def weight(word: str) -> float:
        return idf_map.get(word, 1.0)

    dot = sum(tf_a[word] * tf_b[word] * weight(word) ** 2 for word in shared)
    norm_a = math.sqrt(sum(count * count * weight(word) ** 2 for word, count in tf_a.items()))
    norm_b = math.sqrt(sum(count * count * weight(word) ** 2 for word, count in tf_b.items()))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def _signal_families(signals: NormativeSignals) -> set[tuple[str, str]]:
    """Families of normative values; two clauses in the same family are comparable."""

    families: set[tuple[str, str]] = set()
    for span in signals.deadlines:
        families.add(("deadline", span.unit_normalized))
    for quantity in signals.amounts_and_percents:
        unit = quantity.unit_normalized
        if unit in _MONEY_MULTIPLIERS:
            families.add(("money", "money"))
        elif unit == "percent":
            families.add(("percent", "percent"))
        else:
            families.add(("count", unit))
    if signals.dates:
        families.add(("date", "date"))
    for polarity in signals.deontic_polarities:
        families.add(("deontic", polarity))
    if signals.exception_phrases:
        families.add(("exception", "exception"))
    return families


def _channel_family(channel: str) -> str:
    if channel in {"vector", "vector_strong"}:
        return "vector"
    if channel in {"taxonomy", "structural_taxonomy_lexical"}:
        return "taxonomy"
    if channel == "normative_signal_pair":
        return "normative"
    return "hybrid"


def _canonical_pair_key(id_a: UUID, id_b: UUID) -> tuple[UUID, UUID]:
    return (id_a, id_b) if id_a < id_b else (id_b, id_a)


async def fetch_pgvector_candidate_similarities(
    connection: Any,
    scoped_node_ids: Sequence[UUID],
    *,
    min_similarity: float = SEMANTIC_SIMILARITY_THRESHOLD,
    limit: int = 1000,
) -> dict[tuple[UUID, UUID], float]:
    """Query pgvector cosine similarities on the active ready embedding index (Ruling P7).

    Returns canonical ``(min_node_id, max_node_id) -> similarity`` pairs restricted to
    ``scoped_node_ids`` and cross-document pairs (``n1.document_id <> n2.document_id``).
    Returns ``{}`` cleanly when fewer than 2 nodes are scoped or no active index exists.
    """

    unique_ids = list(dict.fromkeys(scoped_node_ids))
    if len(unique_ids) < 2:
        return {}
    index = await active_index(connection)
    if index is None:
        return {}
    dimensions = int(index["dimensions"])
    try:
        cast = f"{vector_type(dimensions)}({dimensions})"
    except EmbeddingIndexError:
        return {}
    index_id = UUID(str(index["id"]))
    sql = (
        f"""SELECT LEAST(e1.document_node_id, e2.document_node_id) AS node_a_id,
                   GREATEST(e1.document_node_id, e2.document_node_id) AS node_b_id,
                   1 - (e1.embedding::{cast} <=> e2.embedding::{cast}) AS similarity
            FROM node_embeddings e1
            JOIN embedding_indices ei
              ON ei.id = e1.embedding_index_id
             AND ei.is_active = TRUE
             AND ei.status = 'ready'
            JOIN node_embeddings e2
              ON e2.embedding_index_id = e1.embedding_index_id
            JOIN document_nodes n1 ON n1.id = e1.document_node_id
            JOIN document_nodes n2 ON n2.id = e2.document_node_id
            WHERE e1.embedding_index_id = $1
              AND e1.document_node_id = ANY($2::uuid[])
              AND e2.document_node_id = ANY($2::uuid[])
              AND e1.document_node_id < e2.document_node_id
              AND n1.document_id <> n2.document_id
              AND 1 - (e1.embedding::{cast} <=> e2.embedding::{cast}) >= $3
            ORDER BY similarity DESC
            LIMIT $4"""
    )
    try:
        if hasattr(connection, "transaction") and hasattr(connection, "execute"):
            async with connection.transaction():
                await connection.execute("SET LOCAL statement_timeout = 8000")
                rows = await connection.fetch(
                    sql, index_id, unique_ids, min_similarity, max(1, limit)
                )
        else:
            rows = await connection.fetch(
                sql, index_id, unique_ids, min_similarity, max(1, limit)
            )
    except Exception as exc:
        if isinstance(exc, TimeoutError) or exc.__class__.__name__ == "QueryCanceledError":
            return {}
        raise
    similarities: dict[tuple[UUID, UUID], float] = {}
    for row in rows:
        key = _canonical_pair_key(row["node_a_id"], row["node_b_id"])
        similarities[key] = round(float(row["similarity"]), 4)
    return similarities


def _pair_similarity(
    left: LogicalNode,
    right: LogicalNode,
    vector_similarities: Mapping[tuple[UUID, UUID], float] | None,
) -> float | None:
    if vector_similarities is not None:
        key = _canonical_pair_key(left.primary_node_id, right.primary_node_id)
        if key in vector_similarities:
            return round(float(vector_similarities[key]), 4)
    if (
        left.embedding is not None
        and right.embedding is not None
        and len(left.embedding) == len(right.embedding)
        and len(left.embedding) > 0
    ):
        return round(_cosine(left.embedding, right.embedding), 4)
    return None


def generate_candidate_pairs(
    scoped_nodes: Sequence[ScopedLogicalNode],
    *,
    vector_similarities: Mapping[tuple[UUID, UUID], float] | None = None,
    max_pairs: int = DEFAULT_MAX_PAIRS,
    max_pairs_per_node: int = DEFAULT_MAX_PAIRS_PER_NODE,
) -> list[CandidatePair]:
    """Generate bounded, deduplicated cross-document candidate pairs (Channel 1 + Channel 2).

    Enforces ``doc_a != doc_b``, canonical ``node_a_id < node_b_id`` ordering, descending
    priority sorting, per-node degree cap ``<= max_pairs_per_node``, and total cap
    ``<= max_pairs``.  Falls back cleanly to Channel 1 + lexical bigrams when vector
    embeddings are absent.
    """

    if max_pairs <= 0 or max_pairs_per_node <= 0 or len(scoped_nodes) < 2:
        return []

    tokens_by_id: dict[UUID, set[str]] = {}
    tf_by_id: dict[UUID, Counter[str]] = {}
    bigrams_by_id: dict[UUID, set[tuple[str, str]]] = {}
    labels_by_id: dict[UUID, set[str]] = {}
    signal_families_by_id: dict[UUID, set[tuple[str, str]]] = {}
    for item in scoped_nodes:
        nid = item.node.primary_node_id
        content_words = _domain_content_words(item.node.text_original)
        if item.node.parent_heading:
            # L17: the Điều/Chương heading is part of the clause's subject.
            content_words = content_words + _domain_content_words(item.node.parent_heading)
        tokens_by_id[nid] = set(content_words)
        tf_by_id[nid] = Counter(content_words)
        bigrams_by_id[nid] = _bigrams(content_words)
        labels_by_id[nid] = set(item.node.taxonomy_codes)
        signal_families_by_id[nid] = _signal_families(
            extract_normative_signals(item.node.text_original)
        )

    # L17: IDF weights computed from the scoped set itself (no hardcoded keywords).
    document_frequency: dict[str, int] = {}
    for words in tokens_by_id.values():
        for word in words:
            document_frequency[word] = document_frequency.get(word, 0) + 1
    scope_size = max(1, len(tokens_by_id))
    idf_map = {
        word: math.log((scope_size + 1) / (count + 0.5))
        for word, count in document_frequency.items()
    }

    seen_keys: set[tuple[UUID, UUID]] = set()
    candidates: list[CandidatePair] = []

    for idx, first in enumerate(scoped_nodes):
        for second in scoped_nodes[idx + 1 :]:
            if first.document_id == second.document_id:
                continue
            if first.node.primary_node_id == second.node.primary_node_id:
                continue
            node_a, node_b = (
                (first, second)
                if first.node.primary_node_id < second.node.primary_node_id
                else (second, first)
            )
            key = (node_a.node.primary_node_id, node_b.node.primary_node_id)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            shared_labels = tuple(sorted(labels_by_id[key[0]] & labels_by_id[key[1]]))
            subject_overlap = round(
                _idf_weighted_overlap(tokens_by_id[key[0]], tokens_by_id[key[1]], idf_map),
                4,
            )
            lexical_bigram = round(_jaccard(bigrams_by_id[key[0]], bigrams_by_id[key[1]]), 4)
            tfidf_cosine = round(
                _tfidf_cosine(tf_by_id[key[0]], tf_by_id[key[1]], idf_map), 4
            )
            shared_families = signal_families_by_id[key[0]] & signal_families_by_id[key[1]]
            similarity = _pair_similarity(node_a.node, node_b.node, vector_similarities)

            # L17 Stage 1: four generic channels (legacy names are kept as aliases so
            # existing clients/tests keep working).
            channels: list[str] = []
            if similarity is not None and similarity >= SEMANTIC_SIMILARITY_THRESHOLD:
                channels.extend(("vector_strong", "vector"))
            if shared_labels and subject_overlap >= TAXONOMY_SUBJECT_OVERLAP_THRESHOLD:
                channels.extend(("structural_taxonomy_lexical", "taxonomy"))
            hybrid = (
                similarity is not None
                and similarity >= HYBRID_SIMILARITY_THRESHOLD
                and subject_overlap >= HYBRID_SUBJECT_THRESHOLD
            ) or (
                similarity is None
                and subject_overlap >= LEXICAL_FALLBACK_SUBJECT_THRESHOLD
                and lexical_bigram >= LEXICAL_FALLBACK_BIGRAM_THRESHOLD
            ) or (
                tfidf_cosine >= TFIDF_COSINE_THRESHOLD
                and subject_overlap >= HYBRID_SUBJECT_THRESHOLD
            )
            if hybrid:
                channels.append("hybrid_semantic_lexical")
            if shared_families and subject_overlap >= NORMATIVE_SUBJECT_THRESHOLD:
                channels.append("normative_signal_pair")

            if not channels:
                continue

            base_score = (
                0.35 * max(0.0, similarity or 0.0)
                + 0.25 * tfidf_cosine
                + 0.20 * subject_overlap
                + 0.10 * lexical_bigram
                + (0.05 if shared_labels else 0.0)
                + (0.05 if shared_families else 0.0)
            )
            families = {_channel_family(channel) for channel in channels}
            dual_bonus = 0.08 * max(0, len(families) - 1)
            priority_score = round(min(1.0, base_score + dual_bonus), 4)

            candidates.append(
                CandidatePair(
                    node_a=node_a,
                    node_b=node_b,
                    shared_labels=shared_labels,
                    subject_overlap=subject_overlap,
                    lexical_bigram=lexical_bigram,
                    similarity_score=similarity,
                    channels=tuple(channels),
                    priority_score=priority_score,
                )
            )

    candidates.sort(
        key=lambda c: (
            -c.priority_score,
            c.node_a.node.primary_node_id,
            c.node_b.node.primary_node_id,
        )
    )

    selected: list[CandidatePair] = []
    degree: dict[UUID, int] = {}
    for candidate in candidates:
        if len(selected) >= max_pairs:
            break
        id_a = candidate.node_a.node.primary_node_id
        id_b = candidate.node_b.node.primary_node_id
        if degree.get(id_a, 0) >= max_pairs_per_node or degree.get(id_b, 0) >= max_pairs_per_node:
            continue
        selected.append(candidate)
        degree[id_a] = degree.get(id_a, 0) + 1
        degree[id_b] = degree.get(id_b, 0) + 1
    return selected


# ------------------------------------------------------------------ Signal checks


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.;:!?])\s+|\n+")


def _span_sentence_words(text_folded: str, raw_text: str) -> frozenset[str]:
    """Words of the sentence that contains ``raw_text`` (empty when not found)."""

    if not text_folded or not raw_text:
        return frozenset()
    needle = re.sub(r"\s+", " ", fold_text(raw_text)).strip()
    index = text_folded.find(needle)
    if index < 0:
        return frozenset()
    start = max(
        text_folded.rfind(". ", 0, index),
        text_folded.rfind("\n", 0, index),
        0,
    )
    ends = [
        position
        for position in (
            text_folded.find(". ", index),
            text_folded.find("\n", index),
        )
        if position >= 0
    ]
    end = min(ends) if ends else len(text_folded)
    return frozenset(_domain_content_words(text_folded[start:end + 1]))


def _span_sentences_related(
    spans_a: Sequence[DeadlineSpan] | Sequence[QuantitySpan],
    spans_b: Sequence[DeadlineSpan] | Sequence[QuantitySpan],
    text_a: str,
    text_b: str,
) -> bool:
    """True when the compared spans sit in sentences sharing subject words.

    Without source text (unit callers) the caller keeps its previous behaviour.
    """

    if not text_a or not text_b:
        return True
    shared = False
    for span_a in spans_a:
        for span_b in spans_b:
            words_a = _span_sentence_words(text_a, span_a.raw_text)
            words_b = _span_sentence_words(text_b, span_b.raw_text)
            if not words_a or not words_b:
                continue
            shared = True
            if words_a & words_b:
                return True
    return not shared


def _deadline_pair_comparable_values(
    da: DeadlineSpan, db: DeadlineSpan
) -> tuple[float, float] | None:
    """Convert two deadlines to a common scale if convertible, else return None."""

    ua, ub = da.unit_normalized, db.unit_normalized
    if ua == ub:
        return (da.value_num, db.value_num)
    pair = {ua, ub}
    if pair == {"gio", "ngay"}:
        va = da.value_num * (24.0 if ua == "ngay" else 1.0)
        vb = db.value_num * (24.0 if ub == "ngay" else 1.0)
        return (va, vb)
    if pair == {"thang", "nam"}:
        va = da.value_num * (12.0 if ua == "nam" else 1.0)
        vb = db.value_num * (12.0 if ub == "nam" else 1.0)
        return (va, vb)
    if pair == {"ngay", "thang"}:
        va = da.value_num * (30.0 if ua == "thang" else 1.0)
        vb = db.value_num * (30.0 if ub == "thang" else 1.0)
        return (va, vb)
    return None


def _has_deadline_divergence(
    sig_a: NormativeSignals, sig_b: NormativeSignals,
    text_a: str = "", text_b: str = "",
) -> bool:
    if not sig_a.deadlines or not sig_b.deadlines:
        return False

    # Same-unit comparison via normalized sets prevents false mismatches on multi-deadline clauses.
    by_unit_a: dict[str, set[float]] = {}
    by_unit_b: dict[str, set[float]] = {}
    for item in sig_a.deadlines:
        by_unit_a.setdefault(item.unit_normalized, set()).add(round(item.value_num, 6))
    for item in sig_b.deadlines:
        by_unit_b.setdefault(item.unit_normalized, set()).add(round(item.value_num, 6))

    for unit in set(by_unit_a) & set(by_unit_b):
        values_a, values_b = by_unit_a[unit], by_unit_b[unit]
        if values_a != values_b:
            # L17 precision: one clause applying to more cases (a superset) is not
            # a contradiction; only genuinely different values are.
            if values_a < values_b or values_b < values_a:
                continue
            spans_a = [span for span in sig_a.deadlines if span.unit_normalized == unit]
            spans_b = [span for span in sig_b.deadlines if span.unit_normalized == unit]
            if _span_sentences_related(spans_a, spans_b, text_a, text_b):
                return True
            continue

    # Cross-unit convertible calendar check when units differ (e.g. 1 tháng vs 15 ngày).
    for da in sig_a.deadlines:
        for db in sig_b.deadlines:
            if da.unit_normalized == db.unit_normalized:
                continue
            converted = _deadline_pair_comparable_values(da, db)
            if converted is None:
                continue
            va, vb = converted
            if abs(va - vb) > 1e-6:
                # Guard against another span on side B already matching da equivalently.
                if not any(
                    (eq := _deadline_pair_comparable_values(da, other_b)) is not None
                    and abs(eq[0] - eq[1]) <= 1e-6
                    for other_b in sig_b.deadlines
                ):
                    if _span_sentences_related((da,), (db,), text_a, text_b):
                        return True
    return False


def _quantity_family_and_value(span: QuantitySpan) -> tuple[str, float]:
    unit = span.unit_normalized
    if unit in _MONEY_MULTIPLIERS:
        return ("money", round(span.value_num * _MONEY_MULTIPLIERS[unit], 6))
    if unit == "percent":
        return ("percent", round(span.value_num, 6))
    return (f"count:{unit}", round(span.value_num, 6))


def _has_numeric_threshold_divergence(
    sig_a: NormativeSignals, sig_b: NormativeSignals,
    text_a: str = "", text_b: str = "",
) -> bool:
    if not sig_a.amounts_and_percents or not sig_b.amounts_and_percents:
        return False
    # A pair of observations is not a pair of prescriptive thresholds.
    if text_a and text_b:
        for sig, text in ((sig_a, text_a), (sig_b, text_b)):
            normative = sig.deontic_polarities & {"prohibition", "obligation", "permission"}
            if not normative and not re.search(
                r"\b(?:phai|toi thieu|toi da|khong qua|khong duoi|khong vuot|it nhat|"
                r"han muc|dinh muc|muc (?:thu|chi|phi|phat|huong)|phat tien|"
                r"thue suat|quy dinh|bat buoc|gioi han|nguong)\b", text
            ):
                return False
    fam_a: dict[str, set[float]] = {}
    fam_b: dict[str, set[float]] = {}
    for span in sig_a.amounts_and_percents:
        family, value = _quantity_family_and_value(span)
        fam_a.setdefault(family, set()).add(value)
    for span in sig_b.amounts_and_percents:
        family, value = _quantity_family_and_value(span)
        fam_b.setdefault(family, set()).add(value)
    for family in set(fam_a) & set(fam_b):
        values_a, values_b = fam_a[family], fam_b[family]
        if values_a == values_b or values_a < values_b or values_b < values_a:
            continue
        spans_a = [
            span for span in sig_a.amounts_and_percents
            if _quantity_family_and_value(span)[0] == family
        ]
        spans_b = [
            span for span in sig_b.amounts_and_percents
            if _quantity_family_and_value(span)[0] == family
        ]
        if _span_sentences_related(spans_a, spans_b, text_a, text_b):
            return True
    return False


_DEONTIC_CUES: tuple[tuple[str, str], ...] = (
    ("nghiem cam", "prohibition"),
    ("khong duoc", "prohibition"),
    ("cam", "prohibition"),
    ("duoc phep", "permission"),
    ("co quyen", "permission"),
    ("phai", "obligation"),
    ("co trach nhiem", "obligation"),
)


def _deontic_contexts(text_folded: str) -> list[tuple[str, frozenset[str]]]:
    # Polarity cues with the behaviour words that immediately follow them.

    contexts: list[tuple[str, frozenset[str]]] = []
    for cue, polarity in _DEONTIC_CUES:
        start = text_folded.find(cue)
        while start >= 0:
            tail = text_folded[start + len(cue):start + len(cue) + 220]
            tail = _SENTENCE_BOUNDARY.split(tail, maxsplit=1)[0]
            words = frozenset(_domain_content_words(tail)[:12])
            if words:
                contexts.append((polarity, words))
            start = text_folded.find(cue, start + len(cue))
    return contexts


def _has_deontic_polarity_conflict(
    sig_a: NormativeSignals, sig_b: NormativeSignals,
    text_a: str = "", text_b: str = "",
) -> bool:
    # L17 precision: an obligation in one clause and a prohibition in another are not a
    # conflict unless both clauses talk about the same subject matter.
    if not (sig_a.subject_tokens & sig_b.subject_tokens):
        return False
    pol_a = sig_a.deontic_polarities
    pol_b = sig_b.deontic_polarities
    positive = {"permission", "obligation"}
    global_conflict = (
        ("prohibition" in pol_a and "prohibition" not in pol_b and bool(pol_b & positive))
        or ("prohibition" in pol_b and "prohibition" not in pol_a and bool(pol_a & positive))
    )
    if not global_conflict:
        return False
    if not text_a or not text_b:
        return True
    # L17 Stage 2: the forbidden/permitted behaviour itself must also overlap.
    contexts_a = _deontic_contexts(text_a)
    contexts_b = _deontic_contexts(text_b)
    if not contexts_a or not contexts_b:
        return True
    for polarity_a, words_a in contexts_a:
        for polarity_b, words_b in contexts_b:
            if (polarity_a == "prohibition") == (polarity_b == "prohibition"):
                continue
            if words_a & words_b:
                return True
    return False


def _format_local_authority_vi(matched_folded: str) -> str:
    """Format a folded UBND/HĐND authority match back into accented Vietnamese."""

    cleaned = re.sub(r"\s+", " ", matched_folded).strip()
    prefix = ""
    if cleaned.startswith("chu tich "):
        prefix = "Chủ tịch "
        cleaned = cleaned[len("chu tich ") :].strip()
    if cleaned.startswith(("uy ban nhan dan", "ubnd")):
        body = "Ủy ban nhân dân"
        rest = re.sub(r"^(?:uy ban nhan dan|ubnd)\b", "", cleaned).strip()
    else:
        body = "Hội đồng nhân dân"
        rest = re.sub(r"^(?:hoi dong nhan dan|hdnd)\b", "", cleaned).strip()
    if not rest:
        return f"{prefix}{body}"
    cap = ""
    if rest.startswith("cap "):
        cap = "cấp "
        rest = rest[len("cap ") :].strip()
    level = rest
    for folded_level, vi_level in _LOCAL_LEVEL_VI:
        if rest == folded_level:
            level = vi_level
            break
    return f"{prefix}{body} {cap}{level}".strip()


_RECIPIENT_LINE_START_RE = re.compile(
    r"^(?:\d+[a-z]?[.)]\s*)?(?:noi\s+nhan(?:\s*/\s*noi\s+gui)?|noi\s+gui)\s*"
    r"(?::$|:(?=\s*(?:$|-|•|\bnhu\s|\bcac\s|\bbo\s|\bchinh\s+phu|\bthu\s+tuong"
    r"|\bubnd\b|\bhdnd\b|\bcuc\b|\btong\s+cuc\b|\bso\s|\bluu\b)))"
)
_RECIPIENT_INLINE_RE = re.compile(
    r"(?:[.;]\s+|\s{2,})(?:Nơi\s+nhận|Nơi\s+gửi)\s*:"
    r"(?=\s*(?:-|•|Như\b|Các\b|Bộ\b|Cục\b|Tổng\s+cục\b|Ủy\b|Thủ\b|Chính\b|Văn\b|Sở\b|UBND\b|HĐND\b|Lưu\b))",
    re.IGNORECASE,
)


def _strip_recipient_block(text: str) -> str:
    """L12: drop a trailing ``Nơi nhận:`` block from a node's original text.

    Handles standalone headers ("Nơi nhận:"), numbered clause headers ("3. Nơi nhận:"),
    and inline/two-column OCR blocks ("... thi hành. Nơi nhận: - Bộ ...; - Lưu: VT.").
    """

    lines = text.splitlines()
    start = next(
        (
            index
            for index, line in enumerate(lines)
            if fold_text(line).strip().rstrip(":").strip() in _RECIPIENT_HEADER_FOLDED
            or _RECIPIENT_LINE_START_RE.match(fold_text(line).strip())
        ),
        None,
    )
    if start is None:
        inline = _RECIPIENT_INLINE_RE.search(text)
        if inline is None:
            return text
        cut_at = inline.start() + (1 if text[inline.start()] in ".;" else 0)
        return text[:cut_at].strip()
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if _RECIPIENT_FOOTER_FOLDED.match(fold_text(lines[index]).strip())
        ),
        len(lines),
    )
    return "\n".join(lines[:start] + lines[end:]).strip()


def _extract_authority_map(node: LogicalNode) -> dict[str, str]:
    """Return ``normalized_key -> accented_vietnamese_label`` for authority mentions."""

    found: dict[str, str] = {}
    # L12: a "Nơi nhận:" list names the addressees of the whole document, not the subject
    # of this clause, so it must not feed the authority comparison.
    authority_text = _strip_recipient_block(node.text_original)
    authority_text_folded = fold_text(authority_text)
    for pattern, vi_label in _FIXED_AUTHORITY_PATTERNS:
        for match in pattern.finditer(authority_text_folded):
            raw_folded = match.group(0)
            norm = normalize_issuing_authority(raw_folded)
            if norm and norm not in found:
                found[norm] = vi_label if vi_label is not None else _format_local_authority_vi(
                    raw_folded
                )

    # Unwrap soft PDF line breaks before lowercase continuation words so multi-word verbs
    # like "ban\nhành" or "quy\nđịnh" split cleanly instead of leaving trailing fragments.
    normalized_orig = re.sub(
        r"[ \t]*\n[ \t]*(?=[a-zà-ỹđ])",
        " ",
        normalize_text(authority_text),
    )
    pos = 0
    while True:
        agency_match = _AGENCY_TITLE_RE.search(normalized_orig, pos)
        if agency_match is None:
            break
        cut = _AGENCY_STOP_SPLIT_RE.split(agency_match.group(0), maxsplit=1)[0]
        pos = agency_match.start() + max(1, len(cut))
        display = re.sub(r"\s+", " ", cut).strip(" ,;:-–.")
        display = _AGENCY_TRAILING_NOISE_RE.sub("", display).strip(" ,;:-–.")
        norm = normalize_issuing_authority(display)
        if not norm or len(norm.split()) < 2 or len(norm.split()) > 9 or len(display) > 70:
            continue
        if norm not in found:
            found[norm] = display
    # Deduplicate redundant variants inside the same clause (e.g. "Bộ Quốc phòng" and
    # "Bộ trưởng Bộ Quốc phòng" or an equivalent subordinate/alias form).
    deduped: dict[str, str] = {}
    for key in sorted(found, key=lambda item: (len(item.split()), len(item), item)):
        if any(_authorities_equivalent(key, existing) for existing in deduped):
            continue
        deduped[key] = found[key]
    return deduped


_AUTHORITY_GENERIC_WORDS = frozenset({
    "co", "tham", "quyen", "trach", "nhiem", "theo", "quy", "dinh", "cua", "va", "tai",
    "trong", "de", "duoc", "phai", "bo", "nganh", "dia", "phuong", "cap",
})


_PARENT_AGENCY_QUALIFIER_PREFIXES = (
    "bo ",
    "tong cuc ",
    "uy ban ",
    "ubnd ",
    "chinh phu",
    "thu tuong",
    "hdnd ",
)

_AUTHORITY_EQUIVALENCE_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"bo ke hoach va dau tu", "bo tai chinh"}),
    frozenset({"bo giao thong van tai", "bo xay dung"}),
    frozenset({"bo tai nguyen va moi truong", "bo nong nghiep va moi truong"}),
    frozenset({"bo nong nghiep va phat trien nong thon", "bo nong nghiep va moi truong"}),
    frozenset({"bo thong tin va truyen thong", "bo khoa hoc va cong nghe"}),
    frozenset({"bo lao dong thuong binh va xa hoi", "bo noi vu"}),
    frozenset({"uy ban dan toc", "bo dan toc va ton giao"}),
    frozenset({"co quan quan ly xuat nhap canh", "cuc quan ly xuat nhap canh"}),
)


def _canonical_authority_key(auth: str) -> str:
    """Fold head-of-agency titles, local level wording, and legacy prefixes."""
    value = re.sub(r"\s+", " ", auth).strip()
    if not value:
        return ""
    value = re.sub(
        r"^(?:bo truong|thu truong)\s+(?=bo\b)", "", value
    )
    value = re.sub(r"^giam doc\s+(?=so\b)", "", value)
    value = re.sub(r"^tong cuc truong\s+(?=tong cuc\b)", "", value)
    value = re.sub(r"^cuc truong\s+(?=cuc\b)", "", value)
    value = re.sub(r"^chi cuc truong\s+(?=chi cuc\b)", "", value)
    value = re.sub(r"^chu tich\s+(?=uy ban nhan dan\b)", "", value)
    value = re.sub(r"^tong cuc\s+", "cuc ", value)
    value = re.sub(r"\s+viet nam$", "", value)
    # Normalize local government level wording ("UBND tỉnh" / "UBND thành phố" <-> "UBND cấp tỉnh").
    value = re.sub(
        r"^(uy ban nhan dan|hoi dong nhan dan)\s+"
        r"(?:tinh\s+thanh pho(?:\s+truc thuoc trung uong)?"
        r"|tinh|thanh pho(?:\s+truc thuoc trung uong)?)$",
        r"\1 cap tinh",
        value,
    )
    value = re.sub(
        r"^(uy ban nhan dan|hoi dong nhan dan)\s+(?:huyen|quan|thi xa)$",
        r"\1 cap huyen",
        value,
    )
    value = re.sub(
        r"^(uy ban nhan dan|hoi dong nhan dan)\s+(?:xa|phuong|thi tran)$",
        r"\1 cap xa",
        value,
    )
    return value.strip()


def _authorities_equivalent(auth_a: str, auth_b: str) -> bool:
    """Return True when two agency keys denote the same, merged, or parent/child unit."""

    if not auth_a or not auth_b:
        return False
    canon_a = _canonical_authority_key(auth_a)
    canon_b = _canonical_authority_key(auth_b)
    if canon_a == canon_b:
        return True
    if any(canon_a in group and canon_b in group for group in _AUTHORITY_EQUIVALENCE_GROUPS):
        return True
    short, long = (canon_a, canon_b) if len(canon_a) <= len(canon_b) else (canon_b, canon_a)
    if long.startswith(short + " "):
        suffix = long[len(short) + 1:].strip()
        if any(
            suffix == prefix.strip() or suffix.startswith(prefix)
            for prefix in _PARENT_AGENCY_QUALIFIER_PREFIXES
        ):
            return True
    if long.endswith(" " + short) and any(
        short == prefix.strip() or short.startswith(prefix)
        for prefix in _PARENT_AGENCY_QUALIFIER_PREFIXES
    ):
        return True
    return False


def _shares_equivalent_authority(keys_a: set[str], keys_b: set[str]) -> bool:
    return any(_authorities_equivalent(ka, kb) for ka in keys_a for kb in keys_b)


def _authority_action_groups(node: LogicalNode) -> list[tuple[str, frozenset[str]]]:
    """Map each authority mentioned in a sentence to the action words of that sentence."""

    authority_map = _extract_authority_map(node)
    if not authority_map:
        return []
    clean_orig = _strip_recipient_block(node.text_original)
    if not clean_orig:
        return []
    groups: list[tuple[str, frozenset[str]]] = []
    for raw_sentence in _SENTENCE_BOUNDARY.split(fold_text(clean_orig)):
        norm_sentence = normalize_issuing_authority(raw_sentence)
        present = [key for key in authority_map if key and key in norm_sentence]
        if not present:
            continue
        words = set(_domain_content_words(raw_sentence))
        for key in present:
            words -= set(key.split())
        action = frozenset(words - _AUTHORITY_GENERIC_WORDS)
        if not action:
            continue
        for key in present:
            groups.append((key, action))
    return groups


def _has_authority_divergence(
    pair: CandidatePair,
) -> tuple[bool, tuple[str, ...], tuple[str, ...]]:
    map_a = _extract_authority_map(pair.node_a.node)
    map_b = _extract_authority_map(pair.node_b.node)
    auth_a = tuple(map_a[k] for k in sorted(map_a))
    auth_b = tuple(map_b[k] for k in sorted(map_b))
    if not map_a or not map_b or set(map_a) == set(map_b):
        return (False, auth_a, auth_b)

    text_a = fold_text(_strip_recipient_block(pair.node_a.node.text_original))
    text_b = fold_text(_strip_recipient_block(pair.node_b.node.text_original))
    # L17 precision: "Bộ X hướng dẫn; UBND tỉnh tổ chức kiểm tra" is a division of
    # labour, not a conflicting assignment.
    if _COORDINATION_RE.search(text_a) or _COORDINATION_RE.search(text_b):
        return (False, auth_a, auth_b)
    # L17 Stage 2: only the same action group assigned to two different agencies is a
    # conflict; different actions or equivalent subordinate/parent forms are not.
    groups_a = _authority_action_groups(pair.node_a.node)
    groups_b = _authority_action_groups(pair.node_b.node)
    if groups_a and groups_b:
        shared_a = {
            authority_a
            for authority_a, action_a in groups_a
            if any(action_a & action_b for _, action_b in groups_b)
        }
        shared_b = {
            authority_b
            for authority_b, action_b in groups_b
            if any(action_a & action_b for _, action_a in groups_a)
        }
        if not shared_a or not shared_b:
            return (False, auth_a, auth_b)
        if _shares_equivalent_authority(shared_a, shared_b):
            return (False, auth_a, auth_b)
        return (True, auth_a, auth_b)
    if _shares_equivalent_authority(set(map_a), set(map_b)):
        return (False, auth_a, auth_b)
    has_authority_context = "tham_quyen_trach_nhiem" in pair.shared_labels or (
        bool(_AUTHORITY_VERBS_RE.search(text_a)) and bool(_AUTHORITY_VERBS_RE.search(text_b))
    )
    return (has_authority_context, auth_a, auth_b)


def _matching_amendment_actions(
    pair: CandidatePair,
    approved_amendments: Sequence[ApprovedNodeAmendment],
    *,
    as_of_date: date | None = None,
) -> tuple[str, ...]:
    ids_a = set(pair.node_a.node.member_node_ids)
    ids_b = set(pair.node_b.node.member_node_ids)
    key_a = pair.node_a.node.structural_key
    key_b = pair.node_b.node.structural_key
    doc_a = pair.node_a.document_id
    doc_b = pair.node_b.document_id

    actions: list[str] = []
    for am in approved_amendments:
        if not am.approved:
            continue
        action = am.action.strip().lower()
        if action not in AMENDMENT_PRECEDENCE_ACTIONS:
            continue
        if (
            as_of_date is not None
            and am.valid_from is not None
            and am.valid_from > as_of_date
        ):
            continue
        for src_doc, src_ids, tgt_ids, tgt_key, tgt_doc in (
            (doc_a, ids_a, ids_b, key_b, doc_b),
            (doc_b, ids_b, ids_a, key_a, doc_a),
        ):
            node_matches = am.source_node_id in src_ids
            doc_level_whole = (
                am.source_document_id == src_doc
                and am.target_document_id == tgt_doc
                and am.target_node_id is None
                and am.target_path is None
                and action in {"replace", "repeal"}
            )
            if not node_matches and not doc_level_whole:
                continue
            target_matches = doc_level_whole or (
                (am.target_node_id is not None and am.target_node_id in tgt_ids)
                or (
                    am.target_node_id is None
                    and am.target_document_id == tgt_doc
                    and (
                        am.target_path is None
                        or (
                            bool(tgt_key)
                            and normalize_structural_key(am.target_path) == tgt_key
                        )
                    )
                )
            )
            if target_matches:
                actions.append(action)
    return tuple(sorted(set(actions)))


def _has_pair_amendment_or_title_link(
    pair: CandidatePair,
    amendments: Sequence[ApprovedNodeAmendment],
    references: Sequence[ApprovedNodeReference],
) -> bool:
    """True when a draft/approved amendment or title citation links the two documents."""

    doc_a = pair.node_a.document_id
    doc_b = pair.node_b.document_id
    for am in amendments:
        action = am.action.strip().lower()
        if action not in AMENDMENT_PRECEDENCE_ACTIONS:
            continue
        if (
            (am.source_document_id == doc_a and am.target_document_id == doc_b)
            or (am.source_document_id == doc_b and am.target_document_id == doc_a)
        ):
            return True
    for ref in references:
        if ref.verified and ref.target_document_id in {doc_a, doc_b}:
            return True
    for src_title, tgt_num in (
        (pair.node_a.document_title or "", pair.node_b.document_number),
        (pair.node_b.document_title or "", pair.node_a.document_number),
    ):
        if src_title and tgt_num:
            canon_tgt = canonical_document_number(tgt_num)
            if canon_tgt and any(
                canonical_document_number(m) == canon_tgt
                for m in _DOC_NUMBER.findall(src_title)
            ):
                return True
    return False


def _has_cross_reference(
    pair: CandidatePair,
    approved_references: Sequence[ApprovedNodeReference],
) -> bool:
    ids_a = set(pair.node_a.node.member_node_ids)
    ids_b = set(pair.node_b.node.member_node_ids)
    doc_a = pair.node_a.document_id
    doc_b = pair.node_b.document_id

    for ref in approved_references:
        if not ref.verified:
            continue
        for src_ids, tgt_ids, tgt_doc in (
            (ids_a, ids_b, doc_b),
            (ids_b, ids_a, doc_a),
        ):
            if ref.source_node_id in src_ids and (
                (ref.target_node_id is not None and ref.target_node_id in tgt_ids)
                or (ref.target_node_id is None and ref.target_document_id == tgt_doc)
            ):
                return True

    if pair.node_a.document_number:
        canon_a = canonical_document_number(pair.node_a.document_number)
        cited_in_b = {
            canonical_document_number(m)
            for m in _DOC_NUMBER.findall(pair.node_b.node.text_original)
        }
        if canon_a and canon_a in cited_in_b:
            return True
    if pair.node_b.document_number:
        canon_b = canonical_document_number(pair.node_b.document_number)
        cited_in_a = {
            canonical_document_number(m)
            for m in _DOC_NUMBER.findall(pair.node_a.node.text_original)
        }
        if canon_b and canon_b in cited_in_a:
            return True
    return False


def _serialize_deadlines(spans: tuple[DeadlineSpan, ...]) -> list[dict[str, Any]]:
    return [
        {"value_num": s.value_num, "unit": s.unit_normalized, "raw_text": s.raw_text}
        for s in spans
    ]


def _serialize_quantities(spans: tuple[QuantitySpan, ...]) -> list[dict[str, Any]]:
    return [
        {"value_num": s.value_num, "unit": s.unit_normalized, "raw_text": s.raw_text}
        for s in spans
    ]


_EXPLANATION_ACTION_LABELS_VI: dict[str, str] = {
    "modify": "sửa đổi",
    "replace": "thay thế",
    "add": "bổ sung",
    "repeal": "bãi bỏ",
    "repeal_partial": "bãi bỏ một phần",
    "suspend": "tạm đình chỉ",
}


def _build_explanation(
    finding_type: FindingType,
    signals: Sequence[str],
    *,
    amendment_actions: Sequence[str] = (),
    auth_a: Sequence[str] = (),
    auth_b: Sequence[str] = (),
) -> str:
    if finding_type == "superseded_already":
        acts = (
            ", ".join(_EXPLANATION_ACTION_LABELS_VI.get(a, a) for a in amendment_actions)
            or "sửa đổi"
        )
        return (
            f"Cặp điều khoản đã có quan hệ sửa đổi/thay thế được phê duyệt ({acts}) "
            "— không phải mâu thuẫn mới."
        )
    if finding_type == "exception_refinement":
        return (
            "Hai điều khoản có điểm khác biệt nhưng tồn tại cụm ngoại lệ tường minh hoặc "
            "dẫn chiếu liên văn bản — gợi ý đây là quy định ngoại lệ/chi tiết hóa."
        )
    if finding_type == "overlap":
        return (
            "Hai văn bản cùng hiệu lực có nội dung tương đồng cao nhưng chưa có liên kết "
            "sửa đổi hoặc dẫn chiếu — cần rà soát nguy cơ trùng lặp/chồng chéo."
        )
    parts: list[str] = []
    if "deadline_divergence" in signals:
        parts.append("chênh lệch thời hạn")
    if "numeric_threshold_divergence" in signals:
        parts.append("chênh lệch ngưỡng số/tiền/tỷ lệ")
    if "deontic_polarity_conflict" in signals:
        parts.append("trái ngược tính chất bắt buộc/cấm/cho phép")
    if "authority_divergence" in signals:
        def _unique_labels(items: Sequence[str]) -> list[str]:
            seen_keys: set[str] = set()
            out: list[str] = []
            for label in items:
                key = _canonical_authority_key(normalize_issuing_authority(label))
                if not key or key in seen_keys:
                    continue
                seen_keys.add(key)
                out.append(label)
            return out

        parts.append(
            "khác cơ quan có thẩm quyền "
            f"({', '.join(_unique_labels(auth_a))} và {', '.join(_unique_labels(auth_b))})"
        )
    detail = "; ".join(parts) if parts else "có tín hiệu xung đột quy phạm"
    return f"Phát hiện dấu hiệu mâu thuẫn quy phạm trên cùng chủ thể: {detail}."


def _overlap_titles_compatible(pair: CandidatePair) -> bool:
    """Compare document/Điều titles when both sides provide one."""

    title_a = pair.node_a.document_title or ""
    title_b = pair.node_b.document_title or ""
    words_a = set(_domain_content_words(title_a))
    words_b = set(_domain_content_words(title_b))
    if not words_a or not words_b:
        return True
    shared = words_a & words_b
    return bool(shared) and len(shared) / min(len(words_a), len(words_b)) >= 0.20


def classify_candidate_pair(
    pair: CandidatePair,
    *,
    approved_amendments: Sequence[ApprovedNodeAmendment] = (),
    approved_references: Sequence[ApprovedNodeReference] = (),
    as_of_date: date | None = None,
) -> ConflictCandidateFinding | None:
    """Deterministically classify one candidate pair or return ``None`` if benign."""

    node_a = pair.node_a
    node_b = pair.node_b
    sig_a = extract_normative_signals(node_a.node.text_original)
    sig_b = extract_normative_signals(node_b.node.text_original)

    amendment_actions = _matching_amendment_actions(
        pair, approved_amendments, as_of_date=as_of_date
    )
    if amendment_actions:
        signals: tuple[str, ...] = ("superseded_by_approved_amendment",)
        return ConflictCandidateFinding(
            document_a_id=node_a.document_id,
            document_b_id=node_b.document_id,
            node_a_id=node_a.node.primary_node_id,
            node_b_id=node_b.node.primary_node_id,
            finding_type="superseded_already",
            severity="low",
            similarity_score=pair.similarity_score,
            shared_labels=pair.shared_labels,
            signals_json={
                "signals": list(signals),
                "channels": list(pair.channels),
                "subject_overlap": pair.subject_overlap,
                "lexical_bigram": pair.lexical_bigram,
                "amendment_actions": list(amendment_actions),
            },
            explanation=_build_explanation(
                "superseded_already", signals, amendment_actions=amendment_actions
            ),
        )

    divergence_signals: list[str] = []
    if pair.subject_overlap >= DIVERGENCE_SUBJECT_OVERLAP_THRESHOLD:
        if _has_deadline_divergence(
            sig_a, sig_b, node_a.node.text_folded, node_b.node.text_folded
        ):
            divergence_signals.append("deadline_divergence")
        if _has_numeric_threshold_divergence(
            sig_a, sig_b, node_a.node.text_folded, node_b.node.text_folded
        ):
            divergence_signals.append("numeric_threshold_divergence")
        if _has_deontic_polarity_conflict(
            sig_a, sig_b, node_a.node.text_folded, node_b.node.text_folded
        ):
            divergence_signals.append("deontic_polarity_conflict")

    auth_a: tuple[str, ...] = ()
    auth_b: tuple[str, ...] = ()
    if pair.subject_overlap >= AUTHORITY_SUBJECT_OVERLAP_THRESHOLD:
        has_auth_div, auth_a, auth_b = _has_authority_divergence(pair)
        if has_auth_div:
            divergence_signals.append("authority_divergence")

    cross_ref_matched = _has_cross_reference(pair, approved_references)
    base_signals_json: dict[str, Any] = {
        "channels": list(pair.channels),
        "subject_overlap": pair.subject_overlap,
        "lexical_bigram": pair.lexical_bigram,
        "deadlines_a": _serialize_deadlines(sig_a.deadlines),
        "deadlines_b": _serialize_deadlines(sig_b.deadlines),
        "amounts_a": _serialize_quantities(sig_a.amounts_and_percents),
        "amounts_b": _serialize_quantities(sig_b.amounts_and_percents),
        "polarities_a": sorted(sig_a.deontic_polarities),
        "polarities_b": sorted(sig_b.deontic_polarities),
        "authorities_a": list(auth_a),
        "authorities_b": list(auth_b),
        "exception_phrases_a": list(sig_a.exception_phrases),
        "exception_phrases_b": list(sig_b.exception_phrases),
        "cross_reference_matched": cross_ref_matched,
    }

    if divergence_signals:
        if sig_a.has_exception or sig_b.has_exception or cross_ref_matched:
            all_signals = (*divergence_signals, "exception_qualification")
            base_signals_json["signals"] = list(all_signals)
            return ConflictCandidateFinding(
                document_a_id=node_a.document_id,
                document_b_id=node_b.document_id,
                node_a_id=node_a.node.primary_node_id,
                node_b_id=node_b.node.primary_node_id,
                finding_type="exception_refinement",
                severity="low",
                similarity_score=pair.similarity_score,
                shared_labels=pair.shared_labels,
                signals_json=base_signals_json,
                explanation=_build_explanation(
                    "exception_refinement", all_signals, auth_a=auth_a, auth_b=auth_b
                ),
            )

        high_signals = {
            "deadline_divergence",
            "numeric_threshold_divergence",
            "deontic_polarity_conflict",
        }
        severity: Severity = (
            "high" if any(s in high_signals for s in divergence_signals) else "medium"
        )
        all_signals = tuple(divergence_signals)
        base_signals_json["signals"] = list(all_signals)
        return ConflictCandidateFinding(
            document_a_id=node_a.document_id,
            document_b_id=node_b.document_id,
            node_a_id=node_a.node.primary_node_id,
            node_b_id=node_b.node.primary_node_id,
            finding_type="contradiction",
            severity=severity,
            similarity_score=pair.similarity_score,
            shared_labels=pair.shared_labels,
            signals_json=base_signals_json,
            explanation=_build_explanation(
                "contradiction", all_signals, auth_a=auth_a, auth_b=auth_b
            ),
        )

    co_effective = (
        node_a.effective_status_at_date not in INACTIVE_STATUSES
        and node_b.effective_status_at_date not in INACTIVE_STATUSES
    )
    has_doc_link = _has_pair_amendment_or_title_link(
        pair, approved_amendments, approved_references
    )
    high_overlap = _overlap_titles_compatible(pair) and (
        (
            pair.similarity_score is not None
            and (
                pair.similarity_score >= 0.92
                or (
                    pair.similarity_score >= OVERLAP_SIMILARITY_THRESHOLD
                    and pair.subject_overlap >= 0.30
                )
            )
        )
        or (
            pair.subject_overlap >= OVERLAP_SUBJECT_THRESHOLD
            and pair.lexical_bigram >= OVERLAP_BIGRAM_THRESHOLD
        )
    )
    if co_effective and not cross_ref_matched and not has_doc_link and high_overlap:
        overlap_signals: tuple[str, ...] = ("scope_overlap_without_link",)
        base_signals_json["signals"] = list(overlap_signals)
        return ConflictCandidateFinding(
            document_a_id=node_a.document_id,
            document_b_id=node_b.document_id,
            node_a_id=node_a.node.primary_node_id,
            node_b_id=node_b.node.primary_node_id,
            finding_type="overlap",
            severity="medium",
            similarity_score=pair.similarity_score,
            shared_labels=pair.shared_labels,
            signals_json=base_signals_json,
            explanation=_build_explanation("overlap", overlap_signals),
        )

    return None


def detect_conflict_candidates(
    scoped_nodes: Sequence[ScopedLogicalNode],
    *,
    vector_similarities: Mapping[tuple[UUID, UUID], float] | None = None,
    approved_amendments: Sequence[ApprovedNodeAmendment] = (),
    approved_references: Sequence[ApprovedNodeReference] = (),
    as_of_date: date | None = None,
    max_pairs: int = DEFAULT_MAX_PAIRS,
    max_pairs_per_node: int = DEFAULT_MAX_PAIRS_PER_NODE,
) -> list[ConflictCandidateFinding]:
    """Run candidate pairing + deterministic signal classification over filtered nodes."""

    pairs = generate_candidate_pairs(
        scoped_nodes,
        vector_similarities=vector_similarities,
        max_pairs=max_pairs,
        max_pairs_per_node=max_pairs_per_node,
    )
    findings: list[ConflictCandidateFinding] = []
    for pair in pairs:
        finding = classify_candidate_pair(
            pair,
            approved_amendments=approved_amendments,
            approved_references=approved_references,
            as_of_date=as_of_date,
        )
        if finding is not None:
            findings.append(finding)
    return findings
