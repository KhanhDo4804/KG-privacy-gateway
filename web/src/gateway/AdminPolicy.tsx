import { useEffect, useMemo, useState } from "react";
import {
  ApiError, adminPolicy, policyCsvUrl, savePolicy, type AdminPolicy as PolicyData, type Kind, type PolicyChange,
  type PolicyRelation, type RelationEdit,
} from "./api";
import AdminLayout from "./AdminLayout";
import { KIND_LABEL, shortTime } from "./adminFormat";
import { GENERALIZE_TO, relationLabel } from "./data";
import { THRESHOLD_SOURCE, pct, releaseGates, validThreshold } from "./gates";

const KINDS: Kind[] = ["nhay_cam", "che_het"];
const LOAI_TEXT: Record<string, string> = { thuong: "Thường", nhay_cam: "Nhạy cảm", danh_muc: "Danh mục" };
const KNOWN_TEXT: Record<string, string> = { co: "Có", khong: "Không" };
type Draft = Record<Kind, Record<string, Pick<PolicyRelation, "loai" | "nguoi_ngoai_biet">>>;

const toText = (value: number) => String(Math.round(value * 10000) / 100).replace(".", ",");
const parsePercent = (text: string) => Number(text.trim().replace(",", ".")) / 100;

function draftOf(policy: PolicyData): Draft {
  const draft = {} as Draft;
  for (const kind of KINDS) {
    draft[kind] = Object.fromEntries(policy.relations[kind].map((row) => [row.quan_he, { loai: row.loai, nguoi_ngoai_biet: row.nguoi_ngoai_biet }]));
  }
  return draft;
}

/** Quan hệ chiều ngược luôn cùng loại với chiều xuôi; máy chủ cũng áp quy tắc này. */
function loaiOf(draft: Draft, kind: Kind, row: PolicyRelation): string {
  return row.chieu_xuoi ? draft[kind][row.chieu_xuoi]?.loai ?? row.loai : draft[kind][row.quan_he].loai;
}

export default function AdminPolicy() {
  const [policy, setPolicy] = useState<PolicyData | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [thresholdText, setThresholdText] = useState("");
  const [kind, setKind] = useState<Kind>("nhay_cam");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<PolicyChange[] | null>(null);

  const load = () => adminPolicy().then((value) => {
    setPolicy(value);
    setDraft(draftOf(value));
    setThresholdText(toText(value.threshold));
  });
  useEffect(() => { load().catch((failure: Error) => setError(failure.message)); }, []);

  const threshold = parsePercent(thresholdText);
  const thresholdOk = validThreshold(threshold);
  const pending = useMemo(() => {
    if (!policy || !draft) return { edits: {} as Partial<Record<Kind, RelationEdit[]>>, texts: [] as string[], threshold: null as number | null };
    const edits: Partial<Record<Kind, RelationEdit[]>> = {};
    const texts: string[] = [];
    for (const k of KINDS) {
      for (const row of policy.relations[k]) {
        const now = draft[k][row.quan_he];
        const edit: RelationEdit = { quan_he: row.quan_he };
        if (!row.chieu_xuoi && now.loai !== row.loai) {
          edit.loai = now.loai;
          texts.push(`${KIND_LABEL[k]} · ${row.quan_he} · loại: ${LOAI_TEXT[row.loai]} → ${LOAI_TEXT[now.loai]}`);
        }
        if (now.nguoi_ngoai_biet !== row.nguoi_ngoai_biet) {
          edit.nguoi_ngoai_biet = now.nguoi_ngoai_biet;
          texts.push(`${KIND_LABEL[k]} · ${row.quan_he} · người ngoài biết: ${KNOWN_TEXT[row.nguoi_ngoai_biet]} → ${KNOWN_TEXT[now.nguoi_ngoai_biet]}`);
        }
        if (Object.keys(edit).length > 1) (edits[k] ??= []).push(edit);
      }
    }
    const changedThreshold = thresholdOk && Math.abs(threshold - policy.threshold) > 1e-12 ? threshold : null;
    if (changedThreshold !== null) texts.unshift(`Ngưỡng bản che hết ${pct(policy.threshold)} → ${pct(changedThreshold)}`);
    return { edits, texts, threshold: changedThreshold };
  }, [policy, draft, threshold, thresholdOk]);

  const setCell = (k: Kind, name: string, column: "loai" | "nguoi_ngoai_biet", value: string) => {
    setSaved(null);
    setDraft((current) => current && { ...current, [k]: { ...current[k], [name]: { ...current[k][name], [column]: value } } });
  };
  const save = async () => {
    if (!policy || !thresholdOk || pending.texts.length === 0) return;
    setBusy(true);
    setError("");
    try {
      const result = await savePolicy(policy.version, pending.threshold, pending.edits);
      setSaved(result.changes);
      await load();
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Có lỗi không mong muốn.");
    } finally {
      setBusy(false);
    }
  };
  const discard = () => { if (policy) { setDraft(draftOf(policy)); setThresholdText(toText(policy.threshold)); setSaved(null); } };

  if (!policy || !draft) {
    return (
      <AdminLayout current="/admin/policy">
        <h1 className="gw-h1">Chính sách</h1>
        {error ? <p className="gw-error" role="alert">{error}</p> : <p className="gw-muted" role="status">Đang tải chính sách…</p>}
      </AdminLayout>
    );
  }

  const gates = releaseGates(thresholdOk ? threshold : policy.threshold);
  const rows = policy.relations[kind];
  const groups = [
    { loai: "thuong", title: "Quan hệ thường · giữ trên node có tên ở bản chỉ che nhạy cảm", color: "#115E59" },
    { loai: "nhay_cam", title: "Quan hệ nhạy cảm · luôn nằm trên mã ANO_", color: "#991B1B" },
    { loai: "danh_muc", title: "Quan hệ danh mục · dùng để tổng quát hóa", color: "#475569" },
  ];

  return (
    <AdminLayout current="/admin/policy">
      <div className="gw-row" style={{ alignItems: "flex-end", gap: 16 }}>
        <div className="gw-stack" style={{ flex: 1, minWidth: 300, gap: 6 }}>
          <h1 className="gw-h1">Chính sách</h1>
          <p className="gw-muted" style={{ maxWidth: 780 }}>Quan hệ nào nhạy cảm, người ngoài biết được trường nào, và thế nào là đạt. Pipeline dùng chính sách này để che; Gateway dùng cùng chính sách để kiểm tra.</p>
          <span className="gw-small">Phiên bản v{policy.version}{policy.updated_at ? ` · cập nhật ${shortTime(policy.updated_at, true)}${policy.updated_by ? ` bởi ${policy.updated_by}` : ""}` : ""}</span>
        </div>
        <div className="gw-row" style={{ gap: 8 }}>
          <a className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} href={policyCsvUrl(kind)} download="quan_he.csv">Tải quan_he.csv ({KIND_LABEL[kind].toLowerCase()})</a>
          {pending.texts.length > 0 && <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} onClick={discard} disabled={busy}>Bỏ thay đổi</button>}
          <button type="button" className="gw-btn" style={{ height: 42, fontSize: 14 }} disabled={!thresholdOk || pending.texts.length === 0 || busy} onClick={save}>
            {busy ? "Đang lưu…" : `Lưu thành v${policy.version + 1}`}
          </button>
        </div>
      </div>

      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      {saved && (
        <div role="status" className="gw-banner info gw-stack" style={{ gap: 4 }}>
          <span>Đã lưu chính sách v{policy.version} và ghi vào nhật ký. Lần kiểm định làm theo phiên bản cũ phải kiểm định lại trước khi Fix.</span>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{saved.map((change) => <li key={change.text}>{change.text}</li>)}</ul>
        </div>
      )}
      {pending.texts.length > 0 && (
        <div className="gw-banner warn gw-stack" style={{ gap: 4 }} aria-label="Thay đổi chưa lưu" role="region">
          <span style={{ fontWeight: 600 }}>{pending.texts.length} thay đổi chưa lưu</span>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{pending.texts.map((text) => <li key={text}>{text}</li>)}</ul>
        </div>
      )}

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
                  onChange={(event) => { setThresholdText(event.target.value); setSaved(null); }} />
                <span>%</span>
              </div>
              {!thresholdOk && <p className="gw-error" role="alert">Ngưỡng phải lớn hơn 0 và không vượt 9%.</p>}
            </div>
            <span id="gw-threshold-note" className="gw-small">{THRESHOLD_SOURCE}</span>
            <span className="gw-small">Cổng theo % chốt ngày 12/12/2026, sau khi đã xem kết quả thang Fix (Phase FM). Mỗi lần đổi ngưỡng được ghi vào nhật ký.</span>
          </div>
          <span className="gw-small">KG công khai dùng cho bản che hết: mức vừa, đặt trong cấu hình máy chủ (gateway_config.json).</span>
        </section>

        <section className="gw-card" style={{ flex: "1 1 360px" }}>
          <h2 className="gw-h2">Cách Fix</h2>
          <span className="gw-small">Quy tắc cố định của Gateway, không chỉnh ở đây.</span>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 4 }}>
            <span style={{ fontSize: 14, fontWeight: 600 }}>Dữ liệu chỉ che nhạy cảm</span>
            <span className="gw-muted" style={{ fontSize: 14 }}>Chuyển mọi fact thường đang nằm trên mã ANO_ (cờ schema G) về node có tên, theo bảng loại quan hệ bên dưới và anh_xa.tsv.</span>
          </div>
          <div className="gw-stack" style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 8, fontSize: 14 }}>
            <span style={{ fontWeight: 600 }}>Dữ liệu che hết · chạy theo thang, dừng ở bước đầu tiên Đạt</span>
            <span><b style={{ fontWeight: 600 }}>Bước 1 · Tổng quát hóa.</b> <span className="gw-muted">{Object.entries(GENERALIZE_TO).map(([name, up]) => `${relationLabel(name)} → ${up.toLowerCase()}`).join(" · ")}</span></span>
            <span><b style={{ fontWeight: 600 }}>Bước 2 · Lược bỏ giá trị hiếm.</b> <span className="gw-muted">Bỏ cạnh từ mã ANO_ tới giá trị chỉ có 1–2 hồ sơ công khai cùng nối.</span></span>
          </div>
        </section>
      </div>

      <section className="gw-card" style={{ gap: 18 }}>
        <div className="gw-row" style={{ gap: 16 }}>
          <div className="gw-stack" style={{ flex: 1, minWidth: 260, gap: 2 }}>
            <h2 className="gw-h2">Loại quan hệ (quan_he.csv)</h2>
            <span className="gw-small">Sửa được cột Loại và Người ngoài biết. Kiểu node và chiều xuôi mô tả định dạng file nên chỉ để xem. Quan hệ chiều ngược luôn cùng loại với chiều xuôi.</span>
          </div>
          <div className="gw-seg" role="group" aria-label="Loại dữ liệu">
            {KINDS.map((k) => <button key={k} type="button" aria-pressed={k === kind} onClick={() => setKind(k)}>{KIND_LABEL[k]}</button>)}
          </div>
        </div>
        <span className="gw-small">
          Người ngoài biết: ghi lại trường nào người ngoài có thể biết, và quan_he.csv tải lên phải khớp. KG công khai của bản demo đã
          dựng sẵn theo mô hình kênh, nên đổi cột này chưa làm đổi KG công khai.
        </span>

        {groups.map((group) => {
          const chosen = rows.filter((row) => loaiOf(draft, kind, row) === group.loai);
          return (
            <div key={group.loai} className="gw-stack" style={{ gap: 8 }}>
              <h3 className="gw-h3" style={{ color: group.color }}>{group.title} · {chosen.length}</h3>
              {chosen.length > 0 && (
                <div className="gw-table-wrap">
                  <table className="gw-table">
                    <thead><tr>
                      <th scope="col" style={{ width: "28%" }}>Quan hệ</th><th scope="col" style={{ width: "16%" }}>Loại</th>
                      <th scope="col" style={{ width: "14%" }}>Người ngoài biết</th><th scope="col" style={{ width: "14%" }}>Kiểu đầu</th>
                      <th scope="col" style={{ width: "14%" }}>Kiểu đuôi</th><th scope="col" style={{ width: "14%" }}>Chiều xuôi</th>
                    </tr></thead>
                    <tbody>
                      {chosen.map((row) => {
                        const now = draft[kind][row.quan_he];
                        return (
                          <tr key={row.quan_he}>
                            <th scope="row"><span className="gw-mono">{row.quan_he}</span><br /><span className="gw-small">{relationLabel(row.quan_he)}</span></th>
                            <td>
                              {row.chieu_xuoi ? <span className="gw-small">theo chiều xuôi</span> : (
                                <select className="gw-select" aria-label={`Loại của ${row.quan_he}`} value={now.loai}
                                  onChange={(event) => setCell(kind, row.quan_he, "loai", event.target.value)}>
                                  {policy.editable.loai.map((value) => <option key={value} value={value}>{LOAI_TEXT[value] ?? value}</option>)}
                                </select>
                              )}
                            </td>
                            <td>
                              <select className="gw-select" aria-label={`Người ngoài biết ${row.quan_he}`} value={now.nguoi_ngoai_biet}
                                onChange={(event) => setCell(kind, row.quan_he, "nguoi_ngoai_biet", event.target.value)}>
                                {policy.editable.nguoi_ngoai_biet.map((value) => <option key={value} value={value}>{KNOWN_TEXT[value] ?? value}</option>)}
                              </select>
                            </td>
                            <td className="gw-mono">{row.kieu_dau}</td>
                            <td className="gw-mono">{row.kieu_duoi}</td>
                            <td className="gw-mono">{row.chieu_xuoi || "–"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          );
        })}
      </section>

      <section className="gw-card">
        <h2 className="gw-h2">Lịch sử thay đổi</h2>
        {policy.history.length === 0 ? <span className="gw-muted">Chưa có thay đổi nào từ khi tạo chính sách.</span> : (
          <div className="gw-table-wrap">
            <table className="gw-table">
              <thead><tr><th scope="col" style={{ width: "18%" }}>Lúc</th><th scope="col" style={{ width: "22%" }}>Ai</th><th scope="col" style={{ width: "12%" }}>Phiên bản</th><th scope="col" style={{ width: "48%" }}>Thay đổi</th></tr></thead>
              <tbody>
                {policy.history.map((entry) => (
                  <tr key={`${entry.at}-${entry.version_to}`}>
                    <td>{shortTime(entry.at, true)}</td><td>{entry.name ?? entry.account}</td>
                    <td>v{entry.version_from} → v{entry.version_to}</td>
                    <td><ul style={{ margin: 0, paddingLeft: 18 }}>{(entry.changes ?? []).map((text) => <li key={text}>{text}</li>)}</ul></td>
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
