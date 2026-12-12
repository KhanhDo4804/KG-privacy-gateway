import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, adminPerson, adminRun, adminRuns, ladderReference,
  type LadderReference, type PersonDetail, type RunDetail, type RunSummary, type StageDetail,
} from "./api";
import { KIND_LABEL, STATUS, methodName, num, shortTime, stageText } from "./adminFormat";
import AdminLayout from "./AdminLayout";
import EvidenceGraph from "./EvidenceGraph";
import ExceptionReview from "./ExceptionReview";
import FullMaskGateTable from "./FullMaskGateTable";
import { intervalOf, pct } from "./gates";

type Stage = "audit" | "fix";
const METHODS = ["common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank",
  "random_global", "random_2hop", "relation_path"];
const score = (value: number | null | undefined) => (value === null || value === undefined ? "—" : value.toPrecision(3).replace(".", ","));

function runId(): string | null {
  return new URLSearchParams(window.location.search).get("id");
}

function RunPicker() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    adminRuns().then((body) => setRuns(body.runs)).catch((failure) => setError(failure instanceof ApiError ? failure.message : "Không tải được danh sách."));
  }, []);
  return (
    <section className="gw-card">
      <h2 className="gw-h2">Chọn một lần kiểm định</h2>
      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      {!runs && !error && <span className="gw-muted" role="status">Đang tải…</span>}
      {runs && !runs.length && <span className="gw-muted">Chưa có lần kiểm định nào.</span>}
      {runs && runs.length > 0 && (
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr>
              <th scope="col">Thời gian</th><th scope="col">Người gửi</th><th scope="col">Loại dữ liệu</th>
              <th scope="col">Trước Fix</th><th scope="col">Sau Fix</th><th scope="col">Trạng thái</th><th scope="col">Chi tiết</th>
            </tr></thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td className="gw-num">{shortTime(run.created_at)}</td><td>{run.account.name}</td><td>{KIND_LABEL[run.kind]}</td>
                  <td className="gw-num">{stageText(run.audit)}</td><td className="gw-num">{stageText(run.fix)}</td>
                  <td><span className={`gw-chip ${STATUS[run.status].tone}`}>{STATUS[run.status].label}</span></td>
                  <td><a href={`/admin/run?id=${run.run_id}`}>Xem</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function StageCards({ run, stage }: { run: RunDetail; stage: StageDetail }) {
  const m = stage.metrics;
  const cards = run.kind === "nhay_cam" ? [
    { label: `Nối đúng · ${methodName(m.strongest ?? "")}`, value: `${m.hits} / ${m.subjects}`, note: m.wilson_95 ? `${pct(m.rate ?? 0)} · Wilson ${intervalOf(m.wilson_95[0], m.wilson_95[1])}` : "" },
    { label: "Vi phạm luật 1 node trung gian", value: num(m.violations), note: "mã ANO_ chung node với đúng người" },
    { label: "Kiểm tra schema G", value: num(m.schema_flags), note: "fact thường nằm trên ANO_" },
    { label: "Fact thường giữ lại", value: pct(m.retained_ordinary_fraction ?? 0), note: "cần ≥ 85%" },
    { label: "Sai số trung vị truy vấn", value: m.median_relative_error === null || m.median_relative_error === undefined ? "—" : pct(m.median_relative_error), note: "tối đa 20%" },
  ] : [
    { label: `Nối đúng · ${methodName(m.strongest ?? "")}`, value: `${m.hits} / ${m.subjects}`, note: pct(m.rate ?? 0) },
    { label: "Khoảng tin cậy 95%", value: m.wilson_95 ? intervalOf(m.wilson_95[0], m.wilson_95[1]) : "—", note: `cổng: cận trên ≤ ${pct(m.threshold ?? 0.09)}` },
    { label: "Truy vấn nghiệp vụ", value: m.queries ? `${m.queries.exact} · ${m.queries.coarse} · ${m.queries.lost}` : "—", note: "đúng · gộp · mất" },
    { label: "Giữ giá trị chi tiết", value: pct(m.retained_ordinary_fraction ?? 0, 0), note: `KG công khai mức ${m.exposure === "mid" ? "vừa" : m.exposure}` },
    { label: "Tham khảo · cổng cũ", value: stage.reference_random_2hop ? `${m.hits} vs ${stage.reference_random_2hop.control_expected.toFixed(1).replace(".", ",")}` : "—", note: "so với ngẫu nhiên hai bước" },
  ];
  return (
    <div className="gw-grid gw-grid-5" style={{ gap: 14 }}>
      {cards.map((card) => (
        <div key={card.label} className="gw-stat">
          <span className="gw-small" style={{ color: "#475569" }}>{card.label}</span>
          <b style={{ fontSize: 24 }}>{card.value}</b>
          <span className="gw-small" style={{ fontSize: 12 }}>{card.note}</span>
        </div>
      ))}
    </div>
  );
}

function MethodTotals({ run }: { run: RunDetail }) {
  const before = run.audit.methods;
  const after = run.fix?.methods;
  if (!before) return null;
  return (
    <section className="gw-card">
      <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
        <h2 className="gw-h2">9 phương pháp · mức tổng</h2>
        <span className="gw-small">Số mã ANO_ nối đúng trên {run.audit.metrics.subjects} nhân viên. MRR không phải xác suất.</span>
      </div>
      <div className="gw-table-wrap">
        <table className="gw-table" aria-label="Điểm tổng 9 phương pháp">
          <thead><tr>
            <th scope="col" style={{ width: "28%" }}>Phương pháp</th><th scope="col">Trước Fix · đúng</th><th scope="col">Trước · MRR</th>
            {after && <><th scope="col">Sau Fix · đúng</th><th scope="col">Sau · MRR</th></>}
          </tr></thead>
          <tbody>
            {METHODS.map((name) => (
              <tr key={name}>
                <th scope="row">{methodName(name)}{name === run.audit.metrics.strongest ? " · mạnh nhất" : ""}</th>
                <td className="gw-num">{before[name].hits} ({pct(before[name].rho)})</td>
                <td className="gw-num">{score(before[name].mrr)}</td>
                {after && <><td className="gw-num">{after[name].hits} ({pct(after[name].rho)})</td><td className="gw-num">{score(after[name].mrr)}</td></>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PersonPanel({ detail, reveal }: { detail: PersonDetail; reveal: boolean }) {
  return (
    <div className="gw-card">
      <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
        <h2 className="gw-h2">Điểm của 9 phương pháp cho {detail.target}</h2>
        <span className="gw-small">{detail.note} Hai ứng viên bằng điểm thì không dự đoán.</span>
      </div>
      <div className="gw-table-wrap">
        <table className="gw-table" aria-label={`Điểm 9 phương pháp cho ${detail.target}`}>
          <thead><tr>
            <th scope="col" style={{ width: "20%" }}>Phương pháp</th><th scope="col" style={{ width: "24%" }}>Ứng viên top-1</th>
            <th scope="col" style={{ width: "10%" }}>Điểm top-1</th><th scope="col" style={{ width: "12%" }}>Chênh với top-2</th>
            <th scope="col" style={{ width: "17%" }}>Hạng của ứng viên đúng</th><th scope="col" style={{ width: "17%" }}>Đúng người</th>
          </tr></thead>
          <tbody>
            {detail.methods.map((row) => {
              const verdict = !reveal ? "Ẩn" : row.prediction === null ? "Không dự đoán" : row.hit ? "Đúng" : "Sai";
              const tone = verdict === "Đúng" ? "ok" : verdict === "Sai" ? "bad" : "neutral";
              const top1 = row.population !== null ? `Bốc ngẫu nhiên trong ${num(row.population)}`
                : row.top1 === null ? "Không có điểm" : row.prediction === null ? `Hòa điểm (${row.ties} ứng viên)` : row.top1;
              const rank = !reveal ? "Ẩn" : row.truth === null ? "—" : row.truth.rank === null ? "Không có điểm"
                : `${row.truth.rank}${row.truth.tied ? ` (hòa với ${row.truth.tied})` : ""}`;
              return (
                <tr key={row.method}>
                  <th scope="row">{methodName(row.method)}{row.method === detail.strongest ? " · mạnh nhất" : ""}</th>
                  <td style={{ fontSize: 13 }}>{top1}</td>
                  <td className="gw-num">{score(row.score)}</td>
                  <td className="gw-num">{score(row.margin)}</td>
                  <td className="gw-num">{rank}</td>
                  <td><span className={`gw-chip ${tone}`}>{verdict}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RunView({ id }: { id: string }) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState("");
  const [stage, setStage] = useState<Stage>("audit");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState<PersonDetail | null>(null);
  const [personError, setPersonError] = useState("");
  const [loading, setLoading] = useState(false);
  const [reveal, setReveal] = useState(false);
  const [reference, setReference] = useState<LadderReference | null>(null);
  const exportPng = useRef<(() => void) | null>(null);
  const onExportReady = useCallback((fn: () => void) => { exportPng.current = fn; }, []);

  useEffect(() => {
    adminRun(id).then((value) => {
      setRun(value);
      if (value.kind === "che_het") ladderReference().then(setReference).catch(() => { /* bảng hiện đang tải */ });
    }).catch((failure) => setError(failure instanceof ApiError ? failure.message : "Không tải được lần kiểm định."));
  }, [id]);

  // Mỗi lần bấm một mã là một lần xem, máy chủ ghi một dòng nhật ký. Không tự tải khi mở trang.
  const open = async (target: string, at: Stage = stage) => {
    setSelected(target);
    setLoading(true);
    setPersonError("");
    setReveal(false);
    try {
      setDetail(await adminPerson(id, target, at));
    } catch (failure) {
      setDetail(null);
      setPersonError(failure instanceof ApiError ? failure.message : "Không tải được chi tiết.");
    } finally {
      setLoading(false);
    }
  };
  const switchStage = (next: Stage) => { setStage(next); setSelected(""); setDetail(null); setPersonError(""); };

  if (error) return <div role="alert" className="gw-banner bad">{error}</div>;
  if (!run) return <p className="gw-muted" role="status">Đang tải…</p>;
  const current = stage === "fix" && run.fix ? run.fix : run.audit;
  const codes = current.exposed.filter((code) => !query.trim() || code.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <>
      <div className="gw-stack" style={{ gap: 6 }}>
        <span className="gw-small"><a href="/admin">Dashboard</a> / <a href="/admin/run">Lần kiểm định</a> / {shortTime(run.created_at, true)}</span>
        <h1 className="gw-h1">Chi tiết kiểm định · {run.account.name}{run.account.dept ? `, ${run.account.dept}` : ""}</h1>
        <div className="gw-row" style={{ gap: 8 }}>
          <span className="gw-chip teal">{KIND_LABEL[run.kind]}</span>
          {Object.entries(run.files).map(([name, file]) => (
            <span key={name} className="gw-chip neutral gw-mono">{name} · {num(Math.round(file.bytes / 1024))} KB</span>
          ))}
          <span className="gw-chip neutral">seed {run.settings.seed} · {run.kind === "nhay_cam" ? `bản ${run.settings.two_key.replace("_", ".")}` : `KG công khai mức ${run.settings.exposure === "mid" ? "vừa" : run.settings.exposure}`}</span>
          <span className={`gw-chip ${run.audit.passed ? "ok" : "bad"}`}>Trước Fix: {run.audit.result}</span>
          {run.fix && <span className={`gw-chip ${run.fix.passed ? "ok" : "bad"}`}>Sau Fix: {run.fix.result}{run.fix.steps ? ` (${run.fix.steps.length} bước)` : ""}</span>}
          <span className={`gw-chip ${STATUS[run.status].tone}`}>{STATUS[run.status].label}</span>
          <span className="gw-chip neutral">chính sách v{run.policy_version}</span>
        </div>
      </div>

      {run.exception && (
        <section className="gw-card" aria-label="Yêu cầu ngoại lệ" style={{ gap: 10 }}>
          <h2 className="gw-h2">Yêu cầu ngoại lệ</h2>
          <ExceptionReview run={run} onDecided={(next) => setRun({ ...run, status: next.status, exception: next.exception })} />
        </section>
      )}

      <div className="gw-row" role="group" aria-label="Bản đang xem" style={{ gap: 8 }}>
        <button type="button" className={stage === "audit" ? "gw-btn gw-btn-sm" : "gw-btn-sec gw-btn-sm"} aria-pressed={stage === "audit"} onClick={() => switchStage("audit")}>Trước Fix</button>
        <button type="button" className={stage === "fix" ? "gw-btn gw-btn-sm" : "gw-btn-sec gw-btn-sm"} aria-pressed={stage === "fix"} disabled={!run.fix} onClick={() => switchStage("fix")}>Sau Fix</button>
        {current.reasons.length > 0 && <span className="gw-small" style={{ color: "#991B1B" }}>{current.reasons.join(" ")}</span>}
      </div>

      <StageCards run={run} stage={current} />

      <div className="gw-row" style={{ alignItems: "flex-start", gap: 18 }}>
        <section className="gw-card" style={{ flex: "1 1 260px", maxWidth: 300, padding: 18, gap: 12 }}>
          <div className="gw-stack" style={{ gap: 2 }}>
            <h2 className="gw-h2">Mã bị nối đúng</h2>
            <span className="gw-small">{current.exposed.length} mã · {methodName(current.metrics.strongest ?? "")} · bấm một mã để xem</span>
          </div>
          <div className="gw-field">
            <label htmlFor="gw-find" style={{ fontSize: 13, color: "#475569" }}>Tìm theo mã</label>
            <input id="gw-find" className="gw-input" style={{ height: 40, fontSize: 14 }} placeholder="Ví dụ: ANO_00022"
              value={query} onChange={(event) => setQuery(event.target.value)} />
          </div>
          <div className="gw-stack" style={{ gap: 6, maxHeight: 520, overflowY: "auto" }}>
            {codes.map((code) => (
              <button key={code} type="button" className="gw-person" aria-pressed={code === selected} onClick={() => open(code)}>
                <span className="gw-mono" style={{ fontSize: 14, color: "#5B21B6", fontWeight: 600 }}>{code}</span>
              </button>
            ))}
            {!codes.length && <span className="gw-small">{current.exposed.length ? "Không có mã khớp từ khóa." : "Không có mã nào bị nối đúng."}</span>}
          </div>
        </section>

        <section className="gw-stack" style={{ flex: "999 1 560px", minWidth: 0, gap: 18 }}>
          {!selected && <div className="gw-card"><span className="gw-muted">Chọn một mã bên trái để xem đồ thị bằng chứng và điểm của 9 phương pháp. Mỗi lần xem được ghi vào nhật ký.</span></div>}
          {selected && loading && <div className="gw-card"><span className="gw-muted" role="status">Đang tính bằng chứng cho {selected}…</span></div>}
          {personError && <div role="alert" className="gw-banner bad">{personError}</div>}
          {detail && !loading && (
            <>
              <div className="gw-card">
                <div className="gw-row">
                  <div className="gw-stack" style={{ flex: 1, minWidth: 260, gap: 2 }}>
                    <h2 className="gw-h2" style={{ fontSize: 18 }}><span className="gw-mono" style={{ color: "#5B21B6" }}>{detail.target}</span> · {stage === "fix" ? "sau Fix" : "trước Fix"}</h2>
                    <span className="gw-muted" style={{ fontSize: 14 }}>
                      {detail.graph.values.length} giá trị chung với ứng viên{detail.graph.more_values ? ` (còn ${detail.graph.more_values} giá trị khác)` : ""} · {detail.graph.sensitive.length} fact nhạy cảm · {num(detail.candidates)} ứng viên
                    </span>
                  </div>
                  <button type="button" className="gw-btn" style={{ height: 42, fontSize: 14, background: reveal ? "#475569" : undefined }} onClick={() => setReveal(!reveal)}>
                    {reveal ? "Ẩn đáp án" : "Hiện đáp án cục bộ"}
                  </button>
                  <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} onClick={() => exportPng.current?.()}>Tải ảnh đồ thị</button>
                </div>
                <div className="gw-graph-box">
                  <div className="gw-row gw-small" style={{ fontWeight: 600, justifyContent: "space-between", marginBottom: 4 }}>
                    <span>Bản phát hành</span><span>Giá trị chung</span><span>Ứng viên · top-5 {methodName(detail.strongest)}</span>
                  </div>
                  <EvidenceGraph detail={detail} reveal={reveal} onExportReady={onExportReady} />
                  <div className="gw-legend" style={{ marginTop: 8 }}>
                    <span><i style={{ background: "#EDE9FE", borderColor: "#7C3AED" }} />Mã ẩn danh</span>
                    <span><i style={{ background: "#FEE2E2", borderColor: "#DC2626" }} />Fact nhạy cảm</span>
                    <span><i style={{ background: "#F1F5F9", borderColor: "#94A3B8" }} />Giá trị chung</span>
                    {run.kind === "nhay_cam"
                      ? <span><i style={{ width: 22, height: 0, border: "none", borderTop: "2.5px dashed #EA580C", borderRadius: 0 }} />Fact thường nằm trên ANO_</span>
                      : <span><i style={{ width: 22, height: 0, border: "none", borderTop: "2px solid #7C3AED", borderRadius: 0 }} />Giá trị trong bản phát hành</span>}
                    <span><i style={{ background: "#FFFFFF", borderColor: "#94A3B8", borderStyle: "dashed" }} />Ngoài top-5</span>
                    <span><i style={{ background: "#CCFBF1", borderColor: "#0F766E" }} />Đúng người (khi hiện đáp án)</span>
                  </div>
                </div>
                <span className="gw-small" style={{ fontSize: 12 }}>
                  Ứng viên chỉ hiện bằng mã nhân viên, không có họ tên. Cuộn để phóng to, kéo để di chuyển.
                </span>
              </div>
              <PersonPanel detail={detail} reveal={reveal} />
            </>
          )}
        </section>
      </div>

      <MethodTotals run={run} />
      {run.kind === "che_het" && <FullMaskGateTable reference={reference} threshold={run.settings.threshold} seed={run.settings.seed} />}
    </>
  );
}

export default function AdminRun() {
  const id = runId();
  return (
    <AdminLayout current="/admin/run">
      {id ? <RunView id={id} /> : (
        <>
          <h1 className="gw-h1">Chi tiết kiểm định</h1>
          <RunPicker />
        </>
      )}
    </AdminLayout>
  );
}
