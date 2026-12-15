import type { AdminUserItem } from "../types";
import { CLASSIFICATION_OPTIONS } from "./classification";
import { formatRoleList } from "./roleLabels";

interface Props {
  current?: AdminUserItem;
  categoryNames: Map<string, string>;
  roles: string[];
  rank: number;
  all: boolean;
  categories: string[];
  review: string[];
  disabled: boolean;
  expires: string;
  mustChange: boolean;
  resetPassword: boolean;
}

export function PermissionChanges({
  current, categoryNames, roles, rank, all, categories, review,
  disabled, expires, mustChange, resetPassword,
}: Props) {
  if (!current) return null;
  const changes: string[] = [];
  const level = (value: number) => CLASSIFICATION_OPTIONS.find((opt) => opt.rank === value)?.label ?? String(value);
  function compare(label: string, before: string, after: string) {
    if (before !== after) changes.push(`${label}: ${before} → ${after}`);
  }
  function scope(label: string, before: string[], after: string[], wasAll = false, isAll = false) {
    const names = (ids: string[]) => ids.map((id) => categoryNames.get(id) ?? id).join(", ") || "Chưa cấp";
    if (wasAll || isAll) {
      if (wasAll !== isAll) compare(label, wasAll ? "Tất cả" : names(before), isAll ? "Tất cả" : names(after));
      return;
    }
    const added = after.filter((id) => !before.includes(id));
    const removed = before.filter((id) => !after.includes(id));
    if (added.length) changes.push(`${label} · Thêm ${names(added)}`);
    if (removed.length) changes.push(`${label} · Bỏ ${names(removed)}`);
  }
  compare("Vai trò", formatRoleList([...current.roles].sort()), formatRoleList([...roles].sort()));
  compare("Cấp độ mật", level(current.clearance_rank ?? 0), level(rank));
  compare("Hạn quyền", current.clearance_expires_at?.slice(0, 10) || "Không đặt", expires || "Không đặt");
  scope("Tra cứu", current.category_ids ?? [], categories, !!current.all_categories, all);
  scope("Thẩm định", current.review_category_ids ?? [], roles.includes("REVIEWER") ? review : []);
  if (current.disabled !== disabled) changes.push(disabled ? "Khóa tài khoản" : "Bỏ trạng thái vô hiệu hóa");
  if (current.must_change_password !== mustChange) changes.push(mustChange ? "Yêu cầu đổi mật khẩu" : "Bỏ yêu cầu đổi mật khẩu");
  if (resetPassword) changes.push("Đặt lại mật khẩu");
  return (
    <div aria-live="polite">
      {changes.length > 0 && (
        <div className="permission-changes">
          <strong>Thay đổi quyền và đăng nhập sau khi lưu · {current.username}</strong>
          <ul>{changes.map((line) => <li key={line}>{line}</li>)}</ul>
          {!all && categories.length === 0 && <p>Tài khoản sẽ không có danh mục để tra cứu.</p>}
        </div>
      )}
    </div>
  );
}
