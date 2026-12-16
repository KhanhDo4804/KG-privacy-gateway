// Nhãn tiếng Việt dùng chung cho các màn admin nối API.
import type { Kind, LogEntry, PolicyRequestStatus, RequestChoice, RunStatus, StageBrief } from "./api";
import { METHOD_LABELS, pct } from "./gates";

export const KIND_LABEL: Record<Kind, string> = { nhay_cam: "Chỉ che nhạy cảm", che_het: "Che hết" };

export function hasMultipleKinds(rows: readonly { kind: Kind }[]): boolean {
  return rows.some((row) => row.kind !== rows[0].kind);
}

export const LOAI_TEXT: Record<string, string> = { thuong: "Thường", nhay_cam: "Nhạy cảm", danh_muc: "Danh mục" };

export const REQUEST_CHIP: Record<PolicyRequestStatus, { cls: string; text: string }> = {
  cho_chon_mien: { cls: "gw-chip warn", text: "Chờ admin chọn miền" },
  dang_soan_nhap: { cls: "gw-chip info", text: "Đang soạn nháp" },
  cho_duyet: { cls: "gw-chip warn", text: "Chờ duyệt chính sách" },
  loi_soan_nhap: { cls: "gw-chip bad", text: "Lỗi soạn nháp" },
  bi_tu_choi: { cls: "gw-chip bad", text: "Bị từ chối" },
  da_kiem_dinh: { cls: "gw-chip ok", text: "Đã kiểm định" },
};

export const domainName = (mien: string) => (mien === "nhan_su" ? "Nhân sự" : mien);

/** Loại yêu cầu chính sách; chưa có lựa chọn thì đang chờ admin chọn. */
export const requestType = (choice: RequestChoice | null | undefined) =>
  (!choice ? "Chờ chọn" : choice.kieu === "bo_sung" ? `Bổ sung vào ${domainName(choice.mien ?? "")}` : "Miền mới");

export const STATUS: Record<RunStatus, { label: string; tone: string; color: string }> = {
  exported: { label: "Đã xuất", tone: "ok", color: "#15803D" },
  fix_passed: { label: "Đạt sau Fix · chưa xuất", tone: "ok", color: "#4ADE80" },
  audit_passed: { label: "Đạt, chưa Fix", tone: "ok", color: "#86EFAC" },
  waiting_fix: { label: "Chờ Fix", tone: "warn", color: "#F59E0B" },
  fix_failed: { label: "Chưa đạt sau Fix", tone: "bad", color: "#B91C1C" },
  exception_pending: { label: "Ngoại lệ chờ duyệt", tone: "warn", color: "#7C3AED" },
  exception_approved: { label: "Ngoại lệ đã duyệt", tone: "info", color: "#6366F1" },
  exception_rejected: { label: "Ngoại lệ bị từ chối", tone: "bad", color: "#7F1D1D" },
};
export const STATUS_ORDER: RunStatus[] = [
  "exported", "fix_passed", "audit_passed", "waiting_fix", "fix_failed", "exception_pending", "exception_approved", "exception_rejected",
];

const ACTIONS: Record<string, string> = {
  login: "đăng nhập", login_failed: "đăng nhập sai", logout: "đăng xuất", audit: "kiểm định",
  audit_rejected: "bị từ chối khi tải file", fix: "chạy Fix", full_mask_fix: "Fix bản che hết", export: "xuất ban_nhap_da_sua.tsv",
  view_person: "xem chi tiết người", view_file: "xem file đã tải lên", policy_change: "đổi chính sách", exception_request: "gửi yêu cầu ngoại lệ",
  exception_approve: "duyệt ngoại lệ", exception_reject: "từ chối ngoại lệ",
  policy_request: "gửi yêu cầu kiểm định", policy_draft: "nhận bản nháp chính sách", policy_draft_start: "chạy lại LLM soạn nháp",
  policy_draft_resume: "soạn lại nháp sau khi máy chủ khởi động lại", policy_draft_failed: "bị ngắt soạn nháp, chờ Admin", policy_edit: "sửa bản nháp chính sách",
  policy_choice: "chọn hướng xử lý yêu cầu",
  policy_approve: "duyệt chính sách và kiểm định", policy_reject: "từ chối yêu cầu kiểm định", policy_domain_select: "chọn miền chính sách",
  account_create: "tạo tài khoản nhân viên", account_update: "cập nhật tài khoản nhân viên",
};

export const methodName = (method: string) => METHOD_LABELS[method] ?? method;

const two = (value: number) => String(value).padStart(2, "0");

/** Giờ địa phương dạng 12/12 21:40; `withYear` thêm năm: 12/12/2026 21:40. */
export function shortTime(iso: string | null | undefined, withYear = false): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const day = `${two(date.getDate())}/${two(date.getMonth() + 1)}${withYear ? `/${date.getFullYear()}` : ""}`;
  return `${day} ${two(date.getHours())}:${two(date.getMinutes())}`;
}

/** Tóm tắt một bước cho bảng: "61/600 · 10,2%". */
export function stageText(stage: Pick<StageBrief, "result" | "metrics"> | null): string {
  if (!stage) return "—";
  const { hits, subjects, rate } = stage.metrics;
  return hits === undefined || subjects === undefined || rate === undefined ? stage.result : `${hits}/${subjects} · ${pct(rate)}`;
}

export function describeAction(entry: LogEntry): string {
  const who = entry.name ?? entry.account;
  const action = entry.action === "export" && entry.file ? `xuất ${entry.file}`
    : entry.action === "view_file" && entry.file ? `xem file ${entry.file}` : ACTIONS[entry.action] ?? entry.action;
  const parts = [`${who} ${action}`];
  if (entry.version_to) parts.push(`v${entry.version_from} → v${entry.version_to}`);
  if (entry.changes?.length) parts.push(entry.changes.join("; "));
  if (entry.mien) parts.push(`miền ${domainName(entry.mien)}${entry.policy_version ? ` v${entry.policy_version}` : ""}`);
  if (entry.choice) parts.push(`${requestType(entry.choice)}${entry.choice.tu_dong ? " (Gateway soạn trước)" : ""}`);
  if (entry.overlaps?.length) parts.push(`trùng ${entry.overlaps.map((item) => `${item.trung}/${item.tong} với ${domainName(item.mien)} v${item.policy_version}`).join(", ")}`);
  if (entry.added?.length) parts.push(`thêm ${entry.added.join(", ")}`);
  if (entry.action === "policy_draft" && entry.status) {
    parts.push(entry.served_model ? `${entry.status} (${entry.provider}, ${entry.served_model})` : entry.status);
  }
  if (entry.kind) parts.push(KIND_LABEL[entry.kind as Kind] ?? entry.kind);
  if (entry.result) parts.push(entry.result);
  if (entry.target) parts.push(`${entry.target}${entry.stage === "fix" ? " (sau Fix)" : ""}`);
  if (entry.error) parts.push(entry.error === "policy" ? "quan_he.csv khác chính sách" : entry.error === "names" ? "bản nháp còn họ tên trong giá trị" : "sai định dạng");
  if (entry.note) parts.push(`ghi chú: ${entry.note}`);
  return parts.join(" · ");
}

export const num = (value: number | null | undefined) => (value === null || value === undefined ? "—" : value.toLocaleString("vi-VN"));
