import { useState } from "react";
import { ChevronDown, Flag, GitCompareArrows, Send } from "lucide-react";

import { submitExpiryReport } from "../api/client";
import type { Excerpt, TextSpan } from "../types";
import { getDocTypeGroupKey, getDocTypeIcon } from "./categoryIcons";
import { ClassificationBadge } from "./ClassificationBadge";
import { EffectivityBadges } from "./EffectivityBadges";
import {
  MATCH_LABELS,
  SOURCE_FORMAT_LABELS,
  TIER_LABELS,
  formatVnDate,
  requiresEffectivityWarning,
  type DocClauseView,
  type DocView,
} from "./documentDisplay";
import { InlinePdf } from "./InlinePdf";
import { OpenOriginalButton } from "./OpenOriginalButton";

function Marked({ text, highlights }: { text: string; highlights: TextSpan[] }) {
  const ranges = highlights
    .filter((span) => Number.isFinite(span.start) && Number.isFinite(span.end))
    .map((span) => ({ start: Math.max(0, span.start), end: Math.min(text.length, span.end) }))
    .filter((span) => span.end > span.start)
    .sort((a, b) => a.start - b.start);
  const parts: Array<{ text: string; marked: boolean }> = [];
  let cursor = 0;
  for (const range of ranges) {
    if (range.start < cursor) continue;
    if (range.start > cursor) parts.push({ text: text.slice(cursor, range.start), marked: false });
    parts.push({ text: text.slice(range.start, range.end), marked: true });
    cursor = range.end;
  }
  if (cursor < text.length) parts.push({ text: text.slice(cursor), marked: false });
  return (
    <>
      {parts.map((part, index) =>
        part.marked ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>,
      )}
    </>
  );
}

export function ExcerptQuote({ excerpt, fullText, expanded }: {
  excerpt: Excerpt; fullText?: string; expanded: boolean;
}) {
  if (expanded && fullText) {
    const shifted = excerpt.highlights.map((span) => ({
      start: span.start + excerpt.start, end: span.end + excerpt.start,
    }));
    return (
      <blockquote className="clause-quote clause-quote-full">
        <Marked highlights={shifted} text={fullText} />
      </blockquote>
    );
  }
  return (
    <blockquote className="clause-quote">
      {excerpt.truncated_before && <span aria-hidden="true">… </span>}
      <Marked highlights={excerpt.highlights} text={excerpt.text} />
      {excerpt.truncated_after && <span aria-hidden="true"> …</span>}
    </blockquote>
  );
}

function ClauseItem({ clause, sourceFormat, accessToken }: {
  clause: DocClauseView; sourceFormat: string; accessToken?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const canExpand = Boolean(clause.fullText) &&
    (clause.excerpt.truncated_before || clause.excerpt.truncated_after);
  // Opening the best match and displaying the full citation use different pages.
  const preview = sourceFormat === "pdf" ? clause.originalUrl : clause.viewerUrl;
  const start = clause.pageStart ?? clause.page;
  const pageText = start && clause.pageEnd && clause.pageEnd > start
    ? `${sourceFormat === "pdf" ? "" : "Bản PDF chuyển đổi · "}Trang ${start}–${clause.pageEnd}`
    : sourceFormat === "pdf" && start ? `Trang ${start}` : undefined;
  return (
    <li className="doc-clause" data-tier={clause.tier}>
      <div className="doc-clause-head">
        <strong className="doc-clause-label">{clause.label}</strong>
        {clause.heading && <span className="doc-clause-heading">{clause.heading}</span>}
      </div>
      <div className="doc-clause-tags">
        <span className="tag match-tag" data-match={clause.match}>
          {MATCH_LABELS[clause.match] ?? MATCH_LABELS.none}
        </span>
        {clause.tier !== "direct" && (
          <span className="tag tier-tag" data-tier={clause.tier}>
            {TIER_LABELS[clause.tier] ?? clause.tier}
          </span>
        )}
        {pageText && <span className="tag page-tag">{pageText}</span>}
        {clause.effectivity?.level === "node" && (
          <EffectivityBadges compact view={clause.effectivity} />
        )}
      </div>
      {clause.sameAsLabel ? (
        <p className="doc-clause-same">
          Nội dung giống {clause.sameAsLabel} (đã trích ở trên).
          {clause.fullText && (
            <button className="link-button" onClick={() => setExpanded((value) => !value)}
                    type="button">
              {expanded ? "Ẩn" : "Xem nguyên văn"}
            </button>
          )}
        </p>
      ) : null}
      {(!clause.sameAsLabel || expanded) && (
        <ExcerptQuote excerpt={clause.excerpt} expanded={expanded} fullText={clause.fullText} />
      )}
      {clause.alsoMatched.length > 0 && (
        <p className="doc-clause-also">Cùng điều còn khớp: {clause.alsoMatched.join("; ")}.</p>
      )}
      {clause.ocr && (
        <p className="doc-clause-also">
          Trích từ bản scan qua OCR đã được duyệt; vị trí chỉ xác định đến trang. Đối chiếu
          bản gốc khi cần.
        </p>
      )}
      <div className="doc-clause-actions">
        {canExpand && !clause.sameAsLabel && (
          <button className="link-button" onClick={() => setExpanded((value) => !value)}
                  type="button">
            {expanded ? "Thu gọn trích dẫn" : "Xem toàn văn điều khoản"}
          </button>
        )}
        {sourceFormat === "pdf" && clause.page && clause.originalUrl && (
          <OpenOriginalButton
            accessToken={accessToken}
            className="link-button"
            label={`Mở PDF gốc tại trang ${clause.page}`}
            page={clause.page}
            showHint={false}
            sourceFormat={sourceFormat}
            url={clause.originalUrl}
          />
        )}
      </div>
      {preview && accessToken && !!clause.page && (
        <InlinePdf url={preview} page={clause.page} accessToken={accessToken}
                   converted={sourceFormat !== "pdf"} />
      )}
    </li>
  );
}

interface DocumentCardProps {
  document: DocView;
  accessToken?: string;
  index?: number;
  onLoadMore?: () => void;
  loadingMore?: boolean;
  /** Quick access (Task C3): open the compare tab with this document as side A. */
  onCompare?: (documentId: string) => void;
}

export function DocumentCard({
  document, accessToken, index, onLoadMore, loadingMore, onCompare,
}: DocumentCardProps) {
  const [reportOpen, setReportOpen] = useState(false);
  const [reportResult, setReportResult] = useState<"repealed" | "replaced">("repealed");
  const [reportDate, setReportDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reportReplacing, setReportReplacing] = useState("");
  const [reportReason, setReportReason] = useState("");
  const [reportBusy, setReportBusy] = useState(false);
  const [reportMsg, setReportMsg] = useState<string>();
  const date = formatVnDate(document.publicationDate);
  const firstPage = document.clauses.find((clause) => clause.page)?.page;
  const headingId = `doc-${document.key}`;
  const DocTypeIcon = getDocTypeIcon(document.docType);
  const docTypeGroup = getDocTypeGroupKey(document.docType);
  const isAlreadyExpired =
    document.effectivity?.status === "repealed" || document.effectivity?.status === "replaced";

  async function handleSubmitExpiryReport() {
    if (!accessToken || !reportDate || !reportReason.trim()) {
      setReportMsg("Vui lòng nhập ngày hết hiệu lực và căn cứ/lý do.");
      return;
    }
    setReportBusy(true);
    setReportMsg(undefined);
    try {
      await submitExpiryReport(accessToken, document.key, {
        proposed_result: reportResult,
        effective_from: reportDate,
        reason: reportReason.trim(),
        ...(reportReplacing.trim() ? { replacing_document_number: reportReplacing.trim() } : {}),
      });
      setReportOpen(false);
      setReportReason("");
      setReportReplacing("");
      setReportMsg("Đã gửi đề xuất báo hết hiệu lực — chờ cán bộ duyệt xác nhận.");
    } catch (caught) {
      setReportMsg(caught instanceof Error ? caught.message : "Không gửi được đề xuất.");
    } finally {
      setReportBusy(false);
    }
  }
  return (
    <article aria-labelledby={headingId} className="doc-card" data-role={document.role}>
      <header className="doc-card-header">
        <div className="doc-card-ident">
          <p className="doc-card-type">
            {index !== undefined && <span className="doc-card-index">{index}.</span>}
            <span className="doc-type-inline-badge" data-group={docTypeGroup}>
              <DocTypeIcon aria-hidden="true" className="doc-type-inline-icon" size={14} strokeWidth={1.9} />
              <span>{document.docTypeLabel}</span>
            </span>
            <ClassificationBadge
              level={document.classificationLevel}
              rank={document.classificationRank}
            />
            {document.kindLabel && <span className="tag kind-tag">{document.kindLabel}</span>}
            {document.role !== "direct" && (
              <span className="tag tier-tag" data-tier={document.role}>
                {TIER_LABELS[document.role] ?? document.role}
              </span>
            )}
          </p>
          <h3 className="doc-card-number" id={headingId}>
            {document.number ?? "Chưa có số hiệu trong kho"}
          </h3>
        </div>
        <div className="doc-card-actions">
          {accessToken && !isAlreadyExpired && (
            <button
              className="secondary-button"
              onClick={() => {
                setReportOpen((open) => !open);
                setReportMsg(undefined);
              }}
              title="Gửi đề xuất báo văn bản này đã hết hiệu lực toàn bộ để cán bộ duyệt kiểm tra"
              type="button"
            >
              <Flag aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              Đề xuất báo hết hiệu lực
            </button>
          )}
          {onCompare && (
            <button
              className="secondary-button"
              onClick={() => onCompare(document.key)}
              title="So sánh văn bản này với văn bản khác hoặc giữa các phiên bản"
              type="button"
            >
              <GitCompareArrows aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              So sánh
            </button>
          )}
          {document.originalUrl ? (
            <OpenOriginalButton
              accessToken={accessToken}
              page={document.sourceFormat === "pdf" ? firstPage : undefined}
              sourceFormat={document.sourceFormat}
              url={document.originalUrl}
            />
          ) : document.clauses.some((c) => c.viewerUrl) && (
            <span className="muted">Chỉ có bản PDF để đối chiếu</span>
          )}
        </div>
      </header>
      <p className="doc-card-title">{document.title}</p>
      {reportMsg && (
        <p className="status-pill status-warning" role="status">{reportMsg}</p>
      )}
      {reportOpen && (
        <div className="document-confirmation" role="region" aria-label="Đề xuất báo hết hiệu lực">
          <div className="effectivity-attest-form">
            <label className="field-label">
              Trạng thái đề xuất
              <select
                value={reportResult}
                onChange={(event) => setReportResult(event.target.value as "repealed" | "replaced")}
              >
                <option value="repealed">Hết hiệu lực toàn bộ (bãi bỏ)</option>
                <option value="replaced">Bị thay thế toàn bộ</option>
              </select>
            </label>
            <label className="field-label">
              Hết hiệu lực từ ngày
              <input
                type="date"
                value={reportDate}
                onChange={(event) => setReportDate(event.target.value)}
              />
            </label>
            <label className="field-label">
              Số hiệu văn bản thay thế/bãi bỏ (nếu có)
              <input
                placeholder="Ví dụ: 56/2024/TT-BCA"
                value={reportReplacing}
                onChange={(event) => setReportReplacing(event.target.value)}
              />
            </label>
            <label className="field-label">
              Căn cứ / lý do
              <input
                placeholder="Nêu rõ căn cứ văn bản hết hiệu lực toàn bộ"
                value={reportReason}
                onChange={(event) => setReportReason(event.target.value)}
              />
            </label>
            <div className="action-group">
              <button
                className="primary-button"
                disabled={reportBusy}
                onClick={() => void handleSubmitExpiryReport()}
                type="button"
              >
                <Send aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
                {reportBusy ? "Đang gửi…" : "Gửi đề xuất"}
              </button>
              <button
                className="secondary-button"
                disabled={reportBusy}
                onClick={() => setReportOpen(false)}
                type="button"
              >
                Hủy
              </button>
            </div>
          </div>
        </div>
      )}
      <dl className="doc-card-meta">
        <div>
          <dt>Ngày ban hành</dt>
          <dd>{date ?? "Chưa xác định"}</dd>
        </div>
        <div>
          <dt>Cơ quan ban hành</dt>
          <dd>{document.issuingBody ?? "Chưa xác định"}</dd>
        </div>
        <div>
          <dt>Tệp gốc</dt>
          <dd>{SOURCE_FORMAT_LABELS[document.sourceFormat] ?? document.sourceFormat}</dd>
        </div>
        {(!document.docType ||
          requiresEffectivityWarning(document.docType) ||
          document.effectivity?.verification === "verified" ||
          (document.effectivity?.status != null && document.effectivity.status !== "unknown")) && (
          <div>
            <dt>Hiệu lực</dt>
            <dd><EffectivityBadges compact view={document.effectivity} /></dd>
          </div>
        )}
      </dl>
      {document.relations.length > 0 && (
        <ul className="doc-card-relations" aria-label="Quan hệ văn bản">
          {document.relations.map((relation) => (
            <li key={`${relation.kind}-${relation.label}`}>
              {relation.label}
              <small> · {relation.verified ? "đã xác minh" : relation.source.toLowerCase()}</small>
            </li>
          ))}
        </ul>
      )}
      <ol className="doc-clauses">
        {document.clauses.map((clause) => (
          <ClauseItem
            accessToken={accessToken}
            clause={clause}
            key={clause.key}
            sourceFormat={document.sourceFormat}
          />
        ))}
      </ol>
      {document.moreClauses > 0 && (
        <div className="doc-card-more">
          {onLoadMore ? (
            <button className="secondary-button" disabled={loadingMore} onClick={onLoadMore}
                    type="button">
              <ChevronDown aria-hidden="true" className="ui-icon" size={14} strokeWidth={1.75} />
              {loadingMore ? "Đang tải…" : `Xem thêm ${document.moreClauses} điều khoản khớp`}
            </button>
          ) : (
            <span className="evidence-meta">
              Còn {document.moreClauses} điều khoản khớp khác trong văn bản này.
            </span>
          )}
        </div>
      )}
    </article>
  );
}
