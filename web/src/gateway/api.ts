// Gọi API Gateway của máy chủ nội bộ (audit_demo/gateway.py). Phiên đăng nhập là cookie HttpOnly do máy chủ ký;
// trình duyệt không đọc được và không tự quyết vai trò.

import type { Account } from "./Logo";

export type Kind = "nhay_cam" | "che_het";
export const FILE_FIELDS = [
  { field: "ban_nhap", name: "ban_nhap.tsv", label: "Bản đã che, sắp gửi đi" },
  { field: "kg_goc", name: "kg_goc.tsv", label: "KG gốc, trước khi che" },
  { field: "anh_xa", name: "anh_xa.tsv", label: "Bảng ánh xạ ANO_ → mã nhân viên" },
  { field: "quan_he", name: "quan_he.csv", label: "Chính sách quan hệ (quan_he.csv)" },
] as const;
export type FileField = (typeof FILE_FIELDS)[number]["field"];

export interface PolicyDifference { quan_he: string; cot: string; da_duyet: string; tai_len: string }

export class ApiError extends Error {
  constructor(public status: number, message: string, public kind?: string, public differences: PolicyDifference[] = []) {
    super(message);
  }
}

export interface TwoKeyMetrics {
  violations: number; schema_flags: number; strongest: string; hits: number; subjects: number; rate: number;
  wilson_95: [number, number]; retained_ordinary_fraction: number; median_relative_error: number | null;
}
export interface FullMetrics {
  strongest: string; hits: number; subjects: number; rate: number; wilson_95: [number, number]; threshold: number;
  exposure: string; queries: { exact: number; coarse: number; lost: number }; retained_ordinary_fraction: number;
}
export interface FixStepResult {
  step: string; label: string; changed: number; passed: boolean; metrics: TwoKeyMetrics & FullMetrics;
}
export interface RunResult {
  run_id: string;
  kind: Kind;
  stage: "audit" | "fix";
  passed: boolean;
  result: "Đạt" | "Chưa đạt";
  reasons: string[];
  metrics: TwoKeyMetrics & FullMetrics;
  exposed: string[];
  exposed_count: number;
  seconds: number;
  steps?: FixStepResult[];
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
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
  return response.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const login = (email: string, password: string) => request<Account>("/api/gateway/login", json({ email, password }));
export const me = () => request<Account>("/api/gateway/me");
export const logout = () => request<{ signed_out: boolean }>("/api/gateway/logout", { method: "POST" });

export function audit(kind: Kind, files: Record<FileField, File>): Promise<RunResult> {
  const form = new FormData();
  form.append("kind", kind);
  for (const { field, name } of FILE_FIELDS) form.append(field, files[field], name);
  return request<RunResult>("/api/gateway/audit", { method: "POST", body: form });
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

// ---------- Chính sách hiện hành (mọi tài khoản xem; chỉ admin sửa) ----------

export interface PolicyRelation {
  quan_he: string; loai: "thuong" | "nhay_cam" | "danh_muc"; nguoi_ngoai_biet: "co" | "khong";
  kieu_dau: string; kieu_duoi: string; chieu_xuoi: string;
}
export interface Policy {
  version: number; threshold: number; threshold_max: number; updated_at: string | null; updated_by: string | null;
  relations: Record<Kind, PolicyRelation[]>;
}
export interface PolicyChange { field: "threshold" | "relation"; text: string; kind?: Kind; quan_he?: string; cot?: string; old: unknown; new: unknown }
export interface AdminPolicy extends Policy {
  editable: { loai: string[] };
  history: LogEntry[];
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
  metrics: Partial<TwoKeyMetrics & FullMetrics>;
}
export interface AccountView { email: string; name: string; dept: string; role: string | null }
export interface RunSummary {
  run_id: string; created_at: string; kind: Kind; account: AccountView; status: RunStatus;
  audit: StageBrief; fix: StageBrief | null; exports: number; last_export: string | null;
  policy_version: number; exception: ExceptionView | null;
}
export interface MethodAggregate { hits: number; answered: number; rho: number; wilson_95: [number, number] | null; mrr: number | null }
export interface StageDetail extends Omit<StageBrief, "steps"> {
  reasons: string[]; exposed: string[]; methods: Record<string, MethodAggregate> | null;
  reference_random_2hop: { control_expected: number; passed: boolean } | null;
  steps: { step: string; label: string; changed: number; passed: boolean; metrics: Partial<TwoKeyMetrics & FullMetrics> }[] | null;
  at: string | null;
}
export interface RunDetail extends Omit<RunSummary, "audit" | "fix"> {
  settings: { seed: number; exposure: string; two_key: string; corpus_label: string; threshold: number };
  files: Record<string, { bytes: number }>;
  audit: StageDetail; fix: StageDetail | null;
}
export interface KindCounts {
  runs: number; passed: number; failed: number; audit_passed: number; fixed: number; exported: number;
  status: Record<RunStatus, number>;
}
export interface AdminSummary {
  runs: number; accounts: number; by_kind: Record<Kind, KindCounts>; recent: RunSummary[]; exceptions_pending: number;
  settings: { threshold: number; seed: number; exposure: string; two_key: string };
}
export interface LogEntry {
  at: string; account: string; name: string | null; role: string | null; action: string; run_id: string | null;
  kind?: string; result?: string; target?: string; stage?: string; error?: string; steps?: string[]; file?: string;
  exception?: boolean; note?: string; version_from?: number; version_to?: number; changes?: string[];
}
export interface LogPage { total: number; offset: number; limit: number; items: LogEntry[] }

export interface EvidenceValue { id: string; type: string; degree: number; relations: string[] }
export interface EvidenceCandidate { label: string; score: number; rank: number | null; in_top: boolean; truth: boolean; links: number[] }
export interface PersonMethodRow {
  method: string; family: "structural" | "control"; hit: boolean; prediction: string | null; population: number | null;
  top1: string | null; score: number | null; margin: number | null; ties: number | null;
  truth: { rank: number | null; score: number; tied: number | null } | null;
}
export interface PersonDetail {
  run_id: string; kind: Kind; stage: "audit" | "fix"; target: string; strongest: string; exposed: boolean; candidates: number;
  graph: {
    target: string; sensitive: { relation: string; value: string }[]; values: EvidenceValue[]; more_values: number;
    own_values: number; candidates: EvidenceCandidate[];
  };
  methods: PersonMethodRow[]; note: string;
}

export interface LadderCell {
  hits: number; subjects: number; rho: number; strongest: string; wilson_95: [number, number];
  queries: { exact: number; coarse: number; lost: number }; retained_ordinary_fraction: number;
  percent_gate: { passed: boolean; wilson_upper: number; lost: number; threshold: number };
  reference_random_2hop: { control_expected: number; passed: boolean };
}
export interface LadderReference {
  source: string; note: string;
  reference: {
    decided: string; threshold: number;
    seeds: Record<string, { cells: Record<string, Record<string, LadderCell>>; main_exposure: string; stop: string | null }>;
  };
}

export const adminSummary = () => request<AdminSummary>("/api/gateway/admin/summary");
export const adminRuns = () => request<{ runs: RunSummary[] }>("/api/gateway/admin/runs");
export const adminRun = (runId: string) => request<RunDetail>(`/api/gateway/admin/runs/${encodeURIComponent(runId)}`);
export const adminPerson = (runId: string, target: string, stage: "audit" | "fix") =>
  request<PersonDetail>(`/api/gateway/admin/runs/${encodeURIComponent(runId)}/people/${encodeURIComponent(target)}?stage=${stage}`);
export const adminLog = (offset = 0, limit = 50) => request<LogPage>(`/api/gateway/admin/log?offset=${offset}&limit=${limit}`);
export const ladderReference = () => request<LadderReference>("/api/gateway/admin/reference/full-mask-ladder");

export const adminPolicy = () => request<AdminPolicy>("/api/gateway/admin/policy");
export const savePolicy = (version: number, threshold: number | null, relations: Partial<Record<Kind, RelationEdit[]>>) =>
  request<Policy & { changes: PolicyChange[] }>("/api/gateway/admin/policy", {
    ...json({ version, ...(threshold === null ? {} : { threshold }), relations }), method: "PUT",
  });

export const adminExceptions = () => request<{ pending: number; exceptions: RunSummary[] }>("/api/gateway/admin/exceptions");
export const decideException = (runId: string, decision: "approve" | "reject", note: string) =>
  request<RunSummary>(`/api/gateway/admin/exceptions/${encodeURIComponent(runId)}`, json({ decision, note }));

// ---------- KG công khai (chỉ admin; không có liên kết PUB_ → mã NV) ----------

export type Exposure = "low" | "mid" | "high";
export interface PublicNode { id: string; label: string; type: string; degree: number }
export interface PublicKgView {
  seed: number; exposure: Exposure; main_exposure: Exposure;
  totals: {
    nodes: number; edges: number; profiles: number; nodes_by_type: Record<string, number>;
    edges_by_relation: Record<string, number>; profiles_by_channel: Record<string, number>;
    facts_by_channel: Record<string, number>; by_exposure: Record<Exposure, number>;
  };
  suggestions: PublicNode[];
  subgraph: {
    focus: string; limit: number; truncated: boolean; nodes: PublicNode[];
    edges: { source: string; relation: string; target: string }[];
  };
}
export function publicKg(exposure?: Exposure, focus?: string, limit?: number): Promise<PublicKgView> {
  const query = new URLSearchParams();
  if (exposure) query.set("exposure", exposure);
  if (focus) query.set("focus", focus);
  if (limit) query.set("limit", String(limit));
  const text = query.toString();
  return request<PublicKgView>(`/api/gateway/admin/public-kg${text ? `?${text}` : ""}`);
}
