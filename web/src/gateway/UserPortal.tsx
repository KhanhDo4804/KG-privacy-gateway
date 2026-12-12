import { useRef, useState } from "react";
import { CHECKS, DEMO_FILES, type DataType } from "./data";
import { outcomeFor, readFullThreshold, releaseGates } from "./gates";
import { Logo, currentAccount, initials, signOut } from "./Logo";
import PolicyView from "./PolicyView";

type Stage = "idle" | "checked" | "fixed";
type SlotKey = "main" | "source" | "mapping";

const Check = () => (
  <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
);
const Lock = ({ size = 20 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
);

function FileSlot({ label, name, onPick }: { label: string; name: string; onPick: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className={name ? "gw-slot" : "gw-slot empty"}>
      <span className="gw-slot-icon">{name ? <Check /> : <Lock />}</span>
      <span className="gw-slot-body">
        <span className="gw-small" style={{ color: "#475569" }}>{label}</span>
        <span className="gw-slot-name gw-mono">{name || "Chưa chọn file"}</span>
      </span>
      <input ref={input} type="file" accept=".tsv,.txt,.csv" hidden aria-label={label}
        onChange={(event) => { const file = event.target.files?.[0]; if (file) onPick(file); }} />
      <button type="button" className="gw-btn-sec gw-btn-sm" onClick={() => input.current?.click()}>{name ? "Đổi file" : "Chọn file"}</button>
    </div>
  );
}

export default function UserPortal() {
  const account = currentAccount("user");
  const [type, setType] = useState<DataType>("two");
  const [stage, setStage] = useState<Stage>("idle");
  const [sent, setSent] = useState(false);
  const [exported, setExported] = useState(false);
  const [showPolicy, setShowPolicy] = useState(false);
  const [files, setFiles] = useState<Record<SlotKey, string>>({ main: DEMO_FILES.two, source: "kg_goc.tsv", mapping: "anh_xa.tsv" });

  const result = CHECKS[type];
  // Ngưỡng do Bảo vệ dữ liệu đặt; nhân viên chỉ xem, không chỉnh được.
  const threshold = readFullThreshold();
  const gates = releaseGates(threshold);
  const outcome = outcomeFor(type, threshold);
  const checked = stage !== "idle";
  const fixed = stage === "fixed";
  const passed = fixed ? outcome.afterPass : outcome.beforePass;
  const shown = fixed ? outcome.after : outcome.before;
  const gateChip = passed ? { cls: "gw-chip ok", text: "Đạt" } : { cls: "gw-chip bad", text: "Chưa đạt" };
  const pctColor = passed ? "#15803D" : "#B91C1C";
  const ready = Boolean(files.main && files.source && files.mapping);

  const pickType = (next: DataType) => {
    setType(next);
    setStage("idle");
    setSent(false);
    setExported(false);
    setFiles((current) => ({ ...current, main: DEMO_FILES[next] }));
  };
  const pickFile = (slot: SlotKey) => (file: File) => {
    setFiles((current) => ({ ...current, [slot]: file.name }));
    setStage("idle");
  };
  const exportFile = () => {
    const blob = new Blob(["# Bản mẫu giao diện: file thật do API Fix trả về\n"], { type: "text/tab-separated-values" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "ban_nhap_da_sua.tsv";
    link.click();
    URL.revokeObjectURL(link.href);
    setExported(true);
  };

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
        <a href="/login" onClick={signOut} style={{ fontWeight: 500 }}>Đăng xuất</a>
      </header>

      <main className="gw-page">
        <div className="gw-stack" style={{ gap: 6 }}>
          <h1 className="gw-h1" style={{ fontSize: 30 }}>Kiểm định bản dữ liệu trước khi gửi</h1>
          <p className="gw-muted" style={{ fontSize: 16 }}>Chọn loại dữ liệu, tải file do pipeline xuất ra rồi bấm Kiểm định. Mọi file chỉ được xử lý trên máy chủ nội bộ.</p>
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
          <h2 className="gw-h2" style={{ fontSize: 18 }}>2. Tải file</h2>
          <div className="gw-grid gw-grid-2" style={{ gap: 14 }}>
            <FileSlot label="Bản đã che, sắp gửi đi" name={files.main} onPick={pickFile("main")} />
            <FileSlot label="KG gốc, trước khi che" name={files.source} onPick={pickFile("source")} />
            <FileSlot label="Bảng ánh xạ ANO_ → mã nhân viên" name={files.mapping} onPick={pickFile("mapping")} />
            <div className="gw-slot locked">
              <span className="gw-slot-icon"><Lock /></span>
              <span className="gw-slot-body">
                <span className="gw-small" style={{ color: "#475569" }}>Chính sách quan hệ</span>
                <span className="gw-slot-name">Dùng chính sách hiện hành (v3)</span>
              </span>
              <button type="button" className="gw-btn-sec gw-btn-sm" style={{ color: "#3730A3", borderColor: "#C7D2FE", fontWeight: 600 }}
                aria-expanded={showPolicy} aria-controls="gw-policy" onClick={() => setShowPolicy(!showPolicy)}>
                {showPolicy ? "Ẩn chính sách" : "Xem chính sách"}
              </button>
            </div>
          </div>
          {showPolicy && <PolicyView id="gw-policy" onClose={() => setShowPolicy(false)} />}
          <div className="gw-row">
            <button type="button" className="gw-btn gw-btn-lg" disabled={!ready} onClick={() => { setStage("checked"); setSent(false); setExported(false); }}>Kiểm định dữ liệu</button>
            <span className="gw-small" style={{ fontSize: 14 }}>Chạy luật một node trung gian và 9 phương pháp của bài báo trên bản đã che.</span>
          </div>
        </section>

        {checked && (
          <section aria-label="Kết quả kiểm định" className="gw-stack" style={{ gap: 20 }}>
            <div className="gw-grid gw-grid-3">
              <div className="gw-card" style={{ gap: 10, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>Dữ liệu đầu vào</span>
                <span style={{ fontSize: 20, fontWeight: 700, color: "#15803D" }}>Đủ và khớp loại</span>
                <ul className="gw-small" style={{ margin: 0, paddingLeft: 18, color: "#475569" }}>
                  <li>File khớp loại dữ liệu đã chọn</li>
                  <li>Mọi mã ANO_ đều có trong bảng ánh xạ</li>
                  <li>Mọi quan hệ đều có trong chính sách</li>
                </ul>
              </div>
              <div className="gw-card" style={{ gap: 10, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>Mức phát hành</span>
                <span className={gateChip.cls} style={{ alignSelf: "flex-start", fontSize: 18, padding: "6px 14px" }}>{gateChip.text}</span>
                <span className="gw-small" style={{ color: "#475569" }}>Đạt khi ({gates[type].label.toLowerCase()}):</span>
                <ul className="gw-small" style={{ margin: 0, paddingLeft: 18, color: "#475569" }}>
                  {gates[type].conditions.map((condition) => <li key={condition}>{condition}</li>)}
                </ul>
                <span className="gw-small">{gates[type].note}</span>
              </div>
              <div className="gw-card" style={{ gap: 6, padding: 20 }}>
                <span className="gw-small" style={{ fontWeight: 600, color: "#475569" }}>{type === "full" ? "Tỉ lệ đoán đúng" : "Người có thể bị nhận ra"}</span>
                <span style={{ fontSize: 40, lineHeight: 1.1, fontWeight: 700, letterSpacing: "-0.02em", color: pctColor }}>{shown.pct}</span>
                <span className="gw-muted" style={{ fontSize: 14 }}>{shown.count}</span>
                {shown.interval && <span className="gw-small" style={{ fontSize: 14, color: "#334155" }}>{shown.interval}</span>}
                {shown.mark && <span className="gw-small" style={{ fontSize: 14, fontWeight: 600, color: "#334155" }}>{shown.mark}</span>}
              </div>
            </div>

            {sent && !passed && <div role="status" className="gw-banner info">Đã gửi yêu cầu ngoại lệ. Bộ phận Bảo vệ dữ liệu sẽ xem xét và phản hồi trong cổng này.</div>}

            {fixed && (
              <div className="gw-card" style={{ borderColor: passed ? "#BBF7D0" : "#E2E8F0" }}>
                <h2 className="gw-h2" style={{ fontSize: 18 }}>Kết quả sau Fix</h2>
                <div className={`gw-grid ${outcome.fixSteps.length === 4 ? "gw-grid-4" : "gw-grid-3"}`} style={{ gap: 14 }}>
                  {outcome.fixSteps.map((step) => (
                    <div key={step.label} className="gw-stat">
                      <span className="gw-small" style={{ color: "#475569" }}>{step.label}</span>
                      <span style={{ fontSize: 20, fontWeight: 700 }}>{step.value}</span>
                      <span className="gw-small">{step.note}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="gw-card">
              <div className="gw-row" style={{ alignItems: "baseline", gap: 8 }}>
                <h2 className="gw-h2" style={{ fontSize: 18 }}>{fixed ? "Mã từng bị nhận ra trước Fix" : "Mã có thể bị nhận ra"}</h2>
                <span className="gw-small">Chỉ hiện mã ẩn danh. Tên thật chỉ Bảo vệ dữ liệu xem được.</span>
              </div>
              <div className="gw-table-wrap">
                <table className="gw-table">
                  <thead><tr><th scope="col" style={{ width: "30%" }}>Mã ẩn danh</th><th scope="col" style={{ width: "70%" }}>Thuộc tính gây lộ</th></tr></thead>
                  <tbody>
                    {result.rows.map((row) => (
                      <tr key={row.code}><th scope="row" className="gw-mono">{row.code}</th><td>{row.attrs}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <span className="gw-small">{result.more}</span>
              <div className="gw-stack" style={{ gap: 10 }}>
                <h3 className="gw-h3">{result.factorTitle}</h3>
                {result.factors.map((factor) => (
                  <div key={factor.name} className="gw-row" style={{ flexWrap: "nowrap", fontSize: 14 }}>
                    <span style={{ width: 120, flex: "none" }}>{factor.name}</span>
                    {factor.share > 0 ? (
                      <>
                        <span className="gw-bar"><span style={{ width: `${factor.share}%` }} /></span>
                        <span className="gw-muted" style={{ width: 90, flex: "none", textAlign: "right" }}>{factor.count}</span>
                      </>
                    ) : <span className="gw-muted" style={{ flex: 1 }}>{factor.count}</span>}
                  </div>
                ))}
              </div>
              </div>

            <div className="gw-card gw-row" style={{ flexDirection: "row", padding: "18px 20px" }}>
              {fixed && passed ? (
                <>
                  <button type="button" className="gw-btn" onClick={exportFile}>Xuất bản đã sửa</button>
                  <button type="button" className="gw-btn-sec" onClick={() => { setStage("idle"); setExported(false); }}>Kiểm định lại</button>
                  {exported && <span role="status" style={{ fontSize: 14, color: "#15803D", fontWeight: 500 }}>Đã xuất ban_nhap_da_sua.tsv và ghi vào nhật ký</span>}
                </>
              ) : fixed ? (
                <>
                  <button type="button" className="gw-btn-sec" disabled><Lock size={16} />Xuất bản đã sửa</button>
                  <button type="button" className="gw-btn-sec" onClick={() => { setStage("idle"); setExported(false); }}>Kiểm định lại</button>
                  <button type="button" className="gw-btn-sec" onClick={() => setSent(true)}>Gửi yêu cầu ngoại lệ</button>
                  <span className="gw-small" style={{ fontSize: 14 }}>{result.failHint ?? "Bản sau Fix chưa đạt cổng phát hành."}</span>
                </>
              ) : (
                <>
                  <button type="button" className="gw-btn" style={{ padding: "0 28px" }} onClick={() => setStage("fixed")}>Fix</button>
                  <button type="button" className="gw-btn-sec" onClick={() => setSent(true)}>Gửi yêu cầu ngoại lệ</button>
                  <button type="button" className="gw-btn-sec" disabled><Lock size={16} />Xuất bản đã sửa</button>
                  <span className="gw-small">{result.fixHint}</span>
                </>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
