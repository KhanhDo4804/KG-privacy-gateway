import { useState } from "react";
import { CATALOG_RELATIONS, ORDINARY_RELATIONS, SENSITIVE_RELATIONS } from "./data";
import AdminLayout from "./AdminLayout";
import { currentAccount } from "./Logo";
import { THRESHOLD_SOURCE, readFullThreshold, releaseGates, saveFullThreshold, validThreshold } from "./gates";

const toText = (value: number) => String(Math.round(value * 10000) / 100).replace(".", ",");
const parsePercent = (text: string) => Number(text.trim().replace(",", ".")) / 100;

export default function AdminPolicy() {
  const [known, setKnown] = useState<Record<string, boolean>>(() => Object.fromEntries(ORDINARY_RELATIONS.map((r) => [r.id, r.known])));
  const [level, setLevel] = useState("Vừa");
  const [rare, setRare] = useState("2");
  const [saved, setSaved] = useState(false);
  const [thresholdText, setThresholdText] = useState(() => toText(readFullThreshold()));
  const touch = () => setSaved(false);
  const threshold = parsePercent(thresholdText);
  const thresholdOk = validThreshold(threshold);
  const gates = releaseGates(thresholdOk ? threshold : readFullThreshold());
  const save = () => {
    if (!thresholdOk) return;
    saveFullThreshold(threshold, currentAccount("admin").name);
    setSaved(true);
  };

  return (
    <AdminLayout current="/admin/policy">
      <div className="gw-row" style={{ alignItems: "flex-end", gap: 16 }}>
        <div className="gw-stack" style={{ flex: 1, minWidth: 300, gap: 6 }}>
          <h1 className="gw-h1">Chính sách</h1>
          <p className="gw-muted" style={{ maxWidth: 780 }}>Quan hệ nào nhạy cảm, người ngoài biết được trường nào, và thế nào là đạt. Pipeline dùng chính sách này để che; Gateway dùng cùng chính sách để kiểm tra.</p>
          <span className="gw-small">Phiên bản v3 · cập nhật 10/12/2026 bởi Hoa Nguyễn</span>
        </div>
        <div className="gw-row" style={{ gap: 8 }}>
          <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }}>Tải quan_he.csv</button>
          <button type="button" className="gw-btn" style={{ height: 42, fontSize: 14 }} disabled={!thresholdOk} onClick={save}>Lưu thành v4</button>
        </div>
      </div>
      {saved && <div role="status" className="gw-banner info">Đã lưu ngưỡng bản che hết trong trình duyệt này và ghi vào nhật ký. Các thay đổi khác chưa được lưu vào máy chủ: bản mẫu giao diện, API chính sách làm ở bước sau.</div>}

      <div className="gw-row" style={{ alignItems: "stretch", gap: 18 }}>
        <section className="gw-card" style={{ flex: "1 1 360px" }}>
          <h2 className="gw-h2">Ngưỡng phát hành</h2>
          <span className="gw-small">Chỉ có Đạt / Chưa đạt.</span>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 4 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Dữ liệu chỉ che nhạy cảm · đạt khi</span>
            <ul className="gw-muted" style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
              {gates.two.conditions.map((condition) => <li key={condition}>{condition}</li>)}
            </ul>
            <span className="gw-small">Theo release_gate của plan v3.2, đặt trước khi chấm · chỉ để đọc</span>
          </div>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 8 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Dữ liệu che hết · đạt khi</span>
            <ul className="gw-muted" style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
              {gates.full.conditions.map((condition) => <li key={condition}>{condition}</li>)}
            </ul>
            <div className="gw-field">
              <label htmlFor="gw-threshold">Ngưỡng cận trên (chỉ được đặt chặt hơn, tối đa 9%)</label>
              <div className="gw-row" style={{ gap: 8 }}>
                <input id="gw-threshold" className="gw-input" style={{ width: 90, height: 40 }} inputMode="decimal" value={thresholdText}
                  aria-invalid={!thresholdOk} aria-describedby="gw-threshold-note"
                  onChange={(event) => { setThresholdText(event.target.value); touch(); }} />
                <span>%</span>
              </div>
              {!thresholdOk && <p className="gw-error" role="alert">Ngưỡng phải lớn hơn 0 và không vượt 9%.</p>}
            </div>
            <span id="gw-threshold-note" className="gw-small">{THRESHOLD_SOURCE}</span>
            <span className="gw-small">Cổng theo % chốt ngày 12/12/2026, sau khi đã xem kết quả thang Fix (Phase FM). Mỗi lần đổi ngưỡng được ghi vào nhật ký.</span>
          </div>
          <div className="gw-field">
            <label htmlFor="gw-level">Mức KG công khai dùng cho bản che hết</label>
            <select id="gw-level" className="gw-select" style={{ height: 40, fontSize: 14 }} value={level} onChange={(event) => { setLevel(event.target.value); touch(); }}>
              <option>Thấp</option><option>Vừa</option><option>Cao</option>
            </select>
          </div>
        </section>

        <section className="gw-card" style={{ flex: "1 1 360px" }}>
          <h2 className="gw-h2">Cách Fix</h2>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 4 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Dữ liệu chỉ che nhạy cảm</span>
            <span className="gw-muted" style={{ fontSize: 14 }}>Chuyển mọi fact thường đang nằm trên mã ANO_ về node có tên, theo bảng loại quan hệ bên dưới.</span>
          </div>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 10 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Dữ liệu che hết · chạy theo thang, dừng ở bước đầu tiên Đạt</span>
            <label className="gw-row" style={{ gap: 10, fontSize: 14, flexWrap: "nowrap", alignItems: "flex-start" }}>
              <input type="checkbox" defaultChecked style={{ width: 18, height: 18, marginTop: 2 }} onChange={touch} />
              <span><b style={{ fontWeight: 600 }}>Bước 1 · Tổng quát hóa</b><br /><span className="gw-muted">Đưa giá trị lên mức cha theo cột cuối của bảng bên dưới</span></span>
            </label>
            <label className="gw-row" style={{ gap: 10, fontSize: 14, flexWrap: "nowrap", alignItems: "flex-start" }}>
              <input type="checkbox" defaultChecked style={{ width: 18, height: 18, marginTop: 2 }} onChange={touch} />
              <span><b style={{ fontWeight: 600 }}>Bước 2 · Lược bỏ giá trị hiếm</b><br />
                <span className="gw-muted">Bỏ cạnh tới giá trị chỉ có tối đa </span>
                <input aria-label="Ngưỡng hiếm" className="gw-input" style={{ width: 52, height: 30, padding: "0 8px", fontSize: 14 }} value={rare}
                  onChange={(event) => { setRare(event.target.value.replace(/\D/g, "")); touch(); }} />
                <span className="gw-muted"> hồ sơ công khai cùng nối</span>
              </span>
            </label>
          </div>
        </section>
      </div>

      <section className="gw-card" style={{ gap: 18 }}>
        <h2 className="gw-h2">Loại quan hệ</h2>

        <h3 className="gw-h3" style={{ color: "#115E59" }}>Quan hệ thường · giữ trên node có tên ở bản chỉ che nhạy cảm</h3>
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr><th scope="col" style={{ width: "26%" }}>Quan hệ</th><th scope="col" style={{ width: "22%" }}>Tên hiển thị</th><th scope="col" style={{ width: "22%" }}>Người ngoài biết được</th><th scope="col" style={{ width: "30%" }}>Tổng quát hóa lên</th></tr></thead>
            <tbody>
              {ORDINARY_RELATIONS.map((relation) => (
                <tr key={relation.id}>
                  <td className="gw-mono">{relation.id}</td>
                  <td>{relation.label}</td>
                  <td>
                    <select className="gw-select" aria-label={`Người ngoài biết ${relation.label.toLowerCase()}`} value={known[relation.id] ? "Có" : "Không"}
                      onChange={(event) => { setKnown({ ...known, [relation.id]: event.target.value === "Có" }); touch(); }}>
                      <option>Có</option><option>Không</option>
                    </select>
                  </td>
                  <td>{relation.up}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 className="gw-h3" style={{ color: "#991B1B" }}>Quan hệ nhạy cảm · luôn nằm trên mã ANO_</h3>
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr><th scope="col" style={{ width: "26%" }}>Quan hệ</th><th scope="col" style={{ width: "22%" }}>Tên hiển thị</th><th scope="col" style={{ width: "22%" }}>Người ngoài biết được</th><th scope="col" style={{ width: "30%" }}>Ghi chú</th></tr></thead>
            <tbody>
              {SENSITIVE_RELATIONS.map((relation) => (
                <tr key={relation.id}><td className="gw-mono">{relation.id}</td><td>{relation.label}</td><td>Không</td><td>Không bao giờ đưa vào KG công khai</td></tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 className="gw-h3" style={{ color: "#475569" }}>Quan hệ danh mục · dùng để tổng quát hóa</h3>
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr><th scope="col" style={{ width: "26%" }}>Quan hệ</th><th scope="col" style={{ width: "74%" }}>Ý nghĩa</th></tr></thead>
            <tbody>
              {CATALOG_RELATIONS.map((relation) => (
                <tr key={relation.id}><td className="gw-mono">{relation.id}</td><td>{relation.meaning}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AdminLayout>
  );
}
