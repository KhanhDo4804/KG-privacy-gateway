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

/** Tải bản nháp đã sửa. Máy chủ chỉ cho tải khi kết quả sau Fix là Đạt và đúng tài khoản đã tạo lần kiểm định. */
export async function exportRun(runId: string): Promise<Blob> {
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
  return response.blob();
}
