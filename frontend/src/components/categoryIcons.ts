import {
  Archive,
  Bell,
  BookCopy,
  BookMarked,
  BookOpen,
  Briefcase,
  Building2,
  CalendarRange,
  ClipboardCheck,
  ClipboardList,
  FileCheck,
  Files,
  FileText,
  Flag,
  FlaskConical,
  Folders,
  Gavel,
  GitBranch,
  Handshake,
  Landmark,
  Layers,
  Library,
  Lightbulb,
  ListChecks,
  ListTodo,
  Mail,
  Newspaper,
  PenLine,
  RadioTower,
  Scale,
  ScanText,
  ScrollText,
  Send,
  ShieldCheck,
  Signpost,
  Stamp,
  Vote,
  Workflow,
  type LucideIcon,
} from "lucide-react";

import {
  type CategoryGroupKey,
  categoryGroupForDocType,
} from "./categoryGroups";

/**
 * Group header icons keyed by CategoryGroupKey.
 */
export const CATEGORY_GROUP_ICONS: Record<CategoryGroupKey, LucideIcon> = {
  statutory: BookCopy,
  executive_consolidated: Workflow,
  administrative: Briefcase,
  internal_party: ClipboardCheck,
  other_custom: Archive,
};

/**
 * Category icons keyed strictly by category CODE.
 * Every requested Lucide icon is verified present in the installed lucide-react version.
 */
export const CATEGORY_ICON_BY_CODE: Record<string, LucideIcon> = {
  // Nhóm 1: Văn bản Quy phạm Pháp luật
  HIEN_PHAP: Landmark,
  BO_LUAT: Library,
  LUAT: Scale,
  PHAP_LENH: Gavel,
  SAC_LENH: Stamp,
  LENH: ScrollText,
  NGHI_QUYET_LIEN_TICH: Handshake,
  NGHI_DINH: Building2,
  THONG_TU: FileText,
  THONG_TU_LIEN_TICH: Files,
  QUYET_DINH: FileCheck,

  // Nhóm 2: Điều hành & Văn bản hợp nhất
  VAN_BAN_HOP_NHAT: Layers,
  NGHI_QUYET: Vote,
  CHI_THI: Signpost,
  CONG_DIEN: RadioTower,

  // Nhóm 3: Văn bản Hành chính & Giao dịch
  CONG_VAN: Mail,
  THONG_BAO: Bell,
  HUONG_DAN: ListChecks,
  BAO_CAO: ClipboardList,
  TO_TRINH: Send,
  BIEN_BAN: PenLine,
  THONG_CAO: Newspaper,

  // Nhóm 4: Quy chế, Kế hoạch & Văn bản Đảng / Nội bộ
  KET_LUAN: Flag,
  QUY_DINH: ShieldCheck,
  QUY_CHE: BookOpen,
  DIEU_LE: BookMarked,
  CHUONG_TRINH: ListTodo,
  DE_AN: Lightbulb,
  PHUONG_AN: GitBranch,
  KE_HOACH: CalendarRange,

  // Nhóm 5: Khác, Thử nghiệm & Tùy biến
  CAC_LOAI_VAN_BAN_KHAC: Folders,
  THU_NGHIEM_OCR: ScanText,
  PUBLIC_PDF_TEST: FlaskConical,
};

export const DOC_TYPE_TO_CATEGORY_CODE: Record<string, string> = {
  constitution: "HIEN_PHAP",
  code: "BO_LUAT",
  law: "LUAT",
  ordinance: "PHAP_LENH",
  decree_law: "SAC_LENH",
  order: "LENH",
  joint_resolution: "NGHI_QUYET_LIEN_TICH",
  decree: "NGHI_DINH",
  circular: "THONG_TU",
  joint_circular: "THONG_TU_LIEN_TICH",
  decision: "QUYET_DINH",
  consolidated: "VAN_BAN_HOP_NHAT",
  resolution: "NGHI_QUYET",
  directive: "CHI_THI",
  telegram: "CONG_DIEN",
  official_letter: "CONG_VAN",
  notice: "THONG_BAO",
  guideline: "HUONG_DAN",
  report: "BAO_CAO",
  proposal: "TO_TRINH",
  minutes: "BIEN_BAN",
  communique: "THONG_CAO",
  conclusion: "KET_LUAN",
  regulation: "QUY_DINH",
  statute: "QUY_CHE",
  charter: "DIEU_LE",
  program: "CHUONG_TRINH",
  scheme: "DE_AN",
  action_plan: "PHUONG_AN",
  plan: "KE_HOACH",
  other: "CAC_LOAI_VAN_BAN_KHAC",
};

export const DEFAULT_CATEGORY_ICON: LucideIcon = FileText;

export function getCategoryIcon(code?: string | null): LucideIcon {
  const normalized = (code ?? "").trim().toUpperCase();
  if (!normalized) return DEFAULT_CATEGORY_ICON;
  return CATEGORY_ICON_BY_CODE[normalized] ?? DEFAULT_CATEGORY_ICON;
}

export function getDocTypeIcon(docType?: string | null): LucideIcon {
  const normalized = (docType ?? "").trim().toLowerCase();
  if (!normalized) return DEFAULT_CATEGORY_ICON;
  const categoryCode = DOC_TYPE_TO_CATEGORY_CODE[normalized];
  if (!categoryCode) return DEFAULT_CATEGORY_ICON;
  return CATEGORY_ICON_BY_CODE[categoryCode] ?? DEFAULT_CATEGORY_ICON;
}

export function getDocTypeGroupKey(docType?: string | null): CategoryGroupKey {
  return categoryGroupForDocType(docType) ?? "other_custom";
}

export function getGroupIcon(groupKey: CategoryGroupKey): LucideIcon {
  return CATEGORY_GROUP_ICONS[groupKey] ?? Archive;
}
