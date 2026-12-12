import { useCallback, useState } from "react";
import { CHANNELS, LEVELS, NOISE } from "./data";
import AdminLayout from "./AdminLayout";
import PublicKgGraph, { type KgNodeInfo } from "./PublicKgGraph";

export default function AdminPublicKG() {
  const [level, setLevel] = useState(1);
  const [picked, setPicked] = useState<KgNodeInfo | null>(null);
  const onSelect = useCallback((info: KgNodeInfo | null) => setPicked(info), []);
  const current = LEVELS[level];

  return (
    <AdminLayout current="/admin/public-kg">
      <div className="gw-row" style={{ alignItems: "flex-end", gap: 16 }}>
        <div className="gw-stack" style={{ flex: 1, minWidth: 300, gap: 6 }}>
          <h1 className="gw-h1">KG công khai</h1>
          <p className="gw-muted" style={{ maxWidth: 760 }}>Những gì người ngoài có thể biết về nhân viên. Bảo vệ dữ liệu quản lý một bản dùng chung; mọi lần kiểm định dữ liệu che hết đều gộp với bản này, người dùng không phải thu thập gì.</p>
        </div>
        <div className="gw-row" style={{ gap: 8 }}>
          <button type="button" className="gw-btn" style={{ height: 42, fontSize: 14 }}>Tải phiên bản mới</button>
          <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }}>Lịch sử phiên bản</button>
        </div>
      </div>

      <section className="gw-card">
        <div className="gw-row" style={{ gap: 16 }}>
          <div className="gw-stack" style={{ flex: 1, minWidth: 260, gap: 2 }}>
            <h2 className="gw-h2">Phiên bản đang dùng: P(e) mô phỏng · seed 4242</h2>
            <span className="gw-small">Sinh từ hồ sơ nguồn theo mô hình kênh bên dưới, kèm người ngoài làm nhiễu</span>
          </div>
          <div className="gw-seg" role="group" aria-label="Mức phơi bày">
            {LEVELS.map((item, index) => (
              <button key={item.label} type="button" aria-pressed={index === level} onClick={() => { setLevel(index); setPicked(null); }}>{item.label}</button>
            ))}
          </div>
        </div>
        <div className="gw-grid gw-grid-4" style={{ gap: 14 }}>
          <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Hồ sơ công khai PUB_</span><b>{current.profiles}</b><span className="gw-small" style={{ fontSize: 12 }}>nhân viên và người ngoài</span></div>
          <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Hệ số phơi bày</span><b>{current.mult}</b><span className="gw-small" style={{ fontSize: 12 }}>nhân với xác suất từng kênh</span></div>
          <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Nguồn người ngoài</span><b>1.200</b><span className="gw-small" style={{ fontSize: 12 }}>6% trùng tên, 6% cựu nhân viên</span></div>
          <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Dùng cho cổng phát hành</span><b>Mức vừa</b><span className="gw-small" style={{ fontSize: 12 }}>đặt ở trang Chính sách</span></div>
        </div>
        <div className="gw-kg-box">
          <PublicKgGraph nodes={current.nodes} onSelect={onSelect} />
          {picked && (
            <div className="gw-kg-info" role="status">
              <b style={{ fontWeight: 600 }}>{picked.label}</b> · {picked.kind === "hub" ? "giá trị chung" : "hồ sơ công khai"} · nối với {picked.degree} node
            </div>
          )}
          <div className="gw-legend">
            <span><i style={{ background: "#5EEAD4", borderColor: "#5EEAD4", borderRadius: "50%", width: 10, height: 10 }} />Hồ sơ PUB_</span>
            <span><i style={{ background: "#FCD34D", borderColor: "#FCD34D", borderRadius: "50%", width: 12, height: 12 }} />Giá trị chung: phòng ban, kỹ năng, trường, thành phố</span>
            <span style={{ color: "#94A3B8" }}>Xem trước thu nhỏ. Bấm một node để xem chi tiết, cuộn để phóng to.</span>
          </div>
        </div>
      </section>

      <section className="gw-card">
        <div className="gw-stack" style={{ gap: 2 }}>
          <h2 className="gw-h2">Mô hình kênh công khai</h2>
          <span className="gw-small">Xác suất ở mức vừa. Mức thấp và cao nhân thêm hệ số 0,5 và 1,5.</span>
        </div>
        <div className="gw-table-wrap">
          <table className="gw-table">
            <thead><tr><th scope="col" style={{ width: "22%" }}>Kênh</th><th scope="col" style={{ width: "22%" }}>Xác suất có hồ sơ</th><th scope="col" style={{ width: "56%" }}>Trường có thể lộ (xác suất)</th></tr></thead>
            <tbody>
              {CHANNELS.map((channel) => (
                <tr key={channel.name}><th scope="row">{channel.name}</th><td>{channel.profile}</td><td>{channel.fields}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="gw-card">
        <h2 className="gw-h2">Nhiễu có sẵn trong dữ liệu công khai</h2>
        <div className="gw-grid gw-grid-3" style={{ gap: 12 }}>
          {NOISE.map((item) => (
            <div key={item.text} style={{ background: "#F8FAFC", borderRadius: 10, padding: "12px 14px", fontSize: 14 }}>
              <b style={{ fontWeight: 700, fontSize: 18 }}>{item.pct}</b><br /><span className="gw-muted">{item.text}</span>
            </div>
          ))}
        </div>
      </section>
    </AdminLayout>
  );
}
