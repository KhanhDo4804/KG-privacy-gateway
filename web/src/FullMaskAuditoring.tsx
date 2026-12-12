import { useEffect, useState } from "react";
import { ClipboardCheck, RotateCcw, Wrench } from "lucide-react";
import { AuditComparison, readBaseline, writeBaseline } from "./AuditComparison";
import { count, percent, relationLabel } from "./companyModel";
import { kindOf, methodGroups, methodLabels, type DemoMethod } from "./player";
import "./auditoring.css";
import "./fullMaskAuditoring.css";

type Exposure = "low" | "mid" | "high";
type Stage = "before" | "generalize";
type MethodCell = { hits: number; answered: number; rho: number | null; sensitive_facts_disclosed: number };
type Cell = { subjects: number; candidates: number; methods: Record<DemoMethod, MethodCell> };
type Cells = Record<Exposure, Cell>;
type Changes = {
  changed: number;
  removed: number;
  generalized: number;
  ordinary_triples: number;
  retained_ordinary_fraction: number | null;
  by_relation: Record<string, number>;
};
type FixState = { fixed: boolean; changes: { generalize: Changes } | null };
type AuditSummary = FixState & {
  seed: number;
  base_sha256?: string;
  release_sha256: string;
  before: Cells | null;
  after: { generalize: Cells } | null;
};
type Leak = {
  masked_key: string;
  profile: string;
  identified_key: string;
  methods: DemoMethod[];
  shared_anchors: { relation: string; label: string }[];
};
type Reports = Partial<Record<Stage, Partial<Record<Exposure, Leak[]>>>>;

const exposures: { id: Exposure; label: string }[] = [
  { id: "low", label: "KG công khai mức thấp" },
  { id: "mid", label: "KG công khai mức vừa" },
  { id: "high", label: "KG công khai mức cao" },
];
const stageLabels: Record<Stage, string> = { before: "Bản gốc", generalize: "Sau tổng quát hóa" };
const baselineKey = "gateway.fullMaskAuditBaseline";
type Baseline = { release_sha256: string; cells: Cells };

async function request<T>(path: string, method = "GET") {
  const response = await fetch("/api/full-mask/" + path, {
    method, headers: { "X-Mach-Role": "auditor" }, cache: "no-store",
  });
  const body = await response.json().catch(() => null) as { detail?: unknown } | null;
  if (!response.ok) {
    if (Array.isArray(body?.detail)) {
      throw new Error("Máy chủ đang chạy bản cũ, hãy khởi động lại audit_demo.");
    }
    throw new Error(typeof body?.detail === "string" ? body.detail : `Máy chủ trả lỗi ${response.status}.`);
  }
  return body as T;
}

async function readOfflineReports(): Promise<Reports> {
  const response = await fetch("/company?view=auditoring-full", { cache: "no-store" });
  if (!response.ok) throw new Error("Không đọc được danh sách đối chiếu hiện tại.");
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const data = page.getElementById("offline-full-mask-reports")?.textContent;
  return data ? (JSON.parse(data) as { rows: Reports }).rows : {};
}

function Hits({ cell, method }: { cell: Cell; method: DemoMethod }) {
  const hits = cell.methods[method].hits;
  return <><strong>{count(hits)} / {count(cell.subjects)}</strong><small>{percent(hits / cell.subjects)}</small></>;
}

function AuditTable({ data }: { data: AuditSummary }) {
  const cells = data.after?.generalize ?? data.before!;
  return (
    <section className="source-build-results auditoring-corpus-summary" aria-labelledby="full-mask-audit-summary">
      <h2 id="full-mask-audit-summary">{data.after ? "Kết quả Audit sau Tổng quát hóa" : "Kết quả tổng theo mức KG công khai"}</h2>
      <p>{!data.after && "Chấm trên bản che hết gốc. "}
        Dự đoán đúng khi hồ sơ <code>PUB_</code> được chọn thuộc đúng nhân viên của mã <code>ANO_</code>, chấm offline bằng đáp án.</p>
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <thead>
            <tr><th scope="col">Thuật toán</th>
              {exposures.map(({ id, label }) => <th key={id} scope="col">{label}
                <small>{count(cells[id].candidates)} hồ sơ PUB_</small></th>)}
            </tr>
          </thead>
          {methodGroups.map((group) => <tbody key={group.label}>
            <tr><th scope="rowgroup" colSpan={exposures.length + 1}>{group.label}</th></tr>
            {group.methods.map((method) => <tr key={method} data-method={method}>
              <th scope="row">{methodLabels[method]}{kindOf(method) === "random" && <small>Lượt chọn ngẫu nhiên</small>}</th>
              {exposures.map(({ id }) => <td key={id}><Hits cell={cells[id]} method={method} /></td>)}
            </tr>)}
          </tbody>)}
        </table>
      </div>
    </section>
  );
}

function FixComparison({ baseline, data }: { baseline?: Baseline; data: AuditSummary }) {
  const after = data.after?.generalize;
  if (!after) return null;
  // A baseline from another original release (data rebuilt since) is not comparable.
  if (!baseline || (data.base_sha256 && baseline.release_sha256 !== data.base_sha256)) {
    return <section className="source-build-results" aria-labelledby="full-mask-comparison">
      <h2 id="full-mask-comparison">So sánh trước và sau khi sửa</h2>
      <p role="status">Chưa có kết quả Audit của bản gốc. Bấm Về bản gốc, Audit, rồi Fix và Audit lại để có bảng so sánh.</p>
    </section>;
  }
  const cell = (cells: Cells) => (column: string, method: DemoMethod) => {
    const value = cells[column as Exposure];
    return value && { value: value.methods[method].hits, subjects: value.subjects, unit: "hits" as const };
  };
  return <AuditComparison id="full-mask-comparison" title="So sánh trước và sau khi sửa"
    beforeLabel="Bản gốc" afterLabel="Sau tổng quát hóa"
    columns={exposures.map(({ id, label }) => ({ id, label }))}
    before={cell(baseline.cells)} after={cell(after)} />;
}

function FixPanel({ state, fixing, disabled, onFix, onReset }: {
  state?: FixState; fixing: boolean; disabled: boolean; onFix: () => void; onReset: () => void;
}) {
  const changes = state?.changes?.generalize;
  return (
    <section className="source-build-results full-mask-fix-panel" aria-labelledby="full-mask-fix">
      <h2 id="full-mask-fix">Fix</h2>
      <div className="full-mask-fix">
        <strong>Tổng quát hóa</strong>
        <small>Kỹ năng, nhóm và xã được đưa lên nhóm kỹ năng, phòng ban và tỉnh tương ứng. Năm vào làm và năm tốt nghiệp được đưa về khoảng 3 năm.</small>
        {changes && <small className="full-mask-fix-result">
          Đã đổi {count(changes.changed)} / {count(changes.ordinary_triples)} triple thường · giữ nguyên {percent(changes.retained_ordinary_fraction)}.
          {" "}{Object.entries(changes.by_relation).map(([relation, total]) => `${relationLabel(relation)} ×${count(total)}`).join(" · ")}
        </small>}
      </div>
      <div className="source-build-action auditoring-action">
        <button type="button" className="auditoring-fix" disabled={disabled || fixing} aria-busy={fixing} onClick={onFix}>
          <Wrench size={16} aria-hidden="true" /> Fix
        </button>
        {state?.fixed && <button type="button" className="graph-tool" disabled={disabled || fixing} onClick={onReset}>
          <RotateCcw size={14} aria-hidden="true" /> Về bản gốc
        </button>}
        {!fixing && state?.fixed && <p role="status">Đã tổng quát hóa dữ liệu. Bấm Audit để kiểm toán lại.</p>}
      </div>
    </section>
  );
}

function OfflineLeaks({ data, reports }: { data: AuditSummary; reports: Reports }) {
  const stage: Stage = data.after ? "generalize" : "before";
  const [exposure, setExposure] = useState<Exposure>("mid");
  const [method, setMethod] = useState<DemoMethod | "all">("all");
  const [hidden, setHidden] = useState(false);
  const rows = reports[stage]?.[exposure];
  const visible = (rows ?? []).filter((row) => method === "all" || row.methods.includes(method));
  const subjects = (data.after?.generalize ?? data.before!)[exposure].subjects;

  return (
    <section className="source-build-results" aria-labelledby="full-mask-leaks">
      <h2 id="full-mask-leaks">Danh tính đã xác nhận bị lộ</h2>
      <div className="auditoring-leak-controls">
        <label className="auditoring-leak-filter">Mức KG công khai
          <select value={exposure} onChange={(event) => setExposure(event.target.value as Exposure)}>
            {exposures.map(({ id, label }) => <option key={id} value={id}>{label.replace("KG công khai ", "")}</option>)}
          </select>
        </label>
        <label className="auditoring-leak-filter auditoring-method-filter">Thuật toán
          <select value={method} onChange={(event) => setMethod(event.target.value as DemoMethod | "all")}>
            <option value="all">Tất cả phương pháp{rows && ` · ${count(rows.length)}`}</option>
            {methodGroups.map((group) => <optgroup key={group.label} label={group.label}>
              {group.methods.map((item) => <option key={item} value={item}>
                {methodLabels[item]}{rows && ` · ${count(rows.filter((row) => row.methods.includes(item)).length)}`}
              </option>)}
            </optgroup>)}
          </select>
        </label>
        {rows && <button type="button" className="graph-tool" onClick={() => setHidden(!hidden)}>
          {hidden ? "Hiện danh sách" : "Ẩn danh sách"}
        </button>}
      </div>
      {!rows && <p role="status">Chưa có dữ liệu đối chiếu danh tính cho lựa chọn này.</p>}
      {rows && !hidden && <>
        <p role="status"><strong>{count(new Set(visible.map((row) => row.masked_key)).size)} / {count(subjects)}</strong> mã được {method === "all"
          ? "ít nhất một phương pháp" : methodLabels[method]} nối đúng hồ sơ công khai.</p>
        {visible.length > 0 && <div className="source-build-table-wrap auditoring-leak-scroll">
          <table className="source-build-table">
            <caption>Kết quả đối chiếu offline · {stageLabels[stage]}</caption>
            <thead><tr><th scope="col">Mã ANO_</th><th scope="col">Hồ sơ PUB_</th><th scope="col">Danh tính</th>
              <th scope="col">Phương pháp dự đoán đúng</th><th scope="col">Cạnh chung</th></tr></thead>
            <tbody>{visible.map((row) => (
              <tr key={`${row.masked_key}/${row.profile}`}>
                <th scope="row"><code>{row.masked_key}</code></th>
                <td><code>{row.profile}</code></td>
                <td>{row.identified_key}</td>
                <td>{row.methods.map((item) => methodLabels[item]).join(", ")}</td>
                <td className="auditoring-leak-cause">
                  <span>{row.shared_anchors.length > 0 ? `${count(row.shared_anchors.length)} cạnh khớp` : "Không có cạnh khớp trực tiếp"}</span>
                  <small>{row.shared_anchors.slice(0, 4).map(({ relation, label }) => `${relationLabel(relation)} · ${label}`).join(" / ")}</small>
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>}
      </>}
    </section>
  );
}

export default function FullMaskAuditoring() {
  const [offline] = useState(() => !!document.getElementById("offline-full-mask-reports"));
  const [state, setState] = useState<FixState>();
  const [result, setResult] = useState<{ summary: AuditSummary; reports: Reports }>();
  const [auditing, setAuditing] = useState(false);
  const [fixing, setFixing] = useState(false);
  const [error, setError] = useState("");
  const [baseline, setBaseline] = useState(() => readBaseline<Baseline>(baselineKey));

  useEffect(() => {
    if (!offline) return;
    request<FixState>("auditoring/state").then(setState).catch((failure: Error) => setError(failure.message));
  }, [offline]);

  async function audit() {
    setAuditing(true);
    setError("");
    try {
      const summary = await request<AuditSummary>("auditoring", "POST");
      setState({ fixed: summary.fixed, changes: summary.changes });
      if (!summary.fixed && summary.before) {
        // The audit of the original release is the "before" column once the generalized release is audited.
        const next = { release_sha256: summary.release_sha256, cells: summary.before };
        setBaseline(next);
        writeBaseline(baselineKey, next);
      }
      setResult({ summary, reports: await readOfflineReports() });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Không chạy được kiểm toán.");
    } finally {
      setAuditing(false);
    }
  }

  // Fix runs in the background: the table stays on screen until the next Audit.
  function runFix(path: "auditoring/fix" | "auditoring/reset") {
    setFixing(true);
    setError("");
    request<FixState>(path, "POST")
      .then(setState)
      .catch((failure: Error) => setError(failure.message))
      .finally(() => setFixing(false));
  }

  return (
    <div className="source-build auditoring full-mask-auditoring">
      {!offline && <p role="alert" className="source-build-error">Kiểm toán bản che hết chỉ chạy khi mở web trực tiếp trên máy cục bộ qua <code>python -m audit_demo</code>.</p>}
      {offline && <div className="source-build-action auditoring-action">
        <button type="button" disabled={auditing || fixing || !state} aria-busy={auditing} onClick={() => void audit()}>
          <ClipboardCheck size={16} aria-hidden="true" /> Audit
        </button>
      </div>}
      {error && <p role="alert" className="source-build-error">{error}</p>}
      {result && <>
        <AuditTable data={result.summary} />
        <FixComparison baseline={baseline} data={result.summary} />
        <FixPanel state={state} fixing={fixing} disabled={auditing}
          onFix={() => runFix("auditoring/fix")} onReset={() => runFix("auditoring/reset")} />
        <OfflineLeaks key={result.summary.release_sha256} data={result.summary} reports={result.reports} />
      </>}
    </div>
  );
}
