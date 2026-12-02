"""Deterministic legal precedence & effectivity assessment (Phase 2, D2).

Pure-Python evaluation of legal authority hierarchy and effectivity precedence
between two documents, consuming ``legal_authority_rules`` rows and approved
``node_amendments`` / effectivity statuses without database or network I/O.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any, Literal

from app.schemas import AmendmentStatus
from app.vietnamese_nlp.unicode_norm import fold_text

PrecedenceResult = Literal[
    "higher_authority_a",
    "higher_authority_b",
    "same_tier_newer_a",
    "same_tier_newer_b",
    "superseded_by_amendment",
    "undetermined_requires_review",
]

IN_FORCE_STATUSES: frozenset[str] = frozenset(
    {AmendmentStatus.ACTIVE.value, AmendmentStatus.MODIFIED.value}
)
INACTIVE_STATUSES: frozenset[str] = frozenset(
    {
        AmendmentStatus.REPEALED.value,
        AmendmentStatus.REPLACED.value,
        AmendmentStatus.SUSPENDED.value,
        AmendmentStatus.NOT_YET_EFFECTIVE.value,
    }
)
AMENDMENT_PRECEDENCE_ACTIONS: frozenset[str] = frozenset(
    {"replace", "repeal", "repeal_partial", "modify", "suspend"}
)

UNKNOWN_STATUS_CAVEAT = (
    "Trạng thái hiệu lực tại ngày đối chiếu chưa được xác minh "
    "— kết quả thứ bậc chỉ mang tính tham khảo cấu trúc."
)
LEX_SPECIALIS_CAVEAT = (
    "Cần kiểm tra nguyên tắc văn bản chuyên ngành: nếu văn bản ban hành trước "
    "là quy định chuyên ngành cụ thể, văn bản sau không tự động thay thế khi chưa có điều "
    "khoản bãi bỏ hoặc sửa đổi."
)
AMBIGUOUS_ISSUER_REASON = "Loại văn bản cần xác định rõ cơ quan ban hành"
REFERENCE_NOTICE = "Gợi ý tự động — cần chuyên viên thẩm định trước khi áp dụng"

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_ACTION_LABELS_VI: dict[str, str] = {
    "modify": "sửa đổi",
    "replace": "thay thế",
    "add": "bổ sung",
    "repeal": "bãi bỏ",
    "repeal_partial": "bãi bỏ một phần",
    "suspend": "tạm đình chỉ",
}
_STATUS_LABELS_VI: dict[str, str] = {
    AmendmentStatus.ACTIVE.value: "đang có hiệu lực",
    AmendmentStatus.MODIFIED.value: "đang có hiệu lực (đã sửa đổi)",
    AmendmentStatus.REPEALED.value: "đã bị bãi bỏ",
    AmendmentStatus.REPLACED.value: "đã bị thay thế",
    AmendmentStatus.SUSPENDED.value: "đang tạm đình chỉ",
    AmendmentStatus.NOT_YET_EFFECTIVE.value: "chưa có hiệu lực",
    AmendmentStatus.UNKNOWN.value: "chưa rõ trạng thái hiệu lực",
}

_PUNCTUATION_RE = re.compile(r"[.,;:/()\-–—]+")
_WHITESPACE_RE = re.compile(r"\s+")
_AGENCY_PREFIX_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bubnd\b"), "uy ban nhan dan"),
    (re.compile(r"\bhdnd\b"), "hoi dong nhan dan"),
    (re.compile(r"\bubtvqh\b"), "uy ban thuong vu quoc hoi"),
    (re.compile(r"\btp\b"), "thanh pho"),
    (re.compile(r"\bbo truong\s+(?=bo\s)"), ""),
)
_NUMBER_SUFFIX_ISSUERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"/QH\d*$", re.IGNORECASE), "Quốc hội"),
    (re.compile(r"/UBTVQH\d*$", re.IGNORECASE), "Ủy ban Thường vụ Quốc hội"),
    (re.compile(r"-TTg$", re.IGNORECASE), "Thủ tướng Chính phủ"),
    (re.compile(r"-CP$", re.IGNORECASE), "Chính phủ"),
    (re.compile(r"-BCA$", re.IGNORECASE), "Bộ Công an"),
    (re.compile(r"-BTC$", re.IGNORECASE), "Bộ Tài chính"),
    (re.compile(r"-BTP$", re.IGNORECASE), "Bộ Tư pháp"),
    (re.compile(r"-BQP$", re.IGNORECASE), "Bộ Quốc phòng"),
    (re.compile(r"-BNV$", re.IGNORECASE), "Bộ Nội vụ"),
    (re.compile(r"-BYT$", re.IGNORECASE), "Bộ Y tế"),
    (re.compile(r"-BGDĐT$", re.IGNORECASE), "Bộ Giáo dục và Đào tạo"),
    (re.compile(r"-BGTVT$", re.IGNORECASE), "Bộ Giao thông vận tải"),
    (re.compile(r"-BCT$", re.IGNORECASE), "Bộ Công Thương"),
    (re.compile(r"-BTNMT$", re.IGNORECASE), "Bộ Tài nguyên và Môi trường"),
    (re.compile(r"-BNNPTNT$", re.IGNORECASE), "Bộ Nông nghiệp và Phát triển nông thôn"),
    (re.compile(r"-BTTTT$", re.IGNORECASE), "Bộ Thông tin và Truyền thông"),
    (re.compile(r"-BXD$", re.IGNORECASE), "Bộ Xây dựng"),
    (re.compile(r"-BLĐTBXH$", re.IGNORECASE), "Bộ Lao động - Thương binh và Xã hội"),
    (re.compile(r"-NHNN$", re.IGNORECASE), "Ngân hàng Nhà nước"),
)


def infer_issuing_body(
    doc_type: str,
    document_number: str | None,
    issuing_body: str | None,
) -> str | None:
    """Infer issuing authority from explicit metadata or standard Vietnamese number suffix."""
    if issuing_body and issuing_body.strip():
        return issuing_body.strip()
    if document_number and document_number.strip():
        cleaned = document_number.strip()
        for pattern, label in _NUMBER_SUFFIX_ISSUERS:
            if pattern.search(cleaned):
                # Consolidated decrees (VBHN-BCA) still represent Government decrees.
                if doc_type.strip().lower() == "decree" and "VBHN" in cleaned.upper():
                    return "Chính phủ"
                return label
    return None


_PARTIAL_AMENDMENT_ACTIONS = frozenset({"modify", "repeal_partial"})


@dataclass(frozen=True)
class AuthorityRule:
    """One row from ``legal_authority_rules``."""

    rule_code: str
    doc_type: str
    issuing_body_pattern: str | None
    authority_rank: int
    authority_tier_label: str
    is_ambiguous_without_issuer: bool = False
    match_priority: int = 100
    is_active: bool = True
    note: str | None = None


@dataclass(frozen=True)
class DocumentAuthorityMeta:
    """Authority and effectivity metadata for one document in a comparison pair."""

    document_id: str
    doc_type: str
    issuing_body: str | None = None
    document_number: str | None = None
    title: str | None = None
    effective_from: date | None = None
    publication_date: date | None = None
    effective_status_at_date: AmendmentStatus | str = AmendmentStatus.UNKNOWN


@dataclass(frozen=True)
class AmendmentBetweenPair:
    """Approved ``node_amendments`` relation directly linking two documents."""

    source_document_id: str
    target_document_id: str
    action: str
    amendment_id: str | None = None
    effective_from: date | None = None
    description: str | None = None
    approved: bool = True


@dataclass(frozen=True)
class ResolvedAuthorityTier:
    """Result of matching a document against ``legal_authority_rules``."""

    tier: AuthorityRule | None
    reason: str | None = None
    fallback_rule: AuthorityRule | None = None

    @property
    def rule_code(self) -> str | None:
        return self.tier.rule_code if self.tier is not None else None

    @property
    def authority_rank(self) -> int | None:
        return self.tier.authority_rank if self.tier is not None else None

    @property
    def authority_tier_label(self) -> str | None:
        return self.tier.authority_tier_label if self.tier is not None else None


@dataclass(frozen=True)
class PrecedenceAssessment:
    """Structured legal precedence assessment for a document pair."""

    precedence_result: PrecedenceResult
    basis: str
    caveats: tuple[str, ...] = ()
    tier_a: AuthorityRule | None = None
    tier_b: AuthorityRule | None = None
    status_a: str = AmendmentStatus.UNKNOWN.value
    status_b: str = AmendmentStatus.UNKNOWN.value
    preferred_document_id: str | None = None
    as_of_date: date | None = None
    reference_notice: str = REFERENCE_NOTICE

    def to_basis_json(self) -> dict[str, Any]:
        """Serialize rationale for ``conflict_findings.precedence_basis_json``."""

        return {
            "precedence_result": self.precedence_result,
            "preferred_document_id": self.preferred_document_id,
            "basis": self.basis,
            "caveats": list(self.caveats),
            "status_a": self.status_a,
            "status_b": self.status_b,
            "as_of_date": self.as_of_date.isoformat() if self.as_of_date else None,
            "tier_a": _tier_to_dict(self.tier_a),
            "tier_b": _tier_to_dict(self.tier_b),
            "reference_notice": self.reference_notice,
        }


def _tier_to_dict(tier: AuthorityRule | None) -> dict[str, Any] | None:
    if tier is None:
        return None
    return {
        "rule_code": tier.rule_code,
        "doc_type": tier.doc_type,
        "authority_rank": tier.authority_rank,
        "authority_tier_label": tier.authority_tier_label,
    }


def _fold_collapse_issuer(issuing_body: str | None) -> str:
    if not issuing_body:
        return ""
    value = fold_text(issuing_body)
    value = _PUNCTUATION_RE.sub(" ", value)
    return _WHITESPACE_RE.sub(" ", value).strip()


def normalize_issuing_authority(issuing_body: str | None) -> str:
    """Fold accents, punctuation, whitespace, and unambiguous agency prefixes."""

    value = _fold_collapse_issuer(issuing_body)
    if not value:
        return ""
    for pattern, replacement in _AGENCY_PREFIX_REPLACEMENTS:
        value = pattern.sub(replacement, value)
    return _WHITESPACE_RE.sub(" ", value).strip()


def same_issuing_authority(issuer_a: str | None, issuer_b: str | None) -> bool:
    """Return True only when both issuing bodies normalize to the same non-empty agency."""

    norm_a = normalize_issuing_authority(issuer_a)
    norm_b = normalize_issuing_authority(issuer_b)
    return bool(norm_a and norm_b and norm_a == norm_b)


def _fold_pattern_non_ascii(pattern: str) -> str:
    """Fold non-ASCII Vietnamese letters in a regex pattern while preserving regex tokens."""

    return "".join(fold_text(ch) if ord(ch) > 127 else ch for ch in pattern)


@lru_cache(maxsize=256)
def _compile_folded_pattern(folded_pattern: str) -> re.Pattern[str] | None:
    try:
        return re.compile(folded_pattern, re.IGNORECASE)
    except re.error:
        return None


def _pattern_matches(
    pattern: str, normalized_issuer: str, raw_folded_issuer: str = ""
) -> bool:
    candidates = tuple(c for c in (normalized_issuer, raw_folded_issuer) if c)
    if not candidates:
        return False
    folded_pattern = _fold_pattern_non_ascii(pattern)
    compiled = _compile_folded_pattern(folded_pattern)
    if compiled is not None:
        return any(compiled.search(candidate) is not None for candidate in candidates)
    folded_literal = fold_text(pattern)
    return any(folded_literal in candidate for candidate in candidates)


def resolve_authority_tier(
    doc_type: str,
    issuing_body: str | None,
    rules: Sequence[AuthorityRule],
) -> ResolvedAuthorityTier:
    """Match ``doc_type`` and folded ``issuing_body`` against ``legal_authority_rules``."""

    normalized_doc_type = doc_type.strip().lower()
    matching_rules = sorted(
        (
            rule
            for rule in rules
            if rule.is_active and rule.doc_type.strip().lower() == normalized_doc_type
        ),
        key=lambda r: (0 if r.issuing_body_pattern else 1, r.match_priority, r.rule_code),
    )
    if not matching_rules:
        return ResolvedAuthorityTier(
            tier=None,
            reason="Không có quy tắc thứ bậc phù hợp cho loại văn bản này",
        )

    raw_folded_issuer = _fold_collapse_issuer(issuing_body)
    normalized_issuer = normalize_issuing_authority(issuing_body)
    fallback_rules: list[AuthorityRule] = []
    for rule in matching_rules:
        if rule.issuing_body_pattern:
            if _pattern_matches(rule.issuing_body_pattern, normalized_issuer, raw_folded_issuer):
                return ResolvedAuthorityTier(tier=rule)
        else:
            fallback_rules.append(rule)

    if fallback_rules:
        fallback = fallback_rules[0]
        if fallback.is_ambiguous_without_issuer:
            return ResolvedAuthorityTier(
                tier=None,
                reason=AMBIGUOUS_ISSUER_REASON,
                fallback_rule=fallback,
            )
        return ResolvedAuthorityTier(tier=fallback)

    return ResolvedAuthorityTier(
        tier=None,
        reason=AMBIGUOUS_ISSUER_REASON,
    )


def _normalize_status(status: AmendmentStatus | str | None) -> str:
    if status is None:
        return AmendmentStatus.UNKNOWN.value
    raw = status.value if isinstance(status, AmendmentStatus) else str(status)
    cleaned = raw.strip().lower()
    if (
        cleaned in IN_FORCE_STATUSES
        or cleaned in INACTIVE_STATUSES
        or cleaned == AmendmentStatus.UNKNOWN.value
    ):
        return cleaned
    return AmendmentStatus.UNKNOWN.value


def _doc_label(doc: DocumentAuthorityMeta) -> str:
    if doc.document_number and doc.document_number.strip():
        return doc.document_number.strip()
    if doc.title and doc.title.strip():
        return doc.title.strip()
    if doc.document_id and not _UUID_RE.match(doc.document_id.strip()):
        return doc.document_id.strip()
    return "văn bản chưa có số hiệu"


def _format_actions_vi(actions: Sequence[str]) -> str:
    labels = [_ACTION_LABELS_VI.get(action, action) for action in actions]
    return ", ".join(labels) if labels else "sửa đổi"


def _format_status_vi(status: str) -> str:
    return _STATUS_LABELS_VI.get(status, "chưa rõ trạng thái hiệu lực")


def _format_date_vi(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def _effective_date_with_source(doc: DocumentAuthorityMeta) -> tuple[date | None, str]:
    if doc.effective_from is not None:
        return doc.effective_from, "ngày có hiệu lực"
    if doc.publication_date is not None:
        return doc.publication_date, "ngày ban hành/công bố"
    return None, "chưa rõ ngày"


def _active_amendments_between(
    doc_a: DocumentAuthorityMeta,
    doc_b: DocumentAuthorityMeta,
    approved_amendments: Sequence[AmendmentBetweenPair],
    as_of_date: date | None,
) -> tuple[list[AmendmentBetweenPair], list[AmendmentBetweenPair]]:
    """Return ``(b_amends_a, a_amends_b)`` for approved active relations at ``as_of_date``."""

    if doc_a.document_id == doc_b.document_id:
        return [], []
    b_amends_a: list[AmendmentBetweenPair] = []
    a_amends_b: list[AmendmentBetweenPair] = []
    for amendment in approved_amendments:
        if not amendment.approved:
            continue
        if amendment.action.strip().lower() not in AMENDMENT_PRECEDENCE_ACTIONS:
            continue
        if (
            as_of_date is not None
            and amendment.effective_from is not None
            and amendment.effective_from > as_of_date
        ):
            continue
        if (
            amendment.source_document_id == doc_b.document_id
            and amendment.target_document_id == doc_a.document_id
        ):
            b_amends_a.append(amendment)
        elif (
            amendment.source_document_id == doc_a.document_id
            and amendment.target_document_id == doc_b.document_id
        ):
            a_amends_b.append(amendment)
    return b_amends_a, a_amends_b


def _format_tier_summary(label: str, tier: AuthorityRule) -> str:
    return f"{label}: {tier.authority_tier_label}"


def _evaluate_amendment_step(
    doc_a: DocumentAuthorityMeta,
    doc_b: DocumentAuthorityMeta,
    tier_a: ResolvedAuthorityTier,
    tier_b: ResolvedAuthorityTier,
    status_a: str,
    status_b: str,
    approved_amendments: Sequence[AmendmentBetweenPair],
    as_of_date: date | None,
) -> PrecedenceAssessment | None:
    b_amends_a, a_amends_b = _active_amendments_between(
        doc_a, doc_b, approved_amendments, as_of_date
    )
    if b_amends_a and a_amends_b:
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                f"Cả hai văn bản {_doc_label(doc_a)} và {_doc_label(doc_b)} đều có quan hệ "
                "sửa đổi/thay thế chéo đã được duyệt tại ngày đối chiếu — cần chuyên viên rà soát."
            ),
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )
    if b_amends_a or a_amends_b:
        amending_doc, amending_status, target_doc, target_status, relations = (
            (doc_b, status_b, doc_a, status_a, b_amends_a)
            if b_amends_a
            else (doc_a, status_a, doc_b, status_b, a_amends_b)
        )
        actions = sorted({rel.action.strip().lower() for rel in relations})
        actions_text = _format_actions_vi(actions)
        if amending_status in INACTIVE_STATUSES:
            inactive_caveats: tuple[str, ...] = (
                (UNKNOWN_STATUS_CAVEAT,)
                if target_status == AmendmentStatus.UNKNOWN.value
                else ()
            )
            return PrecedenceAssessment(
                precedence_result="undetermined_requires_review",
                basis=(
                    f"Văn bản {_doc_label(amending_doc)} có quan hệ sửa đổi/thay thế đã duyệt "
                    f"({actions_text}) lên {_doc_label(target_doc)}, nhưng bản thân "
                    f"{_doc_label(amending_doc)} đang ở trạng thái "
                    f"{_format_status_vi(amending_status)} tại ngày đối chiếu "
                    "— cần chuyên viên thẩm định."
                ),
                caveats=inactive_caveats,
                tier_a=tier_a.tier,
                tier_b=tier_b.tier,
                status_a=status_a,
                status_b=status_b,
                preferred_document_id=None,
                as_of_date=as_of_date,
            )
        caveats: tuple[str, ...] = ()
        if all(action in _PARTIAL_AMENDMENT_ACTIONS for action in actions):
            caveats = (
                "Quan hệ là sửa đổi/bãi bỏ một phần — chỉ ưu tiên văn bản sửa đổi đối với "
                "phần nội dung bị tác động.",
            )
        return PrecedenceAssessment(
            precedence_result="superseded_by_amendment",
            basis=(
                f"Văn bản {_doc_label(amending_doc)} đã có quan hệ được duyệt ({actions_text}) "
                f"tác động trực tiếp lên {_doc_label(target_doc)}; ưu tiên văn bản đang "
                f"sửa đổi/thay thế {_doc_label(amending_doc)}."
            ),
            caveats=caveats,
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=amending_doc.document_id,
            as_of_date=as_of_date,
        )

    a_in_force = status_a in IN_FORCE_STATUSES
    b_in_force = status_b in IN_FORCE_STATUSES
    a_inactive = status_a in INACTIVE_STATUSES
    b_inactive = status_b in INACTIVE_STATUSES

    if (a_in_force and b_inactive) or (b_in_force and a_inactive):
        in_force_doc, in_force_st, inactive_doc, inactive_st = (
            (doc_a, status_a, doc_b, status_b)
            if a_in_force
            else (doc_b, status_b, doc_a, status_a)
        )
        return PrecedenceAssessment(
            precedence_result="superseded_by_amendment",
            basis=(
                f"Văn bản {_doc_label(in_force_doc)} {_format_status_vi(in_force_st)} trong khi "
                f"{_doc_label(inactive_doc)} {_format_status_vi(inactive_st)}; "
                f"ưu tiên văn bản {_doc_label(in_force_doc)}."
            ),
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=in_force_doc.document_id,
            as_of_date=as_of_date,
        )
    if a_inactive and b_inactive:
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                f"Cả hai văn bản đều không ở trạng thái đang có hiệu lực "
                f"({_doc_label(doc_a)}: {_format_status_vi(status_a)}; "
                f"{_doc_label(doc_b)}: {_format_status_vi(status_b)}) "
                "— cần chuyên viên thẩm định."
            ),
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )
    if (a_inactive and status_b == AmendmentStatus.UNKNOWN.value) or (
        b_inactive and status_a == AmendmentStatus.UNKNOWN.value
    ):
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                f"Một văn bản không còn/chưa có hiệu lực "
                f"({_doc_label(doc_a)}: {_format_status_vi(status_a)}; "
                f"{_doc_label(doc_b)}: {_format_status_vi(status_b)}) trong khi văn bản còn lại "
                "chưa rõ trạng thái hiệu lực — cần chuyên viên thẩm định."
            ),
            caveats=(UNKNOWN_STATUS_CAVEAT,),
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )
    return None


def evaluate_precedence(
    doc_a: DocumentAuthorityMeta,
    doc_b: DocumentAuthorityMeta,
    rules: Sequence[AuthorityRule],
    approved_amendments: Sequence[AmendmentBetweenPair] = (),
    *,
    as_of_date: date | None = None,
) -> PrecedenceAssessment:
    """Evaluate deterministic legal precedence between ``doc_a`` and ``doc_b``.

    Follows the 5-step algorithm:
    1. Approved amendment links & in-force vs inactive status checks.
    2. Authority tier resolution via ``legal_authority_rules``.
    3. Cross-rank comparison (smaller ``authority_rank`` = higher legal authority).
    4. Same-rank comparison (same issuing authority + effective date -> *lex posterior*
       with mandatory *lex specialis* caveat; different agencies -> review required).
    5. Missing basis / ambiguous tier -> ``undetermined_requires_review`` (fail-closed).
    """

    status_a = _normalize_status(doc_a.effective_status_at_date)
    status_b = _normalize_status(doc_b.effective_status_at_date)
    eff_issuer_a = infer_issuing_body(doc_a.doc_type, doc_a.document_number, doc_a.issuing_body)
    eff_issuer_b = infer_issuing_body(doc_b.doc_type, doc_b.document_number, doc_b.issuing_body)
    tier_a = resolve_authority_tier(doc_a.doc_type, eff_issuer_a, rules)
    tier_b = resolve_authority_tier(doc_b.doc_type, eff_issuer_b, rules)

    # Step 1: Effectivity & approved amendments
    step1 = _evaluate_amendment_step(
        doc_a, doc_b, tier_a, tier_b, status_a, status_b, approved_amendments, as_of_date
    )
    if step1 is not None:
        return step1

    base_caveats: list[str] = []
    if AmendmentStatus.UNKNOWN.value in (status_a, status_b):
        base_caveats.append(UNKNOWN_STATUS_CAVEAT)

    # Step 2 & 5: Missing or ambiguous authority tier -> fail-closed
    if tier_a.tier is None or tier_b.tier is None:
        reasons: list[str] = []
        if tier_a.tier is None:
            reasons.append(f"{_doc_label(doc_a)}: {tier_a.reason or AMBIGUOUS_ISSUER_REASON}")
        if tier_b.tier is None:
            reasons.append(f"{_doc_label(doc_b)}: {tier_b.reason or AMBIGUOUS_ISSUER_REASON}")
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                "Chưa đủ căn cứ xác định thứ bậc hiệu lực ("
                + "; ".join(reasons)
                + ") — cần chuyên viên thẩm định."
            ),
            caveats=tuple(base_caveats),
            tier_a=tier_a.tier,
            tier_b=tier_b.tier,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )

    resolved_a = tier_a.tier
    resolved_b = tier_b.tier
    tier_summary = (
        f"{_format_tier_summary(_doc_label(doc_a), resolved_a)}; "
        f"{_format_tier_summary(_doc_label(doc_b), resolved_b)}"
    )

    # Step 3: Different authority ranks (lower rank number = higher authority)
    if resolved_a.authority_rank != resolved_b.authority_rank:
        a_higher = resolved_a.authority_rank < resolved_b.authority_rank
        higher_doc = doc_a if a_higher else doc_b
        result_code: PrecedenceResult = "higher_authority_a" if a_higher else "higher_authority_b"
        return PrecedenceAssessment(
            precedence_result=result_code,
            basis=(
                f"Văn bản {_doc_label(higher_doc)} có bậc hiệu lực pháp lý cao hơn "
                f"({tier_summary}). Cần kiểm tra tính hợp hiến, hợp pháp và thẩm quyền "
                "ban hành của văn bản cấp dưới."
            ),
            caveats=tuple(base_caveats),
            tier_a=resolved_a,
            tier_b=resolved_b,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=higher_doc.document_id,
            as_of_date=as_of_date,
        )

    # Step 4: Same authority rank
    if not same_issuing_authority(eff_issuer_a, eff_issuer_b):
        raw_issuer_a = (eff_issuer_a or "").strip()
        raw_issuer_b = (eff_issuer_b or "").strip()
        if not raw_issuer_a and not raw_issuer_b:
            same_rank_basis = (
                "Hai văn bản cùng bậc nhưng chưa đủ thông tin cơ quan ban hành "
                f"— cần chuyên viên đối chiếu phạm vi quản lý ({tier_summary})."
            )
        elif not raw_issuer_a or not raw_issuer_b:
            issuer_a = raw_issuer_a or "chưa rõ cơ quan ban hành"
            issuer_b = raw_issuer_b or "chưa rõ cơ quan ban hành"
            same_rank_basis = (
                "Hai văn bản cùng bậc nhưng thiếu thông tin cơ quan ban hành "
                f"({_doc_label(doc_a)}: {issuer_a}; {_doc_label(doc_b)}: {issuer_b}) "
                f"— cần chuyên viên đối chiếu phạm vi quản lý ({tier_summary})."
            )
        else:
            same_rank_basis = (
                f"Hai văn bản ngang bậc từ hai cơ quan khác nhau ({raw_issuer_a} và "
                f"{raw_issuer_b}) — cần chuyên viên/cơ quan có thẩm quyền đối chiếu phạm vi "
                f"quản lý ({tier_summary})."
            )
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=same_rank_basis,
            caveats=tuple(base_caveats),
            tier_a=resolved_a,
            tier_b=resolved_b,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )

    date_a, date_a_src = _effective_date_with_source(doc_a)
    date_b, date_b_src = _effective_date_with_source(doc_b)
    if date_a is None or date_b is None:
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                f"Hai văn bản cùng bậc và cùng cơ quan ban hành ({tier_summary}), nhưng thiếu "
                "ngày hiệu lực/ban hành để áp dụng nguyên tắc văn bản ban hành sau."
            ),
            caveats=tuple(base_caveats),
            tier_a=resolved_a,
            tier_b=resolved_b,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )

    if date_a == date_b:
        return PrecedenceAssessment(
            precedence_result="undetermined_requires_review",
            basis=(
                f"Hai văn bản cùng bậc, cùng cơ quan ban hành và cùng mốc thời gian "
                f"{_format_date_vi(date_a)} ({tier_summary}) "
                "— không thể tự động phân định văn bản sau."
            ),
            caveats=tuple(base_caveats),
            tier_a=resolved_a,
            tier_b=resolved_b,
            status_a=status_a,
            status_b=status_b,
            preferred_document_id=None,
            as_of_date=as_of_date,
        )

    a_newer = date_a > date_b
    newer_doc = doc_a if a_newer else doc_b
    same_tier_result: PrecedenceResult = (
        "same_tier_newer_a" if a_newer else "same_tier_newer_b"
    )
    caveats = (*base_caveats, LEX_SPECIALIS_CAVEAT)
    return PrecedenceAssessment(
        precedence_result=same_tier_result,
        basis=(
            f"Hai văn bản cùng bậc và cùng cơ quan ban hành ({tier_summary}); theo nguyên tắc "
            f"văn bản ban hành sau, {_doc_label(newer_doc)} có mốc thời gian mới hơn "
            f"({_doc_label(doc_a)}: {_format_date_vi(date_a)} [{date_a_src}] so với "
            f"{_doc_label(doc_b)}: {_format_date_vi(date_b)} [{date_b_src}])."
        ),
        caveats=caveats,
        tier_a=resolved_a,
        tier_b=resolved_b,
        status_a=status_a,
        status_b=status_b,
        preferred_document_id=newer_doc.document_id,
        as_of_date=as_of_date,
    )
