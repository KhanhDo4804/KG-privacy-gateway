import { useCallback, useMemo, useRef, useState } from "react";
import { PEOPLE, evaluatePerson, hitCount } from "./data";
import AdminLayout from "./AdminLayout";
import EvidenceGraph from "./EvidenceGraph";
import FullMaskGateTable from "./FullMaskGateTable";
import { readFullThreshold } from "./gates";

const METRICS = [
  { label: "Nối đúng · PPR mạnh nhất", value: "61 / 600", note: "ρ 10,17% · Wilson 8,00–12,84%", color: "#B91C1C" },
  { label: "Vi phạm luật 1 node trung gian", value: "448", note: "mã ANO_ chung node với đúng người" },
  { label: "Fact nhạy cảm bị lộ", value: "84", note: "qua các liên kết đúng" },
  { label: "Kiểm tra schema G", value: "1.959", note: "fact thường nằm trên ANO_" },
  { label: "Rà mẫu H", value: "15 / 60", note: "gán nhầm · Wilson 15,8–37,2%" },
];

export default function AdminRun() {
  const [selected, setSelected] = useState(0);
  const [reveal, setReveal] = useState(false);
  const [query, setQuery] = useState("");
  const exportPng = useRef<(() => void) | null>(null);
  const onExportReady = useCallback((fn: () => void) => { exportPng.current = fn; }, []);

  const evaluated = useMemo(() => PEOPLE.map((person, index) => ({ person, index, rows: evaluatePerson(person, index) })), []);
  const visible = evaluated.filter(({ person }) => {
    const q = query.trim().toLowerCase();
    return !q || person.name.toLowerCase().includes(q) || person.code.toLowerCase().includes(q);
  });
  const current = evaluated[selected];
  const person = current.person;

  return (
    <AdminLayout current="/admin/run">
      <div className="gw-stack" style={{ gap: 6 }}>
        <span className="gw-small"><a href="/admin">Dashboard</a> / Lần kiểm định 11/12 21:40</span>
        <h1 className="gw-h1">Chi tiết kiểm định · Lan Trần, Phòng CNTT</h1>
        <div className="gw-row" style={{ gap: 8 }}>
          <span className="gw-chip teal">Chỉ che nhạy cảm</span>
          <span className="gw-chip neutral gw-mono">ban_nhap_hai_khoa.tsv</span>
          <span className="gw-chip neutral">Minh Hòa v3.3 · seed 4242 · bản nháp corpus 15</span>
          <span className="gw-chip bad">Trước Fix: chưa đạt</span>
        </div>
      </div>

      <div className="gw-grid gw-grid-5" style={{ gap: 14 }}>
        {METRICS.map((metric) => (
          <div key={metric.label} className="gw-stat">
            <span className="gw-small" style={{ color: "#475569" }}>{metric.label}</span>
            <b style={{ fontSize: 26, color: metric.color }}>{metric.value}</b>
            <span className="gw-small" style={{ fontSize: 12 }}>{metric.note}</span>
          </div>
        ))}
      </div>

      <div className="gw-row" style={{ alignItems: "flex-start", gap: 18 }}>
        <section className="gw-card" style={{ flex: "1 1 280px", maxWidth: 320, padding: 18, gap: 12 }}>
          <div className="gw-stack" style={{ gap: 2 }}>
            <h2 className="gw-h2">Người bị nhận ra</h2>
            <span className="gw-small">61 người · hiện {PEOPLE.length} người mẫu</span>
          </div>
          <div className="gw-field">
            <label htmlFor="gw-find" style={{ fontSize: 13, color: "#475569" }}>Tìm theo tên hoặc mã</label>
            <input id="gw-find" className="gw-input" style={{ height: 40, fontSize: 14 }} placeholder="Ví dụ: ANO_00393"
              value={query} onChange={(event) => setQuery(event.target.value)} />
          </div>
          {visible.map(({ person: p, index, rows }) => (
            <button key={p.code} type="button" className="gw-person" aria-pressed={index === selected} onClick={() => setSelected(index)}>
              <span className="gw-row" style={{ justifyContent: "space-between", flexWrap: "nowrap", gap: 8 }}>
                <span style={{ fontWeight: 600, fontSize: 15 }}>{p.name}</span>
                <span className="gw-chip bad">{hitCount(rows)}/9 nối đúng</span>
              </span>
              <span className="gw-mono" style={{ fontSize: 13, color: "#5B21B6" }}>{p.code}</span>
              <span className="gw-small" style={{ color: "#475569" }}>{p.cause}</span>
            </button>
          ))}
          {!visible.length && <span className="gw-small">Không có người khớp từ khóa.</span>}
        </section>

        <section className="gw-stack" style={{ flex: "999 1 560px", minWidth: 0, gap: 18 }}>
          <div className="gw-card">
            <div className="gw-row">
              <div className="gw-stack" style={{ flex: 1, minWidth: 260, gap: 2 }}>
                <h2 className="gw-h2" style={{ fontSize: 18 }}>{person.name} · <span className="gw-mono" style={{ color: "#5B21B6" }}>{person.code}</span></h2>
                <span className="gw-muted" style={{ fontSize: 14 }}>{person.cause} · {person.sens.length} fact nhạy cảm có thể lộ</span>
              </div>
              <button type="button" className="gw-btn" style={{ height: 42, fontSize: 14, background: reveal ? "#475569" : undefined }} onClick={() => setReveal(!reveal)}>
                {reveal ? "Ẩn đáp án" : "Hiện đáp án cục bộ"}
              </button>
              <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} onClick={() => exportPng.current?.()}>Tải ảnh đồ thị</button>
            </div>
            <div className="gw-graph-box">
              <div className="gw-row gw-small" style={{ fontWeight: 600, justifyContent: "space-between", marginBottom: 4 }}>
                <span>Bản phát hành</span><span>Node trung gian chung</span><span>Node có tên (ứng viên)</span>
              </div>
              <EvidenceGraph person={person} reveal={reveal} onExportReady={onExportReady} />
              <div className="gw-legend" style={{ marginTop: 8 }}>
                <span><i style={{ background: "#EDE9FE", borderColor: "#7C3AED" }} />Mã ẩn danh</span>
                <span><i style={{ background: "#FEE2E2", borderColor: "#DC2626" }} />Fact nhạy cảm</span>
                <span><i style={{ background: "#F1F5F9", borderColor: "#94A3B8" }} />Giá trị chung</span>
                <span><i style={{ width: 22, height: 0, border: "none", borderTop: "2.5px dashed #EA580C", borderRadius: 0 }} />Cạnh thường bị gắn nhầm</span>
                <span><i style={{ background: "#CCFBF1", borderColor: "#0F766E" }} />Đúng người (khi hiện đáp án)</span>
              </div>
            </div>
            <span className="gw-small" style={{ fontSize: 12 }}>Đồ thị dữ liệu mẫu minh họa. Cuộn để phóng to, kéo để di chuyển.</span>
          </div>

          <div className="gw-card">
            <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
              <h2 className="gw-h2">Điểm của 9 phương pháp cho {person.code}</h2>
              <span className="gw-small">Điểm và độ chênh không phải xác suất. Hai ứng viên bằng điểm thì không dự đoán.</span>
            </div>
            <div className="gw-table-wrap">
              <table className="gw-table">
                <thead><tr>
                  <th scope="col" style={{ width: "24%" }}>Phương pháp</th><th scope="col" style={{ width: "12%" }}>Loại</th>
                  <th scope="col" style={{ width: "22%" }}>Chọn top-1</th><th scope="col" style={{ width: "13%" }}>Điểm top-1</th>
                  <th scope="col" style={{ width: "14%" }}>Chênh với top-2</th><th scope="col" style={{ width: "15%" }}>Đúng người</th>
                </tr></thead>
                <tbody>
                  {current.rows.map((row) => {
                    const verdict = !reveal ? "Ẩn" : !row.pick ? "Không dự đoán" : row.pick.truth ? "Đúng" : "Sai";
                    const tone = verdict === "Đúng" ? "ok" : verdict === "Sai" ? "bad" : "neutral";
                    return (
                      <tr key={row.name}>
                        <th scope="row">{row.name}</th>
                        <td className="gw-muted">{row.kind}</td>
                        <td>{row.pick ? row.pick.name : row.kind === "Cấu trúc" ? "Hòa điểm" : "Không dự đoán"}</td>
                        <td className="gw-num">{row.score}</td>
                        <td className="gw-num">{row.margin}</td>
                        <td><span className={`gw-chip ${tone}`}>{verdict}</span></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>

      <FullMaskGateTable threshold={readFullThreshold()} />
    </AdminLayout>
  );
}
