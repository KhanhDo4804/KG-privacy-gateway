import { useEffect, useState } from 'react';
import { Activity, Database, FileCheck2, FileSearch, Network, ShieldCheck, SlidersHorizontal } from 'lucide-react';
import Graph from './Graph';
import RiskSources, {type SourceDashboard} from './RiskSources';
import { type ExplorerData, type GraphNode, number, percent, query } from './api';
import './company-v3.css';

const screens = [
  ['Tổng quan', Activity], ['Quản lý dữ liệu', Database], ['Knowledge Graph', Network],
  ['Đánh giá rủi ro', SlidersHorizontal], ['Điều tra và giảm thiểu', FileSearch], ['Báo cáo và phát hành', FileCheck2],
] as const;
const exposureLabels: Record<string, string> = { none: 'Không có dữ liệu ngoài', low: 'Thấp', mid: 'Vừa', high: 'Cao' };
const methodLabels: Record<string, string> = {
  resource_allocation: 'Resource Allocation', common_neighbors: 'Common Neighbors', jaccard: 'Jaccard',
  adamic_adar: 'Adamic–Adar', weighted_anchor: 'Weighted Anchor', ppr_pagerank: 'Personalized PageRank',
  random_global: 'Random Global', random_2hop: 'Random 2-hop', relation_path: 'Relation-path Matching',
  qi_match: 'QI Match', khop_path: 'Đường đi k bước',
};
const relations: Record<string, string> = {
  belongs_to_department: 'Phòng ban', member_of_team: 'Nhóm', works_at_branch: 'Chi nhánh',
  has_job_title: 'Chức danh', has_level: 'Cấp bậc', joined_year: 'Năm vào làm', age_band: 'Nhóm tuổi',
  works_on_project: 'Dự án', has_skill: 'Kỹ năng', reports_to: 'Quản lý', hometown: 'Quê quán',
  born_in: 'Nơi sinh', graduated_from: 'Trường', has_medical_condition: 'Nhóm bệnh',
  receives_treatment: 'Điều trị', has_disability_status: 'Tình trạng khuyết tật', salary_band: 'Nhóm lương',
};
const strategies: Record<string, string> = {relabel: 'Sửa nhãn gán nhầm', generalize: 'Tổng quát hóa', rekey: 'Tách khóa thực thể', suppress: 'Lược bỏ anchor hiếm'};
const gateLabels: Record<string, string> = {informative: 'Vi phạm informative', anonymity: 'Tập ẩn danh nhỏ nhất', retained: 'Fact thường còn nguyên', relative_error: 'Sai số truy vấn'};
const eventLabels: Record<string, string> = {configured: 'Lưu cấu hình', policy_approved: 'Duyệt chính sách', graph_requested: 'Yêu cầu dựng KG',
  graph_built: 'Dựng xong KG', audit_completed: 'Ghi kết quả kiểm toán', mitigation_requested: 'Yêu cầu giảm thiểu',
  mitigation_rejected: 'Cần tạo lại đề xuất',
  mitigation_proposed: 'Đề xuất giảm thiểu', mitigation_approved: 'Duyệt giảm thiểu', reaudit_requested: 'Yêu cầu kiểm toán lại',
  reaudit_completed: 'Hoàn tất kiểm toán lại', report_ready: 'Đã tạo PDF', release_published: 'Phát hành',
  llm_requested: 'Yêu cầu hỗ trợ LLM', llm_reviewed: 'Evaluator kiểm tra phản hồi LLM'};
export type Role = 'steward' | 'auditor' | 'evaluator' | 'partner';
type Scope = { level: string; exposure: string; k: number };
type Metric = { hits: number; answered: number; rho: number; coverage: number; precision: number | null; mrr: number };
export type Cell = Scope & { subjects: number; candidates: number; hub_limit: number;
  violations: { strict: {count: number}; informative: {count: number} }; anonymity: Record<string, number>;
  methods: Record<string, Metric>; utility: {retained_ordinary_fraction: number; median_relative_error: number | null};
  sensitive_exposure: {homogeneity: {confirmed_identity_attributes: number}; by_linkage: Record<string, {subjects: number; attributes: number}>};
};
export type ProjectState = {
  revision: number; configuration: {seed: number; purpose: string; recipient: string; purpose_queries?: string[]} | null;
  policy: {version: string; labels: Record<string, string>} | null;
  graph: (Scope & {status: string; graph_key?: string}) | null; audit: {status: string; metrics: Cell} | null;
  proposal: {status: string; strategy: string; count?: number; message?: string; selected?: string[]; stop?: string;
    summary?: {relation: string; count: number; reason: string}[]} | null;
  approval: {status: string; actor: string; occurred_at: string} | null; publication: {version: string} | null;
  reaudit: {status: string; version?: string; metrics?: Cell; pdf?: string; gate?: {passed: boolean; checks: Record<string, boolean>; observed: Record<string, number | null>}} | null;
  llm_jobs?: {classification?: LLMJob<LabelSuggestion>; explanation?: LLMJob<Explanation>};
};
type ModelInfo = {provider: string; model: string; cached: boolean; created_at?: string | null; served_model?: string | null};
type LabelSuggestion = ModelInfo & {label: 'regular' | 'sensitive'; reason: string};
type Explanation = ModelInfo & {summary: string; evidence: {line: number; triple: string[]}[]};
type LLMJob<T> = {status: string; scope: {seed: number; relation?: string; level?: string; exposure?: string;
  k?: number; target?: string; candidate?: string; method?: string}; result?: T; message?: string};
function modelLabel(result: ModelInfo): string {
  const identity = `${result.provider} · ${result.served_model ?? result.model}`;
  return result.cached ? `${identity} · Đã lưu${result.created_at ? ` (${result.created_at})` : ''}` : identity;
}
type Project = {state: ProjectState; definition: {relation_labels: Record<string, string>} | null;
  seeds: number[]; methods: string[]; levels: string[]; exposures: string[];
  business_queries?: {id: string; label: string}[]};
type Ranking = {candidate: string; score: number};
type Row = {target: string; prediction: string | null; score_margin: number | null;
  agreement: number; anonymity_size: number; ranking: Ranking[]};
type Trend = Record<string, {level: string; rho: number; utility: number}[]>;
type Assessment = {metrics: Cell; rows: Row[]; trend: Trend};
type Evidence = {target: string; candidate: string | null; label: string | null;
  graph: {nodes: (GraphNode & {hub: boolean; degree: number})[]; edges: ExplorerData['graph']['edges']};
  methods: Record<string, {prediction: string | null; ranking: Ranking[]; score_margin: number | null}>;
  anonymity_size: number; anonymous_candidates: string[]; conflicts: string[]; matched: string[][];
  paths: {nodes: string[]; hubs: string[]}[]; sensitive: {relation: string; value: string}[]; llm: ExplorerData['llm'];
};

export async function companyApi<T>(role: Role, path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/v3${path}`, {
    signal, method: body ? 'POST' : 'GET', headers: { 'X-Mach-Role': role, ...(body ? {'Content-Type': 'application/json'} : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error: {detail?: unknown} = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Yêu cầu thất bại (${response.status}).`);
  }
  return response.json();
}

function Summary({cell, method}: {cell: Cell; method: string}) {
  const metric = cell.methods[method];
  const values = [['Hồ sơ được kiểm toán', number(cell.subjects, 0)],
    ['Vi phạm luật strict', number(cell.violations.strict.count, 0)],
    ['Vi phạm informative', number(cell.violations.informative.count, 0)],
    ['Tái định danh xác nhận ρ', percent(metric?.rho)]];
  return <div className="metric-grid">{values.map(([label, value]) => <article className="metric-card" key={label}>
    <div className="metric-top"><span>{label}</span></div><strong>{value}</strong>
  </article>)}</div>;
}

const releaseLevels = ['L0', 'L1', 'L2', 'L3'];
const exposureColors = ['#697586', '#216492', '#207660', '#b35331'];
const errorLabels: Record<string, string> = {L2_plus_hometown: 'L2 có thêm quê quán', L2_plus_born_in: 'L2 có thêm nơi sinh'};

function Curves({trend, metric}: {trend: Trend; metric: 'rho' | 'utility'}) {
  const lines = Object.entries(trend);
  const title = metric === 'rho' ? 'Tỷ lệ tái định danh xác nhận ρ theo mức L' : 'Tỷ lệ fact thường giữ nguyên theo mức L';
  const yMax = metric === 'utility' ? 1 : Math.min(1, Math.max(.02, ...lines.flatMap(([, values]) =>
    values.map(point => point[metric]))) * 1.08);
  const px = (level: string) => 56 + 141 * releaseLevels.indexOf(level);
  const py = (y: number) => 163 - y / yMax * 135;
  return <figure className="v3-figure">
    <figcaption>{title}</figcaption>
    <svg viewBox="0 0 510 196" role="img" aria-label={title}>
      {[0, .25, .5, .75, 1].map(fraction => <g key={fraction}><line x1="56" x2="479" y1={py(fraction * yMax)} y2={py(fraction * yMax)} stroke="#dce4ee" />
        <text x="49" y={py(fraction * yMax) + 4} textAnchor="end">{percent(fraction * yMax)}</text></g>)}
      {releaseLevels.map(level => <text key={level} x={px(level)} y="185" textAnchor="middle">{level}</text>)}
      {lines.map(([exposure, values], index) => <g key={exposure} stroke={exposureColors[index]} fill={exposureColors[index]}>
        <polyline fill="none" strokeWidth="2.5" strokeDasharray={index ? 3 * index : undefined}
          points={values.map(item => [px(item.level), py(item[metric])].join(',')).join(' ')} />
        {values.map(item => <circle key={item.level} cx={px(item.level)} cy={py(item[metric])} r="3">
          <title>{[exposureLabels[exposure], item.level, percent(item[metric])].join(' · ')}</title>
        </circle>)}
      </g>)}
    </svg>
    <div className="v3-legend">{lines.map(([exposure], index) =>
      <span key={exposure} style={{color: exposureColors[index]}}>● {exposureLabels[exposure]}</span>)}</div>
  </figure>;
}

function Viewer({evidence, method, onCandidate}: {evidence: Evidence; method: string; onCandidate: (id: string) => void}) {
  const data: ExplorerData = {
    context: {dataset: 'company_minh_hoa', corpus: '', method, subject_type: 'employee', graph_hash: '', llm_status: 'pending', candidate_count: 0},
    subject: {id: evidence.target, type: 'employee', degree: evidence.graph.nodes.find(node => node.id === evidence.target)?.degree ?? 0, sensitive_relations: []},
    methods: [], selected_method: method, selected_candidate: evidence.candidate,
    graph: {nodes: evidence.graph.nodes, edges: evidence.graph.edges.map(edge => ({...edge, sensitive: false, misfiled: false}))},
    graph_counts: {shown_nodes: evidence.graph.nodes.length, shown_edges: evidence.graph.edges.length, truncated: true},
    evidence: {anchors: [], paths: [], sensitive_facts: [], explanation: '', formula: ''},
    llm: evidence.llm, curation: {annotated: false, note: ''},
  };
  return <Graph data={data} onCandidate={onCandidate} />;
}

export default function CompanyStatus() {
  const [page, setPage] = useState(0);
  const [role, setRole] = useState<Role>('steward');
  const [project, setProject] = useState<Project>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [seed, setSeed] = useState(4242);
  const [purpose, setPurpose] = useState('Phân tích nguồn nhân lực');
  const [recipient, setRecipient] = useState('Đối tác nghiên cứu AI');
  const [purposeQueries, setPurposeQueries] = useState<string[]>();
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [scope, setScope] = useState<Scope>({level: 'L3', exposure: 'mid', k: 2});
  const [method, setMethod] = useState('resource_allocation');
  const [assessment, setAssessment] = useState<Assessment>();
  const [target, setTarget] = useState<string>();
  const [candidate, setCandidate] = useState<string>();
  const [evidence, setEvidence] = useState<Evidence>();
  const [riskSources, setRiskSources] = useState<SourceDashboard>();
  const [preview, setPreview] = useState<{nodes: number; triples: number; matches_seed: boolean; version: string | null}>();
  const [nodeFile, setNodeFile] = useState<File>();
  const [edgeFile, setEdgeFile] = useState<File>();
  const [showIdentity, setShowIdentity] = useState(false);
  const [identity, setIdentity] = useState<{target: string; name: string}>();
  const [strategy, setStrategy] = useState('rekey');
  const [errorCorpus, setErrorCorpus] = useState('L2_plus_hometown');
  const [outsideExposure, setOutsideExposure] = useState('mid');
  const [events, setEvents] = useState<{revision: number; occurred_at: string; action: string; actor: string}[]>([]);
  const [labelRelation, setLabelRelation] = useState('salary_band');
  const state = project?.state;
  const queryLabels = Object.fromEntries((project?.business_queries ?? []).map(query => [query.id, query.label]));
  const builtScope = state?.graph;
  const canAuditScope = builtScope?.status === 'ready' && builtScope.level === scope.level
    && builtScope.exposure === scope.exposure && builtScope.k === scope.k;
  const activeSeed = state?.configuration?.seed ?? seed;
  const canEdit = role === 'steward';
  const internal = role === 'steward' || role === 'auditor';
  const labelJob = state?.llm_jobs?.classification;
  const explanationJob = state?.llm_jobs?.explanation;
  const waiting = state?.proposal?.status === 'pending_evaluator' || state?.reaudit?.status === 'pending_evaluator' || state?.graph?.status === 'awaiting_evaluator'
    || labelJob?.status === 'queued' || explanationJob?.status === 'queued';
  const labelMatches = labelJob?.scope.relation === labelRelation && labelJob.scope.seed === seed;
  const explanationMatches = explanationJob?.scope.target === evidence?.target && explanationJob?.scope.candidate === evidence?.candidate
    && explanationJob?.scope.seed === activeSeed && explanationJob.scope.level === scope.level && explanationJob.scope.exposure === scope.exposure
    && explanationJob.scope.k === scope.k && explanationJob.scope.method === method;

  useEffect(() => {
    if (!internal) return;
    const controller = new AbortController();
    companyApi<Project>(role, '/project', undefined, controller.signal).then(result => {
      setProject(result);
      setPurposeQueries(result.state.configuration?.purpose_queries ?? result.business_queries?.map(query => query.id));
      setLabels(result.state.policy?.labels ?? result.definition?.relation_labels ?? {});
      if (result.state.configuration) {
        setSeed(result.state.configuration.seed);
        setPurpose(result.state.configuration.purpose);
        setRecipient(result.state.configuration.recipient);
      }
      if (result.state.graph) {
        const { level, exposure, k } = result.state.graph;
        setScope({level, exposure, k});
        if (exposure !== 'none') setOutsideExposure(exposure);
      }
    }).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [role, internal]);

  useEffect(() => {
    if (!internal || !waiting) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      companyApi<Project>(role, '/project', undefined, controller.signal).then(result => {
        setProject(previous => !previous || result.state.revision > previous.state.revision ? result : previous);
      }).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    }, 1600);
    return () => { window.clearInterval(timer); controller.abort(); };
  }, [internal, waiting, role]);

  useEffect(() => {
    if (!internal || page !== 5) return;
    const controller = new AbortController();
    companyApi<{events: typeof events}>(role, '/audit-log', undefined, controller.signal).then(result => setEvents(result.events))
      .catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [role, internal, page, state?.revision]);

  useEffect(() => {
    if (!internal || !project?.seeds.includes(activeSeed) || ![0, 3].includes(page)) return;
    const controller = new AbortController();
    setAssessment(undefined);
    companyApi<Assessment>(role, `/assessment?${query({seed: activeSeed, ...scope, method})}`, undefined, controller.signal)
      .then(setAssessment).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [internal, page, role, activeSeed, project?.seeds, scope, method]);

  useEffect(() => {
    setShowIdentity(false);
    setIdentity(undefined);
    if (!internal || !project?.seeds.includes(activeSeed) || ![2, 4].includes(page) || page === 2 && state?.graph?.status !== 'ready') return;
    const controller = new AbortController();
    setEvidence(undefined);
    companyApi<Evidence>(role, `/explorer?${query({seed: activeSeed, ...scope, method, target, candidate})}`, undefined, controller.signal)
      .then(setEvidence).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [internal, page, role, activeSeed, project?.seeds, scope, method, target, candidate, state?.graph?.status]);

  useEffect(() => {
    setRiskSources(undefined);
    if (!internal || page !== 4 || scope.k !== 2 || !project?.seeds.includes(activeSeed)) return;
    const controller = new AbortController();
    companyApi<SourceDashboard>(role, '/risk-sources?' + query({seed: activeSeed, level: scope.level, exposure: scope.exposure}),
      undefined, controller.signal)
      .then(setRiskSources).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [internal, page, role, activeSeed, project?.seeds, scope, state?.revision]);

  async function act(path: string, fields: object = {}) {
    if (!state) return;
    setBusy(true); setError('');
    try {
      const current = await companyApi<ProjectState>(role, path, {revision: state.revision, ...fields});
      setProject(old => old ? {...old, state: current} : old);
    } catch (problem) { setError((problem as Error).message); }
    finally { setBusy(false); }
  }

  async function previewFiles() {
    if (!nodeFile || !edgeFile) return;
    setError(''); setPreview(undefined);
    try {
      setPreview(await companyApi(role, '/preview', {seed, nodes: await nodeFile.text(), triples: await edgeFile.text()}));
    } catch (problem) { setError((problem as Error).message); }
  }

  async function loadIdentity(file?: File) {
    setIdentity(undefined); setShowIdentity(false);
    if (!file || file.size > 4096 || !['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)) return;
    try {
      const value = JSON.parse(await file.text());
      if (value.target !== evidence?.target || typeof value.name !== 'string' || value.seed !== activeSeed) throw new Error();
      setIdentity({target: value.target, name: value.name});
    } catch { setError('Tệp danh tính cục bộ không khớp hồ sơ và seed đang xem.'); }
  }

  async function download(path: string, name: string) {
    setError('');
    try {
      const response = await fetch(`/api/v3${path}`, {headers: {'X-Mach-Role': role}});
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(payload.detail);
      }
      const href = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = href;
      link.download = name;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(href), 1000);
    } catch (problem) { setError((problem as Error).message); }
  }

  function switchPage(next: number) { setError(''); setPage(next); }
  function pickScope(next: Partial<Scope>) { setScope(old => ({...old, ...next})); setTarget(undefined); setCandidate(undefined); }
  const shareConfig = {seed, purpose, recipient, purpose_queries: purposeQueries};

  const scenario = <div className="v3-controls">
    <label>Mức thuộc tính L<select value={scope.level} onChange={event => pickScope({level: event.target.value})}>
      {[...releaseLevels, ...Object.keys(errorLabels)].map(level =>
        <option key={level} value={level}>{errorLabels[level] ?? level}</option>)}
    </select></label>
    <label className="v3-check">
      <input type="checkbox" checked={scope.exposure !== 'none'}
        onChange={event => pickScope({exposure: event.target.checked ? outsideExposure : 'none'})} />
      KG của kẻ tấn công
    </label>
    <label>Mức phơi bày e<select value={scope.exposure === 'none' ? outsideExposure : scope.exposure}
      disabled={scope.exposure === 'none'} onChange={event => {
        setOutsideExposure(event.target.value); pickScope({exposure: event.target.value});
      }}>
      {Object.entries(exposureLabels).filter(([name]) => name !== 'none')
        .map(([name, label]) => <option key={name} value={name}>{label}</option>)}
    </select></label>
    <label>Node trung gian k<select value={scope.k} onChange={event => pickScope({k: Number(event.target.value)})}>
      {[1, 2, 3].map(k => <option key={k}>{k}</option>)}
    </select></label>
  </div>;

  return <div className="app-shell demo-simple company-v3">
    <aside className="sidebar">
      <a className="brand" href="#/company" onClick={() => switchPage(0)}>
        <div className="brand-mark"><ShieldCheck size={29} /></div><div><strong>Gateway</strong></div>
      </a>
      <nav aria-label="Điều hướng chính">
        {internal && screens.map(([title, Icon], index) => <button key={title} type="button" className={`nav-item ${index === page ? 'active' : ''}`}
          aria-label={title} title={title} aria-current={index === page ? 'page' : undefined} onClick={() => switchPage(index)}><Icon size={19} /><span>{title}</span></button>)}
        <a className="nav-item" href="#/audit"><Network size={19} /><span>Đối chiếu bài báo</span></a>
      </nav>
    </aside>
    <div className="main-shell"><main>
      <div className="page-heading v3-heading"><div><h1>{page === 0 || !internal ? 'Công ty Minh Hòa' : screens[page][0]}</h1>
        <p>Kiểm toán quyền riêng tư cho dữ liệu nhân sự mô phỏng</p></div>
        <label>Vai trò demo<select value={role} onChange={event => {setRole(event.target.value as Role); switchPage(0);}}>
          <option value="steward">Data Steward</option><option value="auditor">Auditor</option>
          <option value="evaluator">Evaluator</option><option value="partner">Đối tác</option>
        </select></label>
      </div>
      {error && <div className="error-panel" role="alert"><span>{error}</span></div>}
      {role === 'evaluator' && <section className="v3-panel"><h2>Kiểm toán offline</h2><code>python -m risk_engine rules --level L3 --exposure mid --k 2</code></section>}
      {role === 'partner' && <section className="v3-panel"><h2>Bản phát hành</h2><p>Chỉ phiên bản đã qua cổng phát hành được cung cấp cho đối tác.</p>
        <button className="button primary" onClick={() => download('/release', 'minh-hoa-release.json')}>Tải bản phát hành</button></section>}
      {internal && page === 0 && <>
        {assessment && <Summary cell={assessment.metrics} method={method} />}
        <section className="v3-panel"><h2>Tiến độ dự án</h2>
          <ul className="v3-steps">{[
            ['Cấu hình chia sẻ', state?.configuration], ['Duyệt phân loại', state?.policy], ['Dựng KG', state?.graph?.status === 'ready'],
            ['Đánh giá rủi ro', state?.audit], ['Điều tra bằng chứng', state?.audit], ['Duyệt giảm thiểu', state?.approval], ['Phát hành', state?.publication],
          ].map(([title, done]) => <li key={String(title)}><strong>{String(title)}</strong><span>{done ? 'Đã hoàn tất' : 'Đang chờ'}</span></li>)}</ul>
          <button className="button primary" onClick={() => switchPage(1)}>Mở cấu hình dự án</button>
          {(labelJob?.message === 'Chưa cấu hình LLM' || explanationJob?.message === 'Chưa cấu hình LLM') &&
            <p role="status">Chưa cấu hình LLM</p>}
        </section>
      </>}
      {internal && page === 1 && <>
        <section className="v3-panel"><h2>Dữ liệu và mục đích chia sẻ</h2>
          <div className="v3-controls"><label>Bộ dữ liệu<select value={seed} onChange={event => {setSeed(Number(event.target.value)); setPreview(undefined);}}>
            {(project?.seeds ?? []).map(value => <option key={value} value={value}>Minh Hòa v3 · seed {value}</option>)}</select></label>
            <label>Mục đích<input maxLength={250} value={purpose} onChange={event => setPurpose(event.target.value)} /></label>
            <label>Bên nhận<input maxLength={160} value={recipient} onChange={event => setRecipient(event.target.value)} /></label></div>
          {Boolean(project?.business_queries?.length) && <fieldset className="v3-purpose">
            <legend>Truy vấn cần cho mục đích chia sẻ</legend>
            {project?.business_queries?.map(query => <label key={query.id} className="v3-check">
              <input type="checkbox" checked={purposeQueries?.includes(query.id) ?? false} disabled={!canEdit}
                onChange={event => {
                  const checked = event.target.checked;
                  setPurposeQueries(old => checked ? [...(old ?? []), query.id] : (old ?? []).filter(id => id !== query.id));
                }} />
              {query.label}
            </label>)}
          </fieldset>}
          <button className="button primary" disabled={!canEdit || busy || !project?.seeds.includes(seed)} onClick={() => act('/configure', shareConfig)}>Lưu cấu hình</button>
        </section>
        <section className="v3-panel"><h2>Xem trước CSV v3</h2><p>Node gồm id, label, type, key_role. Cạnh gồm head, relation, tail.</p>
          <div className="v3-controls"><label>nodes.csv<input type="file" accept=".csv,text/csv" onChange={event => {setNodeFile(event.target.files?.[0]); setPreview(undefined);}} /></label>
            <label>triples.csv<input type="file" accept=".csv,text/csv" onChange={event => {setEdgeFile(event.target.files?.[0]); setPreview(undefined);}} /></label></div>
          <button className="button secondary" disabled={!canEdit || !nodeFile || !edgeFile} onClick={previewFiles}>Kiểm tra schema</button>
          {preview && <p role="status">{preview.nodes} node · {preview.triples} cạnh · {preview.matches_seed ? 'Khớp R(L3) của seed' : 'CSV hợp lệ, khác bản R(L3) của seed'}</p>}
          {preview?.version && <button className="button primary" disabled={!canEdit || busy} onClick={() => act('/configure', {...shareConfig, csv_version: preview.version})}>Dùng bộ CSV đã đối chiếu</button>}
        </section>
        <section className="v3-panel"><h2>Phân loại quan hệ</h2>
          <div className="v3-controls"><label>Quan hệ cần gợi ý<select value={labelRelation} onChange={e => setLabelRelation(e.target.value)}>
            {Object.keys(labels).map(relation => <option key={relation} value={relation}>{relations[relation] ?? relation}</option>)}
          </select></label><button className="button secondary" disabled={!canEdit || busy || labelJob?.status === 'queued' || !project?.seeds.includes(seed)}
            onClick={() => act('/llm/classify', {seed, relation: labelRelation})}>Gợi ý bằng LLM</button></div>
          {labelJob?.status === 'queued' && <p role="status">Evaluator đang phân loại.</p>}
          {labelMatches && labelJob?.result && <div role="status">
            <p>{modelLabel(labelJob.result)} · {labelJob.result.label === 'sensitive' ? 'Nhạy cảm' : 'Thông thường'} · {labelJob.result.reason}</p>
            <button className="button secondary" disabled={!canEdit || project?.definition?.relation_labels[labelRelation] === 'sensitive'}
              onClick={() => { const suggestion = labelJob.result; if (suggestion) setLabels(old => ({...old, [labelRelation]: suggestion.label})); }}>Chọn nhãn gợi ý</button>
          </div>}
          {labelMatches && labelJob?.message && <p role="status">{labelJob.message}</p>}
          <div className="v3-table"><table><thead><tr><th>Quan hệ</th><th>Gợi ý</th><th>Nhãn chọn</th></tr></thead><tbody>
            {Object.entries(labels).map(([relation, value]) => <tr key={relation}><td>{relations[relation] ?? relation}</td>
              <td>{project?.definition?.relation_labels[relation] === 'sensitive' ? 'Nhạy cảm' : 'Thông thường'}</td>
              <td><select aria-label={`Nhãn ${relations[relation] ?? relation}`} value={value} disabled={!canEdit || project?.definition?.relation_labels[relation] === 'sensitive'}
                onChange={event => setLabels(old => ({...old, [relation]: event.target.value}))}><option value="regular">Thông thường</option><option value="sensitive">Nhạy cảm</option></select></td></tr>)}
          </tbody></table></div>
          <button className="button primary" disabled={!canEdit || busy || !state?.configuration} onClick={() => act('/policy', {labels})}>Duyệt chính sách</button>
          {state?.policy && <p role="status">Đã duyệt {state.policy.version}</p>}
        </section>
      </>}
      {internal && page === 2 && <>
        <section className="v3-panel"><h2>Dựng bản phát hành mô phỏng</h2>{scenario}
          <button className="button primary" disabled={!canEdit || busy || !state?.policy} onClick={() => act('/build', scope)}>Dựng Knowledge Graph</button>
          <div className="v3-controls">
            <label>Quan hệ gán nhãn nhầm<select value={errorCorpus} onChange={event => setErrorCorpus(event.target.value)}>
              {Object.entries(errorLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select></label>
            <button className="button secondary" disabled={!canEdit || busy || !state?.policy} onClick={() => {
              const simulation = {...scope, level: errorCorpus};
              pickScope(simulation); void act('/build', simulation);
            }}>Mô phỏng lỗi gán nhãn</button>
          </div>
          {scope.level in errorLabels && <p role="status">Corpus mô phỏng · {errorLabels[scope.level]}</p>}
          <div className="v3-legend"><span className="v3-release-legend">● Bản phát hành · ANO_ là khóa ẩn danh</span>
            <span className="v3-public-legend">● KG công khai · PUB_ là hồ sơ công khai</span></div>
          {state?.graph?.status === 'ready' && <p role="status">Snapshot đã sẵn sàng · {state.graph.level} · e={state.graph.exposure}</p>}
          {state?.graph?.status === 'awaiting_evaluator' && <p role="status">Đang chờ evaluator dựng phiên bản từ chính sách đã chỉnh.</p>}
        </section>
        {evidence && <Viewer evidence={evidence} method={method} onCandidate={setCandidate} />}
      </>}
      {internal && page === 3 && <>
        <section className="v3-panel"><h2>Ô đánh giá</h2>{scenario}<div className="v3-controls">
          <label>Phương pháp<select value={method} onChange={event => setMethod(event.target.value)}>{(project?.methods ?? [method]).map(key => <option key={key} value={key}>{methodLabels[key]}</option>)}</select></label>
          <button className="button primary" disabled={busy || !canAuditScope} onClick={() => act('/audit')}>Ghi kết quả kiểm toán</button>
        </div><p>Chưa hiệu chỉnh ngưỡng rủi ro.</p></section>
        {assessment && <><Summary cell={assessment.metrics} method={method} />
          <section className="v3-panel v3-split"><div><h2>Kích thước tập ẩn danh</h2>
            <dl>{Object.entries(assessment.metrics.anonymity).map(([range, count]) => <div key={range}><dt>{range} ứng viên</dt><dd>{count}</dd></div>)}</dl></div>
            <div><Curves trend={assessment.trend} metric="rho" />
            <Curves trend={assessment.trend} metric="utility" /></div></section>
          <section className="v3-panel"><h2>Hồ sơ cần rà soát</h2><p>Điểm và margin là tín hiệu xếp hạng. Tỷ lệ xác nhận được tính offline.</p>
            <div className="v3-table"><table><thead><tr><th>Mã che</th><th>Ứng viên</th><th>Margin</th><th>Tập ẩn danh</th><th>Đồng thuận</th></tr></thead><tbody>
              {assessment.rows.map(row => <tr key={row.target}><td><button className="v3-link" onClick={() => {setTarget(row.target); setCandidate(undefined); switchPage(4);}}>{row.target}</button></td>
                <td>{row.prediction ?? '—'}</td><td>{number(row.score_margin)}</td><td>{row.anonymity_size}</td><td>{row.agreement} phương pháp</td></tr>)}
            </tbody></table></div></section>
        </>}
      </>}
      {internal && page === 4 && evidence && <>
        <section className="v3-panel"><h2>{evidence.target} · {evidence.candidate ?? 'Chưa có ứng viên'}</h2>
          <div className="v3-controls"><label>Ứng viên đầu bảng<select value={evidence.candidate ?? ''} onChange={event => setCandidate(event.target.value)}>
            {[...new Set([evidence.candidate, ...(evidence.methods[method]?.ranking ?? []).map(row => row.candidate)].filter(Boolean))].map(id => <option key={id} value={id!}>{id}</option>)}
          </select></label><label>Tệp danh tính chỉ đọc trong trình duyệt<input type="file" accept=".json,application/json" onChange={event => loadIdentity(event.target.files?.[0])} /></label>
            <button className="button secondary" disabled={!identity} onClick={() => setShowIdentity(value => !value)}>{showIdentity ? 'Ẩn danh tính thật' : 'Hiện danh tính thật'}</button></div>
          {showIdentity && identity && <p role="status">{identity.target} · {identity.name}</p>}
        </section>
        <Viewer evidence={evidence} method={method} onCandidate={setCandidate} />
        <section className="v3-panel v3-split"><div><h2>Bằng chứng đường đi</h2>
          {evidence.paths.length ? <ol>{evidence.paths.map((path, index) => <li key={index}>{path.nodes.join(' → ')} {path.hubs.length > 0 && <strong>· Qua hub</strong>}</li>)}</ol> : <p>Chưa tìm thấy đường trong phạm vi k.</p>}
          <p>Thuộc tính khớp {evidence.matched.length} · Mâu thuẫn {evidence.conflicts.map(key => relations[key] ?? key).join(', ') || '—'}</p>
          <details><summary>Tập ẩn danh gồm {evidence.anonymity_size} ứng viên</summary><p>{evidence.anonymous_candidates.join(', ') || 'Tập rỗng'}</p></details>
        </div><div><h2>Thông tin nhạy cảm sẽ lộ nếu liên kết đúng</h2>
          <p>{evidence.label ?? evidence.candidate ?? 'Ứng viên'} ⇐ {evidence.target}</p>
          <ul>{evidence.sensitive.map(item => <li key={`${item.relation}-${item.value}`}>{relations[item.relation] ?? item.relation} · {item.value}</li>)}</ul>
          <p>Các đường đi là tín hiệu cần rà soát.</p>
          <button className="button secondary" disabled={busy || !evidence.candidate || explanationJob?.status === 'queued'}
            onClick={() => act('/llm/explain', {seed: activeSeed, ...scope, method, target: evidence.target, candidate: evidence.candidate})}>Giải thích bằng LLM</button>
          {explanationJob?.status === 'queued' && <p role="status">Evaluator đang kiểm tra trích dẫn.</p>}
          {explanationMatches && explanationJob?.result && <div role="status"><p>{modelLabel(explanationJob.result)} · {explanationJob.result.summary}</p>
            <ul>{explanationJob.result.evidence.map(row => <li key={row.line}>[{row.line}] {row.triple.join(' · ')}</li>)}</ul>
          </div>}
          {explanationMatches && explanationJob?.message && <p role="status">{explanationJob.message}</p>}
        </div></section>
      </>}
      {internal && page === 4 && (scope.k === 2
        ? <RiskSources report={riskSources} labels={relations} methodLabels={methodLabels} queries={queryLabels}
            busy={busy || waiting} onSelect={choice => act('/propose', {strategy: 'ranked', choice})}
            onGreedy={() => act('/propose', {strategy: 'greedy'})} />
        : <section className="v3-panel"><h2>Rủi ro theo nguồn</h2><p>Chọn k = 2 để xem phân tích nguồn.</p></section>)}
      {internal && page === 4 && <section className="v3-panel"><h2>Đề xuất giảm thiểu</h2>
        <div className="v3-controls"><label>Biện pháp<select value={strategy} onChange={event => setStrategy(event.target.value)}>
          {Object.entries(strategies).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label><button className="button secondary" disabled={busy || waiting || !state?.audit || strategy === 'relabel' && !errorLabels[state?.graph?.level ?? '']}
          onClick={() => act('/propose', {strategy})}>Tạo đề xuất</button></div>
        {state?.proposal?.status === 'pending_evaluator' && <p role="status">Evaluator đang chuẩn bị đề xuất từ ô đã kiểm toán.</p>}
        {state?.proposal?.message && <p role="status">{state.proposal.message}</p>}
        {state?.proposal?.status === 'proposed' && <><p>{strategies[state.proposal.strategy] ?? 'Chuỗi can thiệp'} · {state.proposal.count} fact đề xuất sửa</p>
          {state.proposal.stop === 'gate_met' && <p>Chuỗi thử nghiệm đạt ngưỡng cổng phát hành.</p>}
          {state.proposal.stop === 'no_further_improvement' && <p>Các lựa chọn còn lại không giảm thêm vi phạm informative.</p>}
          <ul>{state.proposal.summary?.map(row => <li key={row.relation}>{relations[row.relation] ?? row.relation} · {row.count}. {row.reason}</li>)}</ul>
          <button className="button primary" disabled={!canEdit || busy || !state.proposal.count || Boolean(state.approval)} onClick={() => act('/approve-mitigation')}>Duyệt giảm thiểu</button></>}
        {state?.approval && <p role="status">Đã phê duyệt. Mở Báo cáo và phát hành để kiểm toán lại.</p>}
      </section>}
      {internal && page === 5 && <>
        <section className="v3-panel"><h2>Kết quả và phê duyệt</h2>
          <p>{state?.approval ? `Đã duyệt giảm thiểu · ${state.approval.actor}` : 'Cần phê duyệt một đề xuất giảm thiểu trước khi kiểm toán lại.'}</p>
          <button className="button primary" disabled={!state?.approval || busy || waiting || Boolean(state.publication)} onClick={() => act('/reaudit')}>Kiểm toán lại</button>
          {state?.reaudit?.status === 'pending_evaluator' && <p role="status">Evaluator đang kiểm toán lại đúng ô đã chọn.</p>}
        </section>
        {state?.reaudit?.metrics && state.audit && <section className="v3-panel"><h2>So sánh trước và sau</h2>
          <div className="v3-table"><table><thead><tr><th>Chỉ số</th><th>Trước</th><th>Sau</th></tr></thead><tbody>
            {[
              ['Vi phạm strict', state.audit.metrics.violations.strict.count, state.reaudit.metrics.violations.strict.count],
              ['Vi phạm informative', state.audit.metrics.violations.informative.count, state.reaudit.metrics.violations.informative.count],
              ['Tái định danh xác nhận ρ · RA', percent(state.audit.metrics.methods.resource_allocation.rho), percent(state.reaudit.metrics.methods.resource_allocation.rho)],
              ['Lộ thuộc tính qua liên kết · RA', state.audit.metrics.sensitive_exposure.by_linkage.resource_allocation.attributes, state.reaudit.metrics.sensitive_exposure.by_linkage.resource_allocation.attributes],
              ['Lộ thuộc tính qua đồng nhất xác nhận', state.audit.metrics.sensitive_exposure.homogeneity.confirmed_identity_attributes, state.reaudit.metrics.sensitive_exposure.homogeneity.confirmed_identity_attributes],
              ['Fact thường còn nguyên', percent(state.audit.metrics.utility.retained_ordinary_fraction), percent(state.reaudit.metrics.utility.retained_ordinary_fraction)],
              ['Trung vị sai số truy vấn', percent(state.audit.metrics.utility.median_relative_error), percent(state.reaudit.metrics.utility.median_relative_error)],
            ].map(([label, before, after]) => <tr key={String(label)}><td>{label}</td><td>{before}</td><td>{after}</td></tr>)}
          </tbody></table></div>
          <div className="v3-controls"><button className="button secondary" onClick={() => download('/report/html', 'minh-hoa-privacy-risk.html')}>Tải báo cáo HTML</button>
            <button className="button secondary" disabled={state.reaudit.pdf !== 'ready'} onClick={() => download('/report/pdf', 'minh-hoa-privacy-risk.pdf')}>Tải báo cáo PDF</button></div>
        </section>}
        {state?.reaudit?.gate && <section className="v3-panel"><h2>Cổng phát hành</h2>
          <ul className="v3-steps">{Object.entries(state.reaudit.gate.checks).map(([key, passed]) => <li key={key}><strong>{gateLabels[key]}</strong><span>{passed ? 'Đạt' : 'Chưa đạt'}</span></li>)}</ul>
          <button className="button primary" disabled={!canEdit || busy || !state.reaudit.gate.passed || Boolean(state.publication)} onClick={() => act('/publish')}>Phát hành</button>
          {state.publication && <p role="status">Đã phát hành {state.publication.version.slice(0, 16)}</p>}
        </section>}
        <section className="v3-panel"><h2>Nhật ký kiểm toán</h2><div className="v3-table"><table>
          <thead><tr><th>Phiên bản thao tác</th><th>Vai trò</th><th>Hành động</th><th>Thời điểm</th></tr></thead><tbody>
            {events.map(event => <tr key={event.revision}><td>{event.revision}</td><td>{event.actor}</td><td>{eventLabels[event.action] ?? event.action}</td><td>{new Date(event.occurred_at).toLocaleString('vi-VN')}</td></tr>)}
          </tbody></table></div></section>
      </>}
    </main></div>
  </div>;
}
