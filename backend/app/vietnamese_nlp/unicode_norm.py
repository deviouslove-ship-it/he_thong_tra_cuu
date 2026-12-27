"""Versioned Vietnamese normalization.

`text_original` is never mutated by this module.  The functions return derived
texts and an explicit offset map for a future indexer.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

NORMALIZER_REVISION = "vietnamese-tone-v4"


# Deliberately reviewable table for Vietnamese old-style -> new-style tone placement
# on oa/oe/uy syllables (plus "kì/kỳ" required by Search v1). Intentionally excludes
# ambiguous i/y pairs like "lí/lý" so proper nouns and existing boundaries stay intact.
_TONE_MAP = {
    "hoà": "hòa",
    "hoá": "hóa",
    "hoả": "hỏa",
    "hoã": "hõa",
    "hoạ": "họa",
    "toà": "tòa",
    "toá": "tóa",
    "toả": "tỏa",
    "toã": "tõa",
    "toạ": "tọa",
    "khoá": "khóa",
    "khoả": "khỏa",
    "khoạ": "khọa",
    "thoả": "thỏa",
    "loà": "lòa",
    "loá": "lóa",
    "loả": "lỏa",
    "loã": "lõa",
    "loạ": "lọa",
    "xoá": "xóa",
    "xoà": "xòa",
    "xoả": "xỏa",
    "xoã": "xõa",
    "khoẻ": "khỏe",
    "xoè": "xòe",
    "hoè": "hòe",
    "loè": "lòe",
    "thuý": "thúy",
    "thuỳ": "thùy",
    "thuỷ": "thủy",
    "thuỹ": "thũy",
    "thuỵ": "thụy",
    "tuý": "túy",
    "tuỳ": "tùy",
    "tuỷ": "tủy",
    "tuỹ": "tũy",
    "tuỵ": "tụy",
    "huý": "húy",
    "huỳ": "hùy",
    "huỷ": "hủy",
    "huỹ": "hũy",
    "huỵ": "hụy",
    "uý": "úy",
    "uỳ": "ùy",
    "uỷ": "ủy",
    "uỹ": "ũy",
    "uỵ": "ụy",
    "luý": "lúy",
    "luỳ": "lùy",
    "luỷ": "lủy",
    "luỹ": "lũy",
    "luỵ": "lụy",
    "nguý": "ngúy",
    "nguỳ": "ngùy",
    "nguỷ": "ngủy",
    "nguỹ": "ngũy",
    "nguỵ": "ngụy",
    "kì": "kỳ",
}
_TONE_RE = re.compile(r"\b(?:" + "|".join(map(re.escape, _TONE_MAP)) + r")\b", re.I)


def unicode_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _normalize_tone_spelling(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        source = match.group(0)
        target = _TONE_MAP[source.lower()]
        if source.isupper():
            return target.upper()
        if source[0].isupper():
            target = target[0].upper() + target[1:]
        return target

    return _TONE_RE.sub(replace, text)


def normalize_text(text: str) -> str:
    normalized = _normalize_tone_spelling(unicode_nfc(text))
    return re.sub(r"[ \t]+", " ", normalized).strip()


@lru_cache(maxsize=1024)
def _fold_character(char: str) -> str:
    # Cache individual Unicode characters only, never a query or document.
    if char in "đĐ":
        return "d" if char == "đ" else "D"
    decomposed = unicodedata.normalize("NFD", char)
    return "".join(part for part in decomposed if unicodedata.category(part) != "Mn")


def fold_text(text: str) -> str:
    """Remove accents while preserving the original character `đ` as `d`."""

    value = normalize_text(text)
    if value.isascii():
        return value.casefold()
    return "".join(map(_fold_character, value)).casefold()


def canonical_document_number(value: str) -> str:
    """Return a search key without destroying the source number."""

    raw = re.sub(r"[\ufffe\uffff]\s*(?=[A-ZĐÀ-Ỹa-zđà-ỹ])", "-", value or "")
    raw = re.sub(r"[\u200b\u200c\u200d\u2060\ufeff\ufffe\uffff]", "", raw)
    raw = fold_text(raw)
    raw = raw.replace("–", "-").replace("—", "-")
    raw = re.sub(r"\s+", "", raw)
    raw = re.sub(r"-{2,}", "-", raw)
    return raw.strip(".-/")
