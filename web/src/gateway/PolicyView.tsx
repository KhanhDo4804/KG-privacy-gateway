import { ORDINARY_RELATIONS, SENSITIVE_RELATIONS } from "./data";
import { pct, readFullThreshold, releaseGates } from "./gates";

/** Chính sách hiện hành, bản chỉ xem dành cho nhân viên. Bảo vệ dữ liệu sửa ở /admin/policy. */
export default function PolicyView({ id, onClose }: { id: string; onClose: () => void }) {
  const threshold = readFullThreshold();
  const gates = releaseGates(threshold);
  return (
    <div id={id} role="region" aria-label="Chính sách hiện hành" className="gw-stack"
      style={{ border: "1px solid #C7D2FE", background: "#F8FAFF", borderRadius: 14, padding: 20 }}>
      <div className="gw-row">
        <div className="gw-stack" style={{ flex: 1, minWidth: 240, gap: 2 }}>
          <h3 className="gw-h2">Chính sách hiện hành · v3</h3>
          <span className="gw-small">Cập nhật 10/12/2026 bởi Bảo vệ dữ liệu · bạn chỉ xem, không sửa được</span>
        </div>
        <button type="button" className="gw-btn-sec gw-btn-sm" onClick={onClose}>Đóng</button>
      </div>

      <div className="gw-grid gw-grid-2" style={{ gap: 14 }}>
        <div className="gw-stack" style={{ background: "#FFFFFF", border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 6, fontSize: 14 }}>
          <span style={{ fontWeight: 600 }}>Thế nào là đạt</span>
          {(["two", "full"] as const).map((key) => (
            <div key={key} className="gw-stack" style={{ gap: 2 }}>
              <span style={{ fontWeight: 500 }}>{gates[key].label}</span>
              <ul className="gw-muted" style={{ margin: 0, paddingLeft: 18 }}>
                {gates[key].conditions.map((condition) => <li key={condition}>{condition}</li>)}
              </ul>
            </div>
          ))}
          <span className="gw-muted">Bản che hết được thử với KG công khai mức vừa</span>
          <span className="gw-small">Ngưỡng bản che hết đang áp dụng: <b>{pct(threshold)}</b> · do Bảo vệ dữ liệu đặt</span>
        </div>
        <div className="gw-stack" style={{ background: "#FFFFFF", border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 6, fontSize: 14 }}>
          <span style={{ fontWeight: 600 }}>Fix sẽ làm gì</span>
          <span className="gw-muted">Chỉ che nhạy cảm: đưa thông tin thường bị gắn nhầm về lại node có tên</span>
          <span className="gw-muted">Che hết: gom giá trị lên mức chung hơn, chưa đủ thì bỏ giá trị chỉ 1–2 hồ sơ công khai có</span>
        </div>
      </div>

      <div className="gw-stack" style={{ gap: 8 }}>
        <span style={{ fontSize: 14, fontWeight: 600 }}>Thông tin thường</span>
        <div className="gw-table-wrap" style={{ background: "#FFFFFF" }}>
          <table className="gw-table">
            <thead><tr><th scope="col" style={{ width: "36%" }}>Thông tin</th><th scope="col" style={{ width: "28%" }}>Người ngoài biết được</th><th scope="col" style={{ width: "36%" }}>Khi Fix sẽ gom lên</th></tr></thead>
            <tbody>
              {ORDINARY_RELATIONS.map((relation) => (
                <tr key={relation.id}><th scope="row">{relation.label}</th><td>{relation.known ? "Có" : "Không"}</td><td>{relation.up}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="gw-stack" style={{ gap: 8 }}>
        <span style={{ fontSize: 14, fontWeight: 600 }}>Thông tin nhạy cảm · luôn dùng mã ẩn danh, không bao giờ đi kèm tên</span>
        <div className="gw-row" style={{ gap: 8 }}>
          {SENSITIVE_RELATIONS.map((relation) => <span key={relation.id} className="gw-chip bad" style={{ fontSize: 13, padding: "4px 12px" }}>{relation.label}</span>)}
        </div>
      </div>
    </div>
  );
}
