"""Document classification levels and user security clearance helpers.

Legal hierarchy (Luật Bảo vệ bí mật nhà nước 117/2025/QH15 & NĐ 63/2026/NĐ-CP):
  0 = THUONG     (Thường / Nội bộ)
  1 = MAT        (Mật — 10 năm)
  2 = TOI_MAT    (Tối mật — 20 năm)
  3 = TUYET_MAT  (Tuyệt mật — 30 năm, highest)
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum


class ClassificationLevel(StrEnum):
    THUONG = "THUONG"
    MAT = "MAT"
    TOI_MAT = "TOI_MAT"
    TUYET_MAT = "TUYET_MAT"


CLASSIFICATION_RANKS: dict[str, int] = {
    ClassificationLevel.THUONG.value: 0,
    ClassificationLevel.MAT.value: 1,
    ClassificationLevel.TOI_MAT.value: 2,
    ClassificationLevel.TUYET_MAT.value: 3,
}

RANK_TO_CLASSIFICATION: dict[int, str] = {
    rank: level for level, rank in CLASSIFICATION_RANKS.items()
}

CLASSIFICATION_LABELS_VI: dict[str, str] = {
    ClassificationLevel.THUONG.value: "Thường",
    ClassificationLevel.MAT.value: "Mật",
    ClassificationLevel.TOI_MAT.value: "Tối mật",
    ClassificationLevel.TUYET_MAT.value: "Tuyệt mật",
}

DEFAULT_PROTECTION_YEARS: dict[int, int | None] = {
    0: None,
    1: 10,
    2: 20,
    3: 30,
}

_LEGACY_ALIASES: dict[str, str] = {
    "": ClassificationLevel.THUONG.value,
    "INTERNAL": ClassificationLevel.THUONG.value,
    "PUBLIC": ClassificationLevel.THUONG.value,
    "NORMAL": ClassificationLevel.THUONG.value,
    "THUONG": ClassificationLevel.THUONG.value,
    "THƯỜNG": ClassificationLevel.THUONG.value,
    "MAT": ClassificationLevel.MAT.value,
    "MẬT": ClassificationLevel.MAT.value,
    "TOI_MAT": ClassificationLevel.TOI_MAT.value,
    "TỐI MẬT": ClassificationLevel.TOI_MAT.value,
    "TUYET_MAT": ClassificationLevel.TUYET_MAT.value,
    "TUYỆT MẬT": ClassificationLevel.TUYET_MAT.value,
}


def normalize_classification(
    level: str | None = None,
    rank: int | None = None,
    *,
    allow_legacy: bool = True,
) -> tuple[str, int]:
    """Validate and normalize (classification_level, classification_rank)."""
    resolved_level: str | None = None
    if level is not None:
        raw = level.strip().upper().replace("-", "_").replace(" ", "_")
        if raw in CLASSIFICATION_RANKS:
            resolved_level = raw
        elif allow_legacy and level.strip().upper() in _LEGACY_ALIASES:
            resolved_level = _LEGACY_ALIASES[level.strip().upper()]
        else:
            raise ValueError("INVALID_CLASSIFICATION")

    if rank is not None:
        if (
            not isinstance(rank, int)
            or isinstance(rank, bool)
            or rank not in RANK_TO_CLASSIFICATION
        ):
            raise ValueError("INVALID_CLASSIFICATION")
        rank_level = RANK_TO_CLASSIFICATION[rank]
        if resolved_level is not None and resolved_level != rank_level:
            raise ValueError("INVALID_CLASSIFICATION")
        return rank_level, rank

    if resolved_level is None:
        return ClassificationLevel.THUONG.value, 0
    return resolved_level, CLASSIFICATION_RANKS[resolved_level]


def rank_of(level: str | None) -> int:
    _, rank = normalize_classification(level=level)
    return rank


def level_of(rank: int) -> str:
    level, _ = normalize_classification(rank=rank)
    return level


def default_protect_until(rank: int, base_date: date | None) -> date | None:
    years = DEFAULT_PROTECTION_YEARS.get(rank)
    if years is None or base_date is None:
        return None
    try:
        return base_date.replace(year=base_date.year + years)
    except ValueError:
        # Feb 29 -> Feb 28 in non-leap year.
        return base_date.replace(year=base_date.year + years, day=28)
