import { hasMultipleKinds, KIND_LABEL, shortTime, stageText, STATUS } from "./adminFormat";
import type { RunSummary } from "./api";

export default function AdminRunTable({ runs, showAccount = true }: { runs: RunSummary[]; showAccount?: boolean }) {
  const showKind = hasMultipleKinds(runs);
  return (
    <div className="gw-table-wrap">
      <table className="gw-table" aria-label="Các lần kiểm định">
        <thead><tr>
          <th scope="col">Thời gian</th>{showAccount && <th scope="col">Người gửi</th>}{showKind && <th scope="col">Loại dữ liệu</th>}
          <th scope="col">Kiểm định</th><th scope="col">Sau sửa</th><th scope="col">Trạng thái</th><th scope="col">Chi tiết</th>
        </tr></thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.run_id}>
              <th scope="row" className="gw-num">{shortTime(run.created_at, true)}</th>
              {showAccount && <td>{run.account.name}</td>}
              {showKind && <td>{KIND_LABEL[run.kind]}</td>}
              <td className="gw-num">{stageText(run.audit)}</td><td className="gw-num">{stageText(run.fix)}</td>
              <td><span className={`gw-chip ${STATUS[run.status].tone}`}>{STATUS[run.status].label}</span></td>
              <td><a href={`/admin/run?id=${encodeURIComponent(run.run_id)}`}>Xem</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
