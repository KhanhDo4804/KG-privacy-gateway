import { RUNS, type RunStatus } from "./data";
import AdminLayout from "./AdminLayout";
import FullMaskGateTable from "./FullMaskGateTable";
import { readFullThreshold, readLog, releaseGates } from "./gates";

const STATUS: Record<RunStatus, { label: string; tone: string }> = {
  exported: { label: "Đã xuất", tone: "ok" },
  waiting: { label: "Chờ Fix", tone: "warn" },
  exception: { label: "Ngoại lệ chờ duyệt", tone: "bad" },
};

export default function AdminDashboard() {
  const threshold = readFullThreshold();
  const gates = releaseGates(threshold);
  const log = readLog();
  const total = RUNS.length;
  const exported = RUNS.filter((run) => run.status === "exported").length;
  const waiting = RUNS.filter((run) => run.status === "waiting").length;
  const exceptions = RUNS.filter((run) => run.status === "exception").length;
  const senders = new Set(RUNS.map((run) => run.sender)).size;
  const depts = new Set(RUNS.map((run) => run.dept)).size;
  const byType = (type: "two" | "full") => RUNS.filter((run) => run.type === type);
  const bars = [
    { label: "Chỉ che nhạy cảm", runs: byType("two") },
    { label: "Che hết", runs: byType("full") },
  ];
  const colors: Record<RunStatus, string> = { exported: "#15803D", waiting: "#F59E0B", exception: "#B91C1C" };

  return (
    <AdminLayout current="/admin">
      <div className="gw-row" style={{ alignItems: "flex-end", gap: 16 }}>
        <div className="gw-stack" style={{ flex: 1, minWidth: 280, gap: 4 }}>
          <h1 className="gw-h1">Tổng quan kiểm định</h1>
          <p className="gw-muted">Dữ liệu trình diễn · 08/12 – 11/12/2026</p>
        </div>
        <button type="button" className="gw-btn-sec">Xuất báo cáo tuần</button>
      </div>

      <div className="gw-grid gw-grid-4">
        <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Lần kiểm định</span><b>{total}</b><span className="gw-small">{senders} người gửi · {depts} phòng ban</span></div>
        <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Đã xuất bản đã sửa</span><b style={{ color: "#15803D" }}>{exported}</b><span className="gw-small">Tất cả Đạt sau Fix</span></div>
        <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Chờ Fix</span><b style={{ color: "#B45309" }}>{waiting}</b><span className="gw-small">Đều là dữ liệu che hết</span></div>
        <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Ngoại lệ chờ duyệt</span><b style={{ color: "#B91C1C" }}>{exceptions}</b><span className="gw-small">Phòng Pháp chế</span></div>
      </div>

      <div className="gw-row" style={{ alignItems: "stretch", gap: 16 }}>
        <section className="gw-card" style={{ flex: "2 1 480px" }}>
          <h2 className="gw-h2">Kết quả theo loại dữ liệu</h2>
          {bars.map((bar) => (
            <div key={bar.label} className="gw-stack" style={{ gap: 8 }}>
              <div className="gw-row" style={{ justifyContent: "space-between", fontSize: 14 }}>
                <span style={{ fontWeight: 500 }}>{bar.label}</span><span className="gw-muted">{bar.runs.length} lần</span>
              </div>
              <div style={{ display: "flex", height: 18, borderRadius: 6, overflow: "hidden", gap: 2, width: `${(bar.runs.length / total) * 160}%`, maxWidth: "100%" }}>
                {(["exported", "waiting", "exception"] as RunStatus[]).map((status) => {
                  const count = bar.runs.filter((run) => run.status === status).length;
                  return count ? <span key={status} title={`${STATUS[status].label}: ${count}`} style={{ flex: count, background: colors[status] }} /> : null;
                })}
              </div>
            </div>
          ))}
          <div className="gw-legend">
            {(["exported", "waiting", "exception"] as RunStatus[]).map((status) => (
              <span key={status}><i style={{ background: colors[status], borderColor: colors[status], width: 12, height: 12, borderRadius: 3 }} />{STATUS[status].label}</span>
            ))}
          </div>
        </section>
        <section className="gw-card" style={{ flex: "1 1 280px" }}>
          <h2 className="gw-h2">Ngưỡng đang áp dụng</h2>
          <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "10px 16px", fontSize: 14 }}>
            <dt className="gw-muted">{gates.two.label}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{gates.two.short}</dd>
            <dt className="gw-muted">{gates.full.label}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{gates.full.short}</dd>
            <dt className="gw-muted">KG công khai</dt><dd style={{ margin: 0, fontWeight: 600 }}>P(e) · mức vừa</dd>
            <dt className="gw-muted">Chính sách</dt><dd style={{ margin: 0, fontWeight: 600 }}>phiên bản v3</dd>
          </dl>
          <a href="/admin/policy" style={{ fontSize: 14, fontWeight: 500 }}>Sửa chính sách</a>
        </section>
      </div>

      <FullMaskGateTable threshold={threshold} />

      <section className="gw-card">
        <h2 className="gw-h2">Các lần kiểm định gần đây</h2>
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr>
              <th scope="col" style={{ width: "12%" }}>Thời gian</th><th scope="col" style={{ width: "14%" }}>Người gửi</th>
              <th scope="col" style={{ width: "12%" }}>Phòng ban</th><th scope="col" style={{ width: "17%" }}>Loại dữ liệu</th>
              <th scope="col" style={{ width: "10%" }}>Lộ trước</th><th scope="col" style={{ width: "10%" }}>Lộ sau</th>
              <th scope="col" style={{ width: "17%" }}>Trạng thái</th><th scope="col" style={{ width: "8%" }}>Chi tiết</th>
            </tr></thead>
            <tbody>
              {RUNS.map((run) => (
                <tr key={run.time + run.sender}>
                  <td className="gw-num">{run.time}</td><td>{run.sender}</td><td>{run.dept}</td>
                  <td>{run.type === "two" ? "Chỉ che nhạy cảm" : "Che hết"}</td>
                  <td className="gw-num" style={{ color: "#B91C1C", fontWeight: 600 }}>{run.before}</td>
                  <td className="gw-num" style={{ color: run.after === "—" ? "#64748B" : "#15803D", fontWeight: 600 }}>{run.after}</td>
                  <td><span className={`gw-chip ${STATUS[run.status].tone}`}>{STATUS[run.status].label}</span></td>
                  <td><a href="/admin/run">Xem</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="gw-row" style={{ alignItems: "stretch", gap: 16 }}>
        <section id="ngoai-le" className="gw-card" style={{ flex: "1 1 420px" }}>
          <h2 className="gw-h2">Ngoại lệ chờ duyệt</h2>
          <div className="gw-stack" style={{ border: "1px solid #FECACA", background: "#FEF2F2", borderRadius: 12, padding: 16, gap: 10 }}>
            <div className="gw-row" style={{ justifyContent: "space-between", fontSize: 14 }}>
              <span><b style={{ fontWeight: 600 }}>Thảo Vũ</b> · Pháp chế · Che hết</span><span className="gw-muted">10/12 18:30</span>
            </div>
            <p style={{ fontSize: 14, color: "#334155" }}>Lý do: gửi đơn vị kiểm toán độc lập theo hợp đồng bảo mật, cần giữ nguyên trường chức danh và năm vào làm.</p>
            <p style={{ fontSize: 13, color: "#991B1B" }}>Chưa Fix · 32,5% người có thể bị nhận ra</p>
            <div className="gw-row" style={{ gap: 8 }}>
              <button type="button" className="gw-btn gw-btn-sm" style={{ height: 40 }}>Duyệt kèm điều kiện</button>
              <button type="button" className="gw-btn-sec gw-btn-sm" style={{ height: 40, color: "#991B1B", borderColor: "#FCA5A5" }}>Từ chối</button>
              <a href="/admin/run" className="gw-btn-sec gw-btn-sm" style={{ height: 40 }}>Xem chi tiết</a>
            </div>
          </div>
        </section>
        <section id="nhat-ky" className="gw-card" style={{ flex: "1 1 420px" }}>
          <h2 className="gw-h2">Nhật ký thao tác</h2>
          <ol style={{ margin: 0, padding: 0, listStyle: "none", fontSize: 14 }}>
            {log.map((item, index) => (
              <li key={index} style={{ display: "flex", gap: 14, padding: "10px 0", borderBottom: index < log.length - 1 ? "1px solid #F1F5F9" : "none" }}>
                <span className="gw-num" style={{ width: 80, flex: "none", color: "#64748B" }}>{item.time}</span><span>{item.text}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </AdminLayout>
  );
}
