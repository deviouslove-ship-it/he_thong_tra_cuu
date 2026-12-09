import { Fragment, type ReactNode } from "react";

interface FormattedClaimTextProps {
  text: string;
  label?: string;
}

/**
 * Highlights key Vietnamese legal entities (document numbers, dates/deadlines,
 * figures/percentages, mandatory/exclusion cues) safely using React nodes — never HTML.
 */
const KEY_ENTITY_RE = new RegExp(
  [
    // Explicit **bold** markers emitted by Tier 1 structured summaries
    String.raw`\*\*[^*]{2,140}\*\*`,
    // Document type + number (e.g. Thông tư 80/2026/TT-BXD, Nghị định 09/2019/NĐ-CP)
    String.raw`(?:Thông\s+tư\s+liên\s+tịch|Thông\s+tư|Nghị\s+định|Quyết\s+định|Nghị\s+quyết|Chỉ\s+thị|Công\s+văn|Văn\s+bản\s+hợp\s+nhất|Luật|Pháp\s+lệnh)\s+(?:số\s+)?\d{1,5}(?:/\d{4})?/[A-ZĐ][A-ZĐa-zđ0-9\-]+`,
    // Standalone document number (e.g. 80/2026/TT-BXD, 10933/VPCP-CN, 01/VBHN-BCA)
    String.raw`\b\d{1,5}/\d{4}/[A-ZĐ][A-ZĐa-zđ0-9\-]+\b`,
    String.raw`\b\d{1,5}/[A-ZĐ]{2,}[A-ZĐ0-9]*(?:-[A-ZĐa-zđ0-9]+)+\b`,
    // Full dates & recurring deadlines
    String.raw`\b(?:trước\s+)?(?:ngày\s+)?\d{1,2}/\d{1,2}/\d{4}\b`,
    String.raw`\b(?:trước\s+)?(?:ngày\s+)?\d{1,2}/\d{1,2}\s+hằng\s+năm\b`,
    String.raw`\b\d{1,3}\s+ngày\s+làm\s+việc\b`,
    String.raw`\b(?:hằng\s+năm|hằng\s+tháng|hằng\s+quý|định\s+kỳ)\b`,
    // Monetary figures, percentages, and key counts with units
    String.raw`\b\d+(?:[.,]\d+)+\s*(?:đồng(?:/(?:tháng|năm|ngày|lần))?|triệu\s+đồng|tỷ\s+đồng)\b`,
    String.raw`\b\d+(?:[.,]\d+)?\s*%`,
    // Binding conditions / negations / obligations
    String.raw`\b(?:không\s+áp\s+dụng|không\s+điều\s+chỉnh|bắt\s+buộc\s+ký\s+số|bắt\s+buộc|nghiêm\s+cấm|trừ\s+trường\s+hợp)\b`,
  ].join("|"),
  "gi",
);

function renderHighlighted(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let key = 0;
  KEY_ENTITY_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = KEY_ENTITY_RE.exec(text)) !== null) {
    const start = match.index;
    const raw = match[0];
    if (start > lastIndex) {
      nodes.push(<Fragment key={`t-${key++}`}>{text.slice(lastIndex, start)}</Fragment>);
    }
    const clean = raw.startsWith("**") && raw.endsWith("**") ? raw.slice(2, -2) : raw;
    nodes.push(
      <strong className="claim-key-term" key={`b-${key++}`}>
        {clean}
      </strong>,
    );
    lastIndex = start + raw.length;
  }
  if (lastIndex < text.length) {
    nodes.push(<Fragment key={`t-${key++}`}>{text.slice(lastIndex)}</Fragment>);
  }
  return nodes;
}

export function FormattedClaimText({ text, label }: FormattedClaimTextProps) {
  const cleanLabel = (label ?? "").trim();
  // Avoid duplicating label when text already starts with "<label>:"
  const normalizedText =
    cleanLabel && text.toLowerCase().startsWith(`${cleanLabel.toLowerCase()}:`)
      ? text.slice(cleanLabel.length + 1).trimStart()
      : text;

  return (
    <>
      {cleanLabel && (
        <>
          <strong className="claim-label">{cleanLabel}:</strong>{" "}
        </>
      )}
      {renderHighlighted(normalizedText)}
    </>
  );
}
