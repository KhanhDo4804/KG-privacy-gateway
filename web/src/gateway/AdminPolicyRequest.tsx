import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import {
  ApiError, adminPolicy, approveRequest, policyRequest, policyRequests, redraftPolicy, rejectRequest, saveRequestRows,
  type DraftRow, type PolicyRequestDetail, type PolicyRequestSummary, type RelationStats, type RowEdit,
} from "./api";
import AdminLayout from "./AdminLayout";
import { KIND_LABEL, LOAI_TEXT, REQUEST_CHIP, domainName, num, shortTime } from "./adminFormat";

const COLUMNS = ["loai", "kieu_dau", "kieu_duoi", "chieu_xuoi"] as const;
type Column = (typeof COLUMNS)[number];
type Edits = Record<string, Partial<Record<Column, string>>>;
const CERTAINTY = { cao: "cao", trung_binh: "trung bình", thap: "thấp" } as const;
const SAID = { nhay_cam: "nhạy cảm", thuong: "thường" } as const;
const IDENTIFIER = /^[a-z][a-z0-9_]{0,79}$/;
const POLL_MS = 3000;

const message = (failure: unknown) => (failure instanceof ApiError ? failure.message : "Có lỗi không mong muốn.");

function RequestList() {
  const [requests, setRequests] = useState<PolicyRequestSummary[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { policyRequests().then((value) => setRequests(value.requests)).catch((failure) => setError(message(failure))); }, []);
  return (
    <AdminLayout current="/admin/policy-request">
      <div className="gw-stack gw-admin-heading">
        <h1 className="gw-h1">Yêu cầu chính sách</h1>
        <p className="gw-muted">Bộ dữ liệu chưa có chính sách do nhân viên gửi. Duyệt bảng quan hệ thì Gateway mới kiểm định.</p>
      </div>
      {error && <div role="alert" className="gw-banner bad">{error}</div>}
      <section className="gw-card">
        {!requests && !error && <span className="gw-muted" role="status">Đang tải…</span>}
        {requests?.length === 0 && <p className="gw-admin-empty">Chưa có yêu cầu nào.</p>}
        {requests && requests.length > 0 && (
          <div className="gw-table-wrap">
            <table className="gw-table" aria-label="Các yêu cầu chính sách">
              <thead><tr>
                <th scope="col">Thời gian</th><th scope="col">Người gửi</th><th scope="col">Loại dữ liệu</th>
                <th scope="col">Trạng thái</th><th scope="col">Miền</th><th scope="col">Chi tiết</th>
              </tr></thead>
              <tbody>
                {requests.map((item) => (
                  <tr key={item.run_id}>
                    <td className="gw-num">{shortTime(item.created_at, true)}</td><td>{item.account_name}</td><td>{KIND_LABEL[item.kind]}</td>
                    <td><span className={REQUEST_CHIP[item.status].cls}>{REQUEST_CHIP[item.status].text}</span></td>
                    <td>{item.mien ? `${domainName(item.mien)} v${item.policy_version}` : "—"}</td>
                    <td><a href={`/admin/policy-request?id=${item.run_id}`}>Mở</a></td>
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

/** Điều LLM đề xuất cho một quan hệ; không đổi khi Bảo vệ dữ liệu sửa bảng. */
function Proposal({ row }: { row: DraftRow | undefined }) {
  if (!row?.loai_de_xuat) return <span className="gw-muted">Không có đề xuất</span>;
  return (
    <div className="gw-stack gw-small" style={{ gap: 2 }}>
      <span><strong>{LOAI_TEXT[row.loai_de_xuat]}</strong>{row.chac_chan && ` · chắc chắn ${CERTAINTY[row.chac_chan]}`}</span>
      <span>{row.can_cu === "ten_quan_he" ? "Căn cứ: tên quan hệ" : row.can_cu ? `Căn cứ: “${row.can_cu}”` : "Không có căn cứ hợp lệ"}</span>
      {(row.mo_ta_noi === "nhay_cam" || row.mo_ta_noi === "thuong") && <span>Mô tả nói {SAID[row.mo_ta_noi]}: “{row.trich_mo_ta}”</span>}
    </div>
  );
}

function Counts({ stat }: { stat: RelationStats | undefined }) {
  if (!stat) return null;
  const { facts, ano_heads, ano_tails } = stat.ban_nhap;
  return <span className="gw-small">{num(stat.kg_goc.facts)} fact gốc · {num(stat.chieu_xuoi ? ano_tails : ano_heads)}/{num(facts)} đã che</span>;
}

function RequestDetail({ runId }: { runId: string }) {
  const [detail, setDetail] = useState<PolicyRequestDetail | null>(null);
  const [edits, setEdits] = useState<Edits>({});
  const [domain, setDomain] = useState("");
  const [domains, setDomains] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const load = useCallback(() => policyRequest(runId).then(setDetail), [runId]);
  useEffect(() => {
    load().catch((failure) => setError(message(failure)));
    adminPolicy().then((value) => setDomains((value.domains ?? []).filter((name) => name !== "nhan_su")))
      .catch(() => { /* chỉ để gợi ý tên miền */ });
  }, [load]);
  const drafting = detail?.status === "dang_soan_nhap";
  useEffect(() => {
    if (!drafting) return;
    const timer = window.setInterval(() => { load().catch(() => { /* thử lại ở lượt sau */ }); }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [drafting, load]);

  const act = async (name: string, work: () => Promise<void>) => {
    setBusy(name);
    setError("");
    setSaved(false);
    try { await work(); } catch (failure) { setError(message(failure)); } finally { setBusy(""); }
  };

  if (!detail) {
    return (
      <AdminLayout current="/admin/policy-request">
        <div className="gw-admin-heading"><h1 className="gw-h1">Yêu cầu chính sách</h1></div>
        {error ? <div role="alert" className="gw-banner bad">{error} <a href="/admin/policy-request">Xem danh sách yêu cầu</a></div>
          : <p className="gw-muted" role="status">Đang tải yêu cầu…</p>}
      </AdminLayout>
    );
  }

  const failed = detail.status === "loi_soan_nhap";
  const open = detail.status === "cho_duyet" || failed;
  const locked = !open || !!busy;
  const choosing = detail.choices.length > 0;
  const stats = Object.fromEntries(detail.stats.map((row) => [row.quan_he, row]));
  const proposals = Object.fromEntries((detail.draft?.rows ?? []).map((row) => [row.quan_he, row]));
  const changed: RowEdit[] = detail.rows.flatMap((row) => {
    const kept = Object.fromEntries(COLUMNS.flatMap((key) => {
      const value = edits[row.quan_he]?.[key]?.trim();
      return value !== undefined && value !== row[key] ? [[key, value]] : [];
    }));
    return Object.keys(kept).length ? [{ quan_he: row.quan_he, ...kept } as RowEdit] : [];
  });
  const set = (name: string, key: Column, value: string) => {
    setSaved(false);
    setEdits((current) => ({ ...current, [name]: { ...current[name], [key]: value } }));
  };
  const save = async () => {
    const value = changed.length ? await saveRequestRows(runId, changed) : detail;
    setDetail(value);
    setEdits({});
    return value;
  };
  const redraft = () => act("draft", async () => {
    if (open) await save();
    setDetail(await redraftPolicy(runId));
  });
  const approve = () => act("approve", async () => {
    if (!choosing && (await save()).flags.some((flag) => flag.blocking)) {
      setError("Chưa duyệt được. Bản sửa đã lưu nhưng còn lỗi phải xử lý, xem danh sách phía trên bảng.");
      return;
    }
    setDetail(await approveRequest(runId, domain));
  });
  const meta = detail.draft?.meta;
  const proposed = !!detail.draft?.rows.some((row) => row.loai_de_xuat);
  const blocking = detail.flags.filter((flag) => flag.blocking);
  const notes = detail.flags.filter((flag) => !flag.blocking);
  const flagged = detail.rows.filter((row) => row.flags.length > 0).length;

  return (
    <AdminLayout current="/admin/policy-request">
      <a className="gw-btn-sec gw-btn-sm gw-history-return" href="/admin/policy-request">
        <ArrowLeft size={16} aria-hidden="true" /> Danh sách yêu cầu
      </a>
      <div className="gw-stack gw-admin-heading" style={{ gap: 6, alignItems: "flex-start" }}>
        <div className="gw-row">
          <h1 className="gw-h1">Yêu cầu chính sách</h1>
          <span className={REQUEST_CHIP[detail.status].cls}>{REQUEST_CHIP[detail.status].text}</span>
        </div>
        <p className="gw-muted">{detail.account_name} · {KIND_LABEL[detail.kind]} · gửi {shortTime(detail.created_at, true)}</p>
      </div>
      {error && <div role="alert" className="gw-banner bad">{error}</div>}

      {detail.status === "da_kiem_dinh" && (
        <div role="status" className="gw-banner ok">
          Đã duyệt theo miền {domainName(detail.mien ?? "")} v{detail.policy_version} và kiểm định lúc {shortTime(detail.decided_at)}.{" "}
          <a href={`/admin/run?id=${detail.run_id}`}>Xem kết quả kiểm định</a>
        </div>
      )}
      {detail.status === "bi_tu_choi" && (
        <div role="status" className="gw-banner bad">Đã từ chối lúc {shortTime(detail.decided_at)}. Lý do: {detail.reason}</div>
      )}
      {drafting && detail.reruns_remaining === 0 && (
        <div role="status" className="gw-banner info">
          LLM đang soạn nháp từ {shortTime(detail.draft_started_at)}, có thể mất vài phút. Trang tự cập nhật khi xong.
        </div>
      )}
      {failed && (
        <div role="status" className="gw-banner bad">
          Lượt soạn nháp bị ngắt nhiều lần vì máy chủ khởi động lại, Gateway không tự chạy lại nữa. Bấm Chạy lại LLM hoặc tự điền bảng.
        </div>
      )}
      {drafting && detail.reruns_remaining > 0 && (
        <div role="status" className="gw-banner warn gw-row">
          <span>Lượt soạn nháp trước bị ngắt giữa chừng.</span>
          <button type="button" className="gw-btn-sec gw-btn-sm" disabled={!!busy} onClick={redraft}>Chạy lại LLM</button>
        </div>
      )}

      <section className="gw-card">
        <h2 className="gw-h2">Lời mô tả của nhân viên</h2>
        {detail.description ? <p style={{ whiteSpace: "pre-wrap" }}>{detail.description}</p> : <p className="gw-muted">Nhân viên không ghi mô tả.</p>}
      </section>

      {choosing ? (
        <section className="gw-card" aria-labelledby="gw-choices-title">
          <h2 id="gw-choices-title" className="gw-h2">Chọn miền chính sách</h2>
          <p className="gw-muted" style={{ fontSize: 14 }}>
            Bộ file khớp nhiều miền đã duyệt, nhưng các miền này chấm khác nhau. Chọn miền đúng với dữ liệu rồi kiểm định.
          </p>
          {detail.choices.map((choice) => (
            <div key={choice.mien} className="gw-row" style={{ gap: 8 }}>
              <label className="gw-row" style={{ gap: 8 }}>
                <input type="radio" name="gw-choice" value={choice.mien} checked={domain === choice.mien} disabled={locked}
                  onChange={() => setDomain(choice.mien)} />
                {domainName(choice.mien)} · v{choice.policy_version}
              </label>
              <a className="gw-small" href={choice.mien === "nhan_su" ? "/admin/policy" : `/admin/policy?mien=${choice.mien}`}
                target="_blank" rel="noreferrer">Xem chính sách {domainName(choice.mien)}</a>
            </div>
          ))}
        </section>
      ) : (
        <section className="gw-card" aria-labelledby="gw-draft-title">
          <div className="gw-panel-head">
            <h2 id="gw-draft-title" className="gw-h2">{proposed ? "Đề xuất của LLM, cần Bảo vệ dữ liệu duyệt" : "Bảng chính sách"}</h2>
            {open && (
              <button type="button" className="gw-btn-sec gw-btn-sm" disabled={!!busy || detail.reruns_remaining === 0} onClick={redraft}>
                <RefreshCw size={15} aria-hidden="true" /> Chạy lại LLM (còn {detail.reruns_remaining} lượt)
              </button>
            )}
          </div>
          {meta && (!proposed ? (
            <div className="gw-banner warn">
              {meta.status}{meta.ly_do ? `: ${meta.ly_do.replace(/\.$/, "")}` : ""}. Mọi quan hệ tạm đặt là nhạy cảm, hãy tự điền bảng.
            </div>
          ) : (
            <span className="gw-small">
              {meta.provider} · {meta.served_model ?? "không rõ model"} · prompt {meta.prompt_version} · {flagged} quan hệ có cờ cần xem
            </span>
          ))}
          {blocking.length > 0 && (
            <div className="gw-banner bad gw-stack" style={{ gap: 4 }} role="region" aria-label="Lỗi phải xử lý trước khi duyệt">
              <span style={{ fontWeight: 600 }}>Phải xử lý trước khi duyệt</span>
              <ul style={{ margin: 0, paddingLeft: 18 }}>{blocking.map((flag) => <li key={flag.message}>{flag.message}</li>)}</ul>
            </div>
          )}
          <div className="gw-table-wrap" tabIndex={0}>
            <table className="gw-table gw-draft-table" aria-label="Bảng chính sách nháp">
              <thead><tr>
                <th scope="col">Quan hệ</th><th scope="col">Cờ và đề xuất của LLM</th><th scope="col">Loại</th><th scope="col">Kiểu đầu</th>
                <th scope="col">Kiểu đuôi</th><th scope="col">Chiều xuôi</th>
              </tr></thead>
              <tbody>
                {detail.rows.map((row) => {
                  const value = (key: Column) => edits[row.quan_he]?.[key] ?? row[key];
                  const flags = [...row.flags, ...notes.filter((flag) => flag.quan_he === row.quan_he).map((flag) => flag.message)];
                  const label = (text: string) => `${text} của ${row.quan_he}`;
                  return (
                    <tr key={row.quan_he} data-flagged={flags.length > 0}>
                      <th scope="row"><span className="gw-mono">{row.quan_he}</span><br /><Counts stat={stats[row.quan_he]} /></th>
                      <td>
                        {flags.length > 0 && (
                          <div className="gw-row gw-draft-flags">
                            {flags.map((flag) => (
                              <span key={flag} className={flag === "Mâu thuẫn" || flag === "Có thể quên che" ? "gw-chip bad" : "gw-chip warn"}>{flag}</span>
                            ))}
                          </div>
                        )}
                        <Proposal row={proposals[row.quan_he]} />
                      </td>
                      <td>
                        <select className="gw-select" aria-label={label("Loại")} disabled={locked} value={value("loai")}
                          onChange={(event) => set(row.quan_he, "loai", event.target.value)}>
                          {Object.entries(LOAI_TEXT).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
                        </select>
                      </td>
                      {(["kieu_dau", "kieu_duoi"] as const).map((key) => (
                        <td key={key}>
                          <input className="gw-select gw-mono" aria-label={label(key === "kieu_dau" ? "Kiểu đầu" : "Kiểu đuôi")}
                            list="gw-node-types" maxLength={80} disabled={locked} value={value(key)}
                            aria-invalid={!IDENTIFIER.test(value(key).trim())} onChange={(event) => set(row.quan_he, key, event.target.value)} />
                        </td>
                      ))}
                      <td>
                        <select className="gw-select" aria-label={label("Chiều xuôi")} disabled={locked} value={value("chieu_xuoi")}
                          onChange={(event) => set(row.quan_he, "chieu_xuoi", event.target.value)}>
                          <option value="">Là chiều xuôi</option>
                          {detail.rows.filter((other) => other.quan_he !== row.quan_he)
                            .map((other) => <option key={other.quan_he} value={other.quan_he}>{other.quan_he}</option>)}
                        </select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <datalist id="gw-node-types">
            {[...new Set(detail.rows.flatMap((row) => [row.kieu_dau, row.kieu_duoi]))].filter(Boolean).sort()
              .map((type) => <option key={type} value={type} />)}
          </datalist>
          <span className="gw-small">Kiểu node viết chữ thường không dấu, nối bằng gạch dưới. Mọi node người phải dùng cùng một kiểu.</span>
          {open && (
            <div className="gw-row">
              <button type="button" className="gw-btn-sec" disabled={!!busy || changed.length === 0}
                onClick={() => act("save", async () => { await save(); setSaved(true); })}>
                {busy === "save" ? "Đang lưu…" : "Lưu bản sửa"}
              </button>
              {changed.length > 0 && <span className="gw-small">{changed.length} quan hệ chưa lưu</span>}
              {saved && <span role="status" className="gw-small">Đã lưu và ghi vào nhật ký.</span>}
            </div>
          )}
        </section>
      )}

      {open && (
        <div className="gw-grid gw-grid-2">
          <section className="gw-card" aria-labelledby="gw-approve-title">
            <h2 id="gw-approve-title" className="gw-h2">Duyệt</h2>
            {choosing ? <p className="gw-muted" style={{ fontSize: 14 }}>Kiểm định theo miền đã chọn ở trên.</p> : (
              <div className="gw-field">
                <label htmlFor="gw-domain-name">Tên miền</label>
                <input id="gw-domain-name" className="gw-input gw-mono" list="gw-domains" maxLength={80} value={domain} placeholder="ví dụ benh_vien"
                  aria-describedby="gw-domain-note" onChange={(event) => setDomain(event.target.value)} />
                <datalist id="gw-domains">{domains.map((name) => <option key={name} value={name} />)}</datalist>
                <span id="gw-domain-note" className="gw-small">{domains.includes(domain)
                  ? "Miền này đã có. Nếu bảng khác chính sách hiện tại thì duyệt sẽ tạo phiên bản mới; lần kiểm định cũ chưa sửa phải kiểm định lại."
                  : "Chữ thường không dấu, số và gạch dưới. Miền mới bắt đầu từ phiên bản 1."}</span>
              </div>
            )}
            <div className="gw-row">
              <button type="button" className="gw-btn" onClick={approve}
                disabled={!!busy || !IDENTIFIER.test(domain) || (!choosing && domain === "nhan_su")}>
                {busy === "approve" ? "Đang kiểm định…" : "Duyệt và kiểm định"}
              </button>
            </div>
          </section>
          <section className="gw-card" aria-labelledby="gw-reject-title">
            <h2 id="gw-reject-title" className="gw-h2">Từ chối</h2>
            <div className="gw-field">
              <label htmlFor="gw-reject-reason">Lý do gửi nhân viên</label>
              <textarea id="gw-reject-reason" className="gw-input gw-textarea" rows={3} maxLength={1000} value={reason}
                onChange={(event) => setReason(event.target.value)} />
            </div>
            <div className="gw-row">
              <button type="button" className="gw-btn-sec" disabled={!!busy || !reason.trim()}
                onClick={() => act("reject", async () => setDetail(await rejectRequest(runId, reason.trim())))}>Từ chối yêu cầu</button>
            </div>
          </section>
        </div>
      )}
    </AdminLayout>
  );
}

/** Yêu cầu kiểm định cho bộ dữ liệu chưa có chính sách: không có `id` thì liệt kê, có `?id=` thì xem, sửa và duyệt. */
export default function AdminPolicyRequest() {
  const id = new URLSearchParams(window.location.search).get("id");
  return id ? <RequestDetail runId={id} /> : <RequestList />;
}
