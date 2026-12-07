"""Single source of truth for document types, labels, and behavior families.

Adding a new document type requires adding one entry to ``DOC_TYPE_SPECS`` here
(and matching it in ``frontend/src/components/documentDisplay.ts``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

PromptFamily = Literal["normative", "administrative"]


@dataclass(frozen=True)
class DocTypeSpec:
    code: str
    label_vi: str
    effectivity_warning: bool
    prompt_family: PromptFamily
    keep_in_title: bool = False
    heading_regex: str | None = None
    filename_tokens: tuple[str, ...] = ()


# Order = display order in filters/selectors and matching priority where relevant.
DOC_TYPE_SPECS: tuple[DocTypeSpec, ...] = (
    DocTypeSpec(
        code="law",
        label_vi="Luật",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^LUAT(?:\s+(.*))?$",
        filename_tokens=("luat",),
    ),
    DocTypeSpec(
        code="code",
        label_vi="Bộ luật",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^BO\s+LUAT(?:\s+(.*))?$",
        filename_tokens=("bo-luat", "bo_luat"),
    ),
    DocTypeSpec(
        code="ordinance",
        label_vi="Pháp lệnh",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^PHAP\s+LENH(?:\s+(.*))?$",
        filename_tokens=("phap-lenh", "phap_lenh"),
    ),
    DocTypeSpec(
        code="decree_law",
        label_vi="Sắc lệnh",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^SAC\s+LENH(?:\s+(.*))?$",
        filename_tokens=("sac-lenh", "sac_lenh"),
    ),
    DocTypeSpec(
        code="resolution",
        label_vi="Nghị quyết",
        effectivity_warning=False,
        prompt_family="normative",
        heading_regex=r"^NGHI\s+QUYET(?:\s+(.*))?$",
        filename_tokens=("nghi-quyet", "nghi_quyet", "nq-"),
    ),
    DocTypeSpec(
        code="decree",
        label_vi="Nghị định",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^NGHI\s+DINH(?:\s+(.*))?$",
        filename_tokens=("nghi-dinh", "nghi_dinh"),
    ),
    DocTypeSpec(
        code="circular",
        label_vi="Thông tư",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^THONG\s+TU(?:\s+(.*))?$",
        filename_tokens=("thong-tu", "thong_tu"),
    ),
    DocTypeSpec(
        code="joint_circular",
        label_vi="Thông tư liên tịch",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^THONG\s+TU\s+LIEN\s+TICH(?:\s+(.*))?$",
        filename_tokens=("thong-tu-lien-tich", "thong_tu_lien_tich"),
    ),
    DocTypeSpec(
        code="decision",
        label_vi="Quyết định",
        effectivity_warning=True,
        prompt_family="normative",
        heading_regex=r"^QUYET\s+DINH(?:\s+(.*))?$",
        filename_tokens=("quyet-dinh", "quyet_dinh"),
    ),
    DocTypeSpec(
        code="directive",
        label_vi="Chỉ thị",
        effectivity_warning=False,
        prompt_family="normative",
        heading_regex=r"^CHI\s+THI(?:\s+(.*))?$",
        filename_tokens=("chi-thi", "chi_thi"),
    ),
    DocTypeSpec(
        code="consolidated",
        label_vi="Văn bản hợp nhất",
        effectivity_warning=False,
        prompt_family="normative",
        heading_regex=r"^VAN\s+BAN\s+HOP\s+NHAT(?:\s+(.*))?$",
        filename_tokens=("van-ban-hop-nhat", "van_ban_hop_nhat"),
    ),
    DocTypeSpec(
        code="official_letter",
        label_vi="Công văn",
        effectivity_warning=False,
        prompt_family="administrative",
        heading_regex=r"^CONG\s+VAN(?:\s+(.*))?$",
        filename_tokens=("cong-van", "cong_van"),
    ),
    DocTypeSpec(
        code="report",
        label_vi="Báo cáo",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^BAO\s+CAO(?:\s+(.*))?$",
        filename_tokens=("bao-cao", "bao_cao"),
    ),
    DocTypeSpec(
        code="plan",
        label_vi="Kế hoạch",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^KE\s+HOACH(?:\s+(.*))?$",
        filename_tokens=("ke-hoach", "ke_hoach"),
    ),
    DocTypeSpec(
        code="proposal",
        label_vi="Tờ trình",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^TO\s+TRINH(?:\s+(.*))?$",
        filename_tokens=("to-trinh", "to_trinh"),
    ),
    DocTypeSpec(
        code="notice",
        label_vi="Thông báo",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^THONG\s+BAO(?:\s+(.*))?$",
        filename_tokens=("thong-bao", "thong_bao"),
    ),
    DocTypeSpec(
        code="guideline",
        label_vi="Hướng dẫn",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^HUONG\s+DAN(?:\s+(.*))?$",
        filename_tokens=("huong-dan", "huong_dan"),
    ),
    DocTypeSpec(
        code="minutes",
        label_vi="Biên bản",
        effectivity_warning=False,
        prompt_family="administrative",
        keep_in_title=True,
        heading_regex=r"^BIEN\s+BAN(?:\s+(.*))?$",
        filename_tokens=("bien-ban", "bien_ban"),
    ),
    DocTypeSpec(
        code="other",
        label_vi="Văn bản khác",
        effectivity_warning=False,
        prompt_family="administrative",
    ),
)

DOC_TYPE_BY_CODE: dict[str, DocTypeSpec] = {spec.code: spec for spec in DOC_TYPE_SPECS}
DOC_TYPE_LABELS: dict[str, str] = {spec.code: spec.label_vi for spec in DOC_TYPE_SPECS}
DOC_TYPE_VI_PREFIX: dict[str, str] = {
    spec.code: spec.label_vi for spec in DOC_TYPE_SPECS if spec.code != "other"
}
EFFECTIVITY_WARNING_DOC_TYPES: frozenset[str] = frozenset(
    spec.code for spec in DOC_TYPE_SPECS if spec.effectivity_warning
)
NORMATIVE_PROMPT_DOC_TYPES: frozenset[str] = frozenset(
    spec.code for spec in DOC_TYPE_SPECS if spec.prompt_family == "normative"
)
TITLE_KEEP_WORDS: frozenset[str] = frozenset({
    "ke hoach",
    "bao cao",
    "to trinh",
    "thong bao",
    "huong dan",
    "bien ban",
})

# Longer phrases first so "THONG TU LIEN TICH" beats "THONG TU" and "BO LUAT" beats "LUAT".
_HEADING_ORDER: tuple[str, ...] = (
    "consolidated",
    "joint_circular",
    "resolution",
    "decree",
    "circular",
    "decision",
    "directive",
    "ordinance",
    "decree_law",
    "code",
    "law",
    "official_letter",
    "report",
    "proposal",
    "plan",
    "notice",
    "guideline",
    "minutes",
)
TYPE_HEADING_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    (re.compile(DOC_TYPE_BY_CODE[code].heading_regex or ""), code, DOC_TYPE_BY_CODE[code].label_vi)
    for code in _HEADING_ORDER
    if DOC_TYPE_BY_CODE[code].heading_regex
)

# Filename stem matching order: multi-word forms before single-word forms.
_FILENAME_ORDER: tuple[str, ...] = (
    "consolidated",
    "joint_circular",
    "resolution",
    "decree",
    "circular",
    "decision",
    "directive",
    "ordinance",
    "decree_law",
    "code",
    "law",
    "official_letter",
    "report",
    "plan",
    "proposal",
    "notice",
    "guideline",
    "minutes",
)

_LAW_NUMBER_RE = re.compile(r"(?:/|-)QH\d*(?:-|$)")
_ORDINANCE_NUMBER_RE = re.compile(r"(?:/|-)PL(?:-|$)")
_RESOLUTION_NUMBER_RE = re.compile(r"(?:/|-)NQ(?:-|$)")
_DECREE_NUMBER_RE = re.compile(r"(?:/|-)(?:NĐ|ND)(?:-|$)")
_CIRCULAR_NUMBER_RE = re.compile(r"(?:/|-)TT(?:-|$)")
_DECISION_NUMBER_RE = re.compile(r"(?:/|-)(?:QĐ|QD)(?:-|$)")
_DIRECTIVE_NUMBER_RE = re.compile(r"(?:/|-)CT(?:-|$)")
_LETTER_NUMBER_RE = re.compile(r"(?:/|-)CV(?:-|$)")
_REPORT_NUMBER_RE = re.compile(r"(?:/|-)BC(?:-|$)")
_SL_NUMBER_RE = re.compile(r"(?:^|\d)(?:/|-)SL(?:$|[-/])")
_PLAN_NUMBER_RE = re.compile(r"(?:/|-)KH(?:-|$)")
_PROPOSAL_NUMBER_RE = re.compile(r"(?:/|-)TTR(?:-|$)")
_NOTICE_NUMBER_RE = re.compile(r"(?:/|-)TB(?:-|$)")
_GUIDELINE_NUMBER_RE = re.compile(r"(?:/|-)HD(?:-|$)")
_MINUTES_NUMBER_RE = re.compile(r"(?:/|-)BB(?:-|$)")


def requires_effectivity_warning(doc_type: str | None) -> bool:
    """True only for statutory doc types that should emit unverified-effectivity warnings."""

    if not doc_type:
        return False
    return doc_type.strip().lower() in EFFECTIVITY_WARNING_DOC_TYPES


def prompt_family_for(doc_type: str | None) -> PromptFamily:
    """Return ``normative`` or ``administrative`` prompt family for a document type."""

    if not doc_type:
        return "administrative"
    spec = DOC_TYPE_BY_CODE.get(doc_type.strip().lower())
    return spec.prompt_family if spec is not None else "administrative"


def doc_type_from_number(doc_number: str | None) -> str | None:
    """Infer ``doc_type`` code from a Vietnamese document number (số hiệu)."""

    if not doc_number:
        return None
    upper = doc_number.upper()
    if "VBHN" in upper:
        return "consolidated"
    if "TTLT" in upper:
        return "joint_circular"
    if _LAW_NUMBER_RE.search(upper):
        return "law"
    if "UBTVQH" in upper or _ORDINANCE_NUMBER_RE.search(upper):
        return "ordinance"
    if _RESOLUTION_NUMBER_RE.search(upper):
        return "resolution"
    if _DECREE_NUMBER_RE.search(upper):
        return "decree"
    if _PROPOSAL_NUMBER_RE.search(upper):
        return "proposal"
    if _CIRCULAR_NUMBER_RE.search(upper):
        return "circular"
    if _DECISION_NUMBER_RE.search(upper):
        return "decision"
    if _DIRECTIVE_NUMBER_RE.search(upper):
        return "directive"
    if "/VPCP" in upper or _LETTER_NUMBER_RE.search(upper):
        return "official_letter"
    if _REPORT_NUMBER_RE.search(upper):
        return "report"
    if _PLAN_NUMBER_RE.search(upper):
        return "plan"
    if _NOTICE_NUMBER_RE.search(upper):
        return "notice"
    if _GUIDELINE_NUMBER_RE.search(upper):
        return "guideline"
    if _MINUTES_NUMBER_RE.search(upper):
        return "minutes"
    if _SL_NUMBER_RE.search(upper):
        return "decree_law"
    return None


def doc_type_from_filename_stem(stem: str) -> str | None:
    """Best-effort fallback when filename carries no document number."""

    folded = stem.lower()
    for code in _FILENAME_ORDER:
        spec = DOC_TYPE_BY_CODE[code]
        if any(token in folded for token in spec.filename_tokens):
            return code
    return None
