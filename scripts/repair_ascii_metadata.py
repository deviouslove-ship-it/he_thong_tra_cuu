"""Repair ASCII-only (accentless filename-fallback) titles & doc numbers from page-1 verbatim text.

Usage:
    python scripts/repair_ascii_metadata.py --dry-run
    python scripts/repair_ascii_metadata.py --apply

Never invents text: every repaired title comes verbatim from the first usable ``source_pages``
of that document (or from the document's own first substantive heading), and every repaired
``document_number`` (e.g. ``5349/QD-BCA-C06`` -> ``5349/QĐ-BCA-C06``) only switches ``QD``/``ND``
to ``QĐ``/``NĐ`` when that exact accented form appears on page 1.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.audit import append_audit  # noqa: E402
from app.storage.postgres import create_pool  # noqa: E402
from app.storage.security_context import set_system_security_context  # noqa: E402
from app.vietnamese_nlp.unicode_norm import canonical_document_number  # noqa: E402

_VI_DIACRITIC_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
    r"ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ]"
)
_TYPE_STANDALONE_RE = re.compile(
    r"^(LUẬT|NGHỊ ĐỊNH|THÔNG TƯ LIÊN TỊCH|THÔNG TƯ|QUYẾT ĐỊNH|CHỈ THỊ|VĂN BẢN HỢP NHẤT"
    r"|QUY CHẾ|QUY ĐỊNH|KẾ HOẠCH|CHƯƠNG TRÌNH|HƯỚNG DẪN)\s*$",
    re.IGNORECASE,
)
_ATTACH_HEADING_RE = re.compile(
    r"^(?:PHẦN\s+[IVXLC0-9]+[.:]?\s+|PHỤ\s+LỤC(?:\s+[0-9A-ZIVX]+)?|DANH\s+MỤC\b|"
    r"NỘI\s+DUNG\b|BIỂU\s+MẪU\b|MẪU\s+(?:SỐ\s+)?[0-9A-ZĐ\-]+|QUY\s+CHUẨN\b|"
    r"NỘI\s+QUY\b|QUY\s+CHẾ\b|KẾ\s+HOẠCH\b|PHƯƠNG\s+ÁN\b|CHƯƠNG\s+TRÌNH\b|"
    r"HỢP\s+ĐỒNG\b|BIÊN\s+BẢN\b|BÁO\s+CÁO\b|ĐƠN\s+YÊU\s+CẦU\b|"
    r"ĐƠN\s+ĐỀ\s+NGHỊ\b|TỜ\s+KHAI\b|"
    r"(?:THÔNG\s+TƯ|NGHỊ\s+ĐỊNH|QUYẾT\s+ĐỊNH|VĂN\s+BẢN\s+HỢP\s+NHẤT)\s+"
    r"(?:Quy\s+định|Ban\s+hành|Sửa\s+đổi|Hướng\s+dẫn|Về\s+việc|Công\s+bố|Bãi\s+bỏ)\b)",
    re.IGNORECASE,
)
_BODY_START_RE = re.compile(
    r"^(?:Điều\s+1\b|Chương\s+I\b|Căn\s+cứ\b|STT\s+|TT\s+Tên\s+văn\s+bản)",
    re.IGNORECASE,
)
_PROSE_NOT_TITLE_RE = re.compile(
    r"^(?:Thông\s+tư\s+này|Nghị\s+định\s+này|Quyết\s+định\s+này|"
    r"(?:Luật|Thông\s+tư|Nghị\s+định|Quyết\s+định)\s+(?:số\s+)?\d)",
    re.IGNORECASE,
)
_SKIP_HEADER_RE = re.compile(
    r"^(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|Độc\s+lập\s*[-–—]|BỘ\s+[A-ZĐÀ-Ỹ\s]{2,40}$|"
    r"CHÍNH\s+PHỦ$|ỦY\s+BAN\s+NHÂN\s+DÂN|Số\s*:|Hà\s+Nội,\s+ngày|TP\.\s*Hồ\s+Chí\s+Minh|"
    r"_{3,}|-{3,}|={3,}|\*{3,}|Trang\s+\d+)",
    re.IGNORECASE,
)
_STOP_FOLLOW_RE = re.compile(
    r"^(?:Căn\s+cứ\b|Theo\s+|Xét\s+|Điều\s+\d|Chương\s+[IVX0-9]|"
    r"\(Ban\s+hành\s+kèm\s+theo|Ban\s+hành\s+kèm\s+theo|"
    r"\(Kèm\s+theo|Kèm\s+theo|"
    r"National\s+Technical|HÀ\s+NỘI\s*[-–—]|"
    r"I\.\s|II\.\s|A\.\s|B\.\s|1\.\s|PHẦN\s+I\b|BỘ\s+TRƯỞNG|CHÍNH\s+PHỦ|THỦ\s+TƯỚNG|"
    r"Kính\s+gửi|Nơi\s+nhận|Họ\s+và\s+tên|Tên\s+cơ\s+quan|Ngày\s+\d|\(Ngày|STT\b|Số\s*:)",
    re.IGNORECASE,
)
_TABLE_OR_TOC_NOISE_RE = re.compile(
    r"\.{4,}|_{4,}|…{2,}|\b\d{1,4}/\d{4}/[A-ZĐ]{2,}|\b\d{1,2}/\d{1,2}/\d{4}\b|\bnK\b"
)
_TRAILING_TAIL_RE = re.compile(
    r"\s*(?:\((?:Ban\s+hành\s+)?[Kk]èm\s+theo\b.*|\(Ngày\b.*|National\s+[Tt]echnical\b.*|"
    r"HÀ\s+NỘI\s*[-–—]\s*\d{4}.*|STT\b.*)$",
    re.IGNORECASE,
)
_WEAK_SAMPLE_TITLE_RE = re.compile(
    r"^Mẫu\s+(?:số\s+)?[0-9A-ZĐ\-]+\s+(?:ban\s+hành(?:\s+kèm\s+theo)?|kèm\s+theo).*$",
    re.IGNORECASE,
)
_DOC_NUM_ACCENT_RE = re.compile(
    r"\b\d{1,5}(?:/\d{4})?/[A-ZĐ][A-ZĐa-zđ0-9]*(?:-[A-ZĐa-zđ0-9]+)*\b"
)
_KEEP_UPPER = frozenset({
    "TTHC", "BCA", "BXD", "BTC", "BTP", "BQP", "TTg", "CP", "QH", "UBND", "HĐND",
    "QCVN", "TCVN", "PCCC", "CNCH", "CCCD", "CMND", "CSGT", "C06", "XNC", "VBHN",
    "QĐ", "NĐ", "TT", "NQ", "CT", "TP", "CNTT", "VN", "I", "II", "III", "IV", "V",
    "VI", "VII", "VIII", "IX", "X",
})


def has_vietnamese_diacritics(text: str) -> bool:
    return bool(_VI_DIACRITIC_RE.search(text or ""))


def _humanize_all_caps(text: str) -> str:
    """Convert noisy ALL-CAPS headings into clean Vietnamese sentence case, keeping acronyms."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return text
    upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
    if upper_ratio < 0.72:
        return text
    tokens = text.split(" ")
    out: list[str] = []
    for idx, tok in enumerate(tokens):
        bare = tok.strip(".,;:()[]\"'“”-–—")
        if bare.upper() in _KEEP_UPPER or (
            re.fullmatch(r"[A-ZĐ0-9\-/]+", bare) and any(c.isdigit() for c in bare)
        ):
            out.append(tok)
        elif idx == 0:
            out.append(tok[:1].upper() + tok[1:].lower())
        else:
            out.append(tok.lower())
    result = " ".join(out)
    # Restore common proper nouns in Vietnamese legal headings.
    for proper in (
        "Bộ Công an",
        "Bộ Xây dựng",
        "Bộ Tư pháp",
        "Bộ Tài chính",
        "Chính phủ",
        "Thủ tướng Chính phủ",
        "Công an nhân dân",
        "Quốc gia",
        "Việt Nam",
    ):
        result = re.sub(re.escape(proper.lower()), proper, result, flags=re.IGNORECASE)
    return result


def extract_accented_title_from_page(page_text: str) -> str | None:
    """Extract a clean Vietnamese accented title verbatim from page 1 of a document."""
    if not page_text:
        return None
    raw_lines = [unicodedata.normalize("NFC", ln).strip() for ln in page_text.splitlines()]
    lines = [re.sub(r"\s+", " ", ln) for ln in raw_lines if ln.strip()][:45]
    if not lines:
        return None

    # Pass 1: Standalone normative type header ("THÔNG TƯ" / "NGHỊ ĐỊNH" / "QUYẾT ĐỊNH") + subject.
    for idx, line in enumerate(lines):
        if _BODY_START_RE.match(line):
            break
        if not _TYPE_STANDALONE_RE.match(line):
            continue
        subject: list[str] = []
        for follower in lines[idx + 1 : idx + 6]:
            if (
                _STOP_FOLLOW_RE.match(follower)
                or _TABLE_OR_TOC_NOISE_RE.search(follower)
                or follower.startswith(("-", "—", "_"))
            ):
                break
            if _SKIP_HEADER_RE.match(follower):
                continue
            subject.append(_humanize_all_caps(follower))
        if subject:
            merged = re.sub(r"\s+", " ", f"{_humanize_all_caps(line)} {' '.join(subject)}").strip()
            merged = _TRAILING_TAIL_RE.sub("", merged).strip(" .:-–—")
            if (
                has_vietnamese_diacritics(merged)
                and 18 <= len(merged) <= 280
                and not re.search(r"\b1\.\s*(?:Nghị định|Thông tư|Luật|Quyết định)\b", merged, re.I)
            ):
                return merged

    # Pass 2: Appendix / form / TTHC / QCVN heading lines (before body starts).
    for idx, line in enumerate(lines):
        if _BODY_START_RE.match(line):
            break
        if (
            _SKIP_HEADER_RE.match(line)
            or _PROSE_NOT_TITLE_RE.match(line)
            or _TABLE_OR_TOC_NOISE_RE.search(line)
        ):
            continue
        if not _ATTACH_HEADING_RE.match(line):
            continue
        parts = [_humanize_all_caps(line)]
        for follower in lines[idx + 1 : idx + 6]:
            if (
                _STOP_FOLLOW_RE.match(follower)
                or _SKIP_HEADER_RE.match(follower)
                or _BODY_START_RE.match(follower)
                or _PROSE_NOT_TITLE_RE.match(follower)
                or _TABLE_OR_TOC_NOISE_RE.search(follower)
            ):
                break
            if follower.startswith(("-", "—", "_")) or len(follower) > 180:
                break
            f_clean = _humanize_all_caps(follower)
            # Lowercase continuation word when joining multi-line wrapped ALL-CAPS heading.
            if (
                f_clean
                and f_clean[0].isupper()
                and f_clean.split()[0].strip(".,;:()").upper() not in _KEEP_UPPER
                and not f_clean.startswith(("Bộ ", "Chính phủ", "Thủ tướng", "Công an", "Việt Nam"))
                and not parts[-1].endswith((".", ":", ";"))
            ):
                f_clean = f_clean[0].lower() + f_clean[1:]
            parts.append(f_clean)
            if len(" ".join(parts)) >= 180:
                break
        merged = re.sub(r"\s+", " ", " ".join(parts)).strip(" .:-–—")
        merged = _TRAILING_TAIL_RE.sub("", merged).strip(" .:-–—")
        if _WEAK_SAMPLE_TITLE_RE.match(merged):
            continue
        if has_vietnamese_diacritics(merged) and 12 <= len(merged) <= 280:
            return merged

    return None


def find_accented_document_number(current_number: str, page_text: str) -> str | None:
    """Upgrade '5349/QD-BCA-C06' -> '5349/QĐ-BCA-C06' only if page 1 contains the accented form."""
    if not current_number or not page_text:
        return None
    if not re.search(r"/(?:QD|ND)\b|/(?:QD|ND)-", current_number):
        return None
    target_key = canonical_document_number(current_number)
    for match in _DOC_NUM_ACCENT_RE.finditer(page_text):
        cand = match.group(0)
        if canonical_document_number(cand) == target_key and "Đ" in cand and cand != current_number:
            return cand
    return None


async def run(args: argparse.Namespace) -> int:
    dsn = args.database_url or os.getenv("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL is required (or pass --database-url)", file=sys.stderr)
        return 2
    pool = await create_pool(dsn)
    try:
        async with pool.acquire() as conn, conn.transaction(readonly=True):
            await set_system_security_context(conn)
            rows = await conn.fetch(
                """SELECT d.id::text AS document_id,
                          d.document_number,
                          d.title,
                          dv.id::text AS version_id,
                          dv.original_filename,
                          (SELECT sp.text_original
                           FROM source_pages sp
                           WHERE sp.document_version_id = dv.id AND sp.text_quality = 'usable'
                           ORDER BY sp.page_number ASC
                           LIMIT 1) AS page1
                   FROM documents d
                   JOIN LATERAL (
                       SELECT v.id, v.original_filename
                       FROM document_versions v
                       WHERE v.document_id = d.id AND v.retired_at IS NULL
                       ORDER BY (v.review_status = 'approved') DESC, v.version_number DESC
                       LIMIT 1
                   ) dv ON TRUE
                   WHERE d.deleted_at IS NULL"""
            )
        title_updates: list[dict[str, Any]] = []
        number_updates: list[dict[str, Any]] = []
        unresolved_ascii: list[dict[str, Any]] = []

        accented_by_canon: dict[str, str] = {}
        for row in rows:
            doc_num = str(row["document_number"] or "")
            page1 = str(row["page1"] or "")
            better_num = find_accented_document_number(doc_num, page1)
            if better_num:
                accented_by_canon[canonical_document_number(doc_num)] = better_num

        for row in rows:
            title = str(row["title"] or "")
            doc_num = str(row["document_number"] or "")
            page1 = str(row["page1"] or "")
            alpha_only = re.sub(r"[^A-Za-z]", "", title)
            is_ascii_title = len(alpha_only) >= 10 and not has_vietnamese_diacritics(title)
            if is_ascii_title:
                better = extract_accented_title_from_page(page1)
                if better and better != title:
                    title_updates.append(
                        {
                            "document_id": row["document_id"],
                            "document_number": doc_num,
                            "old_title": title,
                            "new_title": better,
                        }
                    )
                else:
                    unresolved_ascii.append(
                        {
                            "document_id": row["document_id"],
                            "document_number": doc_num,
                            "title": title,
                            "has_page1_text": bool(page1.strip()),
                        }
                    )
            better_num = find_accented_document_number(doc_num, page1) or (
                accented_by_canon.get(canonical_document_number(doc_num))
                if re.search(r"/(?:QD|ND)\b|/(?:QD|ND)-", doc_num)
                else None
            )
            if better_num and better_num != doc_num:
                number_updates.append(
                    {
                        "document_id": row["document_id"],
                        "old_number": doc_num,
                        "new_number": better_num,
                    }
                )

        summary: dict[str, Any] = {
            "mode": "apply" if args.apply else "dry_run",
            "title_repairs": len(title_updates),
            "number_repairs": len(number_updates),
            "unresolved_ascii_titles": len(unresolved_ascii),
            "sample_title_repairs": title_updates[:20],
            "sample_number_repairs": number_updates[:20],
            "sample_unresolved": unresolved_ascii[:15],
        }
        if args.report_out:
            Path(args.report_out).write_text(
                json.dumps(
                    {
                        "summary": summary,
                        "title_updates": title_updates,
                        "number_updates": number_updates,
                        "unresolved": unresolved_ascii,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        if not args.apply or (not title_updates and not number_updates):
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        async with pool.acquire() as conn, conn.transaction():
            await set_system_security_context(conn)
            actor_id = await conn.fetchval(
                "SELECT id FROM users ORDER BY created_at ASC LIMIT 1"
            )
            for item in title_updates:
                await conn.execute(
                    "UPDATE documents SET title = $2 WHERE id = $1",
                    UUID(item["document_id"]),
                    item["new_title"],
                )
            for item in number_updates:
                await conn.execute(
                    "UPDATE documents SET document_number = $2 WHERE id = $1",
                    UUID(item["document_id"]),
                    item["new_number"],
                )
            if actor_id is not None:
                await append_audit(
                    conn,
                    principal_id=actor_id,
                    action="admin.repair_ascii_metadata",
                    target_type="documents",
                    target_id="bulk_repair_ascii_metadata",
                    metadata={
                        "title_repairs": len(title_updates),
                        "number_repairs": len(number_updates),
                        "sample_numbers": [u["document_number"] for u in title_updates[:20]],
                    },
                )
        async with pool.acquire() as conn:
            await conn.execute("ANALYZE documents")
        summary["applied"] = True
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    finally:
        await pool.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report-out", default=None)
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
