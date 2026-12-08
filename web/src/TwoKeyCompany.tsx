import {useEffect, useMemo, useRef, useState, type ChangeEvent} from 'react';
import {Activity, Database, FileCheck2, Files, GitBranch, ShieldCheck, Users} from 'lucide-react';
import Graph from './Graph';
import {number, percent, query, type ExplorerData} from './api';
import './company-v3.css';

const API = '/api/two-key';
const upperLabel = 'Cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người';
const corpusOrder = ['00', '05', '10', '15', '15_nested', 'fix1', 'fix2', 'fix3'];
const methodLabels: Record<string, string> = {
  common_neighbors: 'Láng giềng chung', jaccard: 'Jaccard', adamic_adar: 'Adamic–Adar', resource_allocation: 'Resource Allocation',
  weighted_anchor: 'Weighted Anchor', ppr_pagerank: 'Personalized PageRank', random_global: 'Ngẫu nhiên toàn cục',
  random_2hop: 'Ngẫu nhiên hai bước', relation_path: 'Khớp đường quan hệ',
};
const screens = [
  {label: 'Tổng quan', icon: Activity}, {label: 'Quản lý dữ liệu', icon: Database}, {label: 'Knowledge Graph', icon: GitBranch},
  {label: 'Đánh giá rủi ro', icon: ShieldCheck}, {label: 'Điều tra và giảm thiểu', icon: Users},
  {label: 'Báo cáo và phát hành', icon: FileCheck2},
];
const eventLabels: Record<string, string> = {
  configured: 'Lưu cấu hình', policy_approved: 'Duyệt bảng quan hệ', graph_built: 'Dựng Knowledge Graph',
  audit_recorded: 'Ghi kết quả kiểm toán', mitigation_proposed: 'Chọn đề xuất', mitigation_approved: 'Duyệt giảm thiểu',
  reaudit_requested: 'Yêu cầu kiểm toán lại', reaudit_completed: 'Kiểm toán lại xong', pdf_requested: 'Yêu cầu in PDF',
  pdf_completed: 'PDF sẵn sàng', pdf_retry: 'Chờ in lại PDF', release_published: 'Phát hành cho đối tác',
};
const channels: Record<string, string> = {professional: 'Hồ sơ nghề nghiệp', social: 'Mạng xã hội', company_team: 'Trang đội ngũ',
  technical: 'Bài viết kỹ thuật', press: 'Bài viết dự án'};
const gateLabels: Record<string, string> = {strict: 'Vi phạm luật', schema: 'Cờ schema', retained: 'Fact thường giữ nguyên',
  relative_error: 'Sai số truy vấn', approval: 'Phê duyệt Steward'};

type Role = 'steward' | 'auditor' | 'evaluator' | 'partner';
type Exposure = 'none' | 'low' | 'mid' | 'high';
type Metrics = {subjects: number; violations: number; violation_rate: number; candidates: number;
  methods: Record<string, {rho: number; wilson_95: [number, number]; hits: number; coverage: number;
    precision: number | null; mrr: number; sensitive_facts_disclosed: number}>;
  utility: {retained_ordinary_fraction: number; median_relative_error: number; unanswerable_query_count: number;
    query_count: number; queries: {query: string; status: string; median_relative_error: number | null}[]};
  gate: {passed: boolean; checks: Record<string, boolean>; schema_flags: number};
  all_violations_by_channel?: Record<string, number>; new_violations_by_channel?: Record<string, number>;
};
type Dataset = {seed: number; variant: string; employees: number; corpora: Record<string, {sha256: string; nodes: number; edges: number}>};
type ProjectState = {revision: number;
  configuration: {dataset: string; seed: number; variant: string; purpose: string; recipient: string} | null;
  policy: {approved: boolean; plan_sha256: string} | null;
  graph: {corpus: string; exposure: Exposure; sha256: string; nodes: number; edges: number} | null;
  audit: {metrics: Metrics} | null; proposal: {solution: string; label: string} | null;
  approval: {role: string} | null; reaudit: {status: 'queued' | 'ready' | 'retry'; pdf_status?: string; metrics?: Metrics} | null;
  publication: {version: string} | null};
type Project = {state: ProjectState; datasets: Record<string, Dataset>; methods: string[];
  relations: Record<string, {label: string; classification: string}>;
  gate_thresholds: {minimum_retained_ordinary_fraction: number; max_median_relative_error: number};
  paper: Record<string, {subjects: number; methods: Record<string, number>}>};
type Proposal = {label: string; after: Partial<Record<Exposure, Metrics>>;
  detail: {precision?: number; recall?: number; sample_size?: number; moved_in_sample?: number;
    recommendations?: {channel: string; advice: string; new_violations_contributed: number}[];
    queries_with_at_least_one_available_cell?: number; minimum_cell_count?: number}};
type Result = {metrics: Metrics; exposure: Exposure; context: string;
  trend: (Pick<Metrics, 'subjects' | 'violations' | 'violation_rate' | 'methods'> & {corpus: string})[];
  proposals: Record<string, Proposal>;
  ranking: {ranking?: {solution: string}[]; greedy?: {selected: {solution: string}[]}}};
type GraphResult = Pick<ExplorerData, 'graph' | 'graph_counts'> & {focus: string; targets: string[]; schema_flags: number; focus_flags: number};
type EventLog = {actor: string; action: string; revision: number}[];

async function api<T>(role: Role, path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${API}${path}`, {signal, method: body ? 'POST' : 'GET',
    headers: {'X-Mach-Role': role, ...(body ? {'Content-Type': 'application/json'} : {})}, body: body && JSON.stringify(body)});
  if (!res.ok) {
    const error = await res.json().catch(() => null);
    throw new Error(typeof error?.detail === 'string' ? error.detail : `Yêu cầu thất bại (${res.status}).`);
  }
  return res.json();
}

function presentation(data: GraphResult): ExplorerData {
  return {...data, context: {dataset: 'company_minh_hoa', corpus: '', method: '', subject_type: 'employee',
      graph_hash: '', candidate_count: 0, llm_status: 'pending'},
    subject: {id: data.focus, type: 'employee', degree: 0, sensitive_relations: []}, methods: [],
    selected_method: '', selected_candidate: null, evidence: {anchors: [], paths: [], sensitive_facts: [], formula: '', explanation: ''},
    llm: {status: 'pending', message: ''}, curation: {annotated: false, note: ''}};
}

function Interval({value}: {value: [number, number]}) {
  return <>{`${percent(value[0])} – ${percent(value[1])}`}</>;
}

function Trend({points, method, rule = false}: {points: Result['trend']; method: string; rule?: boolean}) {
  const title = rule ? 'Vi phạm luật theo x' : 'Tỷ lệ tái định danh xác nhận theo x';
  const data = points.map(row => ({corpus: row.corpus, value: rule ? row.violation_rate : row.methods[method].rho,
    interval: rule ? null : row.methods[method].wilson_95}));
  const max = Math.max(.01, ...data.map(row => row.interval?.[1] ?? row.value));
  const y = (value: number) => 155 - 110 * value / max;
  const x = (corpus: string) => 48 + Number(corpus) * 23;
  return <figure className="v3-figure">
    <figcaption>{title}</figcaption>
    <svg role="img" aria-label={title} viewBox="0 0 415 180">
      <path d="M48 38V155H400" fill="none" stroke="#ccd9e3" />
      <text x="44" y="42" textAnchor="end">{percent(max)}</text><text x="44" y="157" textAnchor="end">0%</text>
      <polyline points={data.map(row => `${x(row.corpus)},${y(row.value)}`).join(' ')} fill="none" stroke="#247a69" strokeWidth="2" />
      {data.map(row => <g key={row.corpus}>
        {row.interval && <line x1={x(row.corpus)} x2={x(row.corpus)} y1={y(row.interval[0])} y2={y(row.interval[1])} stroke="#5f81ad" strokeWidth="2" />}
        <circle cx={x(row.corpus)} cy={y(row.value)} r="4" fill="#16745f" />
        <text x={x(row.corpus)} y="174" textAnchor="middle">{Number(row.corpus)}%</text>
      </g>)}
    </svg>
  </figure>;
}

function Indicators({metrics, method}: {metrics: Metrics; method: string}) {
  const score = metrics.methods[method];
  return <div className="m4-indicators">
    <div><small>Vi phạm luật</small><strong>{number(metrics.violations, 0)} / {number(metrics.subjects, 0)}</strong></div>
    <div><small>Khớp đúng · {methodLabels[method]}</small><strong>{percent(score.rho)}</strong><span>Wilson 95% <Interval value={score.wilson_95} /></span></div>
    <div><small>Fact thường giữ nguyên</small><strong>{percent(metrics.utility.retained_ordinary_fraction)}</strong></div>
    <div><small>Sai số trung vị</small><strong>{percent(metrics.utility.median_relative_error)}</strong><span>{metrics.utility.unanswerable_query_count}/{metrics.utility.query_count} truy vấn không trả lời được</span></div>
  </div>;
}

function ChangeTable({before, after}: {before: Metrics; after: Metrics}) {
  return <div className="v3-table"><table><thead><tr><th>Chỉ số</th><th>Trước</th><th>Sau</th></tr></thead><tbody>
    <tr><th>Vi phạm luật</th><td>{before.violations}</td><td>{after.violations}</td></tr>
    <tr><th>Fact thường giữ nguyên</th><td>{percent(before.utility.retained_ordinary_fraction)}</td><td>{percent(after.utility.retained_ordinary_fraction)}</td></tr>
    <tr><th>Sai số trung vị</th><td>{percent(before.utility.median_relative_error)}</td><td>{percent(after.utility.median_relative_error)}</td></tr>
    <tr><th>Truy vấn không trả lời được</th><td>{before.utility.unanswerable_query_count}/{before.utility.query_count}</td><td>{after.utility.unanswerable_query_count}/{after.utility.query_count}</td></tr>
    {Object.keys(methodLabels).map(method => <tr key={method}><th>{methodLabels[method]}</th><td>{percent(before.methods[method].rho)} · {before.methods[method].sensitive_facts_disclosed} fact lộ</td>
      <td>{percent(after.methods[method].rho)} · {after.methods[method].sensitive_facts_disclosed} fact lộ</td></tr>)}
  </tbody></table></div>;
}

export default function TwoKeyCompany() {
  const [page, setPage] = useState(0);
  const [role, setRole] = useState<Role>('steward');
  const [project, setProject] = useState<Project>();
  const [state, setState] = useState<ProjectState>();
  const [dataset, setDataset] = useState('4242');
  const [purpose, setPurpose] = useState('Phân tích dữ liệu nhân sự mô phỏng');
  const [recipient, setRecipient] = useState('Đối tác nghiên cứu');
  const [corpus, setCorpus] = useState('15');
  const [exposure, setExposure] = useState<Exposure>('none');
  const [method, setMethod] = useState('resource_allocation');
  const [result, setResult] = useState<Result>();
  const [graph, setGraph] = useState<GraphResult>();
  const [focus, setFocus] = useState('');
  const [reveal, setReveal] = useState('');
  const revealRequest = useRef(0);
  const [nodesCsv, setNodesCsv] = useState<File>();
  const [triplesCsv, setTriplesCsv] = useState<File>();
  const [preview, setPreview] = useState('');
  const [events, setEvents] = useState<EventLog>([]);
  const [partner, setPartner] = useState<{version: string; graph: {nodes: unknown[]; triples: unknown[]}}>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const graphKey = state?.graph ? `${state.configuration?.dataset}:${state.graph.sha256}:${state.graph.exposure}` : '';
  const jobPending = state?.reaudit?.status === 'queued' || state?.reaudit?.pdf_status === 'queued';

  useEffect(() => {
    const controller = new AbortController();
    setError('');
    if (role === 'partner') {
      setPartner(undefined);
      api<typeof partner>(role, '/release', undefined, controller.signal).then(setPartner)
        .catch(err => {if (!controller.signal.aborted) setError(err.message);});
    } else {
      api<Project>(role, '/project', undefined, controller.signal).then(data => {
        setProject(data); setState(data.state);
        const configuration = data.state.configuration;
        if (configuration) {setDataset(configuration.dataset); setPurpose(configuration.purpose); setRecipient(configuration.recipient);}
        if (data.state.graph) {setCorpus(data.state.graph.corpus); setExposure(data.state.graph.exposure);}
      }).catch(err => {if (!controller.signal.aborted) setError(err.message);});
    }
    return () => controller.abort();
  }, [role]);

  useEffect(() => {
    if (!jobPending || role === 'partner') return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      api<Project>(role, '/project', undefined, controller.signal).then(data => {
        setState(last => !last || data.state.revision > last.revision ? data.state : last);
      }).catch(err => {if (!controller.signal.aborted) setError(err.message);});
    }, 1000);
    return () => {window.clearInterval(timer); controller.abort();};
  }, [jobPending, role]);

  useEffect(() => {
    setResult(undefined);
    if (!graphKey || role === 'partner') return;
    const control = new AbortController();
    api<Result>(role, '/assessment', undefined, control.signal).then(setResult)
      .catch(err => {if (!control.signal.aborted) setError(err.message);});
    return () => control.abort();
  }, [graphKey, role]);

  useEffect(() => {
    setGraph(undefined); setReveal('');
    if (!graphKey || role === 'partner' || page !== 2) return;
    const control = new AbortController();
    api<GraphResult>(role, `/graph?${query({target: focus})}`, undefined, control.signal).then(setGraph)
      .catch(err => {if (!control.signal.aborted) setError(err.message);});
    return () => {revealRequest.current++; control.abort();};
  }, [graphKey, role, focus, page]);

  useEffect(() => {
    if (page !== 5 || role === 'partner') return;
    const control = new AbortController();
    api<{events: EventLog}>(role, '/audit-log', undefined, control.signal).then(data => setEvents(data.events))
      .catch(err => {if (!control.signal.aborted) setError(err.message);});
    return () => control.abort();
  }, [page, role, state?.revision]);

  const view = useMemo(() => graph ? presentation(graph) : undefined, [graph]);
  const enabled = !busy && Boolean(state);
  const steward = role === 'steward';
  const configured = state?.configuration;
  const selectedDataset = project?.datasets[dataset];
  const builtDataset = configured ? project?.datasets[configured.dataset] : undefined;

  async function act(path: string, data: object = {}) {
    if (!state) return;
    setBusy(true); setError('');
    try {setState(await api<ProjectState>(role, path, {revision: state.revision, ...data}));}
    catch (err) {setError((err as Error).message);}
    finally {setBusy(false);}
  }

  async function inspectCsv() {
    if (!state || !nodesCsv || !triplesCsv) return;
    setBusy(true); setPreview(''); setError('');
    try {
      const result = await api<{matches: boolean; received_nodes: number; received_edges: number}>(role, '/preview', {
        revision: state.revision, corpus, exposure, nodes: await nodesCsv.text(), triples: await triplesCsv.text(),
      });
      setPreview(`${result.received_nodes} node · ${result.received_edges} cạnh · ${result.matches ? 'Khớp bản phát hành' : 'Khác bản phát hành'}`);
    } catch (err) {setError((err as Error).message);} finally {setBusy(false);}
  }

  async function readReveal(event: ChangeEvent<HTMLInputElement>) {
    const request = ++revealRequest.current;
    const file = event.target.files?.[0];
    event.target.value = ''; setReveal('');
    if (!file || !graph || !state?.graph || !configured) return;
    try {
      if (file.size > 10000) throw new Error('Tệp đối chiếu quá lớn.');
      const item = JSON.parse(await file.text());
      if (request !== revealRequest.current) return;
      if (item.dataset !== 'company_minh_hoa' || item.seed !== configured.seed || item.variant !== configured.variant
          || item.target !== graph.focus || item.corpus !== state.graph.corpus || item.graph_sha256 !== state.graph.sha256
          || typeof item.identified_key !== 'string' || item.identified_key.length > 100) {
        throw new Error('Tệp không khớp seed, corpus, mã ẩn danh và hash đang xem.');
      }
      setReveal(item.identified_key);
    } catch (err) {if (request === revealRequest.current) setError((err as Error).message);}
  }

  async function download(format: 'html' | 'pdf') {
    setError('');
    try {
      const response = await fetch(`${API}/report/${format}`, {headers: {'X-Mach-Role': role}});
      if (!response.ok) throw new Error('Báo cáo chưa sẵn sàng.');
      const url = URL.createObjectURL(await response.blob());
      const element = document.createElement('a'); element.href = url; element.download = `minh-hoa-hai-khoa.${format}`; element.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {setError((err as Error).message);}
  }

  return <div className="app-shell demo-simple company-v3 company-m4">
    <aside className="sidebar"><a href="#/company" className="brand"><span className="brand-mark"><ShieldCheck size={26} /></span><span>Gateway</span></a>
      <nav className="nav" aria-label="Kiểm toán Minh Hòa">
        {role !== 'partner' && screens.map(({label, icon: Icon}, index) => <button className={`nav-item ${page === index ? 'active' : ''}`}
          type="button" key={label} aria-current={page === index ? 'page' : undefined} onClick={() => setPage(index)}><Icon size={18} /><span>{label}</span></button>)}
        <a className="nav-item" href="#/audit"><Files size={18} /><span>Đối chiếu bài báo</span></a>
      </nav>
    </aside>
    <div className="main-shell"><main className="m4-main">
      <header className="page-header v3-heading m4-heading"><div><h1>Công ty Minh Hòa</h1><p>Bản phát hành hai khóa</p></div>
        <label>Vai trò <select value={role} onChange={event => setRole(event.target.value as Role)}>
          <option value="steward">Steward</option><option value="auditor">Auditor</option><option value="evaluator">Evaluator</option><option value="partner">Đối tác</option>
        </select></label></header>
      {error && <p className="m4-alert" role="alert">{error}</p>}
      {role === 'partner' ? <section className="v3-panel"><h2>Bản dành cho đối tác</h2>
        {partner && <p>{partner.graph.nodes.length} node · {partner.graph.triples.length} cạnh</p>}</section> : <>
        {!project && !error && <p role="status">Đang đọc dữ liệu hai khóa…</p>}
        {page === 0 && <section className="v3-panel"><h2>Tiến độ chia sẻ dữ liệu</h2>
          <ol className="v3-steps">{[
            ['Nhập dữ liệu và cấu hình', configured], ['Phân loại quan hệ', state?.policy], ['Dựng bản hai khóa', state?.graph],
            ['Kiểm toán rủi ro', state?.audit], ['Điều tra và chọn đề xuất', state?.proposal], ['Duyệt giảm thiểu', state?.approval],
            ['Kiểm toán lại và phát hành', state?.publication],
          ].map(([label, complete]) => <li key={String(label)}><span>{String(label)}</span><strong>{complete ? 'Đã xong' : 'Đang chờ'}</strong></li>)}</ol>
          {result && <Indicators metrics={result.metrics} method={method} />}
        </section>}
        {page === 1 && <><section className="v3-panel"><h2>Cấu hình chia sẻ</h2><div className="v3-controls m4-inputs">
          <label>Bộ dữ liệu <select value={dataset} onChange={event => {
            const next = event.target.value; setDataset(next);
            if (!project?.datasets[next].corpora[corpus]) setCorpus('15');
          }}>{Object.entries(project?.datasets ?? {}).map(([key, value]) => <option key={key} value={key}>Seed {value.seed} · {number(value.employees, 0)} người</option>)}</select></label>
          <label>Mục đích <input value={purpose} maxLength={250} onChange={event => setPurpose(event.target.value)} /></label>
          <label>Bên nhận <input value={recipient} maxLength={160} onChange={event => setRecipient(event.target.value)} /></label>
          <button className="button primary" disabled={!enabled || !steward || !selectedDataset || !purpose.trim() || !recipient.trim()} onClick={() => {
            setFocus(''); setPreview(''); void act('/configure', {dataset, purpose, recipient});
          }}>Lưu cấu hình</button></div>
          {configured && <p>Đã lưu seed {configured.seed} · {configured.recipient}</p>}
          {configured && <details><summary>Đối chiếu hai tệp CSV với corpus đã sinh</summary><div className="v3-controls">
            <label>Corpus đối chiếu <select value={corpus} onChange={event => setCorpus(event.target.value)}>{corpusOrder.filter(key => builtDataset?.corpora[key]).map(key => <option key={key}>{key}</option>)}</select></label>
            <label>Node CSV <input type="file" accept=".csv" onChange={event => setNodesCsv(event.target.files?.[0])} /></label>
            <label>Triple CSV <input type="file" accept=".csv" onChange={event => setTriplesCsv(event.target.files?.[0])} /></label>
            <button className="button" disabled={!enabled || !steward || !nodesCsv || !triplesCsv} onClick={inspectCsv}>Đối chiếu CSV</button>
          </div>{preview && <p role="status">{preview}</p>}</details>}
        </section><section className="v3-panel"><h2>Phân loại quan hệ</h2>
          <div className="v3-table"><table><thead><tr><th>Quan hệ</th><th>Nhãn trong kế hoạch đã chốt</th></tr></thead><tbody>
            {Object.entries(project?.relations ?? {}).map(([id, relation]) => <tr key={id}><th>{relation.label}</th><td>{relation.classification === 'sensitive' ? 'Nhạy cảm · ANO_' : 'Thường · node tên'}</td></tr>)}
          </tbody></table></div>
          <button className="button primary" disabled={!enabled || !steward || !configured || !!state?.policy} onClick={() => void act('/policy')}>Duyệt bảng quan hệ</button>
          {state?.policy && <p role="status">Đã duyệt bảng quan hệ</p>}
        </section></>}
        {page === 2 && <section className="v3-panel"><h2>Dựng đồ thị bản hai khóa</h2>
          <div className="v3-controls">
            <label>Corpus <select value={corpus} onChange={event => setCorpus(event.target.value)}>{corpusOrder.filter(key => !builtDataset || builtDataset.corpora[key]).map(key => <option key={key}>{key}</option>)}</select></label>
            <label>Chế độ đánh giá <select value={exposure === 'none' ? 'release' : 'upper'} onChange={event => setExposure(event.target.value === 'release' ? 'none' : 'high')}>
              <option value="release">Chỉ bản phát hành (theo bài báo)</option><option value="upper">Cận trên có KG công khai</option></select></label>
            {exposure !== 'none' && <label>Mức phơi bày e <select value={exposure} onChange={event => setExposure(event.target.value as Exposure)}>
              <option value="low">Thấp</option><option value="mid">Vừa</option><option value="high">Cao</option></select></label>}
            <button className="button primary" disabled={!enabled || !state?.policy || role === 'evaluator' || jobPending}
              onClick={() => {setFocus(''); void act('/build', {corpus, exposure});}}>Dựng Knowledge Graph</button>
          </div>
          {state?.graph && <p role="status">Đồ thị sẵn sàng · corpus {state.graph.corpus} · {number(state.graph.nodes, 0)} node · {number(state.graph.edges, 0)} cạnh</p>}
          {state?.graph?.exposure !== 'none' && state?.graph && <p>{upperLabel}. Đồ thị hiển thị các node PUB_ quan sát được. Số đo cận trên dùng phép gộp offline.</p>}
          {graph && view && <><div className="v3-controls"><label>Mã ẩn danh đang xem <select value={graph.focus} onChange={event => setFocus(event.target.value)}>
            {graph.targets.map(key => <option key={key}>{key}</option>)}</select></label><p>{graph.schema_flags} cạnh thường trên ANO_ · {graph.focus_flags} cạnh ở mã đang xem</p></div>
            <Graph data={view} onCandidate={() => {}} twoKey />
            <details><summary>Đối chiếu danh tính từ tệp offline</summary><p>Tệp chỉ được mở trong trình duyệt và gắn với corpus, hash và mã đang xem.</p>
              <label>Tệp danh tính cục bộ <input type="file" accept=".json,application/json" onChange={readReveal} /></label>
              {reveal && <p role="status">Tên đã đối chiếu · {reveal} <button className="button" onClick={() => setReveal('')}>Ẩn danh tính</button></p>}
            </details></>}
        </section>}
        {page === 3 && <><section className="v3-panel"><h2>Đánh giá rủi ro</h2><div className="v3-controls">
          <label>Phương pháp <select value={method} onChange={event => setMethod(event.target.value)}>{Object.entries(methodLabels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></label>
          <button className="button primary" disabled={!enabled || !result || !!state?.audit} onClick={() => void act('/audit')}>Ghi kết quả kiểm toán</button></div>
          {state?.audit && <p role="status">Đã ghi kết quả kiểm toán</p>}
          {result && <><p>{result.context}</p><Indicators metrics={result.metrics} method={method} />
            <div className="v3-split"><Trend points={result.trend} method={method} /><Trend points={result.trend} method={method} rule /></div>
            <div className="v3-table"><table><thead><tr><th>Corpus</th><th>Khớp đúng</th><th>ρ</th><th>Wilson 95%</th><th>Vi phạm</th></tr></thead><tbody>
              {result.trend.map(row => <tr key={row.corpus}><th>{row.corpus}</th><td>{row.methods[method].hits}/{row.subjects}</td><td>{percent(row.methods[method].rho)}</td>
                <td><Interval value={row.methods[method].wilson_95} /></td><td>{row.violations}</td></tr>)}
            </tbody></table></div></>}
        </section><section className="v3-panel"><h2>Đối chiếu bài báo · FB15k-237</h2><p>Hai bộ dữ liệu dùng tập đối tượng và loại quan hệ khác nhau. Tỷ lệ không so trực tiếp được.</p>
          <div className="v3-table"><table><thead><tr><th>Corpus</th><th>Số đối tượng</th><th>ρ · {methodLabels[method]}</th></tr></thead><tbody>
            {Object.entries(project?.paper ?? {}).map(([key, value]) => <tr key={key}><th>{key}</th><td>{value.subjects}</td><td>{percent(value.methods[method])}</td></tr>)}
          </tbody></table></div></section></>}
        {page === 4 && <section className="v3-panel"><h2>Rủi ro theo nguồn và đề xuất</h2>
          {!result && <p>Hãy dựng đồ thị và ghi kết quả kiểm toán trước.</p>}
          {result && <><p>{result.context}</p><p>{result.metrics.gate.schema_flags} cờ schema. G bắt đủ lỗi mô phỏng vì tên quan hệ vẫn hiện trên cạnh.</p>
            {result.metrics.new_violations_by_channel && <ul className="v3-source-bars">{Object.entries(result.metrics.new_violations_by_channel).map(([key, value]) =>
              <li key={key}><span>{channels[key] ?? key}</span><strong>{value} vi phạm mới</strong></li>)}</ul>}
            {result.ranking.greedy?.selected.length ? <p>Chuỗi tham lam đề xuất {result.ranking.greedy.selected.map(item => item.solution).join(' → ')}.</p> : null}
            <div className="v3-table"><table><thead><tr><th>Giải pháp</th><th>Vi phạm trước → sau</th><th>ρ trước → sau</th><th>Tác động</th></tr></thead><tbody>
              {Object.entries(result.proposals).map(([code, proposal]) => {
                const after = proposal.after[result.exposure];
                const notes = code === 'A' ? 'Phụ thuộc phát hiện đủ lỗi' : code === 'H' ? `Ước lượng theo mẫu ${proposal.detail.sample_size ?? 60} fact` :
                  code === 'K' ? `${proposal.detail.queries_with_at_least_one_available_cell ?? 0} truy vấn có thêm kết quả, che ô dưới ${proposal.detail.minimum_cell_count ?? 5}` :
                  code === 'I' ? 'Cổng theo ngưỡng đã chốt' : code === 'J' ? (proposal.detail.recommendations?.[0]?.advice ?? 'Theo dõi nguồn công khai') :
                  after ? `Giữ ${percent(after.utility.retained_ordinary_fraction)} fact thường` : 'Đo khi kiểm toán lại';
                return <tr key={code}><th><button className="v3-link" disabled={!enabled || !state?.audit || jobPending}
                  onClick={() => void act('/propose', {solution: code})}>Chọn để duyệt · {code}. {proposal.label}</button></th>
                  <td>{after ? `${result.metrics.violations} → ${after.violations}` : 'Chưa đo'}</td>
                  <td>{after ? `${percent(result.metrics.methods[method].rho)} → ${percent(after.methods[method].rho)}` : 'Chưa đo'}</td><td>{notes}</td></tr>;
              })}
            </tbody></table></div>
            {!Object.keys(result.proposals).length && <p>Giải pháp M3 áp dụng cho corpus `15` và `fix3`.</p>}
          </>}
          {state?.proposal && <p role="status">Đề xuất {state.proposal.solution} · {state.proposal.label}</p>}
          <button className="button primary" disabled={!enabled || !steward || !state?.proposal || !!state?.approval}
            onClick={() => void act('/approve-mitigation')}>Duyệt giảm thiểu</button>
          {state?.approval && <p role="status">Đã phê duyệt bởi Steward</p>}
        </section>}
        {page === 5 && <><section className="v3-panel"><h2>Báo cáo và phát hành</h2><div className="v3-controls">
          <button className="button primary" disabled={!enabled || !state?.approval || (Boolean(state?.reaudit) && state?.reaudit?.status !== 'retry')} onClick={() => void act('/reaudit')}>Kiểm toán lại</button>
          <button className="button" disabled={!enabled || state?.reaudit?.status !== 'ready' || !['not_requested', 'retry'].includes(state?.reaudit?.pdf_status ?? '')}
            onClick={() => void act('/print')}>In báo cáo PDF</button>
          <button className="button" disabled={state?.reaudit?.status !== 'ready'} onClick={() => void download('html')}>Tải HTML</button>
          <button className="button" disabled={state?.reaudit?.pdf_status !== 'ready'} onClick={() => void download('pdf')}>Tải PDF</button>
          <button className="button" disabled={!enabled || !steward || !state?.reaudit?.metrics?.gate.passed || !!state?.publication}
            onClick={() => void act('/publish')}>Phát hành</button>
        </div>
          {state?.reaudit?.status === 'queued' && <p role="status">Evaluator đang kiểm toán lại…</p>}
          {state?.reaudit?.status === 'retry' && <p role="status">Chưa kiểm toán lại được. Có thể thử lại.</p>}
          {state?.reaudit?.pdf_status === 'queued' && <p role="status">Đang in báo cáo…</p>}
          {state?.reaudit?.pdf_status === 'retry' && <p role="status">Chưa in được PDF. Có thể thử lại.</p>}
          {state?.reaudit?.pdf_status === 'ready' && <p role="status">PDF đã sẵn sàng</p>}
          {state?.reaudit?.metrics && state.audit && <><h3>So sánh trước và sau</h3><ChangeTable before={state.audit.metrics} after={state.reaudit.metrics} />
            <h3>Cổng phát hành</h3><p>{state.reaudit.metrics.gate.passed ? 'Đạt cổng phát hành' : 'Chưa đạt cổng phát hành'}</p>
            <ul className="v3-steps">{Object.entries(state.reaudit.metrics.gate.checks).map(([key, passed]) => <li key={key}>
              <span>{gateLabels[key] ?? key}</span><strong>{passed ? 'Đạt' : 'Trượt'}</strong></li>)}</ul></>}
        </section><section className="v3-panel"><h2>Nhật ký dự án</h2><ul className="v3-steps">{events.map(event => <li key={event.revision}>
          <span>{eventLabels[event.action] ?? event.action}</span><strong>{event.actor}</strong></li>)}</ul></section></>}
      </>}
    </main></div>
  </div>;
}
