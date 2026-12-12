import { useEffect, useState } from "react";
import {
  ApiError, adminExceptions, adminLog, adminSummary, ladderReference, type AdminSummary, type Kind, type LadderReference, type LogEntry,
  type RunSummary,
} from "./api";
import { KIND_LABEL, STATUS, STATUS_ORDER, describeAction, shortTime, stageText } from "./adminFormat";
import AdminLayout from "./AdminLayout";
import ExceptionReview from "./ExceptionReview";
import FullMaskGateTable from "./FullMaskGateTable";
import { releaseGates } from "./gates";

const KINDS: Kind[] = ["nhay_cam", "che_het"];

export default function AdminDashboard() {
  const [summary, setSummary] = useState<AdminSummary | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [reference, setReference] = useState<LadderReference | null>(null);
  const [error, setError] = useState("");
  const [exceptions, setExceptions] = useState<RunSummary[]>([]);

  useEffect(() => {
    let live = true;
    const fail = (failure: unknown) => { if (live) setError(failure instanceof ApiError ? failure.message : "Không tải được dữ liệu."); };
    adminSummary().then((value) => { if (live) setSummary(value); }).catch(fail);
    adminLog(0, 8).then((page) => { if (live) setLog(page.items); }).catch(fail);
    adminExceptions().then((value) => { if (live) setExceptions(value.exceptions); }).catch(fail);
    ladderReference().then((value) => { if (live) setReference(value); }).catch(() => { /* bảng hiện trạng thái đang tải */ });
    return () => { live = false; };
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
      <div className="gw-stack" style={{ gap: 4 }}>
        <h1 className="gw-h1">Tổng quan kiểm định</h1>
        <p className="gw-muted">Mọi lần kiểm định của mọi tài khoản trên máy chủ Gateway.</p>
      </div>

      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      {!summary && !error && <p className="gw-muted" role="status">Đang tải…</p>}

      {summary && totals && (
        <>
          <div className="gw-grid gw-grid-4">
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Lần kiểm định</span><b>{summary.runs}</b><span className="gw-small">{summary.accounts} tài khoản gửi</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Đạt (kết quả cuối)</span><b style={{ color: "#15803D" }}>{totals.passed}</b><span className="gw-small">Lấy kết quả sau Fix nếu đã Fix</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Chưa đạt</span><b style={{ color: "#B91C1C" }}>{totals.failed}</b><span className="gw-small">Chờ Fix hoặc Fix chưa đủ</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Đã xuất bản đã sửa</span><b>{totals.exported}</b><span className="gw-small">Lần chạy có ít nhất một lần xuất</span></div>
          </div>

          <section className="gw-card" aria-label="Ngoại lệ chờ duyệt">
            <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
              <h2 className="gw-h2">Ngoại lệ chờ duyệt</h2>
              <span className={waiting.length ? "gw-chip warn" : "gw-chip neutral"}>{waiting.length}</span>
            </div>
            {waiting.length === 0 && <span className="gw-muted">Không có yêu cầu nào đang chờ.</span>}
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

          <div className="gw-row" style={{ alignItems: "stretch", gap: 16 }}>
            <section className="gw-card" style={{ flex: "2 1 480px" }}>
              <h2 className="gw-h2">Kết quả theo loại dữ liệu</h2>
              {KINDS.map((kind) => {
                const counts = summary.by_kind[kind];
                return (
                  <div key={kind} className="gw-stack" style={{ gap: 8 }}>
                    <div className="gw-row" style={{ justifyContent: "space-between", fontSize: 14 }}>
                      <span style={{ fontWeight: 500 }}>{KIND_LABEL[kind]}</span>
                      <span className="gw-muted">{counts.runs} lần · Đạt {counts.passed} · Chưa đạt {counts.failed}</span>
                    </div>
                    <div style={{ display: "flex", height: 18, borderRadius: 6, overflow: "hidden", gap: 2, width: `${(counts.runs / widest) * 100}%`, minWidth: 8, background: "#F1F5F9" }}>
                      {STATUS_ORDER.map((status) => {
                        const count = counts.status[status];
                        return count ? <span key={status} title={`${STATUS[status].label}: ${count}`} style={{ flex: count, background: STATUS[status].color }} /> : null;
                      })}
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
            <section className="gw-card" style={{ flex: "1 1 280px" }}>
              <h2 className="gw-h2">Ngưỡng đang áp dụng</h2>
              <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "10px 16px", fontSize: 14 }}>
                <dt className="gw-muted">{gates.two.label}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{gates.two.short}</dd>
                <dt className="gw-muted">{gates.full.label}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{gates.full.short}</dd>
                <dt className="gw-muted">KG công khai</dt><dd style={{ margin: 0, fontWeight: 600 }}>seed {summary.settings.seed} · mức {summary.settings.exposure === "mid" ? "vừa" : summary.settings.exposure}</dd>
                <dt className="gw-muted">Bản hai khóa</dt><dd style={{ margin: 0, fontWeight: 600 }}>{summary.settings.two_key.replace("_", ".")}</dd>
              </dl>
              <a href="/admin/policy" style={{ fontSize: 14, fontWeight: 500 }}>Sửa chính sách</a>
            </section>
          </div>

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
                        <td><a href={`/admin/run?id=${run.run_id}`}>Xem</a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <span className="gw-muted">Chưa có lần kiểm định nào.</span>}
            <span className="gw-small">Trước và sau Fix: số mã bị phương pháp cấu trúc mạnh nhất nối đúng, trên tổng số nhân viên.</span>
          </section>
        </>
      )}

      <FullMaskGateTable reference={reference} threshold={threshold} seed={summary?.settings.seed} />

      <section id="nhat-ky" className="gw-card">
        <div className="gw-row" style={{ alignItems: "baseline" }}>
          <h2 className="gw-h2">Nhật ký thao tác gần đây</h2>
          <span className="gw-spacer" />
          <a href="/admin/log" style={{ fontSize: 14, fontWeight: 500 }}>Xem toàn bộ nhật ký</a>
        </div>
        {log.length ? (
          <ol aria-label="Nhật ký gần đây" style={{ margin: 0, padding: 0, listStyle: "none", fontSize: 14 }}>
            {log.map((item, index) => (
              <li key={`${item.at}-${index}`} style={{ display: "flex", gap: 14, padding: "10px 0", borderBottom: index < log.length - 1 ? "1px solid #F1F5F9" : "none" }}>
                <span className="gw-num" style={{ width: 90, flex: "none", color: "#64748B" }}>{shortTime(item.at)}</span><span>{describeAction(item)}</span>
              </li>
            ))}
          </ol>
        ) : <span className="gw-muted">Nhật ký trống.</span>}
      </section>
    </AdminLayout>
  );
}
