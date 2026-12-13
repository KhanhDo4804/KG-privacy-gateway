import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { ApiError, adminLog, type LogPage } from "./api";
import { describeAction, num, shortTime } from "./adminFormat";
import AdminLayout from "./AdminLayout";

const PAGE = 50;

/** Nhật ký thao tác (ghi nối tiếp trên máy chủ, data/private/gateway_log.jsonl), mới nhất trước. */
export default function AdminLog() {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<LogPage | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    adminLog(offset, PAGE).then((value) => { if (live) setPage(value); })
      .catch((failure) => { if (live) setError(failure instanceof ApiError ? failure.message : "Không tải được nhật ký."); });
    return () => { live = false; };
  }, [offset]);

  const total = page?.total ?? 0;
  return (
    <AdminLayout current="/admin/log">
      <div className="gw-stack gw-admin-heading">
        <h1 className="gw-h1">Nhật ký</h1>
        <p className="gw-muted">Đăng nhập, kiểm định, Fix, xuất file và mỗi lần Bảo vệ dữ liệu xem chi tiết một người. Nhật ký chỉ ghi thêm, không sửa.</p>
      </div>
      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      <section className="gw-card">
        <div className="gw-panel-head">
          <h2 className="gw-h2">{num(total)} dòng</h2>
          <div className="gw-row gw-admin-pagination">
            <span className="gw-small">{total ? `${num(offset + 1)}–${num(Math.min(offset + PAGE, total))}` : ""}</span>
            <button type="button" className="gw-btn-sec gw-btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}><ChevronLeft size={16} aria-hidden="true" />Mới hơn</button>
            <button type="button" className="gw-btn-sec gw-btn-sm" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>Cũ hơn<ChevronRight size={16} aria-hidden="true" /></button>
          </div>
        </div>
        {!page && !error && <span className="gw-muted" role="status">Đang tải…</span>}
        {page && (
          <div className="gw-table-wrap">
            <table className="gw-table" aria-label="Nhật ký thao tác">
              <thead><tr>
                <th scope="col" style={{ width: "15%" }}>Thời gian</th><th scope="col" style={{ width: "22%" }}>Tài khoản</th>
                <th scope="col" style={{ width: "45%" }}>Thao tác</th><th scope="col" style={{ width: "18%" }}>Lần kiểm định</th>
              </tr></thead>
              <tbody>
                {page.items.map((entry, index) => (
                  <tr key={`${entry.at}-${offset + index}`}>
                    <td className="gw-num">{shortTime(entry.at, true)}</td>
                    <td>{entry.name ?? entry.account}{entry.role === "admin" ? " · admin" : ""}</td>
                    <td>{describeAction(entry)}</td>
                    <td>{entry.run_id ? <a className="gw-mono" href={`${entry.action.startsWith("policy_") ? "/admin/policy-request" : "/admin/run"}?id=${entry.run_id}`}>{entry.run_id.slice(0, 8)}…</a> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </AdminLayout>
  );
}
