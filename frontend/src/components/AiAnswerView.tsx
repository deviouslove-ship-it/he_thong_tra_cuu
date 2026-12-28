import { AlertTriangle, CheckCircle2, Link2, Sparkles } from "lucide-react";

import type { FocusedAnswer, FocusedClaim, SynthesisResult } from "../api/client";
import type { AnswerClause, AnswerDocument } from "../types";
import { ClassificationBadge, ClassificationBanner } from "./ClassificationBadge";
import { citationNumbers, formatVnDate } from "./documentDisplay";
import { STATUS_LABELS } from "./effectivityLabels";
import { FormattedClaimText } from "./FormattedClaimText";
import { OpenOriginalButton } from "./OpenOriginalButton";

const SHORT_QUOTE = 320;

function shortQuote(clause: AnswerClause): string {
  const text = clause.excerpt.text.replace(/\s+/g, " ").trim();
  if (text.length <= SHORT_QUOTE) return text;
  const cut = text.lastIndexOf(" ", SHORT_QUOTE);
  return `${text.slice(0, cut > SHORT_QUOTE * 0.6 ? cut : SHORT_QUOTE)} …`;
}

function documentName(document: AnswerDocument): string {
  const kind = document.kind_label === "Văn bản hợp nhất" ? "Văn bản hợp nhất" : document.doc_type_label;
  return `${kind} ${document.document_number ?? "chưa có số hiệu"}`;
}

/** Effectivity is stated only when a person verified it; otherwise say so. */
function effectivityText(document: AnswerDocument): string {
  const view = document.effectivity;
  if (view && view.verification === "verified") {
    return `${STATUS_LABELS[view.status] ?? "Chưa xác định"} (đã xác minh)`;
  }
  return "Chưa xác minh trong kho";
}

/** Display shared scope once, using the source heading without inferring a new label. */
function commonPointHeading({ points, documents }: FocusedAnswer): string | undefined {
  if (points.length < 2 || points.some((point) => point.label || !point.evidence_ids.length)) {
    return undefined;
  }
  const ids = new Set(points.flatMap((point) => point.evidence_ids));
  for (const document of documents) {
    const clauses = document.clauses.filter((clause) => ids.has(clause.evidence_id));
    if (clauses.length !== ids.size) continue;
    const heading = clauses[0]?.heading?.trim();
    if (heading && heading.length <= 110 && clauses.every((c) => c.heading?.trim() === heading)) {
      return heading;
    }
  }
  return undefined;
}

interface EvidencePillInfo {
  shortLabel: string;
  preview: string;
}

function buildEvidencePills(answer: FocusedAnswer): Map<string, EvidencePillInfo> {
  const map = new Map<string, EvidencePillInfo>();
  const quoteById = new Map(answer.evidence.map((ev) => [ev.evidence_id, ev.quote_exact]));
  for (const doc of answer.documents) {
    const num = doc.document_number || doc.doc_type_label;
    for (const clause of doc.clauses) {
      const clauseShort = clause.label
        .replace(/^Khoản\s+(\d+[a-z]?)\s+Điều\s+(\d+[a-zđ]?)/i, "Đ$2.K$1")
        .replace(/^Điều\s+(\d+[a-zđ]?)/i, "Đ$1");
      const shortLabel =
        clauseShort && !clauseShort.startsWith("Đoạn không") && !clauseShort.startsWith("Phần mở")
          ? `${num} · ${clauseShort}`
          : num;
      const rawQuote = quoteById.get(clause.evidence_id) ?? clause.excerpt.text ?? "";
      const preview = rawQuote.replace(/\s+/g, " ").trim().slice(0, 220);
      map.set(clause.evidence_id, { shortLabel, preview });
    }
  }
  return map;
}

function Cites({
  ids,
  numbers,
  anchor,
  pills,
  compactInline,
  onCiteEvidence,
}: {
  ids: string[];
  numbers: Map<string, number>;
  anchor: string;
  pills: Map<string, EvidencePillInfo>;
  compactInline?: boolean;
  onCiteEvidence?: (evidenceId: string) => void;
}) {
  const known = ids.filter((id) => numbers.has(id) || pills.has(id));
  if (!known.length) return null;
  if (compactInline) {
    const visible = known.slice(0, 2);
    const overflow = known.length - visible.length;
    return (
      <span className="ai-cites ai-cites-pills">
        {visible.map((id) => {
          const info = pills.get(id);
          const label = info?.shortLabel ?? `[${numbers.get(id) ?? "?"}]`;
          return (
            <button
              className="ai-cite-pill"
              key={id}
              onClick={() => onCiteEvidence?.(id)}
              title={info?.preview ? `Nguyên văn: ${info.preview}` : "Xem căn cứ gốc ở cột bên phải"}
              type="button"
            >
              <span>{label}</span>
              <Link2 aria-hidden="true" size={11} strokeWidth={2} />
            </button>
          );
        })}
        {overflow > 0 && (
          <button
            className="ai-cite-pill ai-cite-pill-more"
            onClick={() => onCiteEvidence?.(known[visible.length])}
            title="Xem thêm căn cứ ở cột bên phải"
            type="button"
          >
            +{overflow}
          </button>
        )}
      </span>
    );
  }
  return (
    <span className="ai-cites">
      {known.map((id) => (
        <a
          className="ai-cite"
          href={`#${anchor}${id}`}
          key={id}
          onClick={(event) => {
            if (onCiteEvidence) {
              event.preventDefault();
              onCiteEvidence(id);
              return;
            }
            const target = document.getElementById(`${anchor}${id}`);
            if (target) {
              event.preventDefault();
              target.scrollIntoView({ behavior: "smooth", block: "center" });
              target.focus({ preventScroll: true });
            }
          }}
        >
          [{numbers.get(id)}]
        </a>
      ))}
    </span>
  );
}

function Claim({
  claim,
  lead = false,
  numbers,
  anchor,
  pills,
  compactInline,
  onCiteEvidence,
}: {
  claim: FocusedClaim;
  lead?: boolean;
  numbers: Map<string, number>;
  anchor: string;
  pills: Map<string, EvidencePillInfo>;
  compactInline?: boolean;
  onCiteEvidence?: (evidenceId: string) => void;
}) {
  const content = <FormattedClaimText label={claim.label} text={claim.text} />;
  const highlight = lead && claim.source === "ai" && claim.status === "verified"
    && claim.evidence_ids.some((id) => numbers.has(id));
  return (
    <>
      {highlight ? <mark className="ai-key-answer">{content}</mark> : content}{" "}
      <Cites
        anchor={anchor}
        compactInline={compactInline}
        ids={claim.evidence_ids}
        numbers={numbers}
        onCiteEvidence={onCiteEvidence}
        pills={pills}
      />
      {claim.status === "needs_review" && claim.notes.length > 0 && (
        <small className="ai-check-note"> Cần đối chiếu: {claim.notes.join("; ")}.</small>
      )}
    </>
  );
}

function SupportDocument({ document, numbers, anchor, accessToken, index }: {
  document: AnswerDocument; numbers: Map<string, number>; anchor: string;
  accessToken?: string; index?: number;
}) {
  const date = formatVnDate(document.publication_date);
  const firstPage = document.clauses.find((clause) => clause.page)?.page;
  return (
    <article className="ai-support-doc">
      <header className="ai-support-head">
        <div>
          <p className="ai-support-name">
            {index !== undefined && <span className="doc-card-index">{index}.</span>}
            <strong>{documentName(document)}</strong>
            {(document.classification_rank ?? 0) >= 1 && (
              // L30: evidence cards of classified documents must show their level.
              <ClassificationBadge
                level={document.classification_level}
                rank={document.classification_rank}
              />
            )}
            {document.kind_label && document.kind_label !== "Văn bản hợp nhất" && (
              <span className="tag kind-tag">{document.kind_label}</span>
            )}
          </p>
          <p className="ai-support-title">{document.title}</p>
          <p className="ai-support-meta">
            Ngày ban hành: {date ?? "chưa xác định"} · Hiệu lực: {effectivityText(document)}
          </p>
        </div>
        <OpenOriginalButton
          accessToken={accessToken}
          className="secondary-button"
          page={document.source_format === "pdf" ? firstPage : undefined}
          showHint={false}
          sourceFormat={document.source_format}
          url={document.original_url}
        />
      </header>
      <ul className="ai-support-clauses">
        {document.clauses.map((clause) => (
          <li id={`${anchor}${clause.evidence_id}`} key={clause.evidence_id} tabIndex={-1}>
            <p className="ai-support-label">
              {numbers.has(clause.evidence_id) && (
                <span className="ai-cite-number">[{numbers.get(clause.evidence_id)}]</span>
              )}
              <strong>{clause.label}</strong>
              {clause.heading && <span className="doc-clause-heading"> {clause.heading}</span>}
              {document.source_format === "pdf" && clause.page ? (
                <span className="tag page-tag">Trang {clause.page}</span>
              ) : null}
            </p>
            {clause.same_as.length > 0 ? (
              <p className="doc-clause-same">Nội dung giống điều khoản đã trích ở trên.</p>
            ) : (
              <blockquote className="clause-quote">
                {clause.excerpt.truncated_before && <span aria-hidden="true">… </span>}
                {shortQuote(clause)}
              </blockquote>
            )}
            {clause.ocr && (
              <p className="doc-clause-also">
                Trích từ bản scan qua OCR đã duyệt; mở bản gốc để đối chiếu trang {clause.page}.
              </p>
            )}
          </li>
        ))}
      </ul>
    </article>
  );
}

interface AiAnswerViewProps {
  result: SynthesisResult;
  accessToken?: string;
  busy?: boolean;
  onContinue?: () => void;
  /** Distinguishes anchors when two answer views are on one page. */
  anchorPrefix?: string;
  /** Compact AI Overview mode inside the left chat pane (sources stay parallel on the right). */
  compactInline?: boolean;
  /** Jump/highlight the cited evidence in the parallel right pane. */
  onCiteEvidence?: (evidenceId: string) => void;
}

/**
 * "Diễn giải AI": the answer first (lead, then the checked points with [n] citations),
 * then what is missing, then the supporting documents with short verbatim quotes and a
 * button to open the original file.  Documents that only share the subject are listed
 * apart and never presented as answering the question.
 */
export function AiAnswerView({
  result,
  accessToken,
  busy = false,
  onContinue,
  anchorPrefix = "ai-",
  compactInline = false,
  onCiteEvidence,
}: AiAnswerViewProps) {
  const answer: FocusedAnswer | undefined = result.answer;
  if (!answer) return null;
  const anchor = `${anchorPrefix}${result.result_set_id.slice(0, 8)}-`;
  const numbers = citationNumbers(answer.documents);
  const pills = buildEvidencePills(answer);
  const pointHeading = commonPointHeading(answer);
  const focusText = [
    answer.focus.aspects.length ? `Vấn đề hỏi: ${answer.focus.aspects.join(", ")}` : undefined,
    answer.focus.subject.length ? `Nội dung: ${answer.focus.subject.join(", ")}` : undefined,
  ].filter(Boolean).join(" · ");
  const verifiedCount =
    answer.verification?.verified ??
    [...(answer.lead.source === "ai" ? [answer.lead] : []), ...answer.points].filter(
      (item) => item.status === "verified",
    ).length;
  const reviewCount =
    answer.verification?.needs_review ??
    [...(answer.lead.source === "ai" ? [answer.lead] : []), ...answer.points].filter(
      (item) => item.status === "needs_review",
    ).length;
  const totalClaims = answer.verification?.total ?? verifiedCount + reviewCount;
  const isAnswered = answer.status === "answered" || answer.status === "partial";
  return (
    <section
      aria-label="Diễn giải bằng AI"
      className={`ai-answer${compactInline ? " ai-answer-overview" : ""}`}
      data-status={answer.status}
    >
      {!compactInline && (
        <ClassificationBanner
          aiDisabledByClassification={result.ai_disabled_by_classification}
          level={result.max_classification_level}
          rank={result.max_classification_rank}
        />
      )}
      <header className="ai-answer-header">
        <h3 className="ai-overview-title">
          {compactInline && <Sparkles aria-hidden="true" className="ai-overview-icon" size={15} strokeWidth={2} />}
          {answer.status === "model_unavailable" ? "Chưa có tổng quan AI"
            : compactInline ? "Thông tin tổng quan do AI tạo" : "Diễn giải AI"}
        </h3>
        {isAnswered && totalClaims > 0 && (
          <span
            className={`ai-verify-badge${reviewCount > 0 ? " has-review" : " is-verified"}`}
            title="Mỗi ý AI đã được kiểm tra bằng mã đối chiếu số liệu, ngày tháng, số hiệu và phủ định với căn cứ gốc"
          >
            {reviewCount === 0 ? (
              <CheckCircle2 aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.85} />
            ) : (
              <AlertTriangle aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.85} />
            )}
            {reviewCount === 0
              ? `Đã đối chiếu ${verifiedCount}/${totalClaims} ý`
              : `${verifiedCount}/${totalClaims} ý khớp · ${reviewCount} cần đối chiếu`}
          </span>
        )}
        {!compactInline && !isAnswered && focusText && (
          <span className="ai-answer-focus">{focusText}</span>
        )}
      </header>
      <p className="ai-answer-lead" data-source={answer.lead.source}>
        <Claim
          anchor={anchor}
          claim={answer.lead}
          lead
          compactInline={compactInline}
          numbers={numbers}
          onCiteEvidence={onCiteEvidence}
          pills={pills}
        />
      </p>
      {pointHeading && <p className="ai-point-heading"><strong>{pointHeading}</strong></p>}
      {answer.points.length > 0 && (
        <ul className="ai-answer-points" aria-label={pointHeading}>
          {answer.points.map((point, index) => (
            <li data-status={point.status} key={`${index}-${point.text.slice(0, 24)}`}>
              <Claim
                anchor={anchor}
                claim={point}
                compactInline={compactInline}
                numbers={numbers}
                onCiteEvidence={onCiteEvidence}
                pills={pills}
              />
            </li>
          ))}
        </ul>
      )}
      {answer.gaps.length > 0 && (
        <div className="ai-answer-gaps" role="note">
          {answer.gaps.map((gap) => <p key={gap}>{gap}</p>)}
        </div>
      )}
      {!compactInline && answer.notes.length > 0 && (
        <ul className="answer-notes" aria-label="Lưu ý">
          {answer.notes.map((note) => <li key={note}>{note}</li>)}
        </ul>
      )}
      <div className="ai-answer-coverage">
        <span className="evidence-meta">{result.coverage.message}</span>
        {result.can_continue && onContinue && (
          <button className="secondary-button" disabled={busy} onClick={onContinue} type="button">
            {busy ? "Đang diễn giải…" : "Diễn giải tiếp"}
          </button>
        )}
      </div>
      {compactInline && isAnswered && result.disclaimer && (
        <p className="ai-overview-disclaimer">{result.disclaimer}</p>
      )}
      {!compactInline && answer.documents.length > 0 && (
        <section aria-label="Căn cứ hỗ trợ" className="ai-support">
          <h4>Căn cứ hỗ trợ ({answer.documents.length} văn bản)</h4>
          {answer.documents.map((document, index) => (
            <SupportDocument
              accessToken={accessToken}
              anchor={anchor}
              document={document}
              index={index + 1}
              key={document.document_id}
              numbers={numbers}
            />
          ))}
        </section>
      )}
      {!compactInline && answer.reviewed_documents.length > 0 && (
        <details className="ai-more" open={answer.documents.length === 0}>
          <summary>
            {answer.documents.length === 0
              ? `Căn cứ đã đưa vào diễn giải (${answer.reviewed_documents.length} văn bản), đọc nguyên văn`
              : `Đã đọc nhưng chưa có ý diễn giải qua kiểm tra (${answer.reviewed_documents.length} văn bản)`}
          </summary>
          {answer.reviewed_documents.map((document) => (
            <SupportDocument accessToken={accessToken} anchor={`${anchor}r-`} document={document}
                             key={document.document_id} numbers={new Map()} />
          ))}
        </details>
      )}
      {!compactInline && answer.other_documents.length > 0 && (
        <details className="ai-more">
          <summary>
            Nêu cùng nội dung nhưng không trả lời câu hỏi ({answer.other_documents.length} văn bản)
          </summary>
          <p className="evidence-meta">
            Các điều khoản này không được dùng để diễn giải hay suy ra câu hỏi.
          </p>
          {answer.other_documents.map((document) => (
            <SupportDocument accessToken={accessToken} anchor={`${anchor}o-`} document={document}
                             key={document.document_id} numbers={new Map()} />
          ))}
        </details>
      )}
      <details className="ai-more ai-tech">
        <summary>Thông tin kiểm tra</summary>
        <ul>
          <li>
            Điều khoản không đưa vào diễn giải: {answer.excluded.other_aspect} khác vấn đề hỏi,{" "}
            {answer.excluded.off_topic} chỉ trùng từ chung, {answer.excluded.mentioned} thuộc danh
            mục liệt kê văn bản.
          </li>
          <li>Số lần gọi mô hình: {result.model_calls}.</li>
          {answer.rejected.length > 0 && (
            <li>
              Ý AI viết bị loại ({answer.rejected.length}):
              <ul>
                {answer.rejected.map((item, index) => (
                  <li key={index}>“{item.text}” — {item.reasons.join("; ")}.</li>
                ))}
              </ul>
            </li>
          )}
        </ul>
      </details>
    </section>
  );
}
