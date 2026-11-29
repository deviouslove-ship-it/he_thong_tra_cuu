export type ConflictHighlightKind = "ai" | "numeric" | "polarity" | "authority" | "overlap";

export interface HighlightSegment {
  text: string;
  kind?: ConflictHighlightKind;
  label?: string;
}

export interface ConflictHighlightResult {
  segments: HighlightSegment[];
  kindsUsed: ConflictHighlightKind[];
}

export interface AiScreenSummaryInfo {
  summary: string;
  verified: boolean;
  confidence: number | null;
}

export const CONFLICT_HIGHLIGHT_LEGEND: Record<
  ConflictHighlightKind,
  { label: string; className: string }
> = {
  ai: { label: "Trích dẫn AI xác định mâu thuẫn", className: "conflict-hl conflict-hl-ai" },
  numeric: { label: "Thời hạn / ngưỡng số liệu", className: "conflict-hl conflict-hl-numeric" },
  polarity: { label: "Nghĩa vụ / cấm / cho phép", className: "conflict-hl conflict-hl-polarity" },
  authority: { label: "Cơ quan có thẩm quyền", className: "conflict-hl conflict-hl-authority" },
  overlap: { label: "Cụm nội dung trùng lặp", className: "conflict-hl conflict-hl-overlap" },
};

const POLARITY_CUES = [
  "nghiêm cấm",
  "không được phép",
  "không được",
  "cấm",
  "được phép",
  "có quyền",
  "bắt buộc",
  "có trách nhiệm",
  "phải",
];

const OVERLAP_STOPWORDS = new Set([
  "của",
  "và",
  "các",
  "theo",
  "quy",
  "định",
  "tại",
  "về",
  "cho",
  "trong",
  "trên",
  "dưới",
  "với",
  "này",
  "đó",
  "là",
  "có",
  "được",
  "không",
  "hoặc",
  "như",
  "sau",
  "đây",
  "nghị",
  "thông",
  "tư",
  "luật",
  "điều",
  "khoản",
  "điểm",
  "ngày",
  "tháng",
  "năm",
  "chính",
  "phủ",
]);

interface SpanCandidate {
  start: number;
  end: number;
  kind: ConflictHighlightKind;
  priority: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function foldVietnamese(input: string): string {
  return input
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase();
}

function escapeRegExp(literal: string): string {
  return literal.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function findDirectMatches(
  text: string,
  phrase: string,
  kind: ConflictHighlightKind,
  priority: number,
  out: SpanCandidate[],
): boolean {
  const trimmed = phrase.trim();
  if (trimmed.length < 2) return false;
  const pattern = trimmed
    .split(/\s+/)
    .map(escapeRegExp)
    .join("\\s+");
  const re = new RegExp(pattern, "giu");
  let matched = false;
  let match: RegExpExecArray | null = re.exec(text);
  while (match !== null) {
    if (match[0].length > 0) {
      out.push({
        start: match.index,
        end: match.index + match[0].length,
        kind,
        priority,
      });
      matched = true;
    }
    if (match.index === re.lastIndex) {
      re.lastIndex += 1;
    }
    match = re.exec(text);
  }
  return matched;
}

/** Match a possibly unaccented phrase (e.g. legacy DB authority) against accented source text. */
function findFoldedMatches(
  text: string,
  phrase: string,
  kind: ConflictHighlightKind,
  priority: number,
  out: SpanCandidate[],
): void {
  const foldedPhrase = foldVietnamese(phrase).replace(/\s+/g, " ").trim();
  if (foldedPhrase.length < 4) return;
  const charMap: number[] = [];
  let foldedText = "";
  for (let i = 0; i < text.length; i += 1) {
    const piece = foldVietnamese(text[i]);
    for (let j = 0; j < piece.length; j += 1) {
      foldedText += piece[j];
      charMap.push(i);
    }
  }
  const re = new RegExp(
    foldedPhrase
      .split(" ")
      .map(escapeRegExp)
      .join("\\s+"),
    "gi",
  );
  let match: RegExpExecArray | null = re.exec(foldedText);
  while (match !== null) {
    const startIdx = charMap[match.index];
    const endIdx = charMap[match.index + match[0].length - 1];
    if (startIdx !== undefined && endIdx !== undefined && endIdx >= startIdx) {
      out.push({
        start: startIdx,
        end: endIdx + 1,
        kind,
        priority,
      });
    }
    if (match.index === re.lastIndex) {
      re.lastIndex += 1;
    }
    match = re.exec(foldedText);
  }
}

function readRawTextItems(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const results: string[] = [];
  for (const item of value) {
    if (isRecord(item) && typeof item.raw_text === "string" && item.raw_text.trim()) {
      results.push(item.raw_text.trim());
    }
  }
  return results;
}

function readStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string" && item.trim().length > 0);
}

function findSharedOverlapSpans(
  text: string,
  otherText: string,
  out: SpanCandidate[],
): void {
  const otherFolded = foldVietnamese(otherText);
  const tokenRe = /[0-9A-Za-zÀ-ỹĐđ]+/gu;
  const tokens: Array<{ raw: string; folded: string; start: number; end: number }> = [];
  let m: RegExpExecArray | null = tokenRe.exec(text);
  while (m !== null) {
    tokens.push({
      raw: m[0],
      folded: foldVietnamese(m[0]),
      start: m.index,
      end: m.index + m[0].length,
    });
    m = tokenRe.exec(text);
  }
  let idx = 0;
  while (idx < tokens.length - 1) {
    const t1 = tokens[idx];
    const t2 = tokens[idx + 1];
    const meaningful =
      !OVERLAP_STOPWORDS.has(t1.raw.toLowerCase()) ||
      !OVERLAP_STOPWORDS.has(t2.raw.toLowerCase());
    if (!meaningful) {
      idx += 1;
      continue;
    }
    let endIdx = idx + 1;
    let phrase = `${t1.folded} ${t2.folded}`;
    if (!otherFolded.includes(phrase)) {
      idx += 1;
      continue;
    }
    while (endIdx + 1 < tokens.length && endIdx - idx < 8) {
      const nextPhrase = `${phrase} ${tokens[endIdx + 1].folded}`;
      if (otherFolded.includes(nextPhrase)) {
        phrase = nextPhrase;
        endIdx += 1;
      } else {
        break;
      }
    }
    if (tokens[endIdx].end - tokens[idx].start >= 8) {
      out.push({
        start: tokens[idx].start,
        end: tokens[endIdx].end,
        kind: "overlap",
        priority: 5,
      });
    }
    idx = endIdx + 1;
  }
}

export function extractAiScreenSummary(
  signalsJson: Record<string, unknown> | undefined | null,
): AiScreenSummaryInfo | null {
  if (!isRecord(signalsJson)) return null;
  const aiScreen = signalsJson.ai_screen;
  if (!isRecord(aiScreen)) return null;
  const summary = typeof aiScreen.summary_vi === "string" ? aiScreen.summary_vi.trim() : "";
  if (!summary) return null;
  return {
    summary,
    verified: Boolean(aiScreen.verified),
    confidence: typeof aiScreen.confidence === "number" ? aiScreen.confidence : null,
  };
}

export function buildConflictHighlights(
  text: string | null | undefined,
  signalsJson: Record<string, unknown> | undefined | null,
  side: "a" | "b",
  otherText?: string | null,
  findingType?: string,
): ConflictHighlightResult {
  if (!text) {
    return { segments: [], kindsUsed: [] };
  }
  const candidates: SpanCandidate[] = [];
  const signalsRecord = isRecord(signalsJson) ? signalsJson : {};
  const signalCodes = new Set(readStringArray(signalsRecord.signals));

  // 1. AI verbatim quote (highest priority)
  const aiScreen = isRecord(signalsRecord.ai_screen) ? signalsRecord.ai_screen : null;
  const aiQuoteKey = side === "a" ? "quote_a" : "quote_b";
  if (aiScreen && typeof aiScreen[aiQuoteKey] === "string") {
    const quote = aiScreen[aiQuoteKey].trim();
    if (quote.length >= 6) {
      const matched = findDirectMatches(text, quote, "ai", 1, candidates);
      if (!matched) {
        findFoldedMatches(text, quote, "ai", 1, candidates);
      }
    }
  }

  // 2. Deadlines & numeric thresholds
  const deadlines = readRawTextItems(
    signalsRecord[side === "a" ? "deadlines_a" : "deadlines_b"],
  );
  const amounts = readRawTextItems(
    signalsRecord[side === "a" ? "amounts_a" : "amounts_b"],
  );
  if (
    signalCodes.has("deadline_divergence") ||
    signalCodes.has("numeric_threshold_divergence") ||
    deadlines.length > 0 ||
    amounts.length > 0
  ) {
    for (const phrase of [...deadlines, ...amounts]) {
      findDirectMatches(text, phrase, "numeric", 2, candidates);
    }
  }

  // 3. Deontic polarity cues
  if (signalCodes.has("deontic_polarity_conflict")) {
    for (const cue of POLARITY_CUES) {
      const re = new RegExp(`(?<![\\p{L}\\p{N}])${escapeRegExp(cue)}(?![\\p{L}\\p{N}])`, "giu");
      let match: RegExpExecArray | null = re.exec(text);
      while (match !== null) {
        candidates.push({
          start: match.index,
          end: match.index + match[0].length,
          kind: "polarity",
          priority: 3,
        });
        match = re.exec(text);
      }
    }
  }

  // 4. Authority divergence phrases
  if (signalCodes.has("authority_divergence")) {
    const authorities = readStringArray(
      signalsRecord[side === "a" ? "authorities_a" : "authorities_b"],
    );
    for (const auth of authorities) {
      const matched = findDirectMatches(text, auth, "authority", 4, candidates);
      if (!matched) {
        findFoldedMatches(text, auth, "authority", 4, candidates);
      }
    }
  }

  // 5. Fallback for overlap findings so users immediately see matching text
  if (candidates.length === 0 && findingType === "overlap" && otherText) {
    findSharedOverlapSpans(text, otherText, candidates);
  }

  if (candidates.length === 0) {
    return { segments: [{ text }], kindsUsed: [] };
  }

  // Resolve overlapping spans: higher priority (lower number) and longer spans win.
  candidates.sort((a, b) => {
    if (a.priority !== b.priority) return a.priority - b.priority;
    if (b.end - b.start !== a.end - a.start) return b.end - b.start - (a.end - a.start);
    return a.start - b.start;
  });

  const accepted: SpanCandidate[] = [];
  for (const span of candidates) {
    const overlaps = accepted.some((kept) => span.start < kept.end && span.end > kept.start);
    if (!overlaps) {
      accepted.push(span);
    }
  }
  accepted.sort((a, b) => a.start - b.start);

  const segments: HighlightSegment[] = [];
  const kindsSet = new Set<ConflictHighlightKind>();
  let cursor = 0;
  for (const span of accepted) {
    if (span.start > cursor) {
      segments.push({ text: text.slice(cursor, span.start) });
    }
    segments.push({
      text: text.slice(span.start, span.end),
      kind: span.kind,
      label: CONFLICT_HIGHLIGHT_LEGEND[span.kind].label,
    });
    kindsSet.add(span.kind);
    cursor = span.end;
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor) });
  }

  return {
    segments,
    kindsUsed: Array.from(kindsSet),
  };
}
