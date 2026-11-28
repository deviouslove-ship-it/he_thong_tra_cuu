import type { ClassificationLevel } from "../types";

export const CLASSIFICATION_RANK: Record<ClassificationLevel, number> = {
  THUONG: 0,
  MAT: 1,
  TOI_MAT: 2,
  TUYET_MAT: 3,
};

export const CLASSIFICATION_OPTIONS: Array<{
  level: ClassificationLevel;
  rank: number;
  label: string;
}> = [
  { level: "THUONG", rank: 0, label: "Thường" },
  { level: "MAT", rank: 1, label: "Mật" },
  { level: "TOI_MAT", rank: 2, label: "Tối mật" },
  { level: "TUYET_MAT", rank: 3, label: "Tuyệt mật" },
];

export function resolveClassification(
  level?: string | null,
  rank?: number | null,
): { level: ClassificationLevel; rank: number; label: string } {
  const normalized = (level ?? "").trim().toUpperCase();
  const byLevel = CLASSIFICATION_OPTIONS.find((item) => item.level === normalized);
  if (byLevel) return byLevel;
  if (typeof rank === "number" && Number.isInteger(rank)) {
    const byRank = CLASSIFICATION_OPTIONS.find((item) => item.rank === rank);
    if (byRank) return byRank;
  }
  return CLASSIFICATION_OPTIONS[0];
}
