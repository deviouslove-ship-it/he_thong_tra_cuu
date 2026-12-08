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
    category_code: str = "CAC_LOAI_VAN_BAN_KHAC"
    category_name: str = "Các loại văn bản khác"
    keep_in_title: bool = False
    heading_regex: str | None = None
    filename_tokens: tuple[str, ...] = ()


# Order = display order in filters/selectors and matching priority where relevant.
DOC_TYPE_SPECS: tuple[DocTypeSpec, ...] = (
    DocTypeSpec(
        code="constitution",
        label_vi="Hiến pháp",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="HIEN_PHAP",
        category_name="Hiến pháp",
        heading_regex=r"^HIEN\s+PHAP(?:\s+(.*))?$",
        filename_tokens=("hien-phap", "hien_phap"),
    ),
    DocTypeSpec(
        code="code",
        label_vi="Bộ luật",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="BO_LUAT",
        category_name="Bộ luật",
        heading_regex=r"^BO\s+LUAT(?:\s+(.*))?$",
        filename_tokens=("bo-luat", "bo_luat"),
    ),
    DocTypeSpec(
        code="law",
        label_vi="Luật",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="LUAT",
        category_name="Luật",
        heading_regex=r"^LUAT(?:\s+(.*))?$",
        filename_tokens=("luat",),
    ),
    DocTypeSpec(
        code="ordinance",
        label_vi="Pháp lệnh",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="PHAP_LENH",
        category_name="Pháp lệnh",
        heading_regex=r"^PHAP\s+LENH(?:\s+(.*))?$",
        filename_tokens=("phap-lenh", "phap_lenh"),
    ),
    DocTypeSpec(
        code="decree_law",
        label_vi="Sắc lệnh",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="SAC_LENH",
        category_name="Sắc lệnh",
        heading_regex=r"^SAC\s+LENH(?:\s+(.*))?$",
        filename_tokens=("sac-lenh", "sac_lenh"),
    ),
    DocTypeSpec(
        code="order",
        label_vi="Lệnh",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="LENH",
        category_name="Lệnh",
        heading_regex=r"^LENH(?:\s+(.*))?$",
        filename_tokens=("lenh-ctn", "lenh_ctn"),
    ),
    DocTypeSpec(
        code="resolution",
        label_vi="Nghị quyết",
        effectivity_warning=False,
        prompt_family="normative",
        category_code="NGHI_QUYET",
        category_name="Nghị quyết",
        heading_regex=r"^NGHI\s+QUYET(?:\s+(.*))?$",
        filename_tokens=("nghi-quyet", "nghi_quyet", "nq-"),
    ),
    DocTypeSpec(
        code="joint_resolution",
        label_vi="Nghị quyết liên tịch",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="NGHI_QUYET_LIEN_TICH",
        category_name="Nghị quyết liên tịch",
        heading_regex=r"^NGHI\s+QUYET\s+LIEN\s+TICH(?:\s+(.*))?$",
        filename_tokens=("nghi-quyet-lien-tich", "nghi_quyet_lien_tich", "nqlt"),
    ),
    DocTypeSpec(
        code="decree",
        label_vi="Nghị định",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="NGHI_DINH",
        category_name="Nghị định",
        heading_regex=r"^NGHI\s+DINH(?:\s+(.*))?$",
        filename_tokens=("nghi-dinh", "nghi_dinh"),
    ),
    DocTypeSpec(
        code="circular",
        label_vi="Thông tư",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="THONG_TU",
        category_name="Thông tư",
        heading_regex=r"^THONG\s+TU(?:\s+(.*))?$",
        filename_tokens=("thong-tu", "thong_tu"),
    ),
    DocTypeSpec(
        code="joint_circular",
        label_vi="Thông tư liên tịch",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="THONG_TU_LIEN_TICH",
        category_name="Thông tư liên tịch",
        heading_regex=r"^THONG\s+TU\s+LIEN\s+TICH(?:\s+(.*))?$",
        filename_tokens=("thong-tu-lien-tich", "thong_tu_lien_tich"),
    ),
    DocTypeSpec(
        code="decision",
        label_vi="Quyết định",
        effectivity_warning=True,
        prompt_family="normative",
        category_code="QUYET_DINH",
        category_name="Quyết định",
        heading_regex=r"^QUYET\s+DINH(?:\s+(.*))?$",
        filename_tokens=("quyet-dinh", "quyet_dinh"),
    ),
    DocTypeSpec(
        code="directive",
        label_vi="Chỉ thị",
        effectivity_warning=False,
        prompt_family="normative",
        category_code="CHI_THI",
        category_name="Chỉ thị",
        heading_regex=r"^CHI\s+THI(?:\s+(.*))?$",
        filename_tokens=("chi-thi", "chi_thi"),
    ),
    DocTypeSpec(
        code="consolidated",
        label_vi="Văn bản hợp nhất",
        effectivity_warning=False,
        prompt_family="normative",
        category_code="VAN_BAN_HOP_NHAT",
        category_name="Văn bản hợp nhất",
        heading_regex=r"^VAN\s+BAN\s+HOP\s+NHAT(?:\s+(.*))?$",
        filename_tokens=("van-ban-hop-nhat", "van_ban_hop_nhat"),
    ),
    DocTypeSpec(
        code="conclusion",
        label_vi="Kết luận",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="KET_LUAN",
        category_name="Kết luận",
        keep_in_title=True,
        heading_regex=r"^KET\s+LUAN(?:\s+(.*))?$",
        filename_tokens=("ket-luan", "ket_luan"),
    ),
    DocTypeSpec(
        code="regulation",
        label_vi="Quy định",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="QUY_DINH",
        category_name="Quy định",
        keep_in_title=True,
        heading_regex=r"^QUY\s+DINH(?:\s+(.*))?$",
        filename_tokens=("quy-dinh", "quy_dinh"),
    ),
    DocTypeSpec(
        code="statute",
        label_vi="Quy chế",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="QUY_CHE",
        category_name="Quy chế",
        keep_in_title=True,
        heading_regex=r"^QUY\s+CHE(?:\s+(.*))?$",
        filename_tokens=("quy-che", "quy_che"),
    ),
    DocTypeSpec(
        code="charter",
        label_vi="Điều lệ",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="DIEU_LE",
        category_name="Điều lệ",
        keep_in_title=True,
        heading_regex=r"^DIEU\s+LE(?:\s+(.*))?$",
        filename_tokens=("dieu-le", "dieu_le"),
    ),
    DocTypeSpec(
        code="program",
        label_vi="Chương trình",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="CHUONG_TRINH",
        category_name="Chương trình",
        keep_in_title=True,
        heading_regex=r"^CHUONG\s+TRINH(?:\s+(.*))?$",
        filename_tokens=("chuong-trinh", "chuong_trinh"),
    ),
    DocTypeSpec(
        code="scheme",
        label_vi="Đề án",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="DE_AN",
        category_name="Đề án",
        keep_in_title=True,
        heading_regex=r"^DE\s+AN(?:\s+(.*))?$",
        filename_tokens=("de-an", "de_an"),
    ),
    DocTypeSpec(
        code="action_plan",
        label_vi="Phương án",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="PHUONG_AN",
        category_name="Phương án",
        keep_in_title=True,
        heading_regex=r"^PHUONG\s+AN(?:\s+(.*))?$",
        filename_tokens=("phuong-an", "phuong_an"),
    ),
    DocTypeSpec(
        code="plan",
        label_vi="Kế hoạch",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="KE_HOACH",
        category_name="Kế hoạch",
        keep_in_title=True,
        heading_regex=r"^KE\s+HOACH(?:\s+(.*))?$",
        filename_tokens=("ke-hoach", "ke_hoach"),
    ),
    DocTypeSpec(
        code="telegram",
        label_vi="Công điện",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="CONG_DIEN",
        category_name="Công điện",
        keep_in_title=True,
        heading_regex=r"^CONG\s+DIEN(?:\s+(.*))?$",
        filename_tokens=("cong-dien", "cong_dien"),
    ),
    DocTypeSpec(
        code="communique",
        label_vi="Thông cáo",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="THONG_CAO",
        category_name="Thông cáo",
        keep_in_title=True,
        heading_regex=r"^THONG\s+CAO(?:\s+(.*))?$",
        filename_tokens=("thong-cao", "thong_cao"),
    ),
    DocTypeSpec(
        code="official_letter",
        label_vi="Công văn",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="CONG_VAN",
        category_name="Công văn",
        heading_regex=r"^CONG\s+VAN(?:\s+(.*))?$",
        filename_tokens=("cong-van", "cong_van"),
    ),
    DocTypeSpec(
        code="notice",
        label_vi="Thông báo",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="THONG_BAO",
        category_name="Thông báo",
        keep_in_title=True,
        heading_regex=r"^THONG\s+BAO(?:\s+(.*))?$",
        filename_tokens=("thong-bao", "thong_bao"),
    ),
    DocTypeSpec(
        code="guideline",
        label_vi="Hướng dẫn",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="HUONG_DAN",
        category_name="Hướng dẫn",
        keep_in_title=True,
        heading_regex=r"^HUONG\s+DAN(?:\s+(.*))?$",
        filename_tokens=("huong-dan", "huong_dan"),
    ),
    DocTypeSpec(
        code="report",
        label_vi="Báo cáo",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="BAO_CAO",
        category_name="Báo cáo",
        keep_in_title=True,
        heading_regex=r"^BAO\s+CAO(?:\s+(.*))?$",
        filename_tokens=("bao-cao", "bao_cao"),
    ),
    DocTypeSpec(
        code="proposal",
        label_vi="Tờ trình",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="TO_TRINH",
        category_name="Tờ trình",
        keep_in_title=True,
        heading_regex=r"^TO\s+TRINH(?:\s+(.*))?$",
        filename_tokens=("to-trinh", "to_trinh"),
    ),
    DocTypeSpec(
        code="minutes",
        label_vi="Biên bản",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="BIEN_BAN",
        category_name="Biên bản",
        keep_in_title=True,
        heading_regex=r"^BIEN\s+BAN(?:\s+(.*))?$",
        filename_tokens=("bien-ban", "bien_ban"),
    ),
    DocTypeSpec(
        code="other",
        label_vi="Văn bản khác",
        effectivity_warning=False,
        prompt_family="administrative",
        category_code="CAC_LOAI_VAN_BAN_KHAC",
        category_name="Các loại văn bản khác",
    ),
)

DOC_TYPE_BY_CODE: dict[str, DocTypeSpec] = {spec.code: spec for spec in DOC_TYPE_SPECS}
DOC_TYPE_LABELS: dict[str, str] = {spec.code: spec.label_vi for spec in DOC_TYPE_SPECS}
STANDARD_CATEGORY_BY_DOC_TYPE: dict[str, tuple[str, str]] = {
    spec.code: (spec.category_code, spec.category_name) for spec in DOC_TYPE_SPECS
}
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
    "ket luan",
    "quy dinh",
    "quy che",
    "dieu le",
    "chuong trinh",
    "de an",
    "phuong an",
    "cong dien",
    "thong cao",
})

# Longer phrases first so "THONG TU LIEN TICH" beats "THONG TU" and "BO LUAT" beats "LUAT".
_HEADING_ORDER: tuple[str, ...] = (
    "consolidated",
    "joint_circular",
    "joint_resolution",
    "constitution",
    "resolution",
    "decree",
    "circular",
    "decision",
    "directive",
    "ordinance",
    "decree_law",
    "order",
    "code",
    "law",
    "telegram",
    "communique",
    "conclusion",
    "regulation",
    "statute",
    "charter",
    "program",
    "scheme",
    "action_plan",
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
    "joint_resolution",
    "constitution",
    "resolution",
    "decree",
    "circular",
    "decision",
    "directive",
    "ordinance",
    "decree_law",
    "order",
    "code",
    "law",
    "telegram",
    "communique",
    "conclusion",
    "regulation",
    "statute",
    "charter",
    "program",
    "scheme",
    "action_plan",
    "official_letter",
    "report",
    "plan",
    "proposal",
    "notice",
    "guideline",
    "minutes",
)

# Document-type codes follow "/" (state documents: "15/2020/NĐ-CP", "64/CĐ-TTg")
# or "<digit>-" (Party documents: "120-KL/TW", "05-NQ/TW"), NEVER "<letters>-"
# which denotes an issuing sub-unit (e.g. "10610/VPCP-PL", "12/2026/QĐ-UBND-SL").
_LAW_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)QH\d*(?:-|$)")
_ORDINANCE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)PL(?:-|/|$)")
_JOINT_RESOLUTION_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)NQLT(?:-|/|$)")
_RESOLUTION_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)NQ(?:-|/|$)")
_ORDER_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)L(?:-|$)")
_DECREE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)(?:NĐ|ND)(?:-|$)")
_CIRCULAR_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)TT(?:-|$)")
_DECISION_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)(?:QĐ|QD)(?:-|/|$)")
_DIRECTIVE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)CT(?:-|/|$)")
_TELEGRAM_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)(?:CĐ|CD)(?:-|$)")
_CONCLUSION_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)KL(?:-|/|$)")
_PROGRAM_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)CTR(?:-|/|$)")
_SCHEME_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)(?:ĐA|DA)(?:-|/|$)")
_ACTION_PLAN_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)PA(?:-|/|$)")
_COMMUNIQUE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)TC(?:-|/|$)")
_STATUTE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)QC(?:-|/|$)")
_REGULATION_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)(?:QYĐ|QYD)(?:-|/|$)")
_LETTER_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)CV(?:-|/|$)")
_REPORT_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)BC(?:-|/|$)")
_SL_NUMBER_RE = re.compile(r"(?:^|\d)(?:/|-)SL(?:$|[-/])")
_PLAN_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)KH(?:-|/|$)")
_PROPOSAL_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)TTR(?:-|/|$)")
_NOTICE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)TB(?:-|_|$)")
_GUIDELINE_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)HD(?:-|/|$)")
_MINUTES_NUMBER_RE = re.compile(r"(?:/|(?<=\d)-)BB(?:-|/|$)")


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
    if _JOINT_RESOLUTION_NUMBER_RE.search(upper):
        return "joint_resolution"
    if _LAW_NUMBER_RE.search(upper):
        return "law"
    if "UBTVQH" in upper or _ORDINANCE_NUMBER_RE.search(upper):
        return "ordinance"
    if _ORDER_NUMBER_RE.search(upper):
        return "order"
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
    if _TELEGRAM_NUMBER_RE.search(upper):
        return "telegram"
    if _NOTICE_NUMBER_RE.search(upper):
        return "notice"
    if _CONCLUSION_NUMBER_RE.search(upper):
        return "conclusion"
    if _REPORT_NUMBER_RE.search(upper):
        return "report"
    if _PLAN_NUMBER_RE.search(upper):
        return "plan"
    if _PROGRAM_NUMBER_RE.search(upper):
        return "program"
    if _SCHEME_NUMBER_RE.search(upper):
        return "scheme"
    if _ACTION_PLAN_NUMBER_RE.search(upper):
        return "action_plan"
    if _COMMUNIQUE_NUMBER_RE.search(upper):
        return "communique"
    if _STATUTE_NUMBER_RE.search(upper):
        return "statute"
    if _REGULATION_NUMBER_RE.search(upper):
        return "regulation"
    if _GUIDELINE_NUMBER_RE.search(upper):
        return "guideline"
    if _MINUTES_NUMBER_RE.search(upper):
        return "minutes"
    if "/VPCP" in upper or "/TTG-" in upper or _LETTER_NUMBER_RE.search(upper):
        return "official_letter"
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
