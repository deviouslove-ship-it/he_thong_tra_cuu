import { FileText, Lock, ShieldAlert, ShieldBan } from "lucide-react";

import { resolveClassification } from "./classification";

export interface ClassificationBadgeProps {
  level?: string | null;
  rank?: number | null;
  /** Hide when THUONG (rank 0) to keep standard documents uncluttered unless requested. */
  showNormal?: boolean;
  prefix?: string;
}

function classificationIcon(rank: number) {
  if (rank >= 3) return <ShieldBan aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.75} />;
  if (rank === 2) return <ShieldAlert aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.75} />;
  if (rank === 1) return <Lock aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.75} />;
  return <FileText aria-hidden="true" className="ui-icon" size={13} strokeWidth={1.75} />;
}

export function ClassificationBadge({
  level,
  rank,
  showNormal = false,
  prefix,
}: ClassificationBadgeProps) {
  const info = resolveClassification(level, rank);
  if (!showNormal && info.rank === 0) return null;
  return (
    <span
      className="classification-badge"
      data-classification={info.level}
      data-rank={info.rank}
    >
      {classificationIcon(info.rank)}
      {prefix ? `${prefix}: ${info.label}` : info.label}
    </span>
  );
}

export interface ClassificationBannerProps {
  level?: string | null;
  rank?: number | null;
  aiDisabledByClassification?: boolean;
}

export function ClassificationBanner({
  level,
  rank,
  aiDisabledByClassification = false,
}: ClassificationBannerProps) {
  const info = resolveClassification(level, rank);
  if (info.rank < 1 && !aiDisabledByClassification) return null;
  return (
    <div
      className="classification-banner"
      data-classification={info.level}
      role="status"
    >
      <ClassificationBadge level={info.level} rank={info.rank} showNormal />
      <span>
        {aiDisabledByClassification
          ? `Tài liệu mức ${info.label}: chế độ tổng hợp AI cục bộ đang tắt theo cấu hình bảo mật (chỉ hiển thị nguyên văn).`
          : `Kết quả có chứa tài liệu mức ${info.label} — vui lòng sử dụng đúng phạm vi thẩm quyền và không sao chép ra ngoài.`}
      </span>
    </div>
  );
}
