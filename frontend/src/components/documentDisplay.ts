import type { ComprehensiveDocument, ComprehensiveItem } from "../api/client";
import type {
  AnswerDocument,
  ClassificationLevel,
  DocumentRelation,
  EffectivityView,
  EvidenceRef,
  Excerpt,
} from "../types";

/** One clause of a document card, whatever page produced it (chat or search). */
export interface DocClauseView {
  key: string;
  label: string;
  heading?: string | null;
  page?: number | null;
  viewerUrl?: string;
  pageStart?: number | null;
  pageEnd?: number | null;
  tier: string;
  match: string;
  matchedTerms: string[];
  excerpt: Excerpt;
  fullText?: string;
  sameAsLabel?: string;
  alsoMatched: string[];
  originalUrl?: string | null;
  topics: string[];
  effectivity?: EffectivityView | null;
  /** Quote is OCR text of a scanned page (reviewed); the scan is the original. */
  ocr?: boolean;
}

export interface DocView {
  key: string;
  docType?: string;
  docTypeLabel: string;
  kindLabel?: string | null;
  number?: string | null;
  title: string;
  issuingBody?: string | null;
  publicationDate?: string | null;
  sourceFormat: string;
  originalFilename?: string | null;
  originalUrl?: string | null;
  role: string;
  relations: DocumentRelation[];
  effectivity?: EffectivityView | null;
  classificationLevel?: ClassificationLevel;
  classificationRank?: number;
  clauses: DocClauseView[];
  moreClauses: number;
}

export const DOC_TYPE_LABELS: Record<string, string> = {
  constitution: "Hiến pháp",
  code: "Bộ luật",
  law: "Luật",
  ordinance: "Pháp lệnh",
  decree_law: "Sắc lệnh",
  order: "Lệnh",
  resolution: "Nghị quyết",
  joint_resolution: "Nghị quyết liên tịch",
  decree: "Nghị định",
  circular: "Thông tư",
  joint_circular: "Thông tư liên tịch",
  decision: "Quyết định",
  directive: "Chỉ thị",
  consolidated: "Văn bản hợp nhất",
  conclusion: "Kết luận",
  regulation: "Quy định",
  statute: "Quy chế",
  charter: "Điều lệ",
  program: "Chương trình",
  scheme: "Đề án",
  action_plan: "Phương án",
  plan: "Kế hoạch",
  telegram: "Công điện",
  communique: "Thông cáo",
  official_letter: "Công văn",
  notice: "Thông báo",
  guideline: "Hướng dẫn",
  report: "Báo cáo",
  proposal: "Tờ trình",
  minutes: "Biên bản",
  other: "Văn bản khác",
};

export const DOC_TYPE_CODES: readonly string[] = Object.keys(DOC_TYPE_LABELS);

export const ALLOWED_DOC_TYPES: ReadonlySet<string> = new Set(DOC_TYPE_CODES);

export const EFFECTIVITY_WARNING_DOC_TYPES: ReadonlySet<string> = new Set([
  "constitution",
  "code",
  "law",
  "ordinance",
  "decree_law",
  "order",
  "joint_resolution",
  "decree",
  "circular",
  "joint_circular",
  "decision",
]);

export function requiresEffectivityWarning(docType?: string | null): boolean {
  if (!docType) return false;
  return EFFECTIVITY_WARNING_DOC_TYPES.has(docType.trim().toLowerCase());
}

export function guessUploadMetaFromFilename(filename: string): {
  title?: string;
  doc_type?: string;
  document_number?: string;
} {
  const stem = filename.replace(/\.(pdf|docx?|txt)$/i, "").trim();
  if (!stem) return {};
  let docNumber: string | undefined;
  const withYear = /(?:^|[^0-9])(\d{1,5}[a-z]?)[/\-_](\d{4})[/\-_]([A-Za-zĐđ0-9]+(?:[-_][A-Za-zĐđ0-9]+)*)/i.exec(stem);
  if (withYear) {
    const tail = withYear[3]
      .replace(/_+/g, "-")
      .toUpperCase()
      .replace(/^ND(?=-|$)/, "NĐ")
      .replace(/^QD(?=-|$)/, "QĐ")
      .replace(/-HDND$/, "-HĐND");
    docNumber = `${withYear[1]}/${withYear[2]}/${tail}`;
  } else {
    const noYear = /(?:^|[^0-9])(\d{1,5})[/\-_](QĐ|QD|TT|NĐ|ND|NQLT|NQ|CT|CĐ|CD|KL|CV|VPCP|TTg|BC|KH|CTr|ĐA|DA|PA|TC|QC|TTr|TB|HD|BB|SL|L)[-_]([A-Za-zĐđ0-9\-_]+)/i.exec(stem);
    if (noYear) {
      const code = noYear[2].toUpperCase().replace("QD", "QĐ").replace("ND", "NĐ").replace("CD", "CĐ");
      const tail = noYear[3].replace(/_+/g, "-").toUpperCase();
      docNumber = `${noYear[1]}/${code}-${tail}`;
    }
  }
  const upperNum = (docNumber ?? "").toUpperCase();
  const foldedStem = stem.toLowerCase();
  let docType: string | undefined;
  if (upperNum.includes("VBHN")) docType = "consolidated";
  else if (upperNum.includes("TTLT")) docType = "joint_circular";
  else if (/(?:\/|\d-)NQLT(?:-|$)/.test(upperNum)) docType = "joint_resolution";
  else if (/(?:\/|\d-)QH\d*(?:-|$)/.test(upperNum)) docType = "law";
  else if (upperNum.includes("UBTVQH") || /(?:\/|\d-)PL(?:-|$)/.test(upperNum)) docType = "ordinance";
  else if (/(?:\/|\d-)L(?:-|$)/.test(upperNum)) docType = "order";
  else if (/(?:\/|\d-)NQ(?:-|$)/.test(upperNum)) docType = "resolution";
  else if (/(?:\/|\d-)(?:NĐ|ND)(?:-|$)/.test(upperNum)) docType = "decree";
  else if (/(?:\/|\d-)TTR(?:-|$)/.test(upperNum)) docType = "proposal";
  else if (/(?:\/|\d-)TT(?:-|$)/.test(upperNum)) docType = "circular";
  else if (/(?:\/|\d-)(?:QĐ|QD)(?:-|$)/.test(upperNum)) docType = "decision";
  else if (/(?:\/|\d-)CT(?:-|$)/.test(upperNum)) docType = "directive";
  else if (/(?:\/|\d-)(?:CĐ|CD)(?:-|$)/.test(upperNum)) docType = "telegram";
  else if (/(?:\/|\d-)TB(?:-|_|$)/.test(upperNum)) docType = "notice";
  else if (/(?:\/|\d-)KL(?:-|$)/.test(upperNum)) docType = "conclusion";
  else if (/(?:\/|\d-)BC(?:-|$)/.test(upperNum)) docType = "report";
  else if (/(?:\/|\d-)KH(?:-|$)/.test(upperNum)) docType = "plan";
  else if (/(?:\/|\d-)CTR(?:-|$)/.test(upperNum)) docType = "program";
  else if (/(?:\/|\d-)(?:ĐA|DA)(?:-|$)/.test(upperNum)) docType = "scheme";
  else if (/(?:\/|\d-)PA(?:-|$)/.test(upperNum)) docType = "action_plan";
  else if (/(?:\/|\d-)TC(?:-|$)/.test(upperNum)) docType = "communique";
  else if (/(?:\/|\d-)QC(?:-|$)/.test(upperNum)) docType = "statute";
  else if (/(?:\/|\d-)HD(?:-|$)/.test(upperNum)) docType = "guideline";
  else if (/(?:\/|\d-)BB(?:-|$)/.test(upperNum)) docType = "minutes";
  else if (upperNum.includes("/VPCP") || upperNum.includes("/TTG-") || /(?:\/|\d-)CV(?:-|$)/.test(upperNum)) docType = "official_letter";
  else if (/(?:^|\d)(?:\/|-)SL(?:$|[-/])/.test(upperNum)) docType = "decree_law";
  else if (foldedStem.includes("hien-phap") || foldedStem.includes("hien_phap")) docType = "constitution";
  else if (foldedStem.includes("nghi-quyet-lien-tich") || foldedStem.includes("nghi_quyet_lien_tich")) docType = "joint_resolution";
  else if (foldedStem.includes("nghi-quyet") || foldedStem.includes("nghi_quyet")) docType = "resolution";
  else if (foldedStem.includes("nghi-dinh") || foldedStem.includes("nghi_dinh")) docType = "decree";
  else if (foldedStem.includes("thong-tu-lien-tich") || foldedStem.includes("thong_tu_lien_tich")) docType = "joint_circular";
  else if (foldedStem.includes("thong-tu") || foldedStem.includes("thong_tu")) docType = "circular";
  else if (foldedStem.includes("quyet-dinh") || foldedStem.includes("quyet_dinh")) docType = "decision";
  else if (foldedStem.includes("chi-thi") || foldedStem.includes("chi_thi")) docType = "directive";
  else if (foldedStem.includes("bo-luat") || foldedStem.includes("bo_luat")) docType = "code";
  else if (foldedStem.includes("phap-lenh") || foldedStem.includes("phap_lenh")) docType = "ordinance";
  else if (foldedStem.includes("sac-lenh") || foldedStem.includes("sac_lenh")) docType = "decree_law";
  else if (foldedStem.includes("cong-dien") || foldedStem.includes("cong_dien")) docType = "telegram";
  else if (foldedStem.includes("thong-cao") || foldedStem.includes("thong_cao")) docType = "communique";
  else if (foldedStem.includes("ket-luan") || foldedStem.includes("ket_luan")) docType = "conclusion";
  else if (foldedStem.includes("quy-dinh") || foldedStem.includes("quy_dinh")) docType = "regulation";
  else if (foldedStem.includes("quy-che") || foldedStem.includes("quy_che")) docType = "statute";
  else if (foldedStem.includes("dieu-le") || foldedStem.includes("dieu_le")) docType = "charter";
  else if (foldedStem.includes("chuong-trinh") || foldedStem.includes("chuong_trinh")) docType = "program";
  else if (foldedStem.includes("de-an") || foldedStem.includes("de_an")) docType = "scheme";
  else if (foldedStem.includes("phuong-an") || foldedStem.includes("phuong_an")) docType = "action_plan";
  else if (foldedStem.includes("cong-van") || foldedStem.includes("cong_van")) docType = "official_letter";
  else if (foldedStem.includes("bao-cao") || foldedStem.includes("bao_cao")) docType = "report";
  else if (foldedStem.includes("ke-hoach") || foldedStem.includes("ke_hoach")) docType = "plan";
  else if (foldedStem.includes("to-trinh") || foldedStem.includes("to_trinh")) docType = "proposal";
  else if (foldedStem.includes("thong-bao") || foldedStem.includes("thong_bao")) docType = "notice";
  else if (foldedStem.includes("huong-dan") || foldedStem.includes("huong_dan")) docType = "guideline";
  else if (foldedStem.includes("bien-ban") || foldedStem.includes("bien_ban")) docType = "minutes";

  const title = stem.replace(/[_]+/g, " ").trim();
  return {
    ...(title ? { title } : {}),
    ...(docType ? { doc_type: docType } : {}),
    ...(docNumber ? { document_number: docNumber } : {}),
  };
}

export const DOCUMENT_REVIEW_LABELS = {  draft: "Bản nháp",
  pending_review: "Chờ thẩm định",
  approved: "Đã phê duyệt",
  rejected: "Đã từ chối",
};

export const DOCUMENT_AVAILABILITY_LABELS = {
  active: "Cho phép tra cứu bản đã duyệt",
  suspended: "Tạm ngừng tra cứu",
  deleted: "Đã đưa vào thùng rác",
};

// L28: never show an internal comparison key ("dieu:4:", "phuluc::") to the reader.
const STRUCTURAL_KEY_LABELS: Record<string, string> = {
  dieu: "Điều", khoan: "Khoản", diem: "Điểm", chuong: "Chương", muc: "Mục",
  phuluc: "Phụ lục", part: "Phần", doan: "Đoạn văn",
};

export function formatStructuralKeyVi(raw?: string | null): string {
  const key = (raw ?? "").trim();
  if (!key) return "";
  const parts: string[] = [];
  for (const token of key.split("/")) {
    const piece = token.trim().replace(/^\d{1,6}:/, "");
    if (!piece) continue;
    if (piece.toLowerCase() === "doan") {
      parts.push("Đoạn văn");
      continue;
    }
    const [name, value = ""] = piece.split(":");
    const lowerName = name.toLowerCase();
    if (lowerName === "tiep") continue;
    const label = STRUCTURAL_KEY_LABELS[lowerName];
    if (!label) continue;
    const cleaned = value.replace(/:/g, "").trim();
    parts.push(cleaned ? `${label} ${cleaned}` : label);
  }
  return parts.join(", ");
}

export const MATCH_LABELS: Record<string, string> = {
  phrase: "Khớp đúng cụm từ",
  terms: "Khớp đủ từ khóa",
  number: "Đúng số hiệu được hỏi",
  article: "Đúng điều khoản được hỏi",
  semantic: "Khớp theo nghĩa",
  concept: "Khớp khái niệm mở rộng",
  relation: "Văn bản có quan hệ",
  partial: "Khớp một phần",
  none: "Khớp rời rạc",
};

export const TIER_LABELS: Record<string, string> = {
  direct: "Liên quan trực tiếp",
  related: "Có liên quan",
  reference: "Chỉ nhắc đến",
  weak: "Khớp một phần",
  unscored: "Chưa chấm chi tiết",
};

export const SOURCE_FORMAT_LABELS: Record<string, string> = {
  pdf: "PDF",
  docx: "Word (.docx)",
  doc: "Word (.doc)",
  txt: "Văn bản thuần (.txt)",
};

/** Citation numbers [1], [2], … in the order the supporting clauses are listed. */
export function citationNumbers(documents: AnswerDocument[]): Map<string, number> {
  const numbers = new Map<string, number>();
  for (const document of documents) {
    for (const clause of document.clauses) {
      if (!numbers.has(clause.evidence_id)) numbers.set(clause.evidence_id, numbers.size + 1);
    }
  }
  return numbers;
}

export function formatVnDate(value?: string | null): string | undefined {
  if (!value) return undefined;
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : undefined;
}

const LEADING_TYPE = [
  "Thông tư liên tịch", "Văn bản hợp nhất", "Thông tư", "Nghị định", "Quyết định", "Chỉ thị",
  "Nghị quyết", "Pháp lệnh", "Bộ luật", "Luật",
];

function fold(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d")
    .replace(/Đ/g, "D").toLowerCase();
}

/** Trích yếu without a title-cased copy of the type ("Thông Tư Quy định…" → "Quy định…"). */
export function cleanTitle(title: string): string {
  const clean = title.replace(/\s+/g, " ").trim();
  const folded = fold(clean);
  for (const kind of LEADING_TYPE) {
    const key = fold(kind);
    if (folded.startsWith(`${key} `)) {
      const rest = clean.split(" ").slice(kind.split(" ").length).join(" ");
      if (rest && rest[0] === rest[0].toUpperCase() && rest[0] !== rest[0].toLowerCase()) {
        return rest;
      }
    }
  }
  return clean;
}

const ARTICLE_LABEL = /^\s*(Điều\s+\d+[a-zđ]?)\s*[.:]?\s*(.*)$/is;
const SECTION_LABEL = /^\s*((?:Mục|Phần|Phụ\s+lục)\s+[0-9IVXLCDM]+(?:\.[0-9]+)*)\s*[.:–—-]?\s*(.*)$/is;

/** Short citation label and the Điều/Mục title, for clauses of older payloads. */
export function splitLabel(
  label: string, nodeType?: string, path?: string,
): { label: string; heading?: string } {
  const text = label.replace(/\s+/g, " ").trim();
  const part = /\s*\((phần\s+\d+)\)\s*$/i.exec(text);
  const suffix = part ? ` (${part[1]})` : "";
  const base = part ? text.slice(0, part.index) : text;
  if (base === "paragraph" || base === "") {
    return { label: ((path ?? "").startsWith("000001:") ? "Phần mở đầu" : "Đoạn không đánh số") + suffix };
  }
  const article = ARTICLE_LABEL.exec(base);
  if (article && (!nodeType || nodeType === "article")) {
    return { label: article[1] + suffix, heading: article[2] || undefined };
  }
  const section = SECTION_LABEL.exec(base);
  if (section && (nodeType === "section" || nodeType === "heading" || nodeType === "part")) {
    return { label: section[1] + suffix, heading: section[2] || undefined };
  }
  return { label: base + suffix };
}

export function fromAnswerDocument(
  document: AnswerDocument, quotes: Map<string, string>, labels: Map<string, string>,
): DocView {
  return {
    key: document.document_id,
    docType: document.doc_type,
    docTypeLabel: document.doc_type_label,
    kindLabel: document.kind_label,
    number: document.document_number,
    title: document.title,
    issuingBody: document.issuing_body,
    publicationDate: document.publication_date,
    sourceFormat: document.source_format,
    originalFilename: document.original_filename,
    originalUrl: document.original_url,
    role: document.role,
    relations: document.relations,
    effectivity: document.effectivity,
    // L30: keep the classification so evidence cards can show the badge.
    classificationLevel: document.classification_level,
    classificationRank: document.classification_rank,
    moreClauses: document.more_clauses,
    clauses: document.clauses.map((clause) => ({
      key: clause.evidence_id,
      label: clause.label,
      heading: clause.heading,
      page: clause.page,
      viewerUrl: document.viewer_url,
      pageStart: clause.page_start,
      pageEnd: clause.page_end,
      tier: clause.tier,
      match: clause.match,
      matchedTerms: clause.matched_terms,
      excerpt: clause.excerpt,
      fullText: quotes.get(clause.evidence_id),
      sameAsLabel: clause.same_as.length ? labels.get(clause.same_as[0]) : undefined,
      alsoMatched: clause.also_matched,
      originalUrl: document.original_url,
      topics: clause.topics,
      effectivity: clause.effectivity,
      ocr: clause.ocr,
    })),
  };
}

/** Older payloads (and the development profile) carry only the evidence list. */
export function fromEvidence(evidence: EvidenceRef[]): DocView[] {
  const groups = new Map<string, EvidenceRef[]>();
  for (const item of evidence) {
    const list = groups.get(item.document_id) ?? [];
    list.push(item);
    groups.set(item.document_id, list);
  }
  return Array.from(groups.values()).map((items) => {
    const first = items[0];
    return {
      key: first.document_id,
      docTypeLabel: "Văn bản",
      number: first.document_number,
      title: cleanTitle(first.title),
      sourceFormat: "pdf",
      originalUrl: first.original_url,
      role: "related",
      relations: [],
      effectivity: first.effectivity,
      classificationLevel: first.classification_level,
      classificationRank: first.classification_rank,
      moreClauses: 0,
      clauses: items.map((item) => {
        const split = splitLabel(item.label);
        const text = item.quote_exact;
        const end = text.length > 480 ? text.lastIndexOf(" ", 420) : text.length;
        const cut = end > 200 ? end : Math.min(text.length, 480);
        return {
          key: item.evidence_id,
          label: split.label,
          heading: split.heading,
          page: item.page,
          tier: "related",
          match: "partial",
          matchedTerms: [],
          excerpt: {
            start: 0, end: cut, text: text.slice(0, cut), truncated_before: false,
            truncated_after: cut < text.length, highlights: [],
          },
          fullText: text,
          alsoMatched: [],
          originalUrl: item.original_url,
          topics: [],
          effectivity: item.effectivity,
        };
      }),
    };
  });
}

function itemExcerpt(item: ComprehensiveItem): Excerpt {
  if (item.excerpt) return item.excerpt;
  const text = item.quote_exact.slice(0, 480);
  return {
    start: 0, end: text.length, text, truncated_before: false,
    truncated_after: text.length < item.quote_exact.length, highlights: [],
  };
}

export function fromSearchItem(item: ComprehensiveItem): DocClauseView {
  const split = splitLabel(item.label, item.node_type, item.path);
  return {
    key: item.node_id,
    label: split.label,
    heading: item.heading ?? split.heading,
    page: item.page,
    viewerUrl: item.viewer_url,
    pageStart: item.page_start,
    pageEnd: item.page_end,
    tier: item.listing ? "reference" : item.tier ?? "unscored",
    match: item.match ?? "none",
    matchedTerms: item.matched_terms ?? [],
    excerpt: itemExcerpt(item),
    fullText: item.quote_exact,
    alsoMatched: [],
    originalUrl: item.original_url,
    topics: [],
    effectivity: item.effectivity,
    ocr: item.extraction_method === "local_ocr",
  };
}

export function fromSearchDocument(document: ComprehensiveDocument): DocView {
  return {
    key: document.document_id,
    docType: document.doc_type,
    docTypeLabel: DOC_TYPE_LABELS[document.doc_type] ?? "Văn bản",
    kindLabel: document.listing ? "Danh mục, liệt kê văn bản" : document.kind_label,
    number: document.document_number,
    title: document.display_title ?? cleanTitle(document.title),
    issuingBody: document.issuing_body,
    publicationDate: document.publication_date,
    sourceFormat: document.source_format ?? "pdf",
    originalFilename: document.original_filename,
    originalUrl: document.original_url,
    role: document.listing ? "reference" : document.best_tier,
    relations: [],
    effectivity: document.effectivity,
    classificationLevel: document.classification_level,
    classificationRank: document.classification_rank,
    moreClauses: Math.max(0, document.matched_clause_count - document.clauses.length),
    clauses: document.clauses.map(fromSearchItem),
  };
}
