import { Download, FolderOpen, History, RefreshCw } from "lucide-react";
import { hasMultipleKinds, KIND_LABEL, REQUEST_CHIP } from "./adminFormat";
import type { ExceptionView, MyRun, PolicyRequestView } from "./api";

export const EXCEPTION_CHIP: Record<ExceptionView["status"], { cls: string; text: string }> = {
  pending: { cls: "gw-chip warn", text: "Chờ duyệt" },
  approved: { cls: "gw-chip ok", text: "Đã duyệt" },
  rejected: { cls: "gw-chip bad", text: "Bị từ chối" },
};

export const when = (iso: string | null) =>
  (iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "");

const chip = (result: "Đạt" | "Chưa đạt") => <span className={result === "Đạt" ? "gw-chip ok" : "gw-chip bad"}>{result}</span>;
export const runHref = (runId: string) => `/user?run=${encodeURIComponent(runId)}`;

/** Yêu cầu chưa có kết quả: thay cho các cột kết quả là trạng thái của yêu cầu. */
function RequestRow({ item, busy, showKind }: { item: PolicyRequestView; busy: boolean; showKind: boolean }) {
  return (
    <tr>
      <th scope="row">{when(item.created_at)}</th>
      {showKind && <td>{KIND_LABEL[item.kind]}</td>}
      <td colSpan={3}>
        <span className={REQUEST_CHIP[item.status].cls}>{REQUEST_CHIP[item.status].text}</span>
        {item.status === "bi_tu_choi" && item.reason && <div className="gw-small">{item.reason}</div>}
      </td>
      <td>
        <div className="gw-row" style={{ justifyContent: "flex-end" }}>
          <a className="gw-btn-sec gw-btn-sm" href={busy ? undefined : runHref(item.run_id)} aria-disabled={busy || undefined}
            aria-label={`Mở yêu cầu kiểm định lúc ${when(item.created_at)}`}>
            <FolderOpen size={15} aria-hidden="true" /> Mở
          </a>
        </div>
      </td>
    </tr>
  );
}

export default function RunHistory({ runs, requests = [], total, busy, loading, failed, onDownload, onReload }: {
  runs: MyRun[]; requests?: PolicyRequestView[]; total: number; busy: boolean; loading: boolean; failed: boolean;
  onDownload: (run: MyRun) => void; onReload: () => void;
}) {
  const waiting = requests.filter((item) => item.status !== "da_kiem_dinh");
  const showKind = hasMultipleKinds([...runs, ...waiting]);
  const rows = [...runs.map((run) => ({ at: run.created_at, run, item: null })), ...waiting.map((item) => ({ at: item.created_at, run: null, item }))]
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  return (
    <section id="gw-history" tabIndex={-1} className="gw-card gw-history" aria-labelledby="gw-history-title">
      <div className="gw-row" style={{ alignItems: "baseline" }}>
        <h2 id="gw-history-title" className="gw-h2"><History size={19} aria-hidden="true" /> Lịch sử kiểm định của bạn</h2>
        <span className="gw-spacer" />
        <button type="button" className="gw-btn-sec gw-btn-sm" disabled={busy || loading} onClick={onReload}>
          <RefreshCw size={15} aria-hidden="true" /> {loading ? "Đang tải…" : "Cập nhật"}
        </button>
      </div>
      <p className="gw-muted gw-small" style={{ margin: 0 }}>
        Các lần kiểm định được lưu ở máy chủ, đăng xuất không mất. Mở một lần để xem lại kết quả, sửa, gửi ngoại lệ hoặc tải lại file.
      </p>
      {failed ? (
        <p className="gw-small" role="status" style={{ color: "#991B1B", margin: 0 }}>Không tải được lịch sử. Bấm Cập nhật để thử lại.</p>
      ) : rows.length === 0 ? (
        <p className="gw-muted" style={{ margin: 0 }}>{loading ? "Đang tải lịch sử…" : "Bạn chưa có lần kiểm định nào."}</p>
      ) : (
        <div className="gw-table-wrap" tabIndex={0}>
          <table className="gw-table" aria-labelledby="gw-history-title">
            <thead>
              <tr>
                <th scope="col">Thời điểm</th>{showKind && <th scope="col">Loại dữ liệu</th>}<th scope="col">Kiểm định</th>
                <th scope="col">Sau sửa</th><th scope="col">Ngoại lệ</th><th scope="col"><span className="gw-sr-only">Thao tác</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ run, item }) => item ? <RequestRow key={item.run_id} item={item} busy={busy} showKind={showKind} /> : (
                <tr key={run.run_id}>
                  <th scope="row">{when(run.created_at)}</th>
                  {showKind && <td>{KIND_LABEL[run.kind]}</td>}
                  <td>{chip(run.audit.result)}</td>
                  <td>{run.fix ? chip(run.fix.result) : <span className="gw-muted">Chưa sửa</span>}</td>
                  <td>{run.exception ? <span className={EXCEPTION_CHIP[run.exception.status].cls}>{EXCEPTION_CHIP[run.exception.status].text}</span>
                    : <span className="gw-muted">–</span>}</td>
                  <td>
                    <div className="gw-row" style={{ gap: 6, flexWrap: "nowrap", justifyContent: "flex-end" }}>
                      <a className="gw-btn-sec gw-btn-sm" href={busy ? undefined : runHref(run.run_id)} aria-disabled={busy || undefined}
                        aria-label={`Mở lần kiểm định lúc ${when(run.created_at)}`}>
                        <FolderOpen size={15} aria-hidden="true" /> Mở
                      </a>
                      {run.can_export && (
                        <button type="button" className="gw-btn-sec gw-btn-sm" disabled={busy}
                          aria-label={`${run.export_by_exception ? "Tải theo ngoại lệ" : "Tải bản đã sửa"} lúc ${when(run.created_at)}`}
                          onClick={() => onDownload(run)}>
                          <Download size={15} aria-hidden="true" /> {run.export_by_exception ? "Tải theo ngoại lệ" : "Tải"}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > runs.length && <p className="gw-muted gw-small" style={{ margin: 0 }}>Hiện {runs.length} lần gần nhất trong tổng số {total}.</p>}
    </section>
  );
}
