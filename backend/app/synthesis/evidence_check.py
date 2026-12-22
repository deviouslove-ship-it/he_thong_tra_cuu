"""Check support for the requested answer separately from search ranking."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from ..documents.doc_types import DOC_TYPE_LABELS
from ..storage.query_intent import QueryPlan, plan_query
from ..vietnamese_nlp.legal_citation_parser import reference_document_number
from ..vietnamese_nlp.unicode_norm import canonical_document_number, fold_text, normalize_text
from .focus import QuestionFocus, analyze_question, aspects_in

_TYPE_LABELS = frozenset(fold_text(label) for label in DOC_TYPE_LABELS.values())
_RATE_CUE = re.compile(r"\b(?:thue suat|lai suat|ty le phan tram)\b")
_PERCENT = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|phan tram\b)")


def _rate_topic(focus: QuestionFocus, cue: str) -> str:
    """Prefer the name attached to the requested rate over other query qualifiers."""
    # analyze_question can remove "tỷ lệ" as a numeric aspect.
    marker = cue.removeprefix("ty le ")
    other: list[str] = []
    for subject in focus.subject:
        phrase = fold_text(subject).removeprefix("muc ")
        before, match, after = phrase.partition(marker)
        if match:
            name = after.strip() or before.strip()
            if name:
                return name
        elif phrase not in _TYPE_LABELS and len(phrase.split()) >= 2:
            other.append(phrase)
    return max(other, key=len, default="")


def _supports_rate(focus: QuestionFocus, cue: str, quote: str, heading: str) -> bool:
    """Bind the percentage and the requested rate within one statement."""
    topic = _rate_topic(focus, cue)
    named = re.compile(rf"\b{re.escape(topic)}\b") if topic else None
    label = fold_text(heading)
    heading_matches = cue in label and (named is None or named.search(label) is not None)
    # Keep decimal separators and ordinary PDF line wraps, but not separate list items.
    for part in re.split(r"[;!?•]|\n\s*\n|[.,](?!\d)", quote):
        clause = " ".join(fold_text(part).split())
        for value in _PERCENT.finditer(clause):
            local = clause[max(0, value.start() - 120):value.end() + 120]
            if cue in local and (named is None or named.search(local)):
                return True
            # A headed list may give only the value, or repeat the generic rate.
            # Do not let a heading override an explicitly different rate in the row.
            if heading_matches:
                prefix = clause[:value.start()].strip(" :")
                if not prefix or re.fullmatch(rf"(?:muc )?{cue}(?: la)?", prefix):
                    return True
    return False


def _subject_windows(quote: str, pattern: str) -> Iterator[str]:
    """Keep the original Vietnamese text for the accent-aware aspect matcher."""
    for paragraph in re.split(r"\n\s*\n", quote):
        normalized = normalize_text(paragraph)
        for match in re.finditer(pattern, fold_text(normalized)):
            yield normalized[max(0, match.start() - 240):match.end() + 240]


@dataclass(frozen=True)
class EvidenceCheck:
    plan: QueryPlan
    focus: QuestionFocus

    @classmethod
    def for_question(cls, question: str) -> EvidenceCheck:
        return cls(plan_query(question), analyze_question(question))

    def matches_target(self, item: Mapping[str, Any]) -> bool:
        number = str(item.get("document_number") or "")
        if self.plan.number and canonical_document_number(
            reference_document_number(number) or number
        ) != self.plan.number:
            return False
        intent = self.plan.intent
        if intent.doc_types and item.get("doc_type") not in intent.doc_types:
            return False
        if intent.year and str(item.get("publication_date") or "")[:4] != str(intent.year):
            return False
        if intent.doc_types == ("report",) and self.plan.periods:
            years = set(re.findall(r"\b(?:19|20)\d{2}\b", str(item.get("title") or "")))
            if years and not years.intersection(self.plan.periods):
                return False
        return True

    def supports(self, item: Mapping[str, Any]) -> bool:
        """Require evidence in the clause or heading for the requested aspect."""
        if not self.matches_target(item) or item.get("listing"):
            return False
        question = fold_text(self.plan.question)
        quote = str(item.get("quote_exact") or "")
        heading = str(item.get("heading") or "")
        text = fold_text(quote)
        context = fold_text(f"{heading} {quote}")
        title = fold_text(str(item.get("title") or ""))
        strict = {a.code for a in self.focus.aspects if a.strict}
        duration = re.search(r"\b(?:bao nhieu|may) (ngay|gio|tuan|thang|nam)\b", question)
        if duration:
            if not re.search(rf"\b\d+(?:[,.]\d+)?\s*{duration[1]}\b", text):
                return False
            strict.discard("thoi_han")
        rate = _RATE_CUE.search(question)
        if rate and not _supports_rate(self.focus, rate[0], quote, heading):
            return False
        if strict and not strict.issubset(aspects_in(self.focus, [quote, heading])):
            return False

        # Match the subject independently of generic aspect words. Allow
        # intervening words such as "kỳ" in a report title.
        intent = self.plan.intent
        if intent.doc_types == ("report",):
            issuer = fold_text(str(item.get("issuing_body") or ""))
            context = f"{title} {issuer} {context}"
        subjects = [
            fold_text(s).split() for s in self.focus.subject
            if len(s.split()) >= 2
            and not (self.plan.number and fold_text(s) == "quy dinh gi")
            and fold_text(s) not in _TYPE_LABELS and fold_text(s) not in {
                "van ban moi nhat", "van ban", "bao cao", "de cap", "luat so",
                "van ban so", "van ban gan day nhat",
            }
        ]
        if intent.sort_latest:
            context = f"{title} {fold_text(str(item.get('issuing_body') or ''))}"
            subjects = [s for s in subjects if "moi nhat" not in " ".join(s)]
            if not item.get("publication_date"):
                return False
            if subjects and not any(" ".join(s) in context for s in subjects):
                return False
        if intent.doc_types == ("report",) and self.plan.periods:
            if not any(re.search(rf"\b{y}\b", context) for y in self.plan.periods):
                return False
        if self.plan.number and re.search(r"\b(?:sua doi|bo sung|thay the)\b", question):
            return bool(re.search(r"\b(?:sua doi|bo sung|thay the)\b", context))
        if (strict or duration or intent.doc_types or self.plan.number) and subjects:
            tokens = set(re.findall(r"[a-z0-9]+", context))
            # A city or a short legal subject is often a separate two-word phrase.
            # A longer matching topic cannot compensate for the wrong city.
            if duration or (intent.doc_types and not intent.sort_latest):
                required = subjects
            else:
                required = [max(subjects, key=len)]
            for subject in required:
                if len(subject) == 2 and not (intent.doc_types or duration):
                    continue
                if len(tokens.intersection(subject)) < len(set(subject)) * 0.75:
                    return False
                if strict and len(subject) >= 3:
                    # A bag of words from unrelated paragraphs or table rows cannot
                    # support a legal condition. Check the subject and aspect together.
                    anchors = [
                        r"\s+".join(map(re.escape, words[i:i + 3]))
                        for words in subjects for i in range(len(words) - 2)
                    ]
                    if len(subjects) == 1 and len(subject) <= 4:
                        anchors = [r"\s+".join(map(re.escape, subject))]
                    pattern = r"\b(?:" + "|".join(anchors) + r")\b"
                    if re.search(pattern, fold_text(heading)):
                        continue
                    if not any(
                        strict.issubset(aspects_in(self.focus, [window, heading]))
                        and len(set(subject).intersection(re.findall(
                            r"[a-z0-9]+", fold_text(f"{heading} {window}")
                        ))) >= len(set(subject)) * 0.75
                        for window in _subject_windows(quote, pattern)
                    ):
                        return False
        return True
