import { DOC_TYPE_LABELS } from "./documentDisplay";

export type CategoryGroupKey =
  | "statutory"
  | "executive_consolidated"
  | "administrative"
  | "internal_party"
  | "other_custom";

export interface CategoryLike {
  id: string;
  code?: string;
  name: string;
  document_count?: number;
}

export interface CategoryGroupSpec {
  key: CategoryGroupKey;
  label: string;
  shortLabel: string;
  codes: readonly string[];
}

export interface CategoryGroupBucket<T extends CategoryLike> {
  key: CategoryGroupKey;
  label: string;
  shortLabel: string;
  items: T[];
  totalDocuments: number;
}

/**
 * Single source of truth grouping Vietnam's 31 standard document categories
 * (plus test/custom categories) into 5 clean UI groups.
 */
export const CATEGORY_GROUP_SPECS: readonly CategoryGroupSpec[] = [
  {
    key: "statutory",
    label: "Văn bản Quy phạm Pháp luật",
    shortLabel: "VBQPPL",
    codes: [
      "HIEN_PHAP",
      "BO_LUAT",
      "LUAT",
      "PHAP_LENH",
      "SAC_LENH",
      "LENH",
      "NGHI_QUYET_LIEN_TICH",
      "NGHI_DINH",
      "THONG_TU",
      "THONG_TU_LIEN_TICH",
      "QUYET_DINH",
    ],
  },
  {
    key: "executive_consolidated",
    label: "Điều hành & Văn bản hợp nhất",
    shortLabel: "Điều hành & VBHN",
    codes: [
      "VAN_BAN_HOP_NHAT",
      "NGHI_QUYET",
      "CHI_THI",
      "CONG_DIEN",
    ],
  },
  {
    key: "administrative",
    label: "Văn bản Hành chính & Giao dịch",
    shortLabel: "Hành chính",
    codes: [
      "CONG_VAN",
      "THONG_BAO",
      "HUONG_DAN",
      "BAO_CAO",
      "TO_TRINH",
      "BIEN_BAN",
      "THONG_CAO",
    ],
  },
  {
    key: "internal_party",
    label: "Quy chế, Kế hoạch & Văn bản Đảng / Nội bộ",
    shortLabel: "Quy chế & Nội bộ",
    codes: [
      "KET_LUAN",
      "QUY_DINH",
      "QUY_CHE",
      "DIEU_LE",
      "CHUONG_TRINH",
      "DE_AN",
      "PHUONG_AN",
      "KE_HOACH",
    ],
  },
  {
    key: "other_custom",
    label: "Khác, Thử nghiệm & Tùy biến",
    shortLabel: "Khác & Thử nghiệm",
    codes: [
      "CAC_LOAI_VAN_BAN_KHAC",
      "THU_NGHIEM_OCR",
      "PUBLIC_PDF_TEST",
    ],
  },
];

const CODE_TO_GROUP = new Map<string, { key: CategoryGroupKey; order: number }>();
for (const spec of CATEGORY_GROUP_SPECS) {
  spec.codes.forEach((code, idx) => {
    CODE_TO_GROUP.set(code.toUpperCase(), { key: spec.key, order: idx });
  });
}

const NAME_TO_GROUP = new Map<string, { key: CategoryGroupKey; order: number }>([
  ["hien phap", { key: "statutory", order: 0 }],
  ["bo luat", { key: "statutory", order: 1 }],
  ["luat", { key: "statutory", order: 2 }],
  ["phap lenh", { key: "statutory", order: 3 }],
  ["sac lenh", { key: "statutory", order: 4 }],
  ["lenh", { key: "statutory", order: 5 }],
  ["nghi quyet lien tich", { key: "statutory", order: 6 }],
  ["nghi dinh", { key: "statutory", order: 7 }],
  ["thong tu", { key: "statutory", order: 8 }],
  ["thong tu lien tich", { key: "statutory", order: 9 }],
  ["quyet dinh", { key: "statutory", order: 10 }],
  ["van ban hop nhat", { key: "executive_consolidated", order: 0 }],
  ["nghi quyet", { key: "executive_consolidated", order: 1 }],
  ["chi thi", { key: "executive_consolidated", order: 2 }],
  ["cong dien", { key: "executive_consolidated", order: 3 }],
  ["cong van", { key: "administrative", order: 0 }],
  ["thong bao", { key: "administrative", order: 1 }],
  ["huong dan", { key: "administrative", order: 2 }],
  ["bao cao", { key: "administrative", order: 3 }],
  ["to trinh", { key: "administrative", order: 4 }],
  ["bien ban", { key: "administrative", order: 5 }],
  ["thong cao", { key: "administrative", order: 6 }],
  ["ket luan", { key: "internal_party", order: 0 }],
  ["quy dinh", { key: "internal_party", order: 1 }],
  ["quy che", { key: "internal_party", order: 2 }],
  ["dieu le", { key: "internal_party", order: 3 }],
  ["chuong trinh", { key: "internal_party", order: 4 }],
  ["de an", { key: "internal_party", order: 5 }],
  ["phuong an", { key: "internal_party", order: 6 }],
  ["ke hoach", { key: "internal_party", order: 7 }],
]);

function resolveCategoryGroup(cat: CategoryLike): { key: CategoryGroupKey; order: number } | undefined {
  const code = (cat.code ?? "").trim().toUpperCase();
  if (code) {
    const byCode = CODE_TO_GROUP.get(code);
    if (byCode) return byCode;
  }
  return NAME_TO_GROUP.get(foldVietnameseSearch(cat.name));
}

export function foldVietnameseSearch(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .trim();
}

export function groupCategories<T extends CategoryLike>(
  categories: readonly T[],
): CategoryGroupBucket<T>[] {
  const buckets = new Map<CategoryGroupKey, T[]>();
  for (const spec of CATEGORY_GROUP_SPECS) {
    buckets.set(spec.key, []);
  }

  for (const cat of categories) {
    const info = resolveCategoryGroup(cat);
    const key: CategoryGroupKey = info ? info.key : "other_custom";
    buckets.get(key)!.push(cat);
  }

  const result: CategoryGroupBucket<T>[] = [];
  for (const spec of CATEGORY_GROUP_SPECS) {
    const list = buckets.get(spec.key) ?? [];
    if (list.length === 0) continue;
    list.sort((a, b) => {
      const orderA = resolveCategoryGroup(a)?.order ?? 999;
      const orderB = resolveCategoryGroup(b)?.order ?? 999;
      if (orderA !== orderB) return orderA - orderB;
      return a.name.localeCompare(b.name, "vi");
    });
    const totalDocuments = list.reduce((sum, item) => sum + (item.document_count ?? 0), 0);
    result.push({
      key: spec.key,
      label: spec.label,
      shortLabel: spec.shortLabel,
      items: list,
      totalDocuments,
    });
  }
  return result;
}

const DOC_TYPE_TO_GROUP: Record<string, CategoryGroupKey> = {
  constitution: "statutory",
  code: "statutory",
  law: "statutory",
  ordinance: "statutory",
  decree_law: "statutory",
  order: "statutory",
  joint_resolution: "statutory",
  decree: "statutory",
  circular: "statutory",
  joint_circular: "statutory",
  decision: "statutory",
  consolidated: "executive_consolidated",
  resolution: "executive_consolidated",
  directive: "executive_consolidated",
  telegram: "executive_consolidated",
  official_letter: "administrative",
  notice: "administrative",
  guideline: "administrative",
  report: "administrative",
  proposal: "administrative",
  minutes: "administrative",
  communique: "administrative",
  conclusion: "internal_party",
  regulation: "internal_party",
  statute: "internal_party",
  charter: "internal_party",
  program: "internal_party",
  scheme: "internal_party",
  action_plan: "internal_party",
  plan: "internal_party",
  other: "other_custom",
};

export function categoryGroupForDocType(docType?: string | null): CategoryGroupKey | null {
  if (!docType) return null;
  return DOC_TYPE_TO_GROUP[docType.trim().toLowerCase()] ?? "other_custom";
}

export interface DocTypeGroupBucket {
  key: CategoryGroupKey;
  label: string;
  options: Array<{ value: string; label: string }>;
}

/**
 * Group the 31 document types into matching <optgroup> sections for select controls.
 */
export const DOC_TYPE_GROUPS: readonly DocTypeGroupBucket[] = CATEGORY_GROUP_SPECS.map((spec) => {
  const options: Array<{ value: string; label: string }> = [];
  for (const [value, label] of Object.entries(DOC_TYPE_LABELS)) {
    const groupKey = DOC_TYPE_TO_GROUP[value] ?? "other_custom";
    if (groupKey === spec.key) {
      options.push({ value, label });
    }
  }
  return {
    key: spec.key,
    label: spec.label,
    options,
  };
}).filter((group) => group.options.length > 0);
