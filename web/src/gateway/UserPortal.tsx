import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, BookOpen, Check, FileText, ListTree, LockKeyhole as Lock, LogOut, Network, ShieldCheck, Upload, type LucideIcon } from "lucide-react";
import {
  ApiError, FILE_FIELDS, audit, exceptionStatus, exportRun, fix, fixFullMask, getPolicy, logout, me, myRun, myRuns, requestException,
  type ExceptionView, type FileField, type Kind, type MyRun, type PolicyRequestView, type RunResult, type UploadedFiles,
} from "./api";
import type { DataType } from "./data";
import { KIND_LABEL, REQUEST_CHIP, domainName, num } from "./adminFormat";
import { Logo, initials, saveAccount, signOut, type Account } from "./Logo";
import AuditSummary from "./AuditSummary";
import PolicyView from "./PolicyView";
import RunHistory, { runHref, when } from "./RunHistory";
import RunNotifications from "./RunNotifications";

const KIND: Record<DataType, Kind> = { two: "nhay_cam", full: "che_het" };
const FILE_GUIDE: Record<FileField, { label: string; hint: string; icon: LucideIcon }> = {
  ban_nhap: {
    label: "File cần kiểm định",
    icon: FileText,
    hint: "Chọn bản dữ liệu mà quy trình che xuất ra, đúng loại đã chọn ở trên. Mỗi dòng gồm 3 cột, lần lượt là nút đầu, quan hệ và nút cuối.",
  },
  anh_xa: {
    label: "Bảng ánh xạ",
    icon: ListTree,
    hint: "Chọn bảng ánh xạ đi kèm file cần kiểm định. Mỗi dòng gồm 2 cột, lần lượt là mã ANO_ và khóa tên như trong Knowledge Graph gốc.",
  },
  kg_goc: {
    label: "Knowledge Graph gốc",
    icon: Network,
    hint: "Chọn đồ thị nguồn trước khi che, cùng bộ dữ liệu với file cần kiểm định. Mỗi dòng gồm 3 cột, lần lượt là nút đầu, quan hệ và nút cuối.",
  },
};
/** Tên quan hệ trong một file triple, đọc ngay trong trình duyệt để biết bộ file đã có chính sách chưa. */
function readRelations(file: File): Promise<Set<string>> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error);
    reader.onload = () => resolve(new Set(String(reader.result).split(/\r?\n/).map((line) => line.split("\t")[1]?.trim()).filter(Boolean)));
    reader.readAsText(file);
  });
}

const REQUEST_NOTE: Record<PolicyRequestView["status"], string> = {
  cho_chon_mien: "Bảo vệ dữ liệu cần xác định chính sách áp dụng cho bộ dữ liệu này. Bạn có thể rời trang; kết quả nằm trong Lịch sử kiểm định và chuông thông báo.",
  dang_soan_nhap: "LLM đang soạn nháp chính sách cho bộ dữ liệu này, sau đó Bảo vệ dữ liệu xem và duyệt. Bạn có thể rời trang; kết quả nằm trong Lịch sử kiểm định và chuông thông báo.",
  cho_duyet: "Bảo vệ dữ liệu cần duyệt chính sách trước khi Gateway kiểm định. Bạn có thể rời trang; kết quả nằm trong Lịch sử kiểm định và chuông thông báo.",
  loi_soan_nhap: "Việc soạn nháp chính sách bị ngắt. Bảo vệ dữ liệu sẽ chạy lại hoặc tự điền chính sách; bạn không cần gửi lại.",
  bi_tu_choi: "Bảo vệ dữ liệu đã từ chối yêu cầu này, nên Gateway chưa kiểm định bộ dữ liệu.",
  da_kiem_dinh: "Bảo vệ dữ liệu đã duyệt chính sách và Gateway đã kiểm định xong.",
};

function RequestCard({ request }: { request: PolicyRequestView }) {
  return (
    <section className="gw-card" role="status" aria-label="Yêu cầu kiểm định">
      <div className="gw-row" style={{ gap: 10 }}>
        <h2 className="gw-h2">Yêu cầu kiểm định</h2>
        <span className={REQUEST_CHIP[request.status].cls}>{REQUEST_CHIP[request.status].text}</span>
      </div>
      <p className="gw-muted" style={{ fontSize: 14 }}>{REQUEST_NOTE[request.status]}</p>
      {request.reason && <p><span className="gw-muted">Lý do:</span> {request.reason}</p>}
      {request.status === "da_kiem_dinh" && <div><a className="gw-btn" href={runHref(request.run_id)}>Xem kết quả</a></div>}
    </section>
  );
}

type Busy = "" | "audit" | "fix" | "export" | "exception";

function FileSlot({ label, name, hintId, icon: Icon, disabled, onPick }: {
  label: string; name: string; hintId: string; icon: LucideIcon; disabled: boolean; onPick: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const action = name ? "Đổi file" : "Chọn file";
  return (
    <div className={name ? "gw-slot" : "gw-slot empty"}>
      <span className="gw-slot-icon">{name ? <Check size={19} aria-hidden="true" /> : <Icon size={19} aria-hidden="true" />}</span>
      <span className="gw-slot-body">
        <span className="gw-slot-label">{label}</span>
        {name && <span className="gw-slot-name" title={name}>{name}</span>}
      </span>
      <input ref={input} type="file" accept=".tsv,.txt" hidden disabled={disabled} aria-label={label} aria-describedby={hintId}
        onChange={(event) => { const file = event.target.files?.[0]; if (file) onPick(file); event.target.value = ""; }} />
      <button type="button" className="gw-btn-sec gw-btn-sm" disabled={disabled} aria-label={`${action} ${label}`} aria-describedby={hintId}
        onClick={() => input.current?.click()}>{action}</button>
    </div>
  );
}

function ErrorBanner({ error }: { error: ApiError }) {
  return (
    <div role="alert" className="gw-banner bad">
      <span>{error.kind === "format" ? "File tải lên chưa đúng định dạng. " : ""}{error.message}</span>
    </div>
  );
}

const EXCEPTION_TEXT: Record<ExceptionView["status"], { chip: string; text: string }> = {
  pending: { chip: "gw-chip warn", text: "Đang chờ Bảo vệ dữ liệu duyệt" },
  approved: { chip: "gw-chip ok", text: "Đã được duyệt" },
  rejected: { chip: "gw-chip bad", text: "Bị từ chối" },
};
const at = (iso: string | null) => (iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "");

function ExceptionPanel({ exception, blocked, busy, onSend, onCheck }: {
  exception: ExceptionView | null; blocked: boolean; busy: boolean; onSend: (reason: string) => void; onCheck: () => void;
}) {
  const [reason, setReason] = useState("");
  const canSend = !blocked && (!exception || exception.status === "rejected");
  const enough = reason.trim().length >= 10;
  return (
    <div className="gw-card gw-exception-panel" aria-label="Yêu cầu ngoại lệ" role="region">
      <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
        <h2 className="gw-h2" style={{ fontSize: 18 }}>Yêu cầu ngoại lệ</h2>
        {exception && <span className={EXCEPTION_TEXT[exception.status].chip}>{EXCEPTION_TEXT[exception.status].text}</span>}
      </div>
      {exception && (
        <div className="gw-stack" style={{ gap: 4, fontSize: 14 }}>
          <span><span className="gw-muted">Lý do đã gửi ({at(exception.requested_at)}):</span> {exception.reason}</span>
          {exception.status !== "pending" && (
            <span><span className="gw-muted">Bảo vệ dữ liệu ({at(exception.decided_at)}):</span> {exception.note || "Không ghi chú."}</span>
          )}
          {exception.status === "approved" && (
            <span className="gw-small">File ban_nhap_da_sua_ngoai_le.tsv ghi rõ ở dòng đầu rằng bản này chưa đạt kiểm định.</span>
          )}
        </div>
      )}
      {exception?.status === "pending" && (
        <div className="gw-row">
          <button type="button" className="gw-btn-sec" onClick={onCheck} disabled={busy}>Kiểm tra trạng thái</button>
        </div>
      )}
      {canSend && (
        <div className="gw-field">
          <label htmlFor="gw-exception-reason">{exception ? "Gửi lại với lý do mới" : "Vì sao cần gửi bản này dù chưa đạt? (ít nhất 10 ký tự)"}</label>
          <textarea id="gw-exception-reason" className="gw-input" rows={3} maxLength={1000}
            value={reason} onChange={(event) => setReason(event.target.value)} />
          <div className="gw-row">
            <button type="button" className="gw-btn" disabled={!enough || busy} onClick={() => onSend(reason.trim())}>
              {busy ? "Đang gửi…" : "Gửi yêu cầu ngoại lệ"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function UserPortal() {
  const historyRunId = new URLSearchParams(window.location.search).get("run");
  const [account, setAccount] = useState<Account | null>(null);
  const [type, setType] = useState<DataType>("two");
  const [files, setFiles] = useState<Partial<Record<FileField, File>>>({});
  const [publicKg, setPublicKg] = useState<File | null>(null);
  const [busy, setBusy] = useState<Busy>("");
  const [error, setError] = useState<ApiError | null>(null);
  const [audited, setAudited] = useState<RunResult | null>(null);
  const [fixed, setFixed] = useState<RunResult | null>(null);
  const [fullFix, setFullFix] = useState<Awaited<ReturnType<typeof fixFullMask>> | null>(null);
  const [exception, setException] = useState<ExceptionView | null>(null);
  const [exported, setExported] = useState("");
  const [showPolicy, setShowPolicy] = useState(false);
  const [history, setHistory] = useState<{ runs: MyRun[]; total: number; policy_requests?: PolicyRequestView[] }>({ runs: [], total: 0 });
  const [description, setDescription] = useState("");
  const [known, setKnown] = useState<Record<Kind, string[][]> | null>(null);
  const [relations, setRelations] = useState<Partial<Record<FileField, Set<string>>>>({});
  const [submitted, setSubmitted] = useState<PolicyRequestView | null>(null);
  const [historyState, setHistoryState] = useState<"loading" | "ready" | "failed">("loading");
  const historyRequest = useRef(0);
  const [reopened, setReopened] = useState<MyRun | null>(null);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFiles>({});
  const policyDialog = useRef<HTMLDialogElement>(null);
  const resultSection = useRef<HTMLElement>(null);

  useLayoutEffect(() => {
    if (showPolicy) policyDialog.current?.showModal();
  }, [showPolicy]);

  const loadHistory = useCallback(async (background = false) => {
    const request = ++historyRequest.current;
    if (!background) setHistoryState("loading");
    try {
      const data = await myRuns();
      if (request !== historyRequest.current) return;
      setHistory(data);
      setHistoryState("ready");
    } catch (failure) {
      if (request !== historyRequest.current) return;
      if (failure instanceof ApiError && failure.status === 401) { window.location.assign("/login"); return; }
      setHistoryState((current) => background && current !== "loading" ? current : "failed");
    }
  }, []);

  useEffect(() => {
    let live = true;
    me().then((value) => {
      if (!live) return;
      setAccount(value);
      saveAccount(value);
    }).catch(() => { if (live) window.location.assign("/login"); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!account) return;
    void loadHistory();
    const refreshNotices = () => {
      if (!document.hidden) void loadHistory(true);
    };
    const timer = window.setInterval(refreshNotices, 15_000);
    window.addEventListener("focus", refreshNotices);
    return () => {
      historyRequest.current++;
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshNotices);
    };
  }, [account, loadHistory]);

  // Không đọc được chính sách thì nút giữ nhãn chung; máy chủ vẫn tự quyết kiểm định ngay hay tạo yêu cầu.
  useEffect(() => {
    if (!account || historyRunId) return;
    let live = true;
    getPolicy().then((policy) => { if (live) setKnown(policy.known_relations ?? null); }).catch(() => { /* xem ghi chú trên */ });
    return () => { live = false; };
  }, [account, historyRunId]);

  useEffect(() => {
    if (!account || !historyRunId) return;
    let live = true;
    myRun(historyRunId).then((detail) => {
      if (!live) return;
      setUploadedFiles(detail.uploaded_files ?? {});
      if ("policy_request" in detail) { setSubmitted(detail.policy_request); return; }
      setAudited(detail.audit_result);
      setFixed(detail.fix_result);
      setException(detail.exception);
      setReopened(detail);
    }).catch((failure) => {
      if (!live) return;
      if (failure instanceof ApiError && failure.status === 401) { window.location.assign("/login"); return; }
      setError(failure instanceof ApiError ? failure : new ApiError(0, "Không tải được lần kiểm định."));
    });
    return () => { live = false; };
  }, [account, historyRunId]);

  useEffect(() => {
    if (!account || historyRunId || window.location.hash !== "#gw-history") return;
    const section = document.getElementById("gw-history");
    section?.focus({ preventScroll: true });
    section?.scrollIntoView?.({ block: "start" });
  }, [account, historyRunId]);

  useEffect(() => {
    if ((!audited && !fullFix) || historyRunId) return;
    resultSection.current?.focus({ preventScroll: true });
    resultSection.current?.scrollIntoView?.({ block: "start" });
  }, [audited, fixed, fullFix, historyRunId]);

  const reset = () => { setFullFix(null); setSubmitted(null); setAudited(null); setFixed(null); setError(null); setException(null); setExported(""); setReopened(null); };
  const pickType = (next: DataType) => {
    if (next !== type) { setType(next); reset(); }
  };
  const pickFile = (field: FileField) => (file: File) => {
    setFiles((current) => ({ ...current, [field]: file }));
    reset();
    if (field === "anh_xa") return;
    setRelations((current) => ({ ...current, [field]: undefined }));
    readRelations(file).then((names) => setRelations((current) => ({ ...current, [field]: names }))).catch(() => { /* máy chủ báo lỗi file */ });
  };
  const names = relations.ban_nhap && relations.kg_goc ? [...relations.ban_nhap, ...relations.kg_goc] : null;
  const missingPolicy = type === "two" && !!known && !!names && !known[KIND[type]].some((list) => names.every((name) => list.includes(name)));
  const fields = type === "full" ? FILE_FIELDS.filter(({ field }) => field === "ban_nhap") : FILE_FIELDS;
  const pickPublicKg = (file: File | null) => { setPublicKg(file); reset(); };
  const liveRequest = submitted && (history.policy_requests?.find((item) => item.run_id === submitted.run_id) ?? submitted);
  const waiting = !!liveRequest && liveRequest.status !== "bi_tu_choi" && liveRequest.status !== "da_kiem_dinh";
  const selectedCount = fields.filter(({ field }) => files[field]).length;
  const ready = selectedCount === fields.length && !busy;
  const refreshHistory = () => { void loadHistory(); };

  const run = async (stage: Busy, work: () => Promise<void>) => {
    setBusy(stage);
    setError(null);
    try {
      await work();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) { window.location.assign("/login"); return; }
      setError(failure instanceof ApiError ? failure : new ApiError(0, "Có lỗi không mong muốn."));
    } finally {
      setBusy("");
    }
  };
  const startAudit = () => run("audit", async () => {
    reset();
    const result = await audit(KIND[type], files as Record<FileField, File>, description.trim());
    if ("request" in result) setSubmitted(result.request);
    else setAudited(result);
    refreshHistory();
  });
  const startFix = () => run("fix", async () => {
    if (!audited) return;
    setFixed(await fix(audited.run_id));
    refreshHistory();
  });
  const startFullFix = () => run("fix", async () => {
    reset();
    if (files.ban_nhap) setFullFix(await fixFullMask(files.ban_nhap, publicKg));
  });
  const saveFile = (blob: Blob, name: string) => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    URL.revokeObjectURL(link.href);
  };
  const download = async (runId: string) => {
    const { blob, name } = await exportRun(runId);
    saveFile(blob, name);
    refreshHistory();
    return name;
  };
  const startExport = () => run("export", async () => {
    if (audited) setExported(await download(audited.run_id));
  });
  const downloadFromHistory = (item: MyRun) => run("export", async () => {
    const name = await download(item.run_id);
    if (item.run_id === audited?.run_id) setExported(name);
  });
  const sendException = (reason: string) => run("exception", async () => {
    if (!audited) return;
    setException(await requestException(audited.run_id, reason));
    refreshHistory();
  });
  const checkException = () => run("exception", async () => {
    if (!audited) return;
    const current = await exceptionStatus(audited.run_id);
    setException(current.status ? current as ExceptionView : null);
    refreshHistory();
  });
  const signOutNow = async () => {
    try { await logout(); } catch { /* vẫn rời trang */ }
    signOut();
    window.location.assign("/login");
  };

  const shown = fixed ?? audited;
  const passed = shown?.passed;
  const mustReexport = fixed?.kind === "nhay_cam" && (fixed.metrics.named_sensitive_facts ?? 0) > 0;
  const fixBlocked = !!reopened && !fixed && !reopened.can_fix;
  const recheck = historyRunId
    ? <a className="gw-btn-sec" href={busy ? undefined : "/user"} aria-disabled={!!busy || undefined}>Kiểm định lại</a>
    : <button type="button" className="gw-btn-sec" disabled={!!busy} onClick={reset}>Kiểm định lại</button>;

  if (!account) {
    return <div className="gw"><main className="gw-page"><p className="gw-muted" role="status">Đang kiểm tra phiên đăng nhập…</p></main></div>;
  }

  return (
    <div className="gw gw-employee">
      <header className="gw-topbar">
        <div className="gw-topbar-inner">
          <span className="gw-brand"><Logo size={32} />Gateway</span>
          <span className="gw-topbar-context">Cổng nhân viên</span>
          <span className="gw-spacer" />
          <span className="gw-account">
            <span className="gw-avatar" aria-hidden="true">{initials(account)}</span>
            <span className="gw-account-name" title={account.name}>{account.name}</span>
          </span>
          <RunNotifications key={account.email} account={account.email} runs={history.runs} requests={history.policy_requests} />
          <button type="button" className="gw-btn-sec gw-btn-sm" aria-label="Đăng xuất" onClick={signOutNow}>
            <LogOut size={15} aria-hidden="true" /><span>Đăng xuất</span>
          </button>
        </div>
      </header>

      <main className="gw-page">
        {historyRunId ? (
          <>
            <a className="gw-btn-sec gw-btn-sm gw-history-return" href="/user#gw-history">
              <ArrowLeft size={16} aria-hidden="true" /> Quay lại lịch sử
            </a>
            <header className="gw-card gw-history-detail">
              <h1 className="gw-h1">Chi tiết lần kiểm định</h1>
              {reopened && <p className="gw-muted">{KIND_LABEL[reopened.kind]} · {when(reopened.created_at)}</p>}
            </header>
            {Object.keys(uploadedFiles).length > 0 && (
              <section className="gw-card" aria-labelledby="gw-uploaded-files-title">
                <h2 id="gw-uploaded-files-title" className="gw-h2">File đã tải lên</h2>
                <div className="gw-grid gw-grid-3">
                  {FILE_FIELDS.map(({ field }) => {
                    const file = uploadedFiles[field];
                    if (!file) return null;
                    const { label, icon: Icon } = FILE_GUIDE[field];
                    return (
                      <div className="gw-slot" key={field}>
                        <span className="gw-slot-icon"><Icon size={19} aria-hidden="true" /></span>
                        <span className="gw-slot-body">
                          <span className="gw-slot-label">{label}</span>
                          <span className="gw-slot-name" title={file.name}>{file.name}</span>
                          <span className="gw-small">{num(file.bytes)} byte</span>
                        </span>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}
            {!audited && !submitted && !error && <p className="gw-muted" role="status">Đang tải kết quả kiểm định…</p>}
          </>
        ) : (
          <>
            <header className="gw-employee-hero">
              <h1 className="gw-h1">{type === "full" ? "Tạo bản chia sẻ từ dữ liệu che hết" : "Kiểm định bản dữ liệu trước khi gửi"}</h1>
              <span className="gw-hero-mark" aria-hidden="true"><ShieldCheck size={48} strokeWidth={1.4} /></span>
            </header>

            <div className="gw-upload-layout">
              <section className="gw-card gw-type-panel" aria-labelledby="gw-type-title">
                <button type="button" className="gw-btn-sec gw-btn-sm gw-upload-policy"
                  aria-haspopup="dialog" aria-controls="gw-policy" onClick={() => setShowPolicy(true)}>
                  <BookOpen size={16} aria-hidden="true" /> Xem chính sách
                </button>
                <h2 id="gw-type-title" className="gw-h2">Loại dữ liệu</h2>
                <div className="gw-type-options">
                  <button type="button" className="gw-choice" aria-pressed={type === "two"} disabled={!!busy} onClick={() => pickType("two")}>
                    <span className="gw-radio" />Dữ liệu chỉ che nhạy cảm
                  </button>
                  <button type="button" className="gw-choice" aria-pressed={type === "full"} disabled={!!busy} onClick={() => pickType("full")}>
                    <span className="gw-radio" />Dữ liệu che hết
                  </button>
                </div>
              </section>

              <section className="gw-card gw-upload-panel" aria-labelledby="gw-upload-title">
                <div className="gw-upload-header">
                  <h2 id="gw-upload-title" className="gw-h2"><Upload size={19} aria-hidden="true" /> Tải file</h2>
                  <div className="gw-upload-progress" role="status">
                    <span className="gw-progress-dots" aria-hidden="true">
                      {fields.map(({ field }) => <span key={field} className={files[field] ? "gw-progress-done" : undefined} />)}
                    </span>
                    {selectedCount}/{fields.length} {type === "full" ? "file bắt buộc đã chọn" : "file đã chọn"}
                  </div>
                </div>
                <div className="gw-upload-list">
                  {fields.map(({ field, name }) => {
                    const guide = FILE_GUIDE[field];
                    const label = type === "full" && field === "ban_nhap" ? "Bản nháp đã che hết" : guide.label;
                    const hint = type === "two" ? guide.hint : "Chọn bản che hết dùng mã ANO_ cho nhân viên. Gateway tổng quát hóa theo danh mục trong bản nháp.";
                    const icon = guide.icon;
                    const hintId = `gw-upload-${field}-hint`;
                    return (
                      <div key={field} className="gw-upload-row">
                        <FileSlot label={label} name={files[field]?.name ?? ""} hintId={hintId} icon={icon} disabled={!!busy} onPick={pickFile(field)} />
                        <p id={hintId} className="gw-upload-hint"><code className="gw-mono">{name}</code> {hint}</p>
                      </div>
                    );
                  })}
                  {type === "full" && (
                    <div className="gw-upload-row">
                      <FileSlot label="KG công khai (tùy chọn)" name={publicKg?.name ?? ""} hintId="gw-public-kg-hint"
                        icon={Network} disabled={!!busy} onPick={pickPublicKg} />
                      <p id="gw-public-kg-hint" className="gw-upload-hint"><code className="gw-mono">kg_cong_khai.tsv</code>{" "}
                        Mỗi dòng gồm nút đầu, quan hệ và nút cuối, cách nhau bằng tab. Dùng mã PUB_ cho hồ sơ và cùng mã giá trị với bản nháp.
                        Sau khi tổng quát hóa, Gateway bỏ các dòng thông tin thường có giá trị gắn với 1–2 hồ sơ trong file này.</p>
                      {publicKg && <button type="button" className="gw-btn-sec gw-btn-sm" disabled={!!busy} onClick={() => pickPublicKg(null)}>Bỏ file KG công khai</button>}
                    </div>
                  )}
                </div>
                {type === "two" && <div className="gw-field gw-upload-description">
                  <label htmlFor="gw-description">Mô tả dữ liệu</label>
                  <textarea id="gw-description" className="gw-input gw-textarea" rows={3} maxLength={2000} disabled={!!busy} value={description}
                    aria-describedby="gw-description-note" onChange={(event) => setDescription(event.target.value)}
                    placeholder="Ví dụ: Hồ sơ khám bệnh của bệnh viện. Chẩn đoán và đơn thuốc là nhạy cảm, khoa khám là thông tin thường." />
                  <span id="gw-description-note" className="gw-small">
                    Không ghi họ tên hay giá trị cụ thể của dữ liệu. Khi dữ liệu chưa có chính sách, lời mô tả được gửi tới dịch vụ LLM bên ngoài để soạn nháp.
                  </span>
                </div>}
                {missingPolicy && !waiting && (
                  <div className="gw-banner info" role="status">Dữ liệu có quan hệ chưa nằm trong chính sách nào. Gateway sẽ soạn nháp chính sách và chờ Bảo vệ dữ liệu duyệt rồi mới kiểm định.</div>
                )}
                <div className="gw-upload-actions">
                  {busy === "audit" && !missingPolicy && <span className="gw-small" role="status">Gateway đang kiểm tra bản đã che theo chính sách hiện hành.</span>}
                  <button type="button" className="gw-btn gw-btn-lg" disabled={!ready || waiting} onClick={type === "full" ? startFullFix : startAudit}>
                    {type === "full" ? busy === "fix" ? "Đang tạo bản chia sẻ…" : "Tạo bản chia sẻ" : missingPolicy ? busy === "audit" ? "Đang gửi…" : "Gửi yêu cầu kiểm định" : busy === "audit" ? "Đang kiểm định…" : "Kiểm định dữ liệu"} <ArrowRight size={17} aria-hidden="true" />
                  </button>
                </div>
              </section>
            </div>
          </>
        )}

        {error && !audited && <ErrorBanner error={error} />}
        {liveRequest && <RequestCard request={liveRequest} />}

        {fullFix && (
          <section ref={resultSection} tabIndex={-1} className="gw-card" aria-labelledby="gw-full-fix-title">
            <h2 id="gw-full-fix-title" className="gw-h2">Bản chia sẻ đã sẵn sàng</h2>
            <p>{fullFix.changed ? `Đã tổng quát hóa ${num(fullFix.changed)} dòng dữ liệu.` : "Không có dòng dữ liệu nào cần tổng quát hóa theo quy tắc hiện hành."}</p>
            {fullFix.removed !== null && <p>{fullFix.removed
              ? `Đã bỏ ${num(fullFix.removed)} dòng thông tin thường có giá trị hiếm trong KG công khai.`
              : "Đã đối chiếu KG công khai. Không có dòng thông tin thường nào cần bỏ."}</p>}
            <div><button type="button" className="gw-btn" onClick={() => saveFile(fullFix.blob, "ban_chia_se.tsv")}>Tải xuống</button></div>
          </section>
        )}

        {audited && (
          <section ref={resultSection} tabIndex={-1} aria-labelledby="gw-audit-title" className="gw-stack gw-results">
            {reopened && (
              <div className="gw-banner info" role="status">
                Đang xem lần kiểm định lúc {when(reopened.created_at)}, theo chính sách {reopened.mien && reopened.mien !== "nhan_su" ? `miền ${domainName(reopened.mien)} ` : ""}v{reopened.policy_version}.
                {!shown?.exposed_people && " Danh sách nhân viên bị nhận ra chỉ hiện ngay sau khi kiểm định hoặc sửa và không được lưu lại. Muốn xem lại danh sách, hãy kiểm định lại bộ file."}
                {fixBlocked && ` Chính sách đã đổi sang v${reopened.policy_current_version} nên không sửa được lần này nữa, hãy kiểm định lại.`}
              </div>
            )}
            <AuditSummary audit={audited} fixed={fixed}>
              {error && <ErrorBanner error={error} />}
              <div className="gw-card gw-row gw-result-actions">
                {fixed && passed ? (
                  <>
                    <button type="button" className="gw-btn" onClick={startExport} disabled={busy !== ""}>{busy === "export" ? "Đang chuẩn bị file…" : "Tải bản đã sửa"}</button>
                    {recheck}
                    {exported && <span role="status" style={{ fontSize: 14, color: "#15803D", fontWeight: 500 }}>Đã xuất {exported}.</span>}
                  </>
                ) : fixed && exception?.status === "approved" ? (
                  <>
                    <button type="button" className="gw-btn" onClick={startExport} disabled={busy !== ""}>{busy === "export" ? "Đang chuẩn bị file…" : "Tải theo ngoại lệ"}</button>
                    {recheck}
                    {exported && <span role="status" style={{ fontSize: 14, color: "#B45309", fontWeight: 500 }}>Đã xuất {exported} (theo ngoại lệ).</span>}
                  </>
                ) : fixed ? (
                  <>
                    <button type="button" className="gw-btn-sec" disabled><Lock size={16} aria-hidden="true" />Tải bản đã sửa</button>
                    {recheck}
                    <span className="gw-small">{mustReexport
                      ? "Bản nháp còn thông tin nhạy cảm nằm trên tên thật nên không gửi ngoại lệ được. Hãy xuất lại bản nháp rồi kiểm định lại."
                      : "Bạn có thể sửa file rồi kiểm định lại hoặc gửi yêu cầu ngoại lệ."}</span>
                  </>
                ) : (
                  <>
                    <button type="button" className="gw-btn" onClick={startFix} disabled={busy !== "" || fixBlocked}>{busy === "fix" ? "Đang sửa…" : "Sửa"}</button>
                    <button type="button" className="gw-btn-sec" disabled><Lock size={16} aria-hidden="true" />Tải bản đã sửa</button>
                    <span className="gw-small">{passed ? "Nếu cần tải bản do Gateway xử lý, hãy bấm Sửa." : "Gateway sẽ thử sửa bản đã che rồi kiểm định lại."}</span>
                  </>
                )}
              </div>
              {fixed && !passed && (!mustReexport || exception) && (
                <ExceptionPanel key={audited.run_id} exception={exception} blocked={mustReexport} busy={busy === "exception"} onSend={sendException} onCheck={checkException} />
              )}
            </AuditSummary>
          </section>
        )}

        {!historyRunId && type === "two" && (
          <RunHistory runs={history.runs} requests={history.policy_requests} total={history.total} busy={!!busy}
            loading={historyState === "loading"} failed={historyState === "failed"}
            onDownload={downloadFromHistory} onReload={() => void loadHistory()} />
        )}
      </main>
      <dialog id="gw-policy" ref={policyDialog} className="gw-policy-dialog" aria-labelledby="gw-policy-title"
        onClose={() => setShowPolicy(false)}>
        {showPolicy && <PolicyView id="gw-policy-title" kind={KIND[type]} onClose={() => policyDialog.current?.close()} />}
      </dialog>
    </div>
  );
}
