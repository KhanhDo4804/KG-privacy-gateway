// Gọi API Gateway của máy chủ nội bộ (audit_demo/gateway.py). Phiên đăng nhập là cookie HttpOnly do máy chủ ký;
// trình duyệt không đọc được và không tự quyết vai trò.

import type { Account } from "./Logo";

export type Kind = "nhay_cam" | "che_het";
export const FILE_FIELDS = [
  { field: "ban_nhap", name: "ban_nhap.tsv" },
  { field: "anh_xa", name: "anh_xa.tsv" },
  { field: "kg_goc", name: "kg_goc.tsv" },
] as const;
// quan_he.csv không tải lên: máy chủ dùng chính sách quan hệ hiện hành do Admin quản lý (nhân viên chỉ xem).
export type FileField = (typeof FILE_FIELDS)[number]["field"];

export interface PolicyDifference { quan_he: string; cot: string; da_duyet: string; tai_len: string }

export class ApiError extends Error {
  constructor(public status: number, message: string, public kind?: string, public differences: PolicyDifference[] = []) {
    super(message);
  }
}

/** Yêu cầu kiểm định cho bộ dữ liệu chưa có chính sách (Phase LP). Khi đã kiểm định, cùng `run_id` có kết quả trong lịch sử. */
export type PolicyRequestStatus = "cho_chon_mien" | "dang_soan_nhap" | "cho_duyet" | "loi_soan_nhap" | "bi_tu_choi" | "da_kiem_dinh";
export interface PolicyRequestView {
  run_id: string; kind: Kind; created_at: string; status: PolicyRequestStatus; reason: string | null;
  decided_at: string | null; mien: string | null; policy_version: number | null;
}

export interface TwoKeyMetrics {
  violations: number; schema_flags: number; strongest: string; hits: number; subjects: number; rate: number;
  wilson_95: [number, number]; retained_ordinary_fraction: number; median_relative_error: number | null;
  /** Từ 13/12/2026; lần kiểm định cũ không có. */
  named_sensitive_facts?: number;
  checks?: { strict: boolean; schema: boolean; retained: boolean; relative_error: boolean | "khong_ap_dung"; named_sensitive?: boolean };
}
export interface FixStepResult {
  step: string; label: string; changed: number; passed: boolean; metrics: TwoKeyMetrics;
}
export interface ExposedPerson {
  name: string;
  shared_fields: string[];
}
export interface RunResult {
  run_id: string;
  kind: Kind;
  stage: "audit" | "fix";
  passed: boolean;
  result: "Đạt" | "Chưa đạt";
  reasons: string[];
  metrics: TwoKeyMetrics;
  exposed: string[];
  exposed_count: number;
  exposed_people?: ExposedPerson[];
  /** Tỉ lệ đoán đúng của từng cách tấn công; lần kiểm định cũ có thể không có. */
  methods?: Record<string, { hits: number; rate: number; wilson_95: [number, number] | null }> | null;
  /** Người từng cách tấn công đoán đúng. Chỉ có ngay sau kiểm định và Fix, không lưu lại. */
  method_people?: Record<string, ExposedPerson[]>;
  seconds: number;
  steps?: FixStepResult[];
}

async function fetchResponse(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: "same-origin", ...init });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ Gateway.");
  }
  if (!response.ok) {
    let body: { detail?: unknown; error?: string; differences?: PolicyDifference[] } = {};
    try { body = await response.json(); } catch { /* phản hồi không phải JSON */ }
    const detail = typeof body.detail === "string" ? body.detail : `Máy chủ trả lỗi ${response.status}.`;
    throw new ApiError(response.status, detail, body.error, body.differences ?? []);
  }
  return response;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await fetchResponse(path, init)).json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const login = (email: string, password: string) => request<Account>("/api/gateway/login", json({ email, password }));
export const me = () => request<Account>("/api/gateway/me");
export const logout = () => request<{ signed_out: boolean }>("/api/gateway/logout", { method: "POST" });

/** Kết quả kiểm định, hoặc yêu cầu vừa tạo khi bộ dữ liệu chưa có chính sách dùng ngay được. */
export function audit(kind: Kind, files: Record<FileField, File>, description: string): Promise<RunResult | { request: PolicyRequestView }> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("description", description);
  for (const { field, name } of FILE_FIELDS) form.append(field, files[field], name);
  return request("/api/gateway/audit", { method: "POST", body: form });
}

export async function fixFullMask(draft: File, publicKg: File | null) {
  const form = new FormData();
  form.append("kind", "che_het");
  form.append("ban_nhap", draft);
  if (publicKg) form.append("kg_cong_khai", publicKg);
  const response = await fetchResponse("/api/gateway/fix-full-mask", { method: "POST", body: form });
  const removed = response.headers.get("X-Fix-Removed");
  return { blob: await response.blob(), changed: Number(response.headers.get("X-Fix-Changed")),
    removed: removed === null ? null : Number(removed) };
}

export const fix = (runId: string) => request<RunResult>(`/api/gateway/runs/${encodeURIComponent(runId)}/fix`, { method: "POST" });

/** Tải bản nháp đã sửa. Máy chủ chỉ cho tải khi kết quả sau Fix là Đạt (hoặc ngoại lệ đã được duyệt) và đúng tài khoản
 *  đã tạo lần kiểm định. Tên file do máy chủ đặt: bản xuất theo ngoại lệ có tên riêng và dòng đầu ghi rõ là ngoại lệ. */
export async function exportRun(runId: string): Promise<{ blob: Blob; name: string }> {
  let response: Response;
  try {
    response = await fetch(`/api/gateway/runs/${encodeURIComponent(runId)}/export`, { credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ Gateway.");
  }
  if (!response.ok) {
    let detail = `Máy chủ trả lỗi ${response.status}.`;
    try { const body = await response.json(); if (typeof body.detail === "string") detail = body.detail; } catch { /* bỏ qua */ }
    throw new ApiError(response.status, detail);
  }
  const disposition = response.headers?.get?.("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "ban_nhap_da_sua.tsv";
  return { blob: await response.blob(), name };
}

// ---------- Ngoại lệ (nhân viên gửi khi sau Fix vẫn Chưa đạt) ----------

export type ExceptionState = "pending" | "approved" | "rejected";
export interface ExceptionView {
  status: ExceptionState; reason: string; requested_at: string; account: string;
  decided_at: string | null; decided_by: string | null; note: string | null;
}
export const requestException = (runId: string, reason: string) =>
  request<ExceptionView>(`/api/gateway/runs/${encodeURIComponent(runId)}/exception`, json({ reason }));
export const exceptionStatus = (runId: string) =>
  request<ExceptionView | { status: null }>(`/api/gateway/runs/${encodeURIComponent(runId)}/exception`);

// ---------- Lịch sử kiểm định của chính nhân viên (còn nguyên sau khi đăng xuất) ----------

export interface MyRun {
  run_id: string; created_at: string; kind: Kind; audit: StageBrief; fix: StageBrief | null; exception: ExceptionView | null;
  exports: number; last_export: string | null; mien?: string; policy_version: number; policy_current_version: number;
  can_fix: boolean; can_export: boolean; export_by_exception: boolean;
}
/** Mở lại một lần kiểm định. Không có `exposed_people` và `method_people`: danh sách tên chỉ có trong phản hồi kiểm định và Fix, không lưu lại. */
export interface MyRunDetail extends MyRun { audit_result: RunResult; fix_result: RunResult | null }
export type UploadedFiles = Partial<Record<FileField, { name: string; bytes: number }>>;
/** Nội dung nguyên văn một file của lần kiểm định. Đường dẫn này chỉ trả cho tài khoản đã tải file đó lên. */
export const uploadedFileText = async (runId: string, field: FileField) =>
  (await fetchResponse(`/api/gateway/runs/${encodeURIComponent(runId)}/files/${field}`)).text();
/** Như trên, cho admin: file của mọi tài khoản. Mỗi lần mở ghi một dòng nhật ký. */
export const adminFileText = async (runId: string, field: FileField) =>
  (await fetchResponse(`/api/gateway/admin/runs/${encodeURIComponent(runId)}/files/${field}`)).text();
export const myRuns = () => request<{ runs: MyRun[]; total: number; policy_requests?: PolicyRequestView[] }>("/api/gateway/runs");
export const myRun = (runId: string) =>
  request<(MyRunDetail | { policy_request: PolicyRequestView }) & { uploaded_files?: UploadedFiles }>(`/api/gateway/runs/${encodeURIComponent(runId)}`);

// ---------- Chính sách hiện hành (mọi tài khoản xem; chỉ admin sửa) ----------

export interface PolicyRelation {
  quan_he: string; loai: "thuong" | "nhay_cam" | "danh_muc"; nguoi_ngoai_biet: "co" | "khong";
  kieu_dau: string; kieu_duoi: string; chieu_xuoi: string;
}
export interface Policy {
  version: number; updated_at: string | null; updated_by: string | null;
  relations: Record<Kind, PolicyRelation[]>;
  /** Tên quan hệ của từng chính sách đã duyệt, mọi miền. Bộ file nằm trọn trong một danh sách thì không thiếu chính sách. */
  known_relations?: Record<Kind, string[][]>;
}
export interface PolicyChange { field: "relation"; text: string; kind?: Kind; quan_he?: string; cot?: string; old: unknown; new: unknown }
export interface AdminPolicy extends Policy {
  editable: { loai: string[] };
  history: LogEntry[];
  domains?: string[];
  /** Bản chỉ che nhạy cảm: phiên bản đã thêm từng quan hệ, chỉ có quan hệ thêm sau phiên bản đầu. */
  added?: Record<string, number>;
}
/** Chính sách của một miền mới: chỉ có bản chỉ che nhạy cảm, đổi qua màn duyệt yêu cầu. */
export interface DomainPolicy {
  mien: string; domains: string[]; version: number; relations: Record<Kind, PolicyRelation[]>; added?: Record<string, number>;
}
/** Chỉ `loai` sửa được; máy chủ từ chối mọi cột khác (kể cả nguoi_ngoai_biet, không phép chấm nào đọc cột này). */
export type RelationEdit = { quan_he: string } & Partial<Pick<PolicyRelation, "loai">>;

export const getPolicy = () => request<Policy>("/api/gateway/policy");
export const policyCsvUrl = (kind: Kind) => `/api/gateway/policy/${kind}/quan_he.csv`;

// ---------- Cổng admin (chỉ vai trò admin; tài khoản user nhận 404) ----------

export type RunStatus = "exported" | "fix_passed" | "fix_failed" | "waiting_fix" | "audit_passed"
  | "exception_pending" | "exception_approved" | "exception_rejected";
export interface StageBrief {
  passed: boolean; result: "Đạt" | "Chưa đạt"; exposed_count: number; seconds: number; steps: string[] | null;
  metrics: Partial<TwoKeyMetrics>;
}
export interface AccountView { email: string; name: string; dept: string; role: string | null }
export interface ManagedAccount extends Account { active: boolean }
export interface RunSummary {
  run_id: string; created_at: string; kind: Kind; account: AccountView; status: RunStatus;
  audit: StageBrief; fix: StageBrief | null; exports: number; last_export: string | null;
  mien?: string; policy_version: number; exception: ExceptionView | null;
}
export interface MethodAggregate { hits: number; answered: number; rho: number; wilson_95: [number, number] | null; mrr: number | null }
export interface StageDetail extends Omit<StageBrief, "steps"> {
  reasons: string[]; exposed: string[]; methods: Record<string, MethodAggregate> | null;
  steps: { step: string; label: string; changed: number; passed: boolean; metrics: Partial<TwoKeyMetrics> }[] | null;
  at: string | null;
}
export interface RunDetail extends Omit<RunSummary, "audit" | "fix"> {
  settings: { seed: number; two_key: string; corpus_label: string };
  files: Record<string, { bytes: number }>; uploaded_files?: UploadedFiles;
  audit: StageDetail; fix: StageDetail | null;
}
export interface KindCounts {
  runs: number; passed: number; failed: number; audit_passed: number; fixed: number; exported: number;
  status: Record<RunStatus, number>;
}
export interface AdminSummary {
  runs: number; accounts: number; by_kind: Record<Kind, KindCounts>; recent: RunSummary[]; exceptions_pending: number;
  settings: { seed: number; two_key: string };
}
export interface LogEntry {
  at: string; account: string; name: string | null; role: string | null; action: string; run_id: string | null;
  kind?: string; result?: string; target?: string; stage?: string; error?: string; steps?: string[]; file?: string;
  mien?: string; policy_version?: number; status?: string; provider?: string | null; served_model?: string | null;
  exception?: boolean; note?: string; version_from?: number; version_to?: number; changes?: string[];
  choice?: RequestChoice | null; overlaps?: DomainOverlap[] | null; added?: string[] | null;
}
export interface LogPage { total: number; offset: number; limit: number; items: LogEntry[] }

// `named`, `masked`: số node tên và số mã ANO_ gắn với giá trị (không phải số người).
export interface EvidenceValue { id: string; type: string; degree: number; relations: string[]; named?: number; masked?: number }
export interface EvidenceCandidate { label: string; score: number; rank: number | null; in_top: boolean; truth: boolean; links: number[] }
// Vài ứng viên khác và mã ẩn danh khác cùng mang các giá trị chung; không bao giờ là ứng viên đúng.
export interface EvidenceOther { label: string; score: number; rank: number | null; links: number[] }
export interface EvidenceKey { id: string; links: number[] }
export interface PersonMethodRow {
  method: string; family: "structural" | "control"; hit: boolean; prediction: string | null; population: number | null;
  top1: string | null; score: number | null; margin: number | null; ties: number | null;
  truth: { rank: number | null; score: number; tied: number | null } | null;
}
export interface PersonDetail {
  run_id: string; kind: Kind; stage: "audit" | "fix"; target: string; strongest: string; exposed: boolean; candidates: number;
  graph: {
    target: string; sensitive: { relation: string; value: string }[]; values: EvidenceValue[]; more_values: number;
    own_values: number; candidates: EvidenceCandidate[]; other_candidates?: EvidenceOther[]; other_keys?: EvidenceKey[];
  };
  methods: PersonMethodRow[]; note: string;
}

export const adminSummary = () => request<AdminSummary>("/api/gateway/admin/summary");
export const adminRuns = (account?: string) =>
  request<{ runs: RunSummary[] }>(`/api/gateway/admin/runs${account ? `?account=${encodeURIComponent(account)}` : ""}`);
export const adminAccounts = () =>
  request<{ accounts: ManagedAccount[]; editable: boolean }>("/api/gateway/admin/accounts");
export const createEmployee = (email: string, name: string, dept: string, password: string) =>
  request<ManagedAccount>("/api/gateway/admin/accounts", json({ email, name, dept, password }));
export const updateEmployee = (email: string, name: string, dept: string, active: boolean, password: string) =>
  request<ManagedAccount>(`/api/gateway/admin/accounts/${encodeURIComponent(email)}`, {
    ...json({ name, dept, active, password: password || null }), method: "PUT",
  });
export const adminRun = (runId: string) => request<RunDetail>(`/api/gateway/admin/runs/${encodeURIComponent(runId)}`);
export const adminPerson = (runId: string, target: string, stage: "audit" | "fix") =>
  request<PersonDetail>(`/api/gateway/admin/runs/${encodeURIComponent(runId)}/people/${encodeURIComponent(target)}?stage=${stage}`);
export const adminLog = (offset = 0, limit = 50) => request<LogPage>(`/api/gateway/admin/log?offset=${offset}&limit=${limit}`);

export const adminPolicy = () => request<AdminPolicy>("/api/gateway/admin/policy");
export const domainPolicy = (mien: string) => request<DomainPolicy>(`/api/gateway/admin/policy?mien=${encodeURIComponent(mien)}`);
export const savePolicy = (version: number, relations: Partial<Record<Kind, RelationEdit[]>>) =>
  request<Policy & { changes: PolicyChange[] }>("/api/gateway/admin/policy", {
    ...json({ version, relations }), method: "PUT",
  });

export const adminExceptions = () => request<{ pending: number; exceptions: RunSummary[] }>("/api/gateway/admin/exceptions");
export const decideException = (runId: string, decision: "approve" | "reject", note: string) =>
  request<RunSummary>(`/api/gateway/admin/exceptions/${encodeURIComponent(runId)}`, json({ decision, note }));

// ---------- Yêu cầu chính sách (chỉ admin): LLM soạn nháp, Admin sửa và duyệt ----------

export interface RelationCounts {
  facts: number; distinct_tails: number; unique_tail_ratio: number; ano_heads: number; ano_tails: number;
  person_heads: number; person_tails: number;
}
export interface RelationStats { quan_he: string; kg_goc: RelationCounts; ban_nhap: RelationCounts; chieu_xuoi: string; person_tail: boolean }
export interface DraftRow extends PolicyRelation {
  can_cu: string | null; chac_chan: "cao" | "trung_binh" | "thap" | null; loai_de_xuat: PolicyRelation["loai"] | null;
  mo_ta_noi: "nhay_cam" | "thuong" | "khong_nhac" | null; trich_mo_ta: string | null; flags: string[];
  /** Dòng lấy từ chính sách đã duyệt của miền đang bổ sung; máy chủ từ chối sửa. */
  khoa?: boolean;
  /** Khi tạo miền mới: nhãn của quan hệ cùng tên ở miền khác, chỉ để tham khảo. */
  nhan_tham_khao?: { mien: string; loai: PolicyRelation["loai"] }[];
}
export interface DraftMeta {
  status: string; provider: string | null; model: string | null; served_model: string | null; ly_do: string | null; prompt_version: string;
}
/** Số quan hệ của bộ file đã có trong một miền đã duyệt. */
export interface DomainOverlap { mien: string; policy_version: number; trung: number; tong: number }
/** `tu_dong`: Gateway soạn trước theo miền duy nhất có quan hệ trùng, admin chưa chọn. */
export interface RequestChoice { kieu: "bo_sung" | "mien_moi"; mien: string | null; policy_version: number | null; tu_dong: boolean }
export interface PolicyRequestSummary extends PolicyRequestView { account: string; account_name: string; choice?: RequestChoice | null }
export interface PolicyRequestDetail extends PolicyRequestSummary {
  overlaps?: DomainOverlap[] | null; added?: string[] | null;
  description: string; stats: RelationStats[]; choices: { mien: string; policy_version: number }[]; rows: DraftRow[];
  flags: { message: string; quan_he?: string; blocking?: boolean }[]; attempts: number; reruns_remaining: number;
  uploaded_files?: UploadedFiles; draft_started_at: string | null; decided_by: string | null; draft: { rows: DraftRow[]; meta: DraftMeta } | null;
}
export type RowEdit = { quan_he: string } & Partial<Pick<PolicyRelation, "loai" | "kieu_dau" | "kieu_duoi" | "chieu_xuoi">>;

const policyRequestUrl = (runId: string) => `/api/gateway/admin/policy-requests/${encodeURIComponent(runId)}`;
export const policyRequests = () =>
  request<{ pending: number; drafting: number; requests: PolicyRequestSummary[] }>("/api/gateway/admin/policy-requests");
export const policyRequest = (runId: string) => request<PolicyRequestDetail>(policyRequestUrl(runId));
export const redraftPolicy = (runId: string) => request<PolicyRequestDetail>(`${policyRequestUrl(runId)}/draft`, { method: "POST" });
export const saveRequestRows = (runId: string, relations: RowEdit[]) =>
  request<PolicyRequestDetail>(`${policyRequestUrl(runId)}/relations`, { ...json({ relations }), method: "PUT" });
export const chooseDomain = (runId: string, kieu: RequestChoice["kieu"], mien: string | null) =>
  request<PolicyRequestDetail>(`${policyRequestUrl(runId)}/choice`, json({ kieu, mien }));
/** `version`: phiên bản của các dòng khóa đang xem, chỉ gửi khi bổ sung vào miền đã có. */
export const approveRequest = (runId: string, mien: string, version?: number | null) =>
  request<PolicyRequestDetail>(`${policyRequestUrl(runId)}/approve`, json(version ? { mien, policy_version: version } : { mien }));
export const rejectRequest = (runId: string, reason: string) => request<PolicyRequestDetail>(`${policyRequestUrl(runId)}/reject`, json({ reason }));
