import { useEffect, useMemo, useRef, useState, type ChangeEvent, type ReactNode } from "react";
import { AppShell } from "@mantine/core";
import {
  ArrowLeft, ArrowRight, Check, Download, Eye, EyeOff, FileText, GitFork, Maximize, Minimize, MousePointer2,
  Printer, RefreshCw, RotateCcw, Send, ShieldCheck, TriangleAlert, Upload, X, ZoomIn, ZoomOut,
} from "lucide-react";
import Header from "./Header";
import { CompanyDatasetOverview } from "./DatasetOverview";
import Scene, { type SceneControls } from "./Scene";
import { palette, type Dimension } from "./model";
import { methodLabels, type Method } from "./player";
import {
  actionLabels, channelLabels, companyColors, companyScene, count, exposureLabels, maxRho,
  mostDisclosed, ordinaryOnMasked, percent, queryLabels, readRevealFile, relationLabel, roleLabels, sensitivityLabel,
  solutionLabels, solutionNotes, strongestMethod, structuralMethods, wilson,
  type Assessment, type AuditEvent, type Cell, type CompanyScene, type Gate, type GraphView, type Project, type ProjectState,
  type Proposal, type Reveal, type Role,
} from "./companyModel";

const steps = [
  { title: "Tổng quan dữ liệu", lead: "Xem bản nháp nhân sự và khai báo mục đích sử dụng, bên nhận trước khi kiểm toán." },
  { title: "Bản nháp hai khóa", lead: "Duyệt nhãn quan hệ, rồi nhận bản nháp do pipeline gán nhãn tạo ra và chốt bản cần kiểm toán." },
  { title: "Kiểm toán rủi ro", lead: "Ước lượng lỗi gán nhãn, đo vi phạm luật, khả năng khai thác của 9 phương pháp trong bài báo và utility." },
  { title: "Điều tra một mã", lead: "Xem cạnh nào nối mã đã masking với phần mang tên, trên chính đồ thị phát hành." },
  { title: "Giảm thiểu", lead: "So sánh các giải pháp đã chấm offline. Steward chọn và duyệt một giải pháp." },
  { title: "Kiểm toán lại và phát hành", lead: "Evaluator chấm lại bản đã sửa. Chỉ phát hành khi cổng đạt và có phê duyệt." },
];
const graphSolutions = ["A", "B", "C", "D", "E"];
const draftCorpus = "15";
const draftFor = (corpora: Record<string, unknown>) => draftCorpus in corpora ? draftCorpus : Object.keys(corpora).at(-1);
const sensitivityCorpora = ["00", "05", "10", "15"];
const defaultPurpose = "Nạp KG nhân sự vào trợ lý AI nội bộ và kho phân tích nhân sự";
const defaultRecipient = "Trợ lý AI nội bộ và nhóm phân tích nhân sự";
const pollInterval = 2000;

type Busy = string | undefined;

export async function call<T>(path: string, role: Role | "partner", init: { method?: string; body?: unknown; signal?: AbortSignal } = {}) {
  const response = await fetch("/api/two-key/" + path, {
    method: init.method ?? "GET",
    headers: init.body === undefined
      ? { "X-Mach-Role": role }
      : { "X-Mach-Role": role, "Content-Type": "application/json" },
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    cache: "no-store",
    signal: init.signal,
  });
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new Error(typeof detail === "string" ? detail : `Máy chủ trả lỗi ${response.status}.`);
  }
  return body as T;
}

export function useRemote<T>(path: string | undefined, role: Role, refresh: unknown) {
  const key = path ? `${path}#${String(refresh)}` : "";
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    call<T>(path, role, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch((error: Error) => { if (!controller.signal.aborted) setResult({ key, error: error.message }); });
    return () => controller.abort();
  }, [key, role]);
  const current = result?.key === key ? result : undefined;
  return { data: current?.data, error: current?.error, loading: !!path && !current };
}

function firstOpenStep(state: ProjectState) {
  if (!state.configuration) return 1;
  if (!state.graph) return 2;
  if (!state.audit) return 3;
  if (!state.proposal) return 5;
  return 6;
}

const reachable = (state: ProjectState) => [true, !!state.configuration, !!state.graph, !!state.graph, !!state.audit, !!state.proposal];

function technicalGate(gate?: Gate) {
  if (!gate) return false;
  const { approval: _approval, ...checks } = gate.checks;
  return Object.values(checks).every(Boolean);
}

function Delta({ before, after, lowerIsBetter = true, format = count }: {
  before: number | null | undefined; after: number | null | undefined; lowerIsBetter?: boolean;
  format?: (value: number | null | undefined) => string;
}) {
  const known = before !== null && before !== undefined && after !== null && after !== undefined;
  const worse = known && (lowerIsBetter ? after > before + 1e-12 : after < before - 1e-12);
  const better = known && (lowerIsBetter ? after < before - 1e-12 : after > before + 1e-12);
  return <span className={worse ? "delta worse" : better ? "delta better" : "delta"}><b>{format(after)}</b></span>;
}

function GateList({ gate, thresholds, retained }: { gate?: Gate; thresholds: Project["gate_thresholds"]; retained?: number | null }) {
  if (!gate) return <p className="muted">Chưa có kết quả cổng.</p>;
  const items: [keyof Gate["checks"], string][] = [
    ["strict", `Vi phạm luật ≤ ${thresholds.max_strict_violations} (hiện ${count(gate.strict_violations)})`],
    ["schema", `Cờ schema ≤ ${thresholds.max_schema_flags} (hiện ${count(gate.schema_flags)})`],
    ["retained", `Fact thường giữ nguyên ≥ ${percent(thresholds.minimum_retained_ordinary_fraction, 0)}${retained === undefined ? "" : ` (hiện ${percent(retained)})`}`],
    ["relative_error", `Sai số trung vị ≤ ${percent(thresholds.max_median_relative_error, 0)} (hiện ${percent(gate.median_relative_error)})`],
    ["approval", "Steward đã duyệt"],
  ];
  return (
    <ul className="gate-list">
      {items.map(([key, text]) => (
        <li key={key} data-ok={gate.checks[key] ? "true" : "false"}>
          {gate.checks[key] ? <Check size={14} /> : <X size={14} />}{text}
        </li>
      ))}
    </ul>
  );
}

export function GraphPanel({ view, corpus, error, loading, revealed, title, extra, badge, legend: custom, highlight, layout }: {
  view?: GraphView; corpus: string; error?: string; loading: boolean; revealed?: string; title: string; extra?: ReactNode;
  badge?: string; legend?: [string, string][]; highlight?: "misfiled" | "shared";
  layout?: Pick<CompanyScene, "model" | "frame">;
}) {
  const [dim, setDim] = useState<Dimension>("2");
  const [layoutReset, setLayoutReset] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const scene = useRef<SceneControls>(null);
  const built = useMemo(() => layout ?? (view ? companyScene(view, corpus, { revealed, highlight }) : undefined),
    [layout, view, corpus, revealed, highlight]);
  const hasPublic = !!view?.graph.nodes.some((node) => node.role === "public");
  const legend: [string, string][] = custom ?? [
    [palette.masked_person, "Mã đã masking ANO_"], [palette.sensitive, "Fact nhạy cảm"],
    [palette.added, "Fact thường bị chuyển sang ANO_"], [palette.anchor, "Láng giềng qua cạnh bị chuyển"],
    [palette.person, "Nhân viên mang tên"], ...(hasPublic ? [[palette.attribute, "Hồ sơ KG công khai"] as [string, string]] : []),
    ...(revealed ? [[companyColors.revealed, "Danh tính đối chiếu"] as [string, string]] : []),
  ];
  useEffect(() => {
    if (!expanded) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setExpanded(false); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [expanded]);
  return (
    <section className={expanded ? "panel panel-expanded" : "panel"} aria-label={title}>
      <div className="toolbar">
        <div><GitFork size={17} /><h2>{title}</h2><span className="corpus">{badge ?? `Corpus ${corpus}`}</span>{extra}</div>
        <div className="graph-tools">
          <div className="switch" role="group" aria-label="Thu phóng">
            <button aria-label="Thu nhỏ đồ thị" title="Thu nhỏ" disabled={!built} onClick={() => scene.current?.zoom(1 / 1.25)}><ZoomOut size={16} /></button>
            <button aria-label="Phóng to đồ thị" title="Phóng to" disabled={!built} onClick={() => scene.current?.zoom(1.25)}><ZoomIn size={16} /></button>
          </div>
          <button className="graph-tool" disabled={!built} onClick={() => setLayoutReset((value) => value + 1)}>
            <RotateCcw size={13} /> Căn lại đồ thị
          </button>
          <button className="graph-tool" type="button" onClick={() => setExpanded((value) => !value)}>
            {expanded ? <Minimize size={13} /> : <Maximize size={13} />}{expanded ? "Thu gọn khung" : "Mở rộng khung"}
          </button>
          <div className="switch" role="group" aria-label="Chế độ hiển thị">
            {(["2", "3"] as const).map((mode) => (
              <button key={mode} aria-pressed={dim === mode} onClick={() => setDim(mode)}>{mode}D</button>
            ))}
          </div>
        </div>
      </div>
      <div className="graph-scroll">
        <div className="viewport">
          {built
            ? <Scene ref={scene} key={`${built.frame.target}|${corpus}|${view?.exposure ?? ""}|${revealed ?? ""}`}
                model={built.model} view={built.frame} dim={dim} scores={new Map()} layoutReset={layoutReset} />
            : <span role="status" className="loading">{error || (loading ? "Đang tải đồ thị…" : "Chưa có đồ thị.")}</span>}
        </div>
      </div>
      <div className="canvas-footer">
        <div className="legend">{legend.map(([color, text]) => <span key={text}><i style={{ background: color }} />{text}</span>)}</div>
        <span className="mouse-hint"><MousePointer2 size={13} />
          {built ? `${built.frame.ids.size} node · ${built.frame.edges.length} cạnh đang hiện` : ""}
          {view?.graph_counts.truncated ? " · vùng lân cận đã giới hạn" : ""}
        </span>
      </div>
    </section>
  );
}

function RelationTable({ project }: { project: Project }) {
  const entries = Object.entries(project.relations);
  const groups = [
    { key: "regular", title: "Quan hệ thường · gắn với node tên (c_v)" },
    { key: "sensitive", title: "Quan hệ nhạy cảm · gắn với mã ANO_ (m_v)" },
  ];
  return (
    <div className="content relation-columns">
      {groups.map((group) => {
        const rows = entries.filter(([, value]) => value.classification === group.key);
        return (
          <div key={group.key} className={`relation-group ${group.key}`}>
            <h3>{group.title} <small>{rows.length} quan hệ</small></h3>
            <ul>{rows.map(([key, value]) => <li key={key} title={key}>{relationLabel(key, value.label)}<code>{key}</code></li>)}</ul>
          </div>
        );
      })}
    </div>
  );
}

function ConfigureStep({ project, role, run, busy }: {
  project: Project; role: Role; busy: Busy;
  run: (key: string, path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const config = project.state.configuration;
  const [dataset, setDataset] = useState(config?.dataset ?? (project.datasets["4242"] ? "4242" : Object.keys(project.datasets)[0]));
  const [purpose, setPurpose] = useState(config?.purpose ?? defaultPurpose);
  const [recipient, setRecipient] = useState(config?.recipient ?? defaultRecipient);
  const selected = project.datasets[dataset];
  const scope = { regular: [] as string[], sensitive: [] as string[] };
  for (const [key, relation] of Object.entries(project.relations)) scope[relation.classification].push(key);
  const corpus = selected && draftFor(selected.corpora);
  const draft = corpus ? selected.corpora[corpus] : undefined;
  const changed = !config || config.dataset !== dataset || config.purpose !== purpose.trim() || config.recipient !== recipient.trim();
  return (
    <div className="workspace">
      {selected ? <CompanyDatasetOverview seed={selected.seed} subjects={selected.employees} nodes={draft?.nodes}
        triples={draft?.edges} scope={scope} purpose={purpose} recipient={recipient} />
        : <section className="panel"><p className="content" role="status">Chưa có bộ dữ liệu để kiểm toán.</p></section>}
      <aside>
        <form className="aside-body" onSubmit={(event) => {
          event.preventDefault();
          void run("configure", "configure", { dataset, purpose: purpose.trim(), recipient: recipient.trim() });
        }}>
          <h2>Khai báo kiểm toán</h2>
          <label className="field">Bộ dữ liệu
            <select value={dataset} onChange={(event) => setDataset(event.target.value)}>
              {Object.entries(project.datasets).map(([key, item]) => (
                <option key={key} value={key}>Seed {item.seed} · {count(item.employees)} nhân viên{item.variant !== "standard" ? " · " + item.variant : ""}</option>
              ))}
            </select>
          </label>
          <label className="field">Mục đích sử dụng
            <textarea value={purpose} maxLength={250} rows={3} onChange={(event) => setPurpose(event.target.value)} />
          </label>
          <label className="field">Bên dùng dữ liệu
            <input value={recipient} maxLength={160} onChange={(event) => setRecipient(event.target.value)} />
          </label>
          {config && changed && <p className="warning">Lưu lại cấu hình sẽ bắt đầu lại phiên kiểm toán từ đầu.</p>}
          <button className="primary next" type="submit" disabled={role !== "steward" || !!busy || !purpose.trim() || !recipient.trim() || !changed}>
            {config && !changed ? "Đã lưu cấu hình" : "Lưu cấu hình"} <Check size={16} />
          </button>
          {role !== "steward" && <p className="muted">Chỉ Steward được khai báo dữ liệu và mục đích.</p>}
        </form>
      </aside>
    </div>
  );
}

function ReleaseStep({ project, role, run, busy, goNext }: {
  project: Project; role: Role; busy: Busy; goNext: () => void;
  run: (key: string, path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const state = project.state;
  const dataset = project.datasets[state.configuration!.dataset];
  // The pipeline's draft. In the simulation it is corpus 15; the company does not know its error rate.
  const corpus = state.graph?.corpus ?? draftFor(dataset.corpora)!;
  const [exposure, setExposure] = useState(state.graph?.exposure ?? "none");
  const [focus, setFocus] = useState<string>();
  const query = new URLSearchParams({ corpus, exposure });
  if (focus) query.set("target", focus);
  const graph = useRemote<GraphView>(state.policy ? "graph?" + query : undefined, role, state.configuration?.dataset);
  useEffect(() => {
    if (graph.data && !focus) setFocus(graph.data.focus);
  }, [graph.data, focus]);
  const built = state.graph?.corpus === corpus && state.graph?.exposure === exposure;
  return (
    <div className="workspace">
      {state.policy
        ? <GraphPanel view={graph.data} corpus={corpus} error={graph.error} loading={graph.loading}
            title="Bản nháp từ pipeline gán nhãn"
            extra={graph.data && <code className="focus-code">{graph.data.focus}</code>} />
        : <section className="panel">
            <div className="toolbar"><div><ShieldCheck size={17} /><h2>Bảng phân loại quan hệ</h2></div></div>
            <RelationTable project={project} />
          </section>}
      <aside>
        <div className="aside-body">
          <h2>{state.policy ? "Bản nháp cần kiểm toán" : "Duyệt bảng quan hệ"}</h2>
          {!state.policy ? <>
            <p>Mỗi quan hệ được gán nhãn thường hoặc nhạy cảm. Fact nhạy cảm chuyển sang mã ANO_, fact thường giữ trên node tên.</p>
            <button className="primary next" disabled={role !== "steward" || !!busy} onClick={() => void run("policy", "policy", {})}>
              Duyệt bảng quan hệ <Check size={16} />
            </button>
            {role !== "steward" && <p className="muted">Chỉ Steward được duyệt bảng quan hệ.</p>}
          </> : <>
            <p>
              Pipeline gán nhãn tự động đã tách fact của mỗi nhân viên: fact thường giữ trên node tên, fact nhạy cảm chuyển
              sang mã ANO_. Doanh nghiệp không biết trước pipeline gán nhầm bao nhiêu; bước 3 ước lượng con số đó.
            </p>
            <dl>
              <div><dt>Bản nháp</dt><dd>Corpus {corpus} trong mô phỏng</dd></div>
            </dl>
            <label className="field">Dữ liệu kẻ tấn công có
              <select value={exposure} onChange={(event) => setExposure(event.target.value)}>
                {Object.entries(exposureLabels).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
              </select>
            </label>
            {exposure !== "none" && <p className="warning">Cận trên: giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người. Không trộn với bảng chính.</p>}
            {graph.data && <dl>
              <div><dt>Fact thường nằm trên ANO_ (toàn bản)</dt><dd className={graph.data.schema_flags ? "alert" : ""}>{count(graph.data.schema_flags)}</dd></div>
              <div><dt>Fact bị chuyển của {graph.data.focus}</dt><dd className={graph.data.focus_flags ? "alert" : ""}>{count(graph.data.focus_flags)}</dd></div>
            </dl>}
            <p className="muted">Mã đang xem là mã có nhiều fact thường nằm trên ANO_ nhất, xác định bằng phép kiểm schema trên bản phát hành.</p>
            {state.graph && !built && <p className="warning">Dựng lại sẽ xóa kết quả kiểm toán và đề xuất của bản trước.</p>}
            {built
              ? <button className="primary next" onClick={goNext}>Kiểm toán bản này <ArrowRight size={16} /></button>
              : <button className="primary next" disabled={!!busy} onClick={() => void run("build", "build", { corpus, exposure })}>
                  Chốt bản cần kiểm toán <Check size={16} />
                </button>}
          </>}
        </div>
      </aside>
    </div>
  );
}

function MethodTable({ cell, paper, corpus }: { cell: Cell; paper?: Project["paper"][string]; corpus: string }) {
  const best = strongestMethod(cell);
  const methods = Object.keys(methodLabels).filter((method) => cell.methods[method]);
  return (
    <table className="board metrics-table">
      <caption>Strict top-1 trên {count(cell.subjects)} mã ANO_ · {count(cell.candidates ?? cell.subjects)} ứng viên tên</caption>
      <thead><tr>
        <th>Phương pháp</th><th>Đúng</th><th>ρ</th><th>Wilson 95%</th><th>Có trả lời</th><th>Precision</th><th>Fact nhạy cảm lộ</th>
        <th title="Không so trực tiếp được: khác loại quan hệ, phân bố node và tập ứng viên">FB15k-237 · {corpus}</th>
      </tr></thead>
      <tbody>{methods.map((method) => {
        const row = cell.methods[method];
        return (
          <tr key={method} className={method === best && (cell.methods[best]?.rho ?? 0) > 0 ? "leader" : undefined}>
            <th>{methodLabels[method as Method] ?? method}</th>
            <td>{count(row.hits)}</td>
            <td>{percent(row.rho)}</td>
            <td>{row.wilson_95 ? `${percent(row.wilson_95[0])} – ${percent(row.wilson_95[1])}` : "—"}</td>
            <td>{row.coverage === undefined ? "—" : percent(row.coverage, 1)}</td>
            <td>{row.precision === undefined ? "—" : percent(row.precision)}</td>
            <td>{count(row.sensitive_facts_disclosed)}</td>
            <td className="paper-col">{paper?.methods[method] === undefined ? "—" : percent(paper.methods[method])}</td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}

export function Bars({ rows, format }: { rows: { label: string; value: number; tone?: string }[]; format: (value: number) => string }) {
  const top = Math.max(...rows.map((row) => row.value), 0) || 1;
  return (
    <div className="bars">
      {rows.map((row) => (
        <div key={row.label} className="bar-row">
          <span>{row.label}</span>
          <i><b style={{ width: `${Math.max(row.value / top * 100, row.value ? 2 : 0)}%`, background: row.tone }} /></i>
          <strong>{format(row.value)}</strong>
        </div>
      ))}
    </div>
  );
}

function AuditStep({ project, assessment, role, run, busy, goNext }: {
  project: Project; assessment: { data?: Assessment; error?: string; loading: boolean }; role: Role; busy: Busy;
  goNext: () => void; run: (key: string, path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const state = project.state;
  const data = assessment.data;
  const cell = data?.metrics;
  const best = cell && strongestMethod(cell);
  const disclosed = cell && mostDisclosed(cell);
  const moved = Object.entries(cell?.move?.moved_edges_by_relation ?? {}).sort((left, right) => right[1] - left[1]).slice(0, 8);
  const channels = Object.entries(cell?.new_violations_by_channel ?? {}).sort((left, right) => right[1] - left[1]);
  const silent = !!cell && structuralMethods.every((method) => !cell.methods[method]?.answered);
  const anyHit = !!cell && maxRho(cell) > 0;
  const bestRow = cell && best ? cell.methods[best] : undefined;
  const disclosedCount = cell && disclosed ? cell.methods[disclosed]?.sensitive_facts_disclosed ?? 0 : 0;
  const schema = data?.proposals.G;
  const sample = data?.proposals.H;
  const flags = detail<number>(schema, "flags");
  const sampled = detail<number>(sample, "sample_size");
  const wrong = detail<number>(sample, "moved_in_sample");
  const interval = sampled ? wilson(wrong ?? 0, sampled) : undefined;
  const trend = data?.trend.filter((point) => sensitivityCorpora.includes(point.corpus)) ?? [];
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Kết quả kiểm toán</h2>
          {data && <span className="corpus">Corpus {data.corpus} · {exposureLabels[data.exposure]}</span>}</div></div>
        {!cell ? <p className="content muted" role="status">{assessment.error || "Đang tải kết quả kiểm toán…"}</p> : (
          <div className="content">
            <div className="tiers">
              <div className="tier rule">
                <small>1 · Vi phạm luật</small>
                <strong>{count(cell.violations)} / {count(cell.subjects)}</strong>
                <span>{percent(cell.violation_rate)} số người có m_v và c_v chung láng giềng</span>
              </div>
              <div className="tier exploit">
                <small>2 · Khả năng khai thác</small>
                <strong>{percent(bestRow?.rho)}</strong>
                <span>{silent ? "6 phương pháp cấu trúc không đưa ra câu trả lời nào: phần nhạy cảm và phần mang tên rời nhau."
                  : !anyHit ? "Không phương pháp cấu trúc nào chọn đúng tên ở hạng 1."
                  : <>{methodLabels[best as Method]} chọn đúng {count(bestRow?.hits)} mã ở hạng 1, Wilson 95% {bestRow?.wilson_95 ? `${percent(bestRow.wilson_95[0])} – ${percent(bestRow.wilson_95[1])}` : "—"}</>}</span>
              </div>
              <div className="tier disclosed">
                <small>3 · Fact nhạy cảm lộ</small>
                <strong>{count(disclosedCount)}</strong>
                <span>{disclosedCount
                  ? <>qua các liên kết đúng của {methodLabels[disclosed as Method] ?? disclosed}, chấm offline bằng bảng nối</>
                  : "Không fact nhạy cảm nào lộ qua 6 phương pháp cấu trúc."}</span>
              </div>
            </div>
            <p className="explain">
              Vi phạm luật cho biết có đường nối, chưa có nghĩa là đã tái định danh. Qua luật cũng không chứng minh an toàn.
              Score và margin không phải xác suất.
            </p>
            {data.exposure !== "none" && <p className="warning">{data.context}</p>}
            {(schema || sample) && <div className="estimate">
              <h3>Ước lượng lỗi gán nhãn của bản nháp</h3>
              <div className="controls-grid">
                {schema && <div className="control-card"><b>G · Kiểm tra schema</b>
                  <p>Gắn cờ {count(flags)} fact thường đang nằm trên ANO_
                    {cell.utility?.ordinary_facts ? <>, tức {percent((flags ?? 0) / cell.utility.ordinary_facts, 1)} trong {count(cell.utility.ordinary_facts)} fact thường</> : null}.</p>
                  <small>Không cần bảng nối. Bắt được vì cạnh gán nhầm vẫn giữ tên quan hệ thường; pipeline thật có thể không lộ dấu như vậy.</small></div>}
                {sample && <div className="control-card"><b>H · Rà mẫu có người duyệt</b>
                  <p>Rà {count(sampled)} fact trên ANO_ theo từng loại quan hệ: {count(wrong)} bị gán nhầm, tỉ lệ {percent(detail<number>(sample, "sample_error_rate"), 1)}
                    {interval ? <>, Wilson 95% {percent(interval[0], 1)} – {percent(interval[1], 1)}</> : null}.</p>
                  <small>Khoảng còn rộng vì mẫu nhỏ. Mô phỏng đặt lỗi ở corpus {data.corpus}; doanh nghiệp thật không biết con số này.</small></div>}
              </div>
            </div>}
            <MethodTable cell={cell} paper={project.paper[data.corpus]} corpus={data.corpus} />
            <div className="split">
              <div>
                <h3>Phân tích độ nhạy · nếu pipeline gán nhầm nhiều hay ít hơn</h3>
                <Bars rows={trend.map((point) => ({ label: sensitivityLabel(point.corpus), value: point.violations, tone: "#c2564f" }))}
                  format={(value) => `${count(value)} vi phạm`} />
                <Bars rows={trend.map((point) => ({ label: sensitivityLabel(point.corpus), value: maxRho({ ...cell, methods: point.methods }), tone: "#6b5ca5" }))}
                  format={(value) => `ρ cao nhất ${percent(value)}`} />
                <p className="muted">Mỗi dòng là cùng dữ liệu nguồn với một mức lỗi gán nhãn đặt trước, chấm offline như bản nháp.</p>
              </div>
              <div>
                <h3>Fact thường bị chuyển sang ANO_ · {count(cell.move?.moved_edges)} cạnh</h3>
                {moved.length ? <Bars rows={moved.map(([relation, value]) => ({ label: relationLabel(relation), value, tone: "#d9873b" }))}
                  format={count} /> : <p className="muted">Không có cạnh nào bị chuyển.</p>}
              </div>
            </div>
            {channels.length > 0 && <div>
              <h3>Vi phạm mới theo kênh công khai (cận trên)</h3>
              <Bars rows={channels.map(([channel, value]) => ({ label: channelLabels[channel] ?? channel, value, tone: "#4b8aa1" }))} format={count} />
            </div>}
            <div className="split">
              <div>
                <h3>Utility cho bên dùng</h3>
                <dl className="facts">
                  <div><dt>Fact thường giữ nguyên trên node tên</dt><dd>{percent(cell.utility?.retained_ordinary_fraction)}</dd></div>
                  <div><dt>Sai số trung vị của truy vấn nghiệp vụ</dt><dd>{percent(cell.utility?.median_relative_error)}</dd></div>
                  <div><dt>Truy vấn không trả lời được</dt><dd>{count(cell.utility?.unanswerable_query_count)} / {count(cell.utility?.query_count)}</dd></div>
                </dl>
                <ul className="query-list">{(cell.utility?.queries ?? []).filter((query) => query.status === "unanswerable").map((query) => (
                  <li key={query.query}>{queryLabels[query.query] ?? query.query} · cần nối nhạy cảm với thường, mô hình hai khóa không cho phép</li>
                ))}</ul>
              </div>
              <div>
                <h3>Cổng phát hành</h3>
                <GateList gate={cell.gate} thresholds={project.gate_thresholds} retained={cell.utility?.retained_ordinary_fraction} />
              </div>
            </div>
          </div>
        )}
      </section>
      <aside>
        <div className="aside-body">
          <h2>Ghi kết quả</h2>
          <p>Evaluator đã chấm luật và 9 phương pháp offline trên bản này, vì phép chấm cần bảng nối ANO_ ↔ tên. Màn hình chỉ nhận số tổng hợp.</p>
          {state.audit
            ? <p className="ok-note"><Check size={14} /> Đã ghi kết quả kiểm toán cho corpus {state.graph?.corpus}.</p>
            : <button className="primary next" disabled={!!busy || !cell} onClick={() => void run("audit", "audit", {})}>
                Ghi kết quả kiểm toán <Check size={16} />
              </button>}
          <button className="secondary" onClick={goNext}>Điều tra một mã <ArrowRight size={14} /></button>
          {cell && <dl>
            <div><dt>Phương pháp cấu trúc mạnh nhất</dt><dd>{anyHit ? methodLabels[best as Method] : "—"}</dd></div>
            <div><dt>Cổng phát hành</dt><dd className={cell.gate?.passed ? "" : "alert"}>{cell.gate?.passed ? "Đạt" : "Chưa đạt"}</dd></div>
          </dl>}
          <p className="muted">Vai trò hiện tại: {roleLabels[role]}.</p>
        </div>
      </aside>
    </div>
  );
}

function InvestigateStep({ project, role }: { project: Project; role: Role }) {
  const state = project.state;
  const [target, setTarget] = useState<string>();
  const [reveal, setReveal] = useState<Reveal>();
  const [revealError, setRevealError] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const graph = useRemote<GraphView>("graph" + (target ? "?" + new URLSearchParams({ target }) : ""), role,
    `${state.graph?.corpus}|${state.graph?.exposure}|${state.graph?.sha256}`);
  const view = graph.data;
  const focus = view?.focus;
  const revealed = reveal && reveal.target === focus ? reveal.identified : undefined;
  const built = useMemo(() => view ? companyScene(view, state.graph!.corpus, { revealed }) : undefined, [view, state.graph, revealed]);
  const options = view ? [...new Set([...view.targets.slice(0, 40), view.focus])] : [];

  async function readFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0];
    event.target.value = "";
    if (!chosen || !focus || !state.graph || !state.configuration) return;
    try {
      const text = await chosen.text();
      setReveal(readRevealFile(text, {
        seed: state.configuration.seed, variant: state.configuration.variant, corpus: state.graph.corpus,
        sha256: state.graph.sha256, target: focus,
      }));
      setRevealError("");
    } catch (error) {
      setReveal(undefined);
      setRevealError((error as Error).message);
    }
  }

  return (
    <div className="workspace">
      <GraphPanel view={view} corpus={state.graph!.corpus} error={graph.error} loading={graph.loading} revealed={revealed}
        title="Vùng lân cận của mã đã masking" extra={focus && <code className="focus-code">{focus}</code>} />
      <aside>
        <div className="aside-body">
          <h2>Mã đang điều tra</h2>
          <label className="field">Mã ANO_ · sắp theo số fact thường nằm trên mã
            <select value={focus ?? ""} disabled={!view} onChange={(event) => { setTarget(event.target.value); setRevealError(""); }}>
              {options.map((id) => <option key={id} value={id}>{id}</option>)}
            </select>
          </label>
          {view && <dl>
            <div><dt>Fact thường bị chuyển sang mã này</dt><dd className={view.focus_flags ? "alert" : ""}>{count(view.focus_flags)}</dd></div>
            <div><dt>Fact nhạy cảm của mã</dt><dd>{count(built?.sensitive.length)}</dd></div>
            <div><dt>Nhân viên mang tên kề láng giềng (đang hiện)</dt><dd>{count(built?.candidates.length)}</dd></div>
          </dl>}
          {built && built.bridges.some((bridge) => bridge.viaMisfiled) && <div>
            <h3>Cầu nối qua cạnh bị chuyển</h3>
            <ul className="bridges">{built.bridges.filter((bridge) => bridge.viaMisfiled).map((bridge) => (
              <li key={bridge.id}>
                <b>{bridge.label}</b><span>{bridge.relations.join(", ")}</span>
                <small>{bridge.person ? "Nhân viên mang tên" : `${count(bridge.named)} người mang tên kề trong vùng hiển thị`}</small>
              </li>
            ))}</ul>
          </div>}
          {view && !view.focus_flags && <p className="ok-note"><Check size={14} /> Mã này không có fact thường nào trên ANO_.</p>}
          <p className="muted">
            Đồ thị chỉ cho thấy đường nối. Một đường đi không chứng minh hai node là một người; xếp hạng ứng viên do evaluator chấm offline.
          </p>
          <div className="reveal">
            <h3>Đối chiếu danh tính từ tệp offline</h3>
            <p className="muted">Tạo tệp trong vùng tin cậy bằng <code>risk_engine twokey reveal-file</code>. Trình duyệt chỉ đọc trong bộ nhớ.</p>
            <input ref={file} type="file" accept="application/json,.json" hidden onChange={(event) => void readFile(event)} aria-label="Chọn tệp đối chiếu" />
            {revealed
              ? <div className="graph-answer inline">
                  <div><b>Danh tính</b> <code>{revealed}</code>
                    {!built?.candidates.includes(revealed) && <p>Node tên đúng không nằm trong vùng đang hiện.</p>}</div>
                  <button className="graph-tool" onClick={() => setReveal(undefined)}><EyeOff size={13} /> Ẩn</button>
                </div>
              : <button className="graph-tool" disabled={!focus} onClick={() => file.current?.click()}><Upload size={13} /> Chọn tệp đối chiếu</button>}
            {revealError && <p className="run-error" role="alert">{revealError}</p>}
          </div>
        </div>
      </aside>
    </div>
  );
}

function detail<T>(proposal: Proposal | undefined, key: string) {
  return proposal?.detail[key] as T | undefined;
}

function MitigationStep({ project, assessment, role, run, busy, goNext }: {
  project: Project; assessment: { data?: Assessment; error?: string; loading: boolean }; role: Role; busy: Busy;
  goNext: () => void; run: (key: string, path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const state = project.state;
  const data = assessment.data;
  const before = data?.metrics;
  const proposals = data?.proposals ?? {};
  const available = graphSolutions.filter((code) => proposals[code]);
  const greedy = data?.ranking.greedy;
  const g = proposals.G, h = proposals.H, j = proposals.J, k = proposals.K;
  const recommendations = detail<{ advice: string; channel: string; new_violations_contributed: number }[]>(j, "recommendations") ?? [];
  const sampleSizes = detail<Record<string, number>>(h, "sample_sizes_for_detection") ?? {};
  const tables = detail<Record<string, { cells_available_after_suppression: number; positive_source_cells: number }>>(k, "query_utility") ?? {};
  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Giải pháp đã chấm trên corpus {data?.corpus ?? state.graph?.corpus}</h2>
          {data && <span className="corpus">{exposureLabels[data.exposure]}</span>}</div></div>
        {!before ? <p className="content muted" role="status">{assessment.error || "Đang tải giải pháp…"}</p> : !available.length ? (
          <div className="content">
            <p className="warning">Corpus {data.corpus} chưa có đánh giá giải pháp. Phase M3 chấm giải pháp cho corpus 15 và fix3; hãy quay lại bước 2 và chọn một trong hai.</p>
          </div>
        ) : (
          <div className="content">
            <div className="table-scroll">
              <table className="board solutions-table">
                <thead><tr>
                  <th>Giải pháp</th><th>Vi phạm luật</th><th>ρ cao nhất</th><th>Fact nhạy cảm lộ</th>
                  <th>Fact thường giữ nguyên</th><th>Sai số trung vị</th><th>Đánh giá</th><th />
                </tr></thead>
                <tbody>
                  <tr className="baseline">
                    <th><span className="code">–</span><div><b>Bản hiện tại</b><small>Corpus {data.corpus}, chưa sửa</small></div></th>
                    <td>{count(before.violations)}</td>
                    <td>{percent(maxRho(before))}</td>
                    <td>{count(before.methods[mostDisclosed(before)]?.sensitive_facts_disclosed)}</td>
                    <td>{percent(before.utility?.retained_ordinary_fraction)}</td>
                    <td>{percent(before.utility?.median_relative_error)}</td>
                    <td><span className="gate-no">Chưa đạt cổng</span></td>
                    <td />
                  </tr>
                  {available.map((code) => {
                    const proposal = proposals[code];
                    const after = proposal.after[data.exposure] ?? proposal.after.none;
                    const worse = after.violations > before.violations || maxRho(after) > maxRho(before) + 1e-12;
                    const current = state.proposal?.solution === code;
                    return (
                      <tr key={code} className={worse ? "worse" : after.violations === 0 ? "clean" : undefined} data-current={current || undefined}>
                        <th><span className="code">{code}</span><div><b>{solutionLabels[code]}</b><small>{solutionNotes[code]}</small></div></th>
                        <td><Delta before={before.violations} after={after.violations} /></td>
                        <td><Delta before={maxRho(before)} after={maxRho(after)} format={percent} /></td>
                        <td><Delta before={before.methods[mostDisclosed(before)]?.sensitive_facts_disclosed}
                          after={after.methods[mostDisclosed(after)]?.sensitive_facts_disclosed} /></td>
                        <td><Delta before={before.utility?.retained_ordinary_fraction} after={after.utility?.retained_ordinary_fraction}
                          lowerIsBetter={false} format={percent} /></td>
                        <td><Delta before={before.utility?.median_relative_error} after={after.utility?.median_relative_error} format={percent} /></td>
                        <td>
                          {worse ? <em className="badge danger"><TriangleAlert size={12} /> Tăng rủi ro</em>
                            : after.violations === 0 ? <em className="badge good"><Check size={12} /> Về 0 vi phạm</em> : null}
                          <small className={technicalGate(after.gate) ? "gate-ok" : "gate-no"}>
                            {technicalGate(after.gate) ? "Đạt tiêu chí kỹ thuật" : "Chưa đạt cổng"}
                          </small>
                        </td>
                        <td>{current
                          ? <span className="current">{state.approval ? "Đã duyệt" : "Chờ duyệt"}</span>
                          : <button className="graph-tool" disabled={!!busy || !state.audit} onClick={() => void run("propose-" + code, "propose", { solution: code })}>
                              Đề xuất {code}
                            </button>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="muted">
              ρ cao nhất và fact lộ lấy theo 6 phương pháp cấu trúc. Màu đỏ: tệ hơn bản hiện tại; màu xanh: tốt hơn.
              Cổng còn cần Steward duyệt nên chưa giải pháp nào đạt cổng trước khi duyệt.
            </p>
            <h3>Lớp phát hiện và quản trị</h3>
            <div className="controls-grid">
              {g && <div className="control-card"><b>G · {solutionLabels.G}</b>
                <p>Bắt {count(detail<number>(g, "flags"))} fact thường nằm trên ANO_, precision {percent(detail<number>(g, "precision"), 0)}, recall {percent(detail<number>(g, "recall"), 0)}.</p>
                <small>Bắt đủ trong mô phỏng vì cạnh bị chuyển vẫn giữ tên quan hệ.</small></div>}
              {h && <div className="control-card"><b>H · {solutionLabels.H}</b>
                <p>Rà {count(detail<number>(h, "sample_size"))} fact: {count(detail<number>(h, "moved_in_sample"))} gán nhầm ({percent(detail<number>(h, "sample_error_rate"), 1)}).</p>
                <small>Cỡ mẫu để phát hiện lỗi với xác suất 95%: {Object.entries(sampleSizes).map(([rate, size]) => `${percent(Number(rate), 0)} → ${size}`).join(" · ")}</small></div>}
              {recommendations.length > 0 && <div className="control-card"><b>J · {solutionLabels.J}</b>
                <ul>{recommendations.slice(0, 3).map((item) => <li key={item.channel}>{item.advice} <small>({channelLabels[item.channel] ?? item.channel}: {count(item.new_violations_contributed)} vi phạm mới ở cận trên)</small></li>)}</ul></div>}
              {Object.keys(tables).length > 0 && <div className="control-card"><b>K · {solutionLabels.K}</b>
                <ul>{Object.entries(tables).map(([query, row]) => <li key={query}>{queryLabels[query] ?? query}: còn {count(row.cells_available_after_suppression)}/{count(row.positive_source_cells)} ô sau khi che ô dưới 5</li>)}</ul>
                <small>Bảng tổng hợp đi kèm, nằm ngoài điểm tái định danh đo trên đồ thị.</small></div>}
            </div>
          </div>
        )}
      </section>
      <aside>
        <div className="aside-body">
          <h2>Đề xuất và phê duyệt</h2>
          {greedy?.selected?.length ? <p>
            Chuỗi tham lam chọn <b>{greedy.selected.map((item) => item.solution).join(" → ")}</b>
            {greedy.stop === "technical_gate_met" ? ", dừng khi đạt các tiêu chí kỹ thuật của cổng." : "."}
          </p> : null}
          {state.proposal ? <dl>
            <div><dt>Đề xuất</dt><dd>{state.proposal.solution} · {solutionLabels[state.proposal.solution] ?? state.proposal.label}</dd></div>
            <div><dt>Trạng thái</dt><dd className={state.approval ? "" : "alert"}>{state.approval ? "Steward đã duyệt" : "Chờ Steward duyệt"}</dd></div>
          </dl> : <p className="muted">Chọn một giải pháp ở bảng bên trái để đề xuất.</p>}
          {state.proposal && !state.approval && <button className="primary next" disabled={role !== "steward" || !!busy}
            onClick={() => void run("approve", "approve-mitigation", {})}>Duyệt giải pháp {state.proposal.solution} <Check size={16} /></button>}
          {state.proposal && !state.approval && role !== "steward" && <p className="muted">Chỉ Steward được duyệt. Đổi vai trò ở góc trên.</p>}
          {state.approval && <button className="primary next" onClick={goNext}>Kiểm toán lại <ArrowRight size={16} /></button>}
          <p className="muted">Mọi thay đổi chỉ là đề xuất cho đến khi Steward duyệt. Số trên thẻ là kết quả chấm offline của bản đề xuất.</p>
        </div>
      </aside>
    </div>
  );
}

/** After fix A the release should match the correctly labelled corpus 00. Shown only then, as a check. */
function CleanComparison({ role, assessment, after }: {
  role: Role; assessment: { data?: Assessment }; after: Cell;
}) {
  const [show, setShow] = useState(false);
  const clean = assessment.data?.trend.find((point) => point.corpus === "00");
  // The same masked key the draft opens on, so the two pictures can be compared.
  const draft = useRemote<GraphView>(show ? "graph" : undefined, role, "draft");
  const focus = draft.data?.focus;
  const graph = useRemote<GraphView>(show && focus ? "graph?" + new URLSearchParams({ corpus: "00", exposure: "none", target: focus }) : undefined,
    role, "00");
  if (!clean) return null;
  const cleanRho = maxRho({ ...after, methods: clean.methods });
  return (
    <div className="clean-check">
      <h3>Đối chiếu với bản gán nhãn đúng (00)</h3>
      <table className="board compare-table">
        <thead><tr><th>Chỉ số</th><th>Sau giải pháp A</th><th>Bản gán nhãn đúng</th></tr></thead>
        <tbody>
          <tr><th>Vi phạm luật</th><td>{count(after.violations)}</td><td>{count(clean.violations)}</td></tr>
          <tr><th>ρ cao nhất (6 phương pháp cấu trúc)</th><td>{percent(maxRho(after))}</td><td>{percent(cleanRho)}</td></tr>
        </tbody>
      </table>
      <p className="explain">
        Sửa nhãn trả từng fact thường về node tên theo dữ liệu nguồn, nên bản sau A phải khớp bản gán nhãn đúng.
        Bảng này là phép đối chiếu, không phải giả định. Bản 00 chỉ dùng ở đây, sau khi đã sửa.
      </p>
      <button className="secondary" onClick={() => setShow((value) => !value)}>
        {show ? <EyeOff size={14} /> : <Eye size={14} />} {show ? "Ẩn đồ thị bản 00" : "Xem đồ thị bản gán nhãn đúng"}
      </button>
      {show && <GraphPanel view={graph.data} corpus="00" error={draft.error || graph.error} loading={draft.loading || graph.loading}
        title="Bản gán nhãn đúng" extra={focus && <code className="focus-code">{focus}</code>} />}
    </div>
  );
}

function PublishStep({ project, assessment, role, run, busy }: {
  project: Project; assessment: { data?: Assessment; error?: string; loading: boolean }; role: Role; busy: Busy;
  run: (key: string, path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const state = project.state;
  const job = state.reaudit;
  const log = useRemote<{ events: AuditEvent[] }>("audit-log", role, state.revision);
  const [partner, setPartner] = useState<{ version: string; nodes: number; triples: number; masked: number; ordinary: number; projectMembers: number }>();
  const [partnerError, setPartnerError] = useState("");
  const before = state.audit?.metrics;
  const after = job?.status === "ready" ? job.metrics : undefined;
  const rows: { label: string; before?: number | null; after?: number | null; format?: (value: number | null | undefined) => string; higher?: boolean }[] =
    before && after ? [
      { label: "Vi phạm luật", before: before.violations, after: after.violations },
      { label: "Cờ schema", before: before.gate?.schema_flags, after: after.gate?.schema_flags },
      { label: "ρ cao nhất (6 phương pháp cấu trúc)", before: maxRho(before), after: maxRho(after), format: percent },
      { label: "Fact nhạy cảm lộ (cao nhất, 6 phương pháp cấu trúc)", before: before.methods[mostDisclosed(before)]?.sensitive_facts_disclosed, after: after.methods[mostDisclosed(after)]?.sensitive_facts_disclosed },
      { label: "Fact thường giữ nguyên", before: before.utility?.retained_ordinary_fraction, after: after.utility?.retained_ordinary_fraction, format: percent, higher: true },
      { label: "Sai số trung vị", before: before.utility?.median_relative_error, after: after.utility?.median_relative_error, format: percent },
      { label: "Truy vấn không trả lời được", before: before.utility?.unanswerable_query_count, after: after.utility?.unanswerable_query_count },
    ] : [];

  async function viewAsPartner() {
    try {
      const release = await call<{ version: string; graph: { nodes: { id: string; key_role: string }[]; triples: string[][] } }>("release", "partner");
      const named = new Set(release.graph.nodes.filter(node => node.key_role === "identified").map(node => node.id));
      setPartner({
        projectMembers: new Set(release.graph.triples.filter(([head, relation, tail]) =>
          named.has(head) && relation === "works_on_project" && tail === "PROJ_01").map(([head]) => head)).size,
        version: release.version, nodes: release.graph.nodes.length, triples: release.graph.triples.length,
        masked: release.graph.nodes.filter((node) => node.key_role === "masked").length,
        ordinary: ordinaryOnMasked(release.graph, project.relations),
      });
      setPartnerError("");
    } catch (error) {
      setPartnerError((error as Error).message);
    }
  }

  return (
    <div className="workspace">
      <section className="panel">
        <div className="toolbar"><div><ShieldCheck size={17} /><h2>Trước và sau giải pháp {state.proposal?.solution}</h2>
          {state.graph && <span className="corpus">Corpus {state.graph.corpus} · {exposureLabels[state.graph.exposure]}</span>}</div></div>
        <div className="content">
          {!state.approval ? <p className="warning">Cần Steward duyệt giải pháp ở bước 5 trước khi kiểm toán lại.</p>
            : !job ? <p className="muted">Bấm <b>Kiểm toán lại</b> để evaluator chấm lại bản đã sửa.</p>
            : job.status === "queued" ? <p className="muted" role="status"><RefreshCw size={14} className="spin" /> Đang chờ evaluator. Trên máy demo cần chạy <code>python -m risk_engine twokey worker --watch</code>.</p>
            : job.status === "retry" ? <p className="run-error" role="alert">Evaluator chưa kiểm toán lại được. Kiểm tra cửa sổ worker rồi bấm Kiểm toán lại lần nữa.</p>
            : null}
          {after && <>
            <table className="board compare-table">
              <thead><tr><th>Chỉ số</th><th>Trước</th><th>Sau</th></tr></thead>
              <tbody>{rows.map((row) => (
                <tr key={row.label}><th>{row.label}</th><td>{(row.format ?? count)(row.before)}</td>
                  <td><Delta before={row.before} after={row.after} format={row.format} lowerIsBetter={!row.higher} /></td></tr>
              ))}</tbody>
            </table>
            <div className="split">
              <div><h3>Cổng phát hành sau kiểm toán lại</h3><GateList gate={after.gate} thresholds={project.gate_thresholds} retained={after.utility?.retained_ordinary_fraction} /></div>
              <div><h3>Ý nghĩa</h3>
                <p className="explain">
                  {after.gate?.passed
                    ? "Bản đã sửa đạt mọi tiêu chí đã chốt trước khi chấm và có phê duyệt. Steward có thể phát hành cho bên dùng."
                    : "Bản đã sửa chưa đạt cổng. Quay lại bước 5 để chọn giải pháp khác."}
                </p>
              </div>
            </div>
            {state.proposal?.solution === "A" && <CleanComparison role={role} assessment={assessment} after={after} />}
          </>}
          <h3>Nhật ký thao tác</h3>
          {log.data ? <ol className="audit-log">{log.data.events.slice().reverse().map((event) => (
            <li key={event.revision}><span>#{event.revision}</span><b>{actionLabels[event.action] ?? event.action}</b>
              <small>{roleLabels[event.actor] ?? event.actor} · {new Date(event.occurred_at).toLocaleString("vi-VN")}</small></li>
          ))}</ol> : <p className="muted">{log.error || "Đang tải nhật ký…"}</p>}
        </div>
      </section>
      <aside>
        <div className="aside-body">
          <h2>Kiểm toán lại và phát hành</h2>
          {state.proposal && <dl>
            <div><dt>Giải pháp</dt><dd>{state.proposal.solution} · {solutionLabels[state.proposal.solution] ?? state.proposal.label}</dd></div>
            <div><dt>Phê duyệt</dt><dd className={state.approval ? "" : "alert"}>{state.approval ? "Steward đã duyệt" : "Chưa duyệt"}</dd></div>
            <div><dt>Kiểm toán lại</dt><dd>{job ? job.status === "ready" ? "Xong" : job.status === "queued" ? "Đang chờ" : "Lỗi" : "Chưa chạy"}</dd></div>
            <div><dt>Phát hành</dt><dd>{state.publication ? "Đã phát hành" : "Chưa"}</dd></div>
          </dl>}
          {(!job || job.status === "retry") && <button className="primary next" disabled={!state.approval || !!busy}
            onClick={() => void run("reaudit", "reaudit", {})}>Kiểm toán lại <RefreshCw size={15} /></button>}
          {job?.status === "ready" && <>
            <a className="secondary" href="/api/two-key/report/html" target="_blank" rel="noreferrer"><FileText size={14} /> Mở báo cáo HTML</a>
            {job.pdf_status === "ready"
              ? <a className="secondary" href="/api/two-key/report/pdf"><Download size={14} /> Tải báo cáo PDF</a>
              : <button className="secondary" disabled={!!busy || job.pdf_status === "queued"} onClick={() => void run("print", "print", {})}>
                  <Printer size={14} /> {job.pdf_status === "queued" ? "Đang in PDF…" : "In báo cáo PDF"}
                </button>}
            {!state.publication && <button className="primary next" disabled={role !== "steward" || !!busy || !after?.gate?.passed}
              onClick={() => void run("publish", "publish", {})}>Phát hành <Send size={15} /></button>}
            {!state.publication && role !== "steward" && <p className="muted">Chỉ Steward được phát hành.</p>}
          </>}
          {state.publication && <>
            <p className="ok-note"><Check size={14} /> Đã phát hành dữ liệu.</p>
            <button className="secondary" onClick={() => void viewAsPartner()}><Eye size={14} /> Xem như bên nhận</button>
            {partner && <dl>
              <div><dt>Nhân viên mang tên tham gia PROJ_01</dt><dd>{count(partner.projectMembers)}</dd></div>
              <div><dt>Node / triple bên nhận thấy</dt><dd>{count(partner.nodes)} / {count(partner.triples)}</dd></div>
              <div><dt>Mã ANO_</dt><dd>{count(partner.masked)}</dd></div>
              <div><dt>Fact thường còn trên ANO_</dt><dd>{count(partner.ordinary)}</dd></div>
            </dl>}
            {partnerError && <p className="run-error" role="alert">{partnerError}</p>}
          </>}
        </div>
      </aside>
    </div>
  );
}

export default function Company() {
  const [role, setRole] = useState<Role>("steward");
  const [project, setProject] = useState<Project>();
  const [loadError, setLoadError] = useState("");
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState<Busy>();
  const [actionError, setActionError] = useState("");
  const state = project?.state;
  const scope = state?.graph ? `${state.configuration?.dataset}|${state.graph.corpus}|${state.graph.exposure}|${state.graph.sha256}` : "";
  const assessment = useRemote<Assessment>(state?.graph && step >= 3 ? "assessment" : undefined, role, scope);
  const queued = state?.reaudit?.status === "queued" || state?.reaudit?.pdf_status === "queued";

  useEffect(() => { document.title = "Gateway · Ứng dụng doanh nghiệp"; }, []);

  async function load(signal?: AbortSignal) {
    try {
      const next = await call<Project>("project", role, { signal });
      if (signal?.aborted) return;
      setProject(next);
      setLoadError("");
      setStep((current) => current || firstOpenStep(next.state));
    } catch (error) {
      if (!signal?.aborted) setLoadError((error as Error).message);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [role]);

  useEffect(() => {
    if (!queued) return;
    const timer = setInterval(() => void load(), pollInterval);
    return () => clearInterval(timer);
  }, [queued, role]);

  async function run(key: string, path: string, body: Record<string, unknown>) {
    if (!project) return;
    setBusy(key);
    setActionError("");
    try {
      const next = await call<ProjectState>(path, role, { method: "POST", body: { revision: project.state.revision, ...body } });
      setProject((current) => current && { ...current, state: next });
      if (path === "configure") setStep(2);
    } catch (error) {
      setActionError((error as Error).message);
      void load();
    } finally {
      setBusy(undefined);
    }
  }

  const open = state ? reachable(state) : [true];
  const current = steps[(step || 1) - 1];
  const go = (next: number) => { if (open[next - 1]) { setStep(next); setActionError(""); } };

  return (
    <AppShell>
      <Header flow="business" />
      <main className="paper company">
        <div className="heading">
          <div>
            <h1>Kiểm toán trước khi phát hành</h1>
            <p>{current.lead}</p>
          </div>
          <div className="case">
            <label htmlFor="company-role">Vai trò mô phỏng</label>
            <select id="company-role" value={role} onChange={(event) => setRole(event.target.value as Role)}>
              <option value="steward">Steward · người quản lý dữ liệu</option>
              <option value="auditor">Auditor · người kiểm toán</option>
            </select>
            {state?.configuration && <code>Seed {state.configuration.seed}{state.graph ? ` · corpus ${state.graph.corpus}` : ""}</code>}
          </div>
        </div>
        <nav className="stages six" aria-label="Các bước kiểm toán">
          {steps.map((item, index) => (
            <button key={item.title} aria-current={step === index + 1 ? "step" : undefined} disabled={!open[index]}
              onClick={() => go(index + 1)}>
              <span>{index + 1}</span>{item.title}
            </button>
          ))}
        </nav>
        {actionError && <p className="action-error" role="alert"><TriangleAlert size={14} /> {actionError}</p>}
        {!project || !step ? (
          <section className="panel"><p className="content" role="status">
            {loadError ? <>{loadError} Trên máy demo, chạy <code>python -m risk_engine twokey prepare-web</code> rồi tải lại trang.</> : "Đang tải dự án kiểm toán…"}
          </p></section>
        ) : step === 1 ? <ConfigureStep key={state!.configuration?.manifest_sha256 ?? "new"} project={project} role={role} run={run} busy={busy} />
          : step === 2 ? <ReleaseStep key={state!.configuration!.dataset} project={project} role={role} run={run} busy={busy} goNext={() => go(3)} />
          : step === 3 ? <AuditStep project={project} assessment={assessment} role={role} run={run} busy={busy} goNext={() => go(4)} />
          : step === 4 ? <InvestigateStep key={scope} project={project} role={role} />
          : step === 5 ? <MitigationStep project={project} assessment={assessment} role={role} run={run} busy={busy} goNext={() => go(6)} />
          : <PublishStep project={project} assessment={assessment} role={role} run={run} busy={busy} />}
        <footer>
          <span>Công ty giả lập và mọi nhân viên đều hư cấu. Vai trò là mô phỏng, chỉ dùng trên máy trình diễn.</span>
          <div className="footer-nav">
            {step > 1 && <button onClick={() => go(step - 1)}><ArrowLeft size={15} /> Quay lại</button>}
            {step < 6 && open[step] && <button onClick={() => go(step + 1)}>Bước tiếp <ArrowRight size={15} /></button>}
          </div>
        </footer>
      </main>
    </AppShell>
  );
}
