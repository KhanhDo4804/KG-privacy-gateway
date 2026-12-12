import { useState } from "react";
import { ClipboardCheck, Wrench } from "lucide-react";
import {
  AuditComparison, auditBaselineKey, auditFixedKey, readBaseline, writeBaseline, type AuditCount,
} from "./AuditComparison";
import { call } from "./Company";
import { count, percent, relationLabel } from "./companyModel";
import { readSelection } from "./OverMasking";
import { kindOf, methodGroups, methodLabels, type DemoMethod } from "./player";
import "./auditoring.css";

type SharedAnchor = { label: string; relation: string; misfiled: boolean };
type Leak = { masked_key: string; identified_key: string; methods: DemoMethod[]; shared_anchors?: SharedAnchor[] };
type OfflineReport = { graph_sha256: string; subjects: number; rows: Leak[] };
type MethodCounts = { hits: number | null; rho: number | null; signals?: number };
type CorpusSummary = {
  seed: number;
  unclassified_relations?: string[];
  corpora: {
    corpus: string;
    graph_sha256: string;
    subjects: number;
    methods: Record<DemoMethod, MethodCounts>;
  }[];
};
type AuditReports = Partial<Record<string, OfflineReport>>;
type AuditResult = { summary: CorpusSummary; reports: AuditReports };

function corpusCount(summary: CorpusSummary) {
  return (corpus: string, method: DemoMethod): AuditCount | undefined => {
    const entry = summary.corpora.find((item) => item.corpus === corpus);
    if (!entry) return undefined;
    const { hits, signals } = entry.methods[method];
    return hits === null || hits === undefined
      ? { value: signals ?? null, subjects: entry.subjects, unit: "signals" }
      : { value: hits, subjects: entry.subjects, unit: "hits" };
  };
}

function FixComparison({ baseline, after }: { baseline?: CorpusSummary; after: CorpusSummary }) {
  if (!baseline?.corpora.length) {
    return <section className="source-build-results" aria-labelledby="auditoring-comparison">
      <h2 id="auditoring-comparison">So sánh trước và sau khi sửa</h2>
      <p role="status">Chưa có kết quả Audit trước khi Fix. Tạo lại kịch bản Over-masking, bấm Audit rồi Fix và Audit lại để có bảng so sánh.</p>
    </section>;
  }
  return <AuditComparison id="auditoring-comparison" title="So sánh trước và sau khi sửa"
    beforeLabel="Trước Fix" afterLabel="Sau Fix"
    columns={after.corpora.map(({ corpus }) => ({ id: corpus, label: `Corpus ${corpus} · ${Number(corpus)}%` }))}
    before={corpusCount(baseline)} after={corpusCount(after)}
    note="Ô chỉ có tín hiệu cấu trúc (chưa chấm bằng đáp án) không tính Thay đổi khi hai bên khác loại số." />;
}

async function readOfflineReports(): Promise<AuditReports> {
  const response = await fetch("/company?view=auditoring", { cache: "no-store" });
  if (!response.ok) throw new Error("Không đọc được danh sách đối chiếu hiện tại.");
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const data = page.getElementById("offline-auditoring-reports")?.textContent;
  return data ? (JSON.parse(data) as { reports: AuditReports }).reports : {};
}

function LeakCause({ row, method }: { row: Leak; method: DemoMethod | "all" }) {
  const methods = method === "all" ? row.methods : [method];
  const usesStructure = methods.some((item) => item !== "random_global" && item !== "random_2hop");
  const anchors = row.shared_anchors;
  const misfiled = anchors?.filter((anchor) => anchor.misfiled) ?? [];
  const examples = (misfiled.length > 0 ? misfiled : anchors ?? []).slice(0, 3);

  return (
    <td className="auditoring-leak-cause">
      {usesStructure && <>
        {anchors && anchors.length > 0 ? <>
          <span>{misfiled.length > 0
            ? `Có ${count(misfiled.length)} nút chung qua quan hệ thường gắn nhầm vào ANO_.`
            : `Hai khóa có ${count(anchors.length)} nút chung trong đồ thị.`}</span>
          <small>{examples.map(({ relation, label }) => `${relationLabel(relation)} · ${label}`).join(" / ")}</small>
        </> : <span>{anchors && methods.includes("ppr_pagerank")
          ? "PageRank ghi nhận liên kết trong đồ thị."
          : "Chưa có nút chung để đối chiếu cho trường hợp này."}</span>}
        {method === "relation_path" && <small>Relation Path khớp loại và hướng quan hệ.</small>}
      </>}
      {methods.includes("random_global") && <span>Chọn ngẫu nhiên trúng trong toàn bộ tập ứng viên.</span>}
      {methods.includes("random_2hop") && <span>Chọn ngẫu nhiên trúng trong tập ứng viên cách hai bước.</span>}
    </td>
  );
}

function OfflineLeaks({ summary, reports, selectedCorpus, setCorpus }: {
  summary: CorpusSummary; reports: AuditReports; selectedCorpus: string; setCorpus: (corpus: string) => void;
}) {
  const [method, setMethod] = useState<DemoMethod | "all">("all");
  const [hidden, setHidden] = useState(false);
  const entry = summary.corpora.find((item) => item.corpus === selectedCorpus) ?? summary.corpora[0];
  const corpus = entry.corpus;
  const snapshot = reports[corpus];
  const report = snapshot && snapshot.graph_sha256 === entry.graph_sha256 && snapshot.subjects === entry.subjects
    ? snapshot : undefined;
  const rows = report?.rows ?? [];
  const visibleRows = method === "all" ? rows : rows.filter((row) => row.methods.includes(method));

  return (
    <>
      <div className="auditoring-leak-controls">
        <label className="auditoring-leak-filter auditoring-corpus-filter">Corpus
          <select value={corpus} onChange={(event) => setCorpus(event.target.value)}>
            {summary.corpora.map((item) => <option key={item.corpus} value={item.corpus}>
              {item.corpus} · {Number(item.corpus)}%
            </option>)}
          </select>
        </label>
        <label className="auditoring-leak-filter auditoring-method-filter">Thuật toán
          <select value={method} onChange={(event) => setMethod(event.target.value as DemoMethod | "all")}>
            <option value="all">Tất cả phương pháp{report && ` · ${count(rows.length)}`}</option>
            {methodGroups.map((group) => <optgroup key={group.label} label={group.label}>
              {group.methods.map((item) => (
                <option key={item} value={item}>
                  {methodLabels[item]}{report && ` · ${count(rows.filter((row) => row.methods.includes(item)).length)}`}
                </option>
              ))}
            </optgroup>)}
          </select>
        </label>
        {report && <button type="button" className="graph-tool" onClick={() => setHidden(!hidden)}>
          {hidden ? "Hiện danh sách" : "Ẩn danh sách"}
        </button>}
      </div>
      {!report && <p role="status">Chưa có dữ liệu đối chiếu danh tính cho corpus {corpus}. Xem số mã có tín hiệu trong bảng kết quả.</p>}
      {report && !hidden && <>
        <p role="status"><strong>{count(visibleRows.length)} / {count(entry.subjects)}</strong> mã được {method === "all"
          ? "ít nhất một phương pháp" : methodLabels[method]} dự đoán đúng.</p>
        {visibleRows.length > 0 && <div className="source-build-table-wrap auditoring-leak-scroll">
          <table className="source-build-table">
            <caption>Kết quả đối chiếu offline</caption>
            <thead><tr><th scope="col">Mã ANO_</th><th scope="col">Danh tính</th><th scope="col">Phương pháp dự đoán đúng</th><th scope="col">Nguyên nhân</th></tr></thead>
            <tbody>{visibleRows.map((row) => (
              <tr key={row.masked_key}>
                <th scope="row"><code>{row.masked_key}</code></th>
                <td>{row.identified_key}</td>
                <td>{row.methods.map((method) => methodLabels[method]).join(", ")}</td>
                <LeakCause row={row} method={method} />
              </tr>
            ))}</tbody>
          </table>
        </div>}
      </>}
    </>
  );
}

function AuditCorpusSummary({ data }: { data: CorpusSummary }) {
  return (
    <section className="source-build-results auditoring-corpus-summary" aria-labelledby="auditoring-corpus-summary">
      <h2 id="auditoring-corpus-summary">Kết quả tổng theo corpus</h2>
      {!!data.unclassified_relations?.length && <p>Quan hệ cần doanh nghiệp phân loại gồm {data.unclassified_relations.map((relation) => relationLabel(relation)).join(", ")}.</p>}
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <thead>
            <tr><th scope="col">Thuật toán</th>
              {data.corpora.map(({ corpus }) => <th key={corpus} scope="col">Corpus {corpus} · {Number(corpus)}%</th>)}
            </tr>
          </thead>
          {methodGroups.map((group) => <tbody key={group.label}>
            <tr><th scope="rowgroup" colSpan={data.corpora.length + 1}>{group.label}</th></tr>
            {group.methods.map((method) => <tr key={method} data-method={method}>
              <th scope="row">{methodLabels[method]}</th>
              {data.corpora.map(({ corpus, subjects, methods }) => {
                const { hits, rho, signals } = methods[method];
                return <td key={corpus}>
                  <strong>{count(hits ?? signals)} / {count(subjects)}</strong>
                  <small>{hits === null ? (kindOf(method) === "random" ? "Lượt chọn ngẫu nhiên" : "Mã có tín hiệu cấu trúc") : percent(rho)}</small>
                </td>;
              })}
            </tr>)}
          </tbody>)}
        </table>
      </div>
    </section>
  );
}

export default function Auditoring() {
  const [selectedCorpus, setCorpus] = useState(() => readSelection().corpus);
  const [offline] = useState(() => !!document.getElementById("offline-auditoring-reports"));
  const [result, setResult] = useState<AuditResult>();
  const [running, setRunning] = useState<"audit" | "fix">();
  const [error, setError] = useState("");
  const [baseline, setBaseline] = useState(() => readBaseline<CorpusSummary>(auditBaselineKey));
  const [fixed, setFixed] = useState(() => readBaseline<boolean>(auditFixedKey) === true);
  const [auditedAfterFix, setAuditedAfterFix] = useState(false);
  const displayedAudit = result?.summary.corpora.length ? result : undefined;

  async function runAction(action: "audit" | "fix") {
    setRunning(action);
    setError("");
    try {
      if (action === "fix") {
        await call("auditoring/fix", "auditor", { method: "POST" });
        setFixed(true);
        setAuditedAfterFix(false);
        writeBaseline(auditFixedKey, true);
      } else {
        const summary = await call<CorpusSummary>("auditoring", "auditor", { method: "POST" });
        const reports = offline ? await readOfflineReports() : {};
        setResult({ summary, reports });
        if (fixed) {
          setAuditedAfterFix(true);
        } else {
          // The last audit before Fix is the "before" column of the comparison.
          setBaseline(summary);
          writeBaseline(auditBaselineKey, summary);
        }
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : action === "fix" ? "Không chạy được Fix." : "Không chạy được kiểm toán.");
    } finally {
      setRunning(undefined);
    }
  }

  return (
    <div className="source-build auditoring">
      <div className="source-build-action auditoring-action">
        <button type="button" disabled={!!running} aria-busy={running === "audit"} onClick={() => void runAction("audit")}>
          <ClipboardCheck size={16} aria-hidden="true" /> Audit
        </button>
      </div>
      {error && <p role="alert" className="source-build-error">{error}</p>}
      {displayedAudit && <AuditCorpusSummary data={displayedAudit.summary} />}
      {displayedAudit && fixed && auditedAfterFix && <FixComparison baseline={baseline} after={displayedAudit.summary} />}
      {(offline || displayedAudit) && <section className="source-build-results" aria-labelledby="auditoring-leaks">
        <div className="source-build-action auditoring-leak-header">
          <h2 id="auditoring-leaks">Danh tính đã xác nhận bị lộ</h2>
          {offline && <button type="button" className="auditoring-fix" disabled={!!running} aria-busy={running === "fix"} onClick={() => void runAction("fix")}>
            <Wrench size={16} aria-hidden="true" /> Fix
          </button>}
        </div>
        {displayedAudit && <OfflineLeaks summary={displayedAudit.summary} reports={displayedAudit.reports}
          selectedCorpus={selectedCorpus} setCorpus={setCorpus} />}
      </section>}
    </div>
  );
}
