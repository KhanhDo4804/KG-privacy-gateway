import { useEffect, useRef, useState } from "react";
import {
  ApiError, FILE_FIELDS, audit, exportRun, fix, logout, me, type FileField, type Kind, type RunResult,
} from "./api";
import type { DataType } from "./data";
import { METHOD_LABELS, intervalOf, pct, readFullThreshold, releaseGates } from "./gates";
import { Logo, initials, saveAccount, signOut, type Account } from "./Logo";
import PolicyView from "./PolicyView";

const KIND: Record<DataType, Kind> = { two: "nhay_cam", full: "che_het" };
const FIX_HINT: Record<DataType, string> = {
  two: "Fix chuyển các fact thường đang nằm trên mã ẩn danh về node có tên.",
  full: "Fix tổng quát hóa trước, chưa đạt thì lược bỏ giá trị hiếm. Dừng ở bước đầu tiên Đạt.",
};
const FAIL_HINT = "Có thể bớt trường gửi đi, chuyển sang dữ liệu chỉ che nhạy cảm, hoặc gửi yêu cầu ngoại lệ.";

type Busy = "" | "audit" | "fix" | "export";

const Check = () => (
  <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
);
const Lock = ({ size = 20 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
);

function FileSlot({ label, name, accept, onPick }: { label: string; name: string; accept: string; onPick: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className={name ? "gw-slot" : "gw-slot empty"}>
      <span className="gw-slot-icon">{name ? <Check /> : <Lock />}</span>
      <span className="gw-slot-body">
        <span className="gw-small" style={{ color: "#475569" }}>{label}</span>
        <span className="gw-slot-name gw-mono">{name || "Chưa chọn file"}</span>
      </span>
      <input ref={input} type="file" accept={accept} hidden aria-label={label}
        onChange={(event) => { const file = event.target.files?.[0]; if (file) onPick(file); event.target.value = ""; }} />
      <button type="button" className="gw-btn-sec gw-btn-sm" onClick={() => input.current?.click()}>{name ? "Đổi file" : "Chọn file"}</button>
    </div>
  );
}

const percentOrDash = (value: number | null | undefined) => (value === null || value === undefined ? "–" : pct(value));

function ErrorBanner({ error }: { error: ApiError }) {
  return (
    <div role="alert" className="gw-banner bad gw-stack" style={{ gap: 8 }}>
      <span>{error.kind === "policy" ? "quan_he.csv không khớp chính sách đã duyệt. " : error.kind === "format" ? "File tải lên chưa đúng định dạng. " : ""}{error.message}</span>
      {error.differences.length > 0 && (
        <div className="gw-table-wrap" style={{ background: "#FFFFFF" }}>
          <table className="gw-table">
            <thead><tr><th scope="col">Quan hệ</th><th scope="col">Cột</th><th scope="col">Đã duyệt</th><th scope="col">Tải lên</th></tr></thead>
            <tbody>
              {error.differences.slice(0, 20).map((row) => (
                <tr key={`${row.quan_he}-${row.cot}`}><th scope="row" className="gw-mono">{row.quan_he}</th><td>{row.cot}</td><td>{row.da_duyet}</td><td>{row.tai_len}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function UserPortal() {
  const [account, setAccount] = useState<Account | null>(null);
  const [type, setType] = useState<DataType>("two");
  const [files, setFiles] = useState<Partial<Record<FileField, File>>>({});
  const [busy, setBusy] = useState<Busy>("");
  const [error, setError] = useState<ApiError | null>(null);
  const [audited, setAudited] = useState<RunResult | null>(null);
  const [fixed, setFixed] = useState<RunResult | null>(null);
  const [sent, setSent] = useState(false);
  const [exported, setExported] = useState(false);
  const [showPolicy, setShowPolicy] = useState(false);

  useEffect(() => {
    let live = true;
    me().then((value) => { if (live) { setAccount(value); saveAccount(value); } })
      .catch(() => { if (live) window.location.assign("/login"); });
    return () => { live = false; };
  }, []);

  const reset = () => { setAudited(null); setFixed(null); setError(null); setSent(false); setExported(false); };
  const pickType = (next: DataType) => { setType(next); reset(); };
  const pickFile = (field: FileField) => (file: File) => { setFiles((current) => ({ ...current, [field]: file })); reset(); };
  const ready = FILE_FIELDS.every(({ field }) => files[field]) && !busy;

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
    setAudited(await audit(KIND[type], files as Record<FileField, File>));
  });
  const startFix = () => run("fix", async () => { if (audited) setFixed(await fix(audited.run_id)); });
  const startExport = () => run("export", async () => {
    if (!audited) return;
    const blob = await exportRun(audited.run_id);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "ban_nhap_da_sua.tsv";
    link.click();
    URL.revokeObjectURL(link.href);
    setExported(true);
  });
  const signOutNow = async () => {
    try { await logout(); } catch { /* vẫn rời trang */ }
    signOut();
    window.location.assign("/login");
  };

  const shown = fixed ?? audited;
  const metrics = shown?.metrics;
  const threshold = audited?.kind === "che_het" ? audited.metrics.threshold : readFullThreshold();
  const gates = releaseGates(threshold);
  const passed = Boolean(shown?.passed);
  const gateChip = passed ? { cls: "gw-chip ok", text: "Đạt" } : { cls: "gw-chip bad", text: "Chưa đạt" };
  const pctColor = passed ? "#15803D" : "#B91C1C";
  const full = shown?.kind === "che_het";

  if (!account) {
    return <div className="gw"><main className="gw-page"><p className="gw-muted" role="status">Đang kiểm tra phiên đăng nhập…</p></main></div>;
  }

  return (
    <div className="gw">
      <header className="gw-topbar">
        <span className="gw-brand"><Logo />Gateway</span>
        <span className="gw-chip teal">Cổng nhân viên</span>
        <span className="gw-spacer" />
        <span className="gw-row" style={{ gap: 10 }}>
          <span className="gw-avatar">{initials(account.name)}</span>
          <span><b style={{ fontWeight: 600 }}>{account.name}</b> · {account.dept}</span>
        </span>
        <button type="button" className="gw-btn-sec gw-btn-sm" onClick={signOutNow}>Đăng xuất</button>
      </header>

      <main className="gw-page">
        <div className="gw-stack" style={{ gap: 6 }}>
          <h1 className="gw-h1" style={{ fontSize: 30 }}>Kiểm định bản dữ liệu trước khi gửi</h1>
          <p className="gw-muted" style={{ fontSize: 16 }}>Chọn loại dữ liệu, tải 4 file do pipeline xuất ra rồi bấm Kiểm định. Mọi file chỉ được xử lý trên máy chủ nội bộ.</p>
        </div>

        <section className="gw-card">
          <h2 className="gw-h2" style={{ fontSize: 18 }}>1. Loại dữ liệu</h2>
          <div className="gw-grid gw-grid-2">
            <button type="button" className="gw-choice" aria-pressed={type === "two"} onClick={() => pickType("two")}>
              <span className="gw-radio" />
              <span className="gw-stack" style={{ gap: 4 }}>
                <span style={{ fontSize: 17, fontWeight: 600 }}>Dữ liệu chỉ che nhạy cảm</span>
                <span className="gw-muted" style={{ fontSize: 14 }}>Thông tin thường giữ tên. Sức khỏe và lương dùng mã ẩn danh ANO_.</span>
              </span>
            </button>
            <button type="button" className="gw-choice" aria-pressed={type === "full"} onClick={() => pickType("full")}>
              <span className="gw-radio" />
              <span className="gw-stack" style={{ gap: 4 }}>
                <span style={{ fontSize: 17, fontWeight: 600 }}>Dữ liệu che hết</span>
                <span className="gw-muted" style={{ fontSize: 14 }}>Không còn tên ai. Mỗi nhân viên chỉ còn một mã ANO_.</span>
              </span>
            </button>
          </div>
        </section>

        <section className="gw-card">
          <div className="gw-row" style={{ alignItems: "baseline" }}>
            <h2 className="gw-h2" style={{ fontSize: 18 }}>2. Tải file</h2>
            <span className="gw-spacer" />
            <button type="button" className="gw-btn-sec gw-btn-sm" style={{ color: "#3730A3", borderColor: "#C7D2FE", fontWeight: 600 }}
              aria-expanded={showPolicy} aria-controls="gw-policy" onClick={() => setShowPolicy(!showPolicy)}>
              {showPolicy ? "Ẩn chính sách" : "Xem chính sách"}
            </button>
          </div>
          <div className="gw-grid gw-grid-2" style={{ gap: 14 }}>
            {FILE_FIELDS.map(({ field, label, name }) => (
              <FileSlot key={field} label={label} name={files[field]?.name ?? ""} accept={name.endsWith(".csv") ? ".csv" : ".tsv,.txt"}
                onPick={pickFile(field)} />
            ))}
          </div>
          <span className="gw-small">quan_he.csv phải khớp chính sách quan hệ Bảo vệ dữ liệu đã duyệt cho loại dữ liệu này.</span>
          {showPolicy && <PolicyView id="gw-policy" onClose={() => setShowPolicy(false)} />}
          <div className="gw-row">
            <button type="button" className="gw-btn gw-btn-lg" disabled={!ready} onClick={startAudit}>
              {busy === "audit" ? "Đang kiểm định…" : "Kiểm định dữ liệu"}
            </button>
            <span className="gw-small" style={{ fontSize: 14 }}>
              {busy === "audit" ? "Đang chạy luật một node trung gian và 9 phương pháp, thường mất vài giây." :
                "Chạy luật một node trung gian và 9 phương pháp của bài báo trên bản đã che."}
            </span>
          </div>
        </section>

        {error && <ErrorBanner error={error} />}

        {audited && metrics && (
          <section aria-label="Kết quả kiểm định" className="gw-stack" style={{ gap: 20 }}>
            <div className="gw-grid gw-grid-3">
              <div className="gw-card" style={{ gap: 10, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>Dữ liệu đầu vào</span>
                <span style={{ fontSize: 20, fontWeight: 700, color: "#15803D" }}>Đủ và khớp loại</span>
                <ul className="gw-small" style={{ margin: 0, paddingLeft: 18, color: "#475569" }}>
                  <li>File khớp loại dữ liệu đã chọn</li>
                  <li>Mọi mã ANO_ đều có trong bảng ánh xạ</li>
                  <li>quan_he.csv khớp chính sách đã duyệt</li>
                </ul>
              </div>
              <div className="gw-card" style={{ gap: 10, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>Mức phát hành{fixed ? " · sau Fix" : ""}</span>
                <span className={gateChip.cls} style={{ alignSelf: "flex-start", fontSize: 18, padding: "6px 14px" }}>{gateChip.text}</span>
                {shown && shown.reasons.length > 0 ? (
                  <ul className="gw-small" aria-label="Lý do chưa đạt" style={{ margin: 0, paddingLeft: 18, color: "#991B1B" }}>
                    {shown.reasons.map((reason) => <li key={reason}>{reason}</li>)}
                  </ul>
                ) : (
                  <>
                    <span className="gw-small" style={{ color: "#475569" }}>Đạt khi ({gates[type].label.toLowerCase()}):</span>
                    <ul className="gw-small" style={{ margin: 0, paddingLeft: 18, color: "#475569" }}>
                      {gates[type].conditions.map((condition) => <li key={condition}>{condition}</li>)}
                    </ul>
                  </>
                )}
                <span className="gw-small">{gates[type].note}</span>
              </div>
              <div className="gw-card" style={{ gap: 6, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>{full ? "Tỉ lệ đoán đúng" : "Người có thể bị nhận ra"}</span>
                <span style={{ fontSize: 40, lineHeight: 1.1, fontWeight: 700, letterSpacing: "-0.02em", color: pctColor }}>{pct(metrics.rate)}</span>
                <span className="gw-muted" style={{ fontSize: 14 }}>{metrics.hits} trên {metrics.subjects} nhân viên · {METHOD_LABELS[metrics.strongest] ?? metrics.strongest}</span>
                {full ? (
                  <>
                    <span className="gw-small" style={{ fontSize: 14, color: "#334155" }}>Khoảng tin cậy 95%: {intervalOf(metrics.wilson_95[0], metrics.wilson_95[1])}</span>
                    <span className="gw-small" style={{ fontSize: 14, fontWeight: 600, color: "#334155" }}>Mốc phát hành: cận trên ≤ {pct(metrics.threshold)}</span>
                    <span className="gw-small">Truy vấn: {metrics.queries.exact} đúng · {metrics.queries.coarse} gộp · {metrics.queries.lost} mất</span>
                  </>
                ) : (
                  <span className="gw-small" style={{ fontSize: 14, color: "#334155" }}>
                    {metrics.violations} vi phạm · {metrics.schema_flags} cờ schema G · giữ {pct(metrics.retained_ordinary_fraction)} fact thường · sai số trung vị {percentOrDash(metrics.median_relative_error)}
                  </span>
                )}
              </div>
            </div>

            {sent && !passed && <div role="status" className="gw-banner info">Đã gửi yêu cầu ngoại lệ. Bộ phận Bảo vệ dữ liệu sẽ xem xét và phản hồi trong cổng này.</div>}

            {fixed?.steps && (
              <div className="gw-card" style={{ borderColor: passed ? "#BBF7D0" : "#E2E8F0" }}>
                <h2 className="gw-h2" style={{ fontSize: 18 }}>Kết quả sau Fix</h2>
                <div className="gw-grid gw-grid-3" style={{ gap: 14 }}>
                  {fixed.steps.map((step) => (
                    <div key={step.step} className="gw-stat">
                      <span className="gw-small" style={{ color: "#475569" }}>{step.label}</span>
                      <span style={{ fontSize: 20, fontWeight: 700 }}>{pct(step.metrics.rate)}</span>
                      <span className="gw-small">
                        {step.metrics.hits} người · {full ? `cận trên ${pct(step.metrics.wilson_95[1])}` : `${step.metrics.violations} vi phạm`} · {step.changed.toLocaleString("vi-VN")} cạnh đã đổi · {step.passed ? "Đạt" : "Chưa đạt"}
                      </span>
                    </div>
                  ))}
                  {full && fixed.steps.length === 1 && (
                    <div className="gw-stat">
                      <span className="gw-small" style={{ color: "#475569" }}>Bước 2 · Lược bỏ giá trị hiếm</span>
                      <span style={{ fontSize: 20, fontWeight: 700 }}>Không cần chạy</span>
                      <span className="gw-small">Đã Đạt ở bước 1</span>
                    </div>
                  )}
                  <div className="gw-stat">
                    <span className="gw-small" style={{ color: "#475569" }}>{full ? "Giữ nguyên giá trị chi tiết" : "Fact thường giữ lại"}</span>
                    <span style={{ fontSize: 20, fontWeight: 700 }}>{pct(fixed.metrics.retained_ordinary_fraction, 0)}</span>
                    <span className="gw-small">{full ? "Phần còn lại đã được gộp lên mức chung hơn hoặc lược bỏ" : "Không mất thông tin nghiệp vụ"}</span>
                  </div>
                </div>
              </div>
            )}

            <div className="gw-card">
              <div className="gw-row" style={{ alignItems: "baseline", gap: 8 }}>
                <h2 className="gw-h2" style={{ fontSize: 18 }}>{fixed ? "Mã từng bị nhận ra trước Fix" : "Mã có thể bị nhận ra"}</h2>
                <span className="gw-small">{audited.exposed_count} mã bị phương pháp mạnh nhất nối đúng người{fixed ? ` · sau Fix còn ${fixed.exposed_count}` : ""}. Chỉ hiện mã ẩn danh; tên thật chỉ Bảo vệ dữ liệu xem được.</span>
              </div>
              {audited.exposed.length > 0 ? (
                <ul aria-label="Mã ẩn danh bị nhận ra" className="gw-row" style={{ listStyle: "none", margin: 0, padding: 0, gap: 6, maxHeight: 180, overflowY: "auto" }}>
                  {audited.exposed.map((code) => <li key={code} className="gw-chip neutral gw-mono">{code}</li>)}
                </ul>
              ) : <span className="gw-muted">Không có mã nào bị nối đúng.</span>}
            </div>

            <div className="gw-card gw-row" style={{ flexDirection: "row", padding: "18px 20px" }}>
              {fixed && passed ? (
                <>
                  <button type="button" className="gw-btn" onClick={startExport} disabled={busy !== ""}>{busy === "export" ? "Đang xuất…" : "Xuất bản đã sửa"}</button>
                  <button type="button" className="gw-btn-sec" onClick={reset}>Kiểm định lại</button>
                  {exported && <span role="status" style={{ fontSize: 14, color: "#15803D", fontWeight: 500 }}>Đã xuất ban_nhap_da_sua.tsv và ghi vào nhật ký</span>}
                </>
              ) : fixed ? (
                <>
                  <button type="button" className="gw-btn-sec" disabled><Lock size={16} />Xuất bản đã sửa</button>
                  <button type="button" className="gw-btn-sec" onClick={reset}>Kiểm định lại</button>
                  <button type="button" className="gw-btn-sec" onClick={() => setSent(true)}>Gửi yêu cầu ngoại lệ</button>
                  <span className="gw-small" style={{ fontSize: 14 }}>{FAIL_HINT}</span>
                </>
              ) : (
                <>
                  <button type="button" className="gw-btn" style={{ padding: "0 28px" }} onClick={startFix} disabled={busy !== ""}>{busy === "fix" ? "Đang Fix…" : "Fix"}</button>
                  <button type="button" className="gw-btn-sec" onClick={() => setSent(true)}>Gửi yêu cầu ngoại lệ</button>
                  <button type="button" className="gw-btn-sec" disabled><Lock size={16} />Xuất bản đã sửa</button>
                  <span className="gw-small">{FIX_HINT[type]}</span>
                </>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
