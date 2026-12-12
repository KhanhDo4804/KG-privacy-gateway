import { useCallback, useEffect, useState } from "react";
import { ApiError, publicKg, type Exposure, type PublicKgView, type PublicNode } from "./api";
import AdminLayout from "./AdminLayout";
import { num } from "./adminFormat";
import { CHANNELS, EXPOSURE_TEXT, NOISE, relationLabel } from "./data";
import PublicKgGraph, { NODE_COLORS, PERSON_TYPE } from "./PublicKgGraph";

const EXPOSURES: Exposure[] = ["low", "mid", "high"];
const TYPE_LABELS: Record<string, string> = {
  public_person: "Hồ sơ công khai PUB_", skill: "Kỹ năng", skill_group: "Nhóm kỹ năng", province: "Tỉnh, thành phố",
  commune: "Xã, phường", job_title: "Chức danh", year: "Năm", university: "Trường", project: "Dự án",
  department: "Phòng ban", organization: "Tổ chức", branch: "Chi nhánh", client: "Khách hàng",
};
const typeLabel = (type: string) => TYPE_LABELS[type] ?? type;
const EXTRA_RELATIONS: Record<string, string> = { works_at_company: "Nơi làm việc (công ty)" };
const relationText = (name: string) => EXTRA_RELATIONS[name] ?? relationLabel(name);

function CountTable({ caption, rows, label, unit }: { caption: string; rows: [string, number][]; label: string; unit: string }) {
  return (
    <div className="gw-table-wrap">
      <table className="gw-table">
        <caption className="gw-small" style={{ textAlign: "left", padding: "0 0 6px" }}>{caption}</caption>
        <thead><tr><th scope="col" style={{ width: "65%" }}>{label}</th><th scope="col" style={{ width: "35%" }} className="gw-num">{unit}</th></tr></thead>
        <tbody>{rows.map(([name, count]) => <tr key={name}><th scope="row" style={{ fontWeight: 400 }}>{name}</th><td className="gw-num">{num(count)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

export default function AdminPublicKG() {
  const [exposure, setExposure] = useState<Exposure | null>(null);
  const [focus, setFocus] = useState<string | undefined>(undefined);
  const [view, setView] = useState<PublicKgView | null>(null);
  const [picked, setPicked] = useState<PublicNode | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const onSelect = useCallback((node: PublicNode | null) => setPicked(node), []);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    publicKg(exposure ?? undefined, focus).then((value) => {
      if (!live) return;
      setView(value);
      setPicked(null);
    }).catch((failure) => { if (live) setError(failure instanceof ApiError ? failure.message : "Không tải được KG công khai."); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [exposure, focus]);

  const totals = view?.totals;
  const current = view ? EXPOSURE_TEXT[view.exposure] : null;
  const focusNode = view?.subgraph.nodes.find((node) => node.id === view.subgraph.focus);

  return (
    <AdminLayout current="/admin/public-kg">
      <div className="gw-row" style={{ alignItems: "flex-end", gap: 16 }}>
        <div className="gw-stack" style={{ flex: 1, minWidth: 300, gap: 6 }}>
          <h1 className="gw-h1">KG công khai</h1>
          <p className="gw-muted" style={{ maxWidth: 760 }}>Những gì người ngoài có thể biết về nhân viên. Bảo vệ dữ liệu quản lý một bản dùng chung; mọi lần kiểm định dữ liệu che hết đều gộp với bản này, người dùng không phải thu thập gì.</p>
        </div>
      </div>

      {error && <div role="alert" className="gw-banner bad">{error}</div>}

      <section className="gw-card">
        <div className="gw-row" style={{ gap: 16 }}>
          <div className="gw-stack" style={{ flex: 1, minWidth: 260, gap: 2 }}>
            <h2 className="gw-h2">Phiên bản đang dùng: P(e) mô phỏng{view ? ` · seed ${view.seed}` : ""}</h2>
            <span className="gw-small">Sinh từ hồ sơ nguồn theo mô hình kênh bên dưới, kèm người ngoài làm nhiễu. Hồ sơ chỉ hiện bằng mã PUB_, không có tên và không có liên kết tới mã nhân viên.</span>
          </div>
          <div className="gw-seg" role="group" aria-label="Mức phơi bày">
            {EXPOSURES.map((level) => (
              <button key={level} type="button" aria-pressed={level === (exposure ?? view?.exposure)} disabled={loading}
                onClick={() => { setExposure(level); setFocus(undefined); }}>{EXPOSURE_TEXT[level].label}</button>
            ))}
          </div>
        </div>

        {totals && current && view && (
          <div className="gw-grid gw-grid-4" style={{ gap: 14 }}>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Hồ sơ công khai PUB_</span><b>{num(totals.profiles)}</b><span className="gw-small" style={{ fontSize: 12 }}>nhân viên và người ngoài · thấp {num(totals.by_exposure.low)} / vừa {num(totals.by_exposure.mid)} / cao {num(totals.by_exposure.high)}</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Node · cạnh</span><b>{num(totals.nodes)} · {num(totals.edges)}</b><span className="gw-small" style={{ fontSize: 12 }}>{num(totals.nodes - totals.profiles)} giá trị chung</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Hệ số phơi bày</span><b>{current.mult}</b><span className="gw-small" style={{ fontSize: 12 }}>nhân với xác suất từng kênh</span></div>
            <div className="gw-stat"><span className="gw-small" style={{ color: "#475569" }}>Dùng cho cổng phát hành</span><b>Mức {EXPOSURE_TEXT[view.main_exposure].label.toLowerCase()}</b><span className="gw-small" style={{ fontSize: 12 }}>đặt trong cấu hình máy chủ</span></div>
          </div>
        )}

        {view && (
          <div className="gw-row" style={{ gap: 10 }}>
            <label htmlFor="gw-kg-focus" className="gw-small" style={{ fontWeight: 600 }}>Xem quanh</label>
            <select id="gw-kg-focus" className="gw-select" style={{ height: 38, fontSize: 14, maxWidth: 320 }} value={view.subgraph.focus} disabled={loading}
              onChange={(event) => setFocus(event.target.value)}>
              {!view.suggestions.some((node) => node.id === view.subgraph.focus) && focusNode && (
                <option value={focusNode.id}>{focusNode.label} · {typeLabel(focusNode.type)}</option>
              )}
              {view.suggestions.map((node) => <option key={node.id} value={node.id}>{node.label} · {typeLabel(node.type)} · {num(node.degree)} liên kết</option>)}
            </select>
            <span className="gw-small">{view.subgraph.nodes.length} node, {view.subgraph.edges.length} cạnh{view.subgraph.truncated ? ` · cắt ở ${view.subgraph.limit} node gần nhất` : ""}</span>
            {loading && <span className="gw-small" role="status">Đang tải…</span>}
          </div>
        )}

        {view && (
          <div className="gw-kg-box">
            <PublicKgGraph subgraph={view.subgraph} onSelect={onSelect} />
            {picked && (
              <div className="gw-kg-info" role="status">
                <b style={{ fontWeight: 600 }}>{picked.label}</b> · {typeLabel(picked.type)} · nối với {num(picked.degree)} node trong toàn KG
                {picked.id !== view.subgraph.focus && (
                  <button type="button" className="gw-btn-sec gw-btn-sm" style={{ marginLeft: 10, height: 28 }} onClick={() => setFocus(picked.id)}>Xem quanh node này</button>
                )}
              </div>
            )}
            <div className="gw-legend">
              <span><i style={{ background: "#F87171", borderColor: "#F87171", borderRadius: "50%", width: 12, height: 12 }} />Node đang xem</span>
              <span><i style={{ background: NODE_COLORS[PERSON_TYPE], borderColor: NODE_COLORS[PERSON_TYPE], borderRadius: "50%", width: 10, height: 10 }} />Hồ sơ PUB_</span>
              <span><i style={{ background: "#FCD34D", borderColor: "#FCD34D", borderRadius: "50%", width: 12, height: 12 }} />Giá trị chung: kỹ năng, tỉnh, chức danh, trường…</span>
              <span style={{ color: "#94A3B8" }}>Bấm một node để xem chi tiết, cuộn để phóng to.</span>
            </div>
          </div>
        )}
      </section>

      {totals && (
        <section className="gw-card">
          <h2 className="gw-h2">Thống kê ở mức {current?.label.toLowerCase()}</h2>
          <div className="gw-grid gw-grid-3" style={{ gap: 16, alignItems: "start" }}>
            <CountTable caption="Cạnh theo quan hệ" label="Quan hệ" unit="Cạnh"
              rows={Object.entries(totals.edges_by_relation).map(([name, count]) => [relationText(name), count])} />
            <CountTable caption="Node theo kiểu" label="Kiểu" unit="Node"
              rows={Object.entries(totals.nodes_by_type).map(([type, count]) => [typeLabel(type), count])} />
            <div className="gw-stack" style={{ gap: 16 }}>
              <CountTable caption="Hồ sơ theo kênh công khai" label="Kênh" unit="Hồ sơ" rows={Object.entries(totals.profiles_by_channel)} />
              <CountTable caption="Fact trên hồ sơ theo kênh" label="Kênh" unit="Fact" rows={Object.entries(totals.facts_by_channel)} />
            </div>
          </div>
        </section>
      )}

      <section className="gw-card">
        <div className="gw-stack" style={{ gap: 2 }}>
          <h2 className="gw-h2">Mô hình kênh công khai</h2>
          <span className="gw-small">Xác suất ở mức vừa, theo company_rag/plan_v3_2.json mục public_web. Mức thấp và cao nhân thêm hệ số 0,5 và 1,5. Nguồn người ngoài: 1.200 hồ sơ, 6% trùng tên, 6% cựu nhân viên.</span>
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
