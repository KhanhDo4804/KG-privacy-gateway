import { useEffect, useState } from "react";
import { getPolicy, policyCsvUrl, type Kind, type Policy } from "./api";
import { GENERALIZE_TO, relationLabel } from "./data";
import { pct, releaseGates } from "./gates";

const KIND_TEXT: Record<Kind, string> = { nhay_cam: "dữ liệu chỉ che nhạy cảm", che_het: "dữ liệu che hết" };
export const shortDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: iso.length > 10 ? "short" : undefined }) : "";

/** Chính sách hiện hành, bản chỉ xem dành cho nhân viên. Bảo vệ dữ liệu sửa ở /admin/policy. */
export default function PolicyView({ id, kind, onClose }: { id: string; kind: Kind; onClose: () => void }) {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [failed, setFailed] = useState("");

  useEffect(() => {
    let live = true;
    getPolicy().then((value) => { if (live) setPolicy(value); })
      .catch((error: Error) => { if (live) setFailed(error.message); });
    return () => { live = false; };
  }, []);

  const rows = policy?.relations[kind] ?? [];
  const ordinary = rows.filter((row) => row.loai === "thuong" && !row.chieu_xuoi);
  const sensitive = rows.filter((row) => row.loai === "nhay_cam");
  const gates = policy ? releaseGates(policy.threshold) : null;

  return (
    <div id={id} role="region" aria-label="Chính sách hiện hành" className="gw-stack"
      style={{ border: "1px solid #C7D2FE", background: "#F8FAFF", borderRadius: 14, padding: 20 }}>
      <div className="gw-row">
        <div className="gw-stack" style={{ flex: 1, minWidth: 240, gap: 2 }}>
          <h3 className="gw-h2">Chính sách hiện hành{policy ? ` · v${policy.version}` : ""}</h3>
          <span className="gw-small">
            {policy?.updated_at ? `Cập nhật ${shortDate(policy.updated_at)} bởi Bảo vệ dữ liệu · ` : ""}bạn chỉ xem, không sửa được
          </span>
        </div>
        {policy && <a className="gw-btn-sec gw-btn-sm" href={policyCsvUrl(kind)} download="quan_he.csv">Tải quan_he.csv</a>}
        <button type="button" className="gw-btn-sec gw-btn-sm" onClick={onClose}>Đóng</button>
      </div>

      {failed && <p className="gw-error" role="alert">Không tải được chính sách: {failed}</p>}
      {!policy && !failed && <p className="gw-muted" role="status">Đang tải chính sách…</p>}

      {policy && gates && (
        <>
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
              <span className="gw-small">Ngưỡng bản che hết đang áp dụng: <b>{pct(policy.threshold)}</b> · do Bảo vệ dữ liệu đặt</span>
            </div>
            <div className="gw-stack" style={{ background: "#FFFFFF", border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 6, fontSize: 14 }}>
              <span style={{ fontWeight: 600 }}>Fix sẽ làm gì</span>
              <span className="gw-muted">Chỉ che nhạy cảm: đưa thông tin thường bị gắn nhầm về lại node có tên</span>
              <span className="gw-muted">Che hết: gom giá trị lên mức chung hơn, chưa đủ thì bỏ giá trị chỉ 1–2 hồ sơ công khai có</span>
              <span className="gw-small">quan_he.csv bạn tải lên phải khớp bảng của chính sách này ({KIND_TEXT[kind]}).</span>
            </div>
          </div>

          <div className="gw-stack" style={{ gap: 8 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Thông tin thường · {KIND_TEXT[kind]}</span>
            <div className="gw-table-wrap" style={{ background: "#FFFFFF" }}>
              <table className="gw-table">
                <thead><tr><th scope="col" style={{ width: "36%" }}>Thông tin</th><th scope="col" style={{ width: "28%" }}>Người ngoài biết được</th><th scope="col" style={{ width: "36%" }}>Khi Fix bản che hết sẽ gom lên</th></tr></thead>
                <tbody>
                  {ordinary.map((row) => (
                    <tr key={row.quan_he}>
                      <th scope="row">{relationLabel(row.quan_he)}</th>
                      <td>{row.nguoi_ngoai_biet === "co" ? "Có" : "Không"}</td>
                      <td>{GENERALIZE_TO[row.quan_he] ?? "Giữ nguyên, bỏ nếu hiếm"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="gw-stack" style={{ gap: 8 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Thông tin nhạy cảm · luôn dùng mã ẩn danh, không bao giờ đi kèm tên</span>
            <div className="gw-row" style={{ gap: 8 }}>
              {sensitive.map((row) => <span key={row.quan_he} className="gw-chip bad" style={{ fontSize: 13, padding: "4px 12px" }}>{relationLabel(row.quan_he)}</span>)}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
