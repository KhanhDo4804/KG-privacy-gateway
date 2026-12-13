import { useEffect, useState } from "react";
import { getPolicy, policyCsvUrl, type Kind, type Policy } from "./api";
import { relationLabel } from "./data";
import { pct, TWO_KEY_MAX_MEDIAN_ERROR_PERCENT, TWO_KEY_MIN_RETAINED_PERCENT } from "./gates";

const KIND_TEXT: Record<Kind, string> = { nhay_cam: "Dữ liệu chỉ che nhạy cảm", che_het: "Dữ liệu che hết" };
const shortDate = (iso: string) =>
  new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: iso.length > 10 ? "short" : undefined });

/** Chính sách hiện hành, bản chỉ xem dành cho nhân viên. Bảo vệ dữ liệu sửa ở /admin/policy. */
export default function PolicyView({ id, kind, onClose }: { id: string; kind: Kind; onClose: () => void }) {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    getPolicy().then((value) => { if (live) setPolicy(value); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, []);

  const rows = policy?.relations[kind] ?? [];
  const ordinary = rows.filter((row) => row.loai === "thuong" && !row.chieu_xuoi);
  const sensitive = rows.filter((row) => row.loai === "nhay_cam");
  const fullyMasked = kind === "che_het";

  return (
    <div className="gw-stack gw-policy-view">
      <div className="gw-row gw-policy-header">
        <div className="gw-stack" style={{ flex: "1 1 200px", gap: 2 }}>
          <h2 id={id} className="gw-h2">Chính sách hiện hành</h2>
          {policy && <span className="gw-small">
            Phiên bản {policy.version}{policy.updated_at ? ` · Cập nhật ${shortDate(policy.updated_at)}` : ""}
          </span>}
        </div>
        <button type="button" className="gw-btn-sec gw-btn-sm" onClick={onClose}>Đóng</button>
      </div>

      {failed && <p className="gw-error" role="alert">Chưa tải được chính sách. Hãy đóng hộp thoại rồi mở lại để thử lại.</p>}
      {!policy && !failed && <p className="gw-muted" role="status">Đang tải chính sách…</p>}

      {policy && (
        <>
          <p className="gw-muted">Đang xem quy tắc cho <strong>{KIND_TEXT[kind]}</strong>.</p>

          <div className="gw-grid gw-grid-2">
            <section className="gw-card gw-policy-section">
              <h3 className="gw-h2">Khi nào bản dữ liệu đạt?</h3>
              {fullyMasked ? (
                <ul className="gw-policy-checks gw-muted">
                  <li>Gateway thử đoán danh tính từ thông tin công khai. Sau khi tính thêm phần dự phòng, tỷ lệ đoán đúng phải từ <strong>{pct(policy.threshold)} trở xuống</strong>.</li>
                  <li>Dữ liệu vẫn trả lời được mọi câu hỏi thống kê mà Gateway kiểm tra. Câu trả lời có thể ở mức tổng hợp.</li>
                </ul>
              ) : (
                <ul className="gw-policy-checks gw-muted">
                  <li>Tên thật và mã ẩn danh của cùng một người không cùng gắn với một chi tiết trong bản dữ liệu.</li>
                  <li>Không có thông tin thường gắn với mã ẩn danh.</li>
                  <li>Giữ nguyên ít nhất <strong>{TWO_KEY_MIN_RETAINED_PERCENT}%</strong> thông tin thường so với dữ liệu gốc.</li>
                  <li>Khi so số liệu thống kê với bản gốc, mức sai lệch ở giữa (sau khi xếp từ thấp đến cao) phải từ <strong>{TWO_KEY_MAX_MEDIAN_ERROR_PERCENT}% trở xuống</strong>.</li>
                </ul>
              )}
            </section>
            <section className="gw-card gw-policy-section">
              <h3 className="gw-h2">Nếu bản dữ liệu chưa đạt</h3>
              <p className="gw-muted">Bấm <strong>Thử sửa (Fix)</strong> để Gateway thử sửa bản đã che và kiểm tra lại.</p>
              {fullyMasked ? (
                <p className="gw-muted">Gateway giảm độ chi tiết, ví dụ chỉ giữ tên tỉnh thay cho tên xã. Nếu vẫn chưa đạt, Gateway thử bỏ những chi tiết chỉ có trong một hoặc hai hồ sơ công khai.</p>
              ) : (
                <p className="gw-muted">Gateway chuyển thông tin thường bị gắn nhầm với mã ẩn danh về hồ sơ có tên.</p>
              )}
              <p className="gw-muted">Nếu đã sửa mà vẫn chưa đạt, bạn có thể gửi yêu cầu ngoại lệ để bộ phận Bảo vệ dữ liệu xem xét.</p>
            </section>
          </div>

          <details className="gw-policy-details">
            <summary className="gw-h2">Xem danh sách thông tin theo chính sách</summary>
            <div className="gw-stack">
              {sensitive.length > 0 && (
                <section className="gw-stack" style={{ gap: 6 }}>
                  <h3 className="gw-h3">Thông tin nhạy cảm</h3>
                  <div className="gw-row" style={{ gap: 8 }}>
                    {sensitive.map((row) => <span key={row.quan_he} className="gw-chip bad">{relationLabel(row.quan_he)}</span>)}
                  </div>
                </section>
              )}
              {ordinary.length > 0 && (
                <section className="gw-stack" style={{ gap: 6 }}>
                  <h3 className="gw-h3">Thông tin thường</h3>
                  <div className="gw-row" style={{ gap: 8 }}>
                    {ordinary.map((row) => <span key={row.quan_he} className="gw-chip neutral">{relationLabel(row.quan_he)}</span>)}
                  </div>
                </section>
              )}
              <div>
                <a className="gw-btn-sec gw-btn-sm" href={policyCsvUrl(kind)} download="quan_he.csv">Tải bảng chính sách</a>
              </div>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
