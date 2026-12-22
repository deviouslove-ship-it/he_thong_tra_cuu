"""Bind land-use time questions to the qualifying article and the dated clause."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..vietnamese_nlp.unicode_norm import fold_text

_DATE = r"ngay (\d{1,2}) thang (\d{1,2}) nam (\d{4})"
_PERIOD = re.compile(
    rf"su dung (?:dat )?(?:on dinh )?(?:tu (?:{_DATE} den )?)?truoc {_DATE}\b"
)
_NO_PAPERS = re.compile(r"\bkhong (?:co )?(?:cac )?giay to\b")


def _text(raw: str) -> str:
    return " ".join(fold_text(raw).split())


def _period(text: str) -> tuple[date | None, date] | None:
    match = _PERIOD.search(_text(text))
    if not match:
        return None
    d, m, y, day, month, year = match.groups()
    try:
        start = date(int(y), int(m), int(d)) if y else None
        end = date(int(year), int(month), int(day))
    except ValueError:
        return None
    return (start, end) if start is None or start < end else None


@dataclass(frozen=True)
class LandUseQuestion:
    year: int | None
    transition: bool = False

    @classmethod
    def parse(cls, question: str) -> LandUseQuestion | None:
        q = _text(question)
        if "cap giay chung nhan" not in q or "su dung dat" not in q:
            return None
        if "ho so" in q and re.search(r"\b(?:da (?:duoc )?tiep nhan|chuyen tiep)\b", q):
            return cls(None, transition=True)
        if ("ho gia dinh" not in q or not _NO_PAPERS.search(q)
                or not re.search(r"\b(?:moc thoi gian|thoi diem) su dung dat\b", q)
                or re.search(r"\b(?:boi thuong|thu hoi dat|dat nong nghiep)\b", q)):
            return None
        year = re.search(r"su dung dat (?:on dinh )?(?:tu )?(?:nam )?((?:19|20)\d{2})\b", q)
        return cls(int(year[1]) if year else None)

    @property
    def keywords(self) -> str:
        if self.transition:
            return "hồ sơ, cấp giấy chứng nhận quyền sử dụng đất, tiếp nhận, hiệu lực thi hành"
        return "hộ gia đình, sử dụng đất, cấp giấy chứng nhận"

    def select(self, items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Use only hydrated evidence. The no-papers qualifier can span several PDF lines."""
        articles = {
            i["node_id"]: _text(i["quote_exact"]) for i in items if i.get("node_type") == "article"
        }
        matches = []
        periods: dict[str, list[tuple[bool, date, dict[str, Any]]]] = {}
        for item in items:
            if item.get("node_type") != "clause" or item.get("listing"):
                continue
            text = _text(item["quote_exact"])
            if "cap giay chung nhan" not in text or "su dung dat" not in text:
                continue
            if self.transition:
                required = ("ho so", "tiep nhan", "co hieu luc", "chua", "tiep tuc")
                if all(t in text for t in required):
                    matches.append({**item, "tier": "direct"})
                continue
            heading = articles.get(item.get("parent_id", ""), "")
            if "cap giay chung nhan" not in heading or not _NO_PAPERS.search(heading):
                continue
            if "ho gia dinh" not in text or "khong co tranh chap" not in text:
                continue
            period = _period(text)
            if not period:
                continue
            start, end = period
            # A year is an interval, never a guessed day. Prefer an overlapping range.
            overlaps = self.year is None or (
                (not start or start.year <= self.year) and date(self.year, 1, 1) < end
            )
            periods.setdefault(item["parent_id"], []).append((overlaps, end, item))
        for group in periods.values():
            # If none overlaps, retain the nearest cutoff for comparison, not an
            # affirmative eligibility decision. Do not cite unrelated earlier ranges.
            group.sort(key=lambda entry: entry[:2], reverse=True)
            for rank, (overlaps, _, item) in enumerate(group):
                if rank and not overlaps:
                    continue
                matches.append({**item, "tier": "direct", "relevance": 1.0, "rank": rank})
        # The operative dates precede the certificate keywords. Keep that part
        # of the original clause visible on the evidence card and in claims.
        for match in matches:
            quote = match["quote_exact"]
            stop = min(len(quote), 520)
            match["excerpt"] = {
                "start": 0, "end": stop, "text": quote[:stop], "truncated_before": False,
                "truncated_after": stop < len(quote), "highlights": [],
            }
        return matches

    def summary(self, label: str, name: str, quote: str, verified: bool, as_of: date) -> str:
        prefix = f"{label}, {name}"
        if not verified:
            prefix += f" (chưa xác minh hiệu lực tại {as_of:%d/%m/%Y})"
        if self.transition:
            return (f"{prefix} nêu quy định chuyển tiếp cho hồ sơ đã tiếp nhận. "
                    "Cần đối chiếu tình trạng giải quyết hồ sơ và các ngoại lệ trong khoản này.")
        period = _period(quote)
        assert period is not None
        start, end = period
        window = (f"từ {start:%d/%m/%Y} đến " if start else "") + f"trước {end:%d/%m/%Y}"
        result = f"{prefix} nêu mốc sử dụng đất {window}."
        if self.year is not None:
            first, last = date(self.year, 1, 1), date(self.year, 12, 31)
            if first >= end or (start and last < start):
                result += f" Năm {self.year} nằm ngoài khoảng này."
            elif last < end and (not start or first >= start):
                result += f" Năm {self.year} nằm trong khoảng này."
            else:
                result += f" Cần biết ngày bắt đầu sử dụng đất trong năm {self.year}."
        else:
            result += " Cần biết thời điểm bắt đầu sử dụng đất để chọn đúng mốc."
        return result + " Riêng mốc thời gian chưa đủ để kết luận được cấp giấy."
