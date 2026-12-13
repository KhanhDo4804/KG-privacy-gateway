import { useEffect, useState } from "react";
import { ArrowRight, CircleAlert, CircleCheck, ClipboardCheck, Download, FileClock, History, Inbox } from "lucide-react";
import {
  ApiError, adminExceptions, adminLog, adminSummary, policyRequests, type AdminSummary, type Kind, type LogEntry,
  type PolicyRequestSummary, type RunSummary,
} from "./api";
import { KIND_LABEL, REQUEST_CHIP, STATUS, STATUS_ORDER, describeAction, num, shortTime, stageText } from "./adminFormat";
import AdminLayout from "./AdminLayout";
import ExceptionReview from "./ExceptionReview";
import { releaseGates } from "./gates";

const KINDS: Kind[] = ["nhay_cam", "che_het"];

export default function AdminDashboard() {
  const [summary, setSummary] = useState<AdminSummary | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [error, setError] = useState("");
  const [exceptions, setExceptions] = useState<RunSummary[]>([]);
  const [requests, setRequests] = useState<PolicyRequestSummary[]>([]);

  useEffect(() => {
    let live = true;
    const fail = (failure: unknown) => { if (live) setError(failure instanceof ApiError ? failure.message : "Không tải được dữ liệu."); };
    adminSummary().then((value) => { if (live) setSummary(value); }).catch(fail);
    adminLog(0, 8).then((page) => { if (live) setLog(page.items); }).catch(fail);
    adminExceptions().then((value) => { if (live) setExceptions(value.exceptions); }).catch(fail);
    const loadRequests = () => policyRequests().then((value) => {
      if (live) setRequests(value.requests.filter((item) => item.status !== "bi_tu_choi" && item.status !== "da_kiem_dinh"));
    });
    loadRequests().catch(fail);
    const timer = window.setInterval(() => { if (!document.hidden) loadRequests().catch(() => { /* giữ danh sách cũ */ }); }, 15_000);
    return () => { live = false; window.clearInterval(timer); };
  }, []);

  const threshold = summary?.settings.threshold ?? 0.09;
  const gates = releaseGates(threshold);
  const totals = summary ? KINDS.reduce((sum, kind) => {
    const counts = summary.by_kind[kind];
    return { passed: sum.passed + counts.passed, failed: sum.failed + counts.failed, exported: sum.exported + counts.exported };
  }, { passed: 0, failed: 0, exported: 0 }) : null;
  const decided = (run: RunSummary) => {
    setExceptions((current) => current.map((item) => (item.run_id === run.run_id ? run : item)));
    adminSummary().then(setSummary).catch(() => { /* giữ số cũ */ });
    adminLog(0, 8).then((page) => setLog(page.items)).catch(() => { /* giữ nhật ký cũ */ });
  };
  const waiting = exceptions.filter((run) => run.exception?.status === "pending");
  const recentDecided = exceptions.filter((run) => run.exception?.status !== "pending").slice(0, 3);
  const widest = summary ? Math.max(1, ...KINDS.map((kind) => summary.by_kind[kind].runs)) : 1;

  return (
    <AdminLayout current="/admin">
      <section className="gw-admin-hero" aria-labelledby="gw-admin-title">
        <div className="gw-stack">
          <h1 id="gw-admin-title" className="gw-h1">Tổng quan kiểm định</h1>
          <p>Theo dõi kết quả kiểm định và xử lý yêu cầu ngoại lệ.</p>
        </div>
        <a className="gw-admin-hero-link" href="/admin/run">Xem các lần kiểm định <ArrowRight size={17} aria-hidden="true" /></a>
      </section>

      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      {!summary && !error && <p className="gw-muted" role="status">Đang tải…</p>}

      {summary && totals && (
        <>
          <div className="gw-grid gw-grid-4 gw-admin-kpis">
            {[
              { label: "Lần kiểm định", value: summary.runs, note: `${num(summary.accounts)} tài khoản gửi`, icon: ClipboardCheck, tone: "teal" },
              { label: "Đạt", value: totals.passed, note: "Theo kết quả cuối cùng", icon: CircleCheck, tone: "green" },
              { label: "Chưa đạt", value: totals.failed, note: "Chờ Fix hoặc Fix chưa đủ", icon: CircleAlert, tone: "amber" },
              { label: "Đã xuất bản đã sửa", value: totals.exported, note: "Có ít nhất một lượt tải", icon: Download, tone: "blue" },
            ].map(({ label, value, note, icon: Icon, tone }) => (
              <div key={label} className="gw-stat gw-admin-kpi">
                <span className="gw-kpi-label"><span className={`gw-kpi-icon ${tone}`}><Icon size={19} aria-hidden="true" /></span>{label}</span>
                <b>{num(value)}</b>
                <span className="gw-small">{note}</span>
              </div>
            ))}
          </div>

          <section className="gw-card" aria-label="Yêu cầu chính sách chờ duyệt">
            <div className="gw-panel-head">
              <h2 className="gw-h2"><FileClock size={20} aria-hidden="true" />Yêu cầu chính sách chờ duyệt</h2>
              <span className={requests.length ? "gw-chip warn" : "gw-chip neutral"}>{requests.length}</span>
            </div>
            {requests.length === 0 && <p className="gw-admin-empty">Không có bộ dữ liệu nào chờ duyệt chính sách.</p>}
            {requests.map((item) => (
              <div key={item.run_id} className="gw-row gw-admin-exception" data-status="pending">
                <span className={REQUEST_CHIP[item.status].cls}>{REQUEST_CHIP[item.status].text}</span>
                <span><b style={{ fontWeight: 600 }}>{item.account_name}</b> · {KIND_LABEL[item.kind]} · gửi {shortTime(item.created_at)}</span>
                <span className="gw-spacer" />
                <a className="gw-admin-inline-link" href={`/admin/policy-request?id=${item.run_id}`}>Mở yêu cầu <ArrowRight size={14} aria-hidden="true" /></a>
              </div>
            ))}
          </section>

          <section className="gw-card" aria-label="Ngoại lệ chờ duyệt">
            <div className="gw-panel-head">
              <h2 className="gw-h2"><Inbox size={20} aria-hidden="true" />Ngoại lệ chờ duyệt</h2>
              <span className={waiting.length ? "gw-chip warn" : "gw-chip neutral"}>{waiting.length}</span>
            </div>
            {waiting.length === 0 && <p className="gw-admin-empty">Không có yêu cầu nào đang chờ.</p>}
            {waiting.map((run) => <ExceptionReview key={run.run_id} run={run} showRun onDecided={decided} />)}
            {recentDecided.length > 0 && (
              <details>
                <summary className="gw-small" style={{ cursor: "pointer" }}>Đã quyết gần đây ({recentDecided.length})</summary>
                <div className="gw-stack" style={{ gap: 8, marginTop: 8 }}>
                  {recentDecided.map((run) => <ExceptionReview key={run.run_id} run={run} showRun onDecided={decided} />)}
                </div>
              </details>
            )}
          </section>

          <section className="gw-card">
            <h2 className="gw-h2">Các lần kiểm định gần đây</h2>
            {summary.recent.length ? (
              <div className="gw-table-wrap">
                <table className="gw-table">
                  <thead><tr>
                    <th scope="col" style={{ width: "11%" }}>Thời gian</th><th scope="col" style={{ width: "14%" }}>Người gửi</th>
                    <th scope="col" style={{ width: "12%" }}>Phòng ban</th><th scope="col" style={{ width: "14%" }}>Loại dữ liệu</th>
                    <th scope="col" style={{ width: "14%" }}>Trước Fix</th><th scope="col" style={{ width: "14%" }}>Sau Fix</th>
                    <th scope="col" style={{ width: "14%" }}>Trạng thái</th><th scope="col" style={{ width: "7%" }}>Chi tiết</th>
                  </tr></thead>
                  <tbody>
                    {summary.recent.map((run) => (
                      <tr key={run.run_id}>
                        <td className="gw-num">{shortTime(run.created_at)}</td><td>{run.account.name}</td><td>{run.account.dept}</td>
                        <td>{KIND_LABEL[run.kind]}</td>
                        <td className="gw-num" style={{ color: run.audit.passed ? "#15803D" : "#B91C1C", fontWeight: 600 }}>{stageText(run.audit)}</td>
                        <td className="gw-num" style={{ color: !run.fix ? "#64748B" : run.fix.passed ? "#15803D" : "#B91C1C", fontWeight: 600 }}>{stageText(run.fix)}</td>
                        <td><span className={`gw-chip ${STATUS[run.status].tone}`}>{STATUS[run.status].label}</span></td>
                        <td><a className="gw-admin-inline-link" href={`/admin/run?id=${run.run_id}`}>Xem <ArrowRight size={14} aria-hidden="true" /></a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="gw-admin-empty">Chưa có lần kiểm định nào.</p>}
            <span className="gw-small">Trước và sau Fix: số mã bị phương pháp cấu trúc mạnh nhất nối đúng, trên tổng số nhân viên.</span>
          </section>

          <div className="gw-dashboard-insights">
            <section className="gw-card">
              <h2 className="gw-h2">Kết quả theo loại dữ liệu</h2>
              {KINDS.map((kind) => {
                const counts = summary.by_kind[kind];
                return (
                  <div key={kind} className="gw-dashboard-bar">
                    <div className="gw-panel-head">
                      <strong>{KIND_LABEL[kind]}</strong>
                      <span className="gw-small">{num(counts.runs)} lần · Đạt {num(counts.passed)} · Chưa đạt {num(counts.failed)}</span>
                    </div>
                    <div className="gw-dashboard-track">
                      <div style={{ width: `${(counts.runs / widest) * 100}%` }}>
                        {STATUS_ORDER.map((status) => {
                          const count = counts.status[status];
                          return count ? <span key={status} title={`${STATUS[status].label}: ${count}`} style={{ flex: count, background: STATUS[status].color }} /> : null;
                        })}
                      </div>
                    </div>
                  </div>
                );
              })}
              <div className="gw-legend">
                {STATUS_ORDER.map((status) => (
                  <span key={status}><i style={{ background: STATUS[status].color, borderColor: STATUS[status].color, width: 12, height: 12, borderRadius: 3 }} />{STATUS[status].label}</span>
                ))}
              </div>
            </section>
            <section className="gw-card">
              <div className="gw-panel-head">
                <h2 className="gw-h2">Ngưỡng đang áp dụng</h2>
                <a className="gw-admin-inline-link" href="/admin/policy">Sửa chính sách <ArrowRight size={15} aria-hidden="true" /></a>
              </div>
              <dl className="gw-dashboard-settings">
                <div><dt>{gates.two.label}</dt><dd>{gates.two.short}</dd></div>
                <div><dt>{gates.full.label}</dt><dd>{gates.full.short}</dd></div>
                <div><dt>KG công khai</dt><dd>seed {summary.settings.seed} · mức {summary.settings.exposure === "mid" ? "vừa" : summary.settings.exposure}</dd></div>
                <div><dt>Bản hai khóa</dt><dd>{summary.settings.two_key.replace("_", ".")}</dd></div>
              </dl>
            </section>
          </div>
        </>
      )}

      <section id="nhat-ky" className="gw-card">
        <div className="gw-panel-head">
          <h2 className="gw-h2"><History size={19} aria-hidden="true" />Nhật ký thao tác gần đây</h2>
          <a className="gw-admin-inline-link" href="/admin/log">Xem toàn bộ nhật ký <ArrowRight size={15} aria-hidden="true" /></a>
        </div>
        {log.length ? (
          <ol className="gw-dashboard-log" aria-label="Nhật ký gần đây">
            {log.map((item, index) => (
              <li key={`${item.at}-${index}`}>
                <time className="gw-num" dateTime={item.at}>{shortTime(item.at)}</time><span>{describeAction(item)}</span>
              </li>
            ))}
          </ol>
        ) : <span className="gw-muted">Nhật ký trống.</span>}
      </section>
    </AdminLayout>
  );
}
