import { useEffect, useMemo, useState } from "react";
import {
  ApiError, adminPolicy, domainPolicy, policyCsvUrl, savePolicy, type AdminPolicy as PolicyData, type DomainPolicy, type Kind, type PolicyChange,
  type PolicyRelation, type RelationEdit,
} from "./api";
import AdminLayout from "./AdminLayout";
import { KIND_LABEL, LOAI_TEXT, domainName, shortTime } from "./adminFormat";
import { GENERALIZE_TO, relationLabel } from "./data";
import { THRESHOLD_SOURCE, pct, releaseGates, validThreshold } from "./gates";

const KINDS: Kind[] = ["nhay_cam", "che_het"];
type Draft = Record<Kind, Record<string, Pick<PolicyRelation, "loai">>>;

const toText = (value: number) => String(Math.round(value * 10000) / 100).replace(".", ",");
const parsePercent = (text: string) => Number(text.trim().replace(",", ".")) / 100;

function draftOf(policy: PolicyData): Draft {
  const draft = {} as Draft;
  for (const kind of KINDS) {
    draft[kind] = Object.fromEntries(policy.relations[kind].map((row) => [row.quan_he, { loai: row.loai }]));
  }
  return draft;
}

/** Quan hệ chiều ngược luôn cùng loại với chiều xuôi; máy chủ cũng áp quy tắc này. */
function loaiOf(draft: Draft, kind: Kind, row: PolicyRelation): string {
  return row.chieu_xuoi ? draft[kind][row.chieu_xuoi]?.loai ?? row.loai : draft[kind][row.quan_he].loai;
}

/** Đổi miền là đổi trang, nên bản sửa dở của miền Nhân sự không lẫn sang miền khác. */
function DomainPicker({ domains, current }: { domains: string[]; current: string }) {
  const open = (mien: string) => window.location.assign(mien === "nhan_su" ? "/admin/policy" : `/admin/policy?mien=${encodeURIComponent(mien)}`);
  return (
    <div className="gw-row" style={{ gap: 8 }}>
      <label htmlFor="gw-domain" style={{ fontSize: 14, fontWeight: 600 }}>Miền dữ liệu</label>
      <select id="gw-domain" className="gw-select" value={current} onChange={(event) => open(event.target.value)}>
        {domains.map((name) => <option key={name} value={name}>{domainName(name)}</option>)}
      </select>
    </div>
  );
}

/** Chính sách của một miền tạo từ yêu cầu kiểm định: chỉ để xem. */
function DomainPage({ mien }: { mien: string }) {
  const [policy, setPolicy] = useState<DomainPolicy | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { domainPolicy(mien).then(setPolicy).catch((failure: Error) => setError(failure.message)); }, [mien]);
  return (
    <AdminLayout current="/admin/policy">
      <div className="gw-stack gw-admin-heading" style={{ alignItems: "flex-start" }}>
        <h1 className="gw-h1">Chính sách</h1>
        {policy && <DomainPicker domains={policy.domains} current={mien} />}
      </div>
      {error && <div role="alert" className="gw-banner bad">{error} <a href="/admin/policy">Về miền Nhân sự</a></div>}
      {!policy && !error && <p className="gw-muted" role="status">Đang tải chính sách…</p>}
      {policy && (
        <section className="gw-card">
          <h2 className="gw-h2">Miền {domainName(mien)} · phiên bản v{policy.version}</h2>
          <p className="gw-muted" style={{ fontSize: 14 }}>
            Miền này chỉ nhận bản chỉ che nhạy cảm. Sai số truy vấn không áp dụng vì bộ truy vấn chỉ viết cho Nhân sự; các điều kiện phát
            hành khác giữ nguyên. Bảng quan hệ chỉ đổi khi duyệt một yêu cầu kiểm định cho miền này.
          </p>
          <div className="gw-table-wrap" tabIndex={0}>
            <table className="gw-table" aria-label={`Chính sách miền ${domainName(mien)}`}>
              <thead><tr>
                <th scope="col">Quan hệ</th><th scope="col">Loại</th><th scope="col">Kiểu đầu</th><th scope="col">Kiểu đuôi</th><th scope="col">Chiều xuôi</th>
              </tr></thead>
              <tbody>
                {policy.relations.nhay_cam.map((row) => (
                  <tr key={row.quan_he}>
                    <th scope="row" className="gw-mono">{row.quan_he}</th>
                    <td><span className={`gw-chip ${row.loai === "nhay_cam" ? "bad" : "neutral"}`}>{LOAI_TEXT[row.loai]}</span></td>
                    <td className="gw-mono">{row.kieu_dau}</td><td className="gw-mono">{row.kieu_duoi}</td>
                    <td className="gw-mono">{row.chieu_xuoi || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </AdminLayout>
  );
}

export default function AdminPolicy() {
  const mien = new URLSearchParams(window.location.search).get("mien");
  return mien && mien !== "nhan_su" ? <DomainPage mien={mien} /> : <HrPolicy />;
}

function HrPolicy() {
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
        if (Object.keys(edit).length > 1) (edits[k] ??= []).push(edit);
      }
    }
    const changedThreshold = thresholdOk && Math.abs(threshold - policy.threshold) > 1e-12 ? threshold : null;
    if (changedThreshold !== null) texts.unshift(`Ngưỡng bản che hết ${pct(policy.threshold)} → ${pct(changedThreshold)}`);
    return { edits, texts, threshold: changedThreshold };
  }, [policy, draft, threshold, thresholdOk]);

  const setRelationType = (row: PolicyRelation, loai: string) => {
    const key = row.chieu_xuoi || row.quan_he;
    setSaved(null);
    setDraft((current) => current && { ...current, [kind]: { ...current[kind], [key]: { loai } } });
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
        <div className="gw-admin-heading"><h1 className="gw-h1">Chính sách</h1></div>
        {error ? <p className="gw-error" role="alert">{error}</p> : <p className="gw-muted" role="status">Đang tải chính sách…</p>}
      </AdminLayout>
    );
  }

  const gates = releaseGates(thresholdOk ? threshold : policy.threshold);
  const fullMask = kind === "che_het";
  const gate = fullMask ? gates.full : gates.two;
  const thresholdError = "Ngưỡng của bản Che hết phải lớn hơn 0 và không vượt 9%.";
  const rows = policy.relations[kind];
  const groups = [
    { loai: "thuong", title: "Quan hệ thường · giữ trên node có tên ở bản chỉ che nhạy cảm", color: "#115E59" },
    { loai: "nhay_cam", title: "Quan hệ nhạy cảm · luôn nằm trên mã ANO_", color: "#991B1B" },
    { loai: "danh_muc", title: "Quan hệ danh mục · dùng để tổng quát hóa", color: "#475569" },
  ].filter((group) => group.loai !== "danh_muc" || fullMask);

  return (
    <AdminLayout current="/admin/policy">
      <div className="gw-row gw-admin-heading">
        <div className="gw-stack gw-admin-heading-copy">
          <h1 className="gw-h1">Chính sách</h1>
          <DomainPicker domains={policy.domains ?? ["nhan_su"]} current="nhan_su" />
          <p className="gw-muted" style={{ maxWidth: 780 }}>Quy định cách phân loại quan hệ và điều kiện để bản dữ liệu đạt kiểm định.</p>
          <span className="gw-small">Phiên bản v{policy.version}{policy.updated_at ? ` · cập nhật ${shortTime(policy.updated_at, true)}${policy.updated_by ? ` bởi ${policy.updated_by}` : ""}` : ""}</span>
        </div>
        <div className="gw-row" style={{ gap: 8 }}>
          <a className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} href={policyCsvUrl(kind)} download="quan_he.csv">Tải quan_he.csv ({KIND_LABEL[kind].toLowerCase()})</a>
          {(pending.texts.length > 0 || !thresholdOk) && <button type="button" className="gw-btn-sec" style={{ height: 42, fontSize: 14 }} onClick={discard} disabled={busy}>Bỏ thay đổi</button>}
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

      <div className="gw-row">
        <div className="gw-seg" role="group" aria-label="Loại dữ liệu">
          {KINDS.map((k) => <button key={k} type="button" aria-pressed={k === kind} onClick={() => setKind(k)}>{KIND_LABEL[k]}</button>)}
        </div>
      </div>
      {!thresholdOk && !fullMask && <p className="gw-error" role="alert">{thresholdError}</p>}

      <section className="gw-card">
        <h2 className="gw-h2">Ngưỡng phát hành</h2>
        <ul className="gw-muted" style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
          {gate.conditions.map((condition) => <li key={condition}>{condition}</li>)}
        </ul>
        {fullMask ? (
          <>
            <div className="gw-field">
              <label htmlFor="gw-threshold">Ngưỡng cận trên (chỉ được đặt chặt hơn, tối đa 9%)</label>
              <div className="gw-row" style={{ gap: 8 }}>
                <input id="gw-threshold" className="gw-input" style={{ width: 90, height: 40 }} inputMode="decimal" value={thresholdText}
                  aria-invalid={!thresholdOk} aria-describedby="gw-threshold-note"
                  onChange={(event) => { setThresholdText(event.target.value); setSaved(null); }} />
                <span>%</span>
              </div>
              {!thresholdOk && <p className="gw-error" role="alert">{thresholdError}</p>}
            </div>
            <span id="gw-threshold-note" className="gw-small">{THRESHOLD_SOURCE}</span>
            <span className="gw-small">Cổng theo % chốt ngày 12/12/2026, sau khi đã xem kết quả thang Fix (Phase FM). Mỗi lần đổi ngưỡng được ghi vào nhật ký.</span>
            <span className="gw-small">KG công khai dùng cho bản che hết: mức vừa, đặt trong cấu hình máy chủ (gateway_config.json).</span>
          </>
        ) : (
          <span className="gw-small">Theo release_gate của plan v3.2, đặt trước khi chấm. Điều kiện nhạy cảm trên tên thật thêm ngày 13/12/2026, chỉ làm cổng chặt hơn · chỉ để đọc</span>
        )}
      </section>

      <section className="gw-card" style={{ gap: 18 }}>
        <div className="gw-stack" style={{ gap: 2 }}>
          <h2 className="gw-h2">Loại quan hệ (quan_he.csv)</h2>
          <span className="gw-small">Chọn loại cho từng quan hệ. Các quan hệ ghép cặp được cập nhật cùng nhau.</span>
        </div>
        <details className="gw-policy-details">
          <summary className="gw-h2">Cách Fix</summary>
          <div className="gw-stack" style={{ gap: 8 }}>
            {fullMask ? (
              <>
                <p>Gateway kiểm định lại sau mỗi bước và dừng khi bản dữ liệu đạt.</p>
                <p><strong>Bước 1 · Tổng quát hóa.</strong> {Object.entries(GENERALIZE_TO).map(([name, up]) => `${relationLabel(name)} → ${up.toLowerCase()}`).join(" · ")}</p>
                <p><strong>Bước 2 · Bỏ chi tiết hiếm.</strong> Bỏ thông tin thường chỉ xuất hiện trong một hoặc hai hồ sơ công khai.</p>
              </>
            ) : (
              <p>Gateway dùng bảng ánh xạ để chuyển thông tin thường gắn nhầm với mã ANO_ về hồ sơ có tên.</p>
            )}
          </div>
        </details>
        {groups.map((group) => {
          const chosen = rows.filter((row) => loaiOf(draft, kind, row) === group.loai);
          return (
            <div key={group.loai} className="gw-stack" style={{ gap: 8 }}>
              <h3 className="gw-h3" style={{ color: group.color }}>{group.title} · {chosen.length}</h3>
              {chosen.length > 0 && (
                <div className="gw-table-wrap">
                  <table className="gw-table">
                    <thead><tr>
                      <th scope="col" style={{ width: "40%" }}>Quan hệ</th><th scope="col" style={{ width: "20%" }}>Loại</th>
                      <th scope="col" style={{ width: "20%" }}>Kiểu đầu</th><th scope="col" style={{ width: "20%" }}>Kiểu đuôi</th>
                    </tr></thead>
                    <tbody>
                      {chosen.map((row) => (
                        <tr key={row.quan_he}>
                          <th scope="row"><span className="gw-mono">{row.quan_he}</span><br /><span className="gw-small">{relationLabel(row.quan_he)}</span></th>
                          <td>
                            <select className="gw-select" aria-label={`Loại của ${row.quan_he}`} value={loaiOf(draft, kind, row)}
                              onChange={(event) => setRelationType(row, event.target.value)}>
                              {policy.editable.loai.map((value) => <option key={value} value={value}>{LOAI_TEXT[value] ?? value}</option>)}
                            </select>
                          </td>
                          <td className="gw-mono">{row.kieu_dau}</td>
                          <td className="gw-mono">{row.kieu_duoi}</td>
                        </tr>
                      ))}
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
