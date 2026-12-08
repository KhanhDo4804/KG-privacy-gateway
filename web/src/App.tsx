import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Activity, ArrowDown, ArrowLeft, ArrowRight, ArrowUpRight, ChevronLeft, ChevronRight, CircleHelp, Database, Download, Eye, FlaskConical, GitBranch, Info, Layers3, Link2, LoaderCircle, Network, Search, ShieldCheck, SlidersHorizontal, Users, X } from 'lucide-react';
import Graph from './Graph';
import TwoKeyCompany from './TwoKeyCompany';
import { useIdentityPresentation } from './IdentityReveal';
import { type AuditData, type AuditRow, type Catalog, type ExplorerData, decisions, displayLabel, getJson, number, percent, query, shortId } from './api';

function useApi<T>(path: string | null) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    if (!path) { setData(undefined); setLoading(false); return; }
    const controller = new AbortController();
    setLoading(true); setError(''); setData(undefined);
    getJson<T>(path, controller.signal).then(result => {
      if (!controller.signal.aborted) { setData(result); setLoading(false); }
    }).catch(err => { if (!controller.signal.aborted) { setError(err.message); setLoading(false); } });
    return () => controller.abort();
  }, [path, reload]);
  return { data, error, loading, retry: () => setReload(value => value + 1) };
}

function useDebounce(value: string) {
  const [delayed, setDelayed] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDelayed(value), 250);
    return () => clearTimeout(timer);
  }, [value]);
  return delayed;
}

interface Route { view: 'audit' | 'explorer'; dataset: string; corpus: string; method: string; subject_type: string; target: string; candidate: string }
const initial: Route = { view: 'audit', dataset: '', corpus: '15', method: 'resource_allocation', subject_type: '', target: '', candidate: '' };
const corpusLabels: Record<string, string> = {
  '00': '0% · Không lỗi', '05': '5% · Ngẫu nhiên', '10': '10% · Ngẫu nhiên',
  '15': '15% · Ngẫu nhiên', '15_nested': '15% · Giữ lỗi từ mức 10%',
  systematic_project: 'Lỗi theo dự án',
};

function corpusLabel(id: string) { return corpusLabels[id] || id; }
function readRoute(): Route {
  const [path, search] = window.location.hash.slice(1).split('?');
  const values = Object.fromEntries(new URLSearchParams(search || ''));
  return { ...initial, ...values, view: path === '/explorer' && values.target ? 'explorer' : 'audit' } as Route;
}
function Badge({ decision }: { decision: string }) {
  return <span className={`status-badge ${decision}`}><i />{decisions[decision] || decision}</span>;
}
function Empty({ title, children }: { title: string; children: ReactNode }) {
  return <div className="empty-state"><Search size={26} strokeWidth={1.5} /><h3>{title}</h3><div>{children}</div></div>;
}
function Loading({ detail = 'Đang tải kết quả…' }: { detail?: string }) {
  return <div className="loading-state" role="status"><LoaderCircle className="spin" size={24} /><p>{detail}</p></div>;
}
function ErrorPanel({ error, retry }: { error: string; retry: () => void }) {
  return <div className="error-panel" role="alert"><Info size={22} /><div><strong>Chưa tải được dữ liệu</strong><p>{error}</p></div><button className="button secondary" onClick={retry}>Thử lại</button></div>;
}
function Dialog({ title, children, onClose, wide = false }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} aria-label={title} className={`dialog ${wide ? 'wide' : ''}`} onClose={onClose} onClick={event => { if (event.target === ref.current) onClose(); }}>
    <div className="dialog-heading"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng hộp thoại"><X size={20} /></button></div>
    {children}
  </dialog>;
}

function LegacyApp() {
  const [route, setRoute] = useState<Route>(readRoute);
  const [modal, setModal] = useState<'help' | null>(null);
  const [q, setQ] = useState('');
  const delayedQ = useDebounce(q);
  const [decision, setDecision] = useState('all');
  const [correctness, setCorrectness] = useState('all');
  const [sensitive, setSensitive] = useState('');
  const [minDegree, setMinDegree] = useState(0);
  const [sort, setSort] = useState('margin_desc');
  const [page, setPage] = useState(1);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [explanationTab, setExplanationTab] = useState<'evidence' | 'methods'>('evidence');
  const catalog = useApi<Catalog>('/api/datasets');
  const selectedDataset = catalog.data?.datasets.find(dataset => dataset.id === route.dataset);
  const selectedMethod = catalog.data?.methods.find(method => method.id === route.method);
  const filterArgs = { dataset: route.dataset, corpus: route.corpus, method: route.method, subject_type: route.subject_type,
    q: delayedQ, decision, correctness, min_degree: minDegree, sensitive, sort };
  const audit = useApi<AuditData>(catalog.data && route.dataset && route.view === 'audit' ? `/api/audit?${query({ ...filterArgs, page, page_size: 15 })}` : null);
  const explorer = useApi<ExplorerData>(catalog.data && route.dataset && route.view === 'explorer' && route.target ? `/api/explorer?${query({ dataset: route.dataset, corpus: route.corpus, target: route.target, method: route.method, candidate: route.candidate })}` : null);
  const methodResult = explorer.data?.methods.find(method => method.id === route.method);
  const presentation = useIdentityPresentation(explorer.data,
    JSON.stringify([route.view, route.dataset, route.corpus, route.target, route.method, route.candidate, explorer.data?.context.graph_hash]));
  const activeFilters = Number(decision !== 'all') + Number(correctness !== 'all') + Number(sensitive !== '') + Number(minDegree > 0);

  useEffect(() => {
    const handler = () => setRoute(readRoute());
    window.addEventListener('popstate', handler); window.addEventListener('hashchange', handler);
    return () => { window.removeEventListener('popstate', handler); window.removeEventListener('hashchange', handler); };
  }, []);
  useEffect(() => {
    const { view, ...values } = route;
    window.history.replaceState({}, '', `#/${view}?${query(values)}`);
  }, [route]);
  useEffect(() => {
    if (!catalog.data?.datasets.length) return;
    const dataset = catalog.data.datasets.find(item => item.id === route.dataset)
      || catalog.data.datasets.find(item => item.id === catalog.data!.default_dataset)
      || catalog.data.datasets[0];
    const corpus = dataset.corpora.some(item => item.id === route.corpus) ? route.corpus : dataset.corpora[0]?.id;
    const subjectType = dataset.subject_types.some(item => item.id === route.subject_type)
      ? route.subject_type : dataset.subject_types[0]?.id;
    if (route.dataset !== dataset.id || route.corpus !== corpus || route.subject_type !== subjectType) {
      setRoute(value => ({ ...value, dataset: dataset.id, corpus, subject_type: subjectType,
        view: value.dataset && value.dataset !== dataset.id ? 'audit' : value.view,
        target: value.dataset === dataset.id ? value.target : '', candidate: '' }));
    }
  }, [catalog.data, route.dataset, route.corpus, route.subject_type]);
  useEffect(() => { setPage(1); }, [delayedQ, decision, correctness, minDegree, sensitive, sort, route.dataset, route.corpus, route.method, route.subject_type]);

  function navigate(changes: Partial<Route>, push = false) {
    const next = { ...route, ...changes };
    if (push) {
      const { view, ...values } = next;
      window.history.pushState({}, '', `#/${view}?${query(values)}`);
    }
    setRoute(next);
  }
  function openSubject(row: AuditRow) {
    navigate({ view: 'explorer', target: row.target, candidate: '' }, true);
    setExplanationTab('evidence');
  }
  function resetFilters() { setQ(''); setDecision('all'); setCorrectness('all'); setSensitive(''); setMinDegree(0); setSort('margin_desc'); setPage(1); }

  return <div className="app-shell demo-simple">
    <aside className="sidebar">
      <a className="brand" href="#/audit" onClick={event => { event.preventDefault(); navigate({ view: 'audit' }); }} aria-label="Về trang kiểm tra rủi ro">
        <div className="brand-mark"><Network size={28} strokeWidth={1.8} /></div><div><strong>Dữ liệu ẩn danh</strong></div>
      </a>
      <nav aria-label="Điều hướng chính">
        <a className="nav-item" href="#/company"><FilesIcon /><span>Công ty Minh Hòa</span></a>
        <button className={route.view === 'audit' ? 'nav-item active' : 'nav-item'} aria-current={route.view === 'audit' ? 'page' : undefined} aria-label="Kiểm tra rủi ro" title="Kiểm tra rủi ro" onClick={() => navigate({ view: 'audit' })}>
          <ShieldCheck size={19} /><span>Kiểm tra rủi ro</span>
        </button>
        <button className={route.view === 'explorer' ? 'nav-item active' : 'nav-item'} aria-current={route.view === 'explorer' ? 'page' : undefined} aria-label="Xem bằng chứng" title={route.target ? 'Xem bằng chứng' : 'Chọn một đối tượng trong bảng kết quả để xem bằng chứng'} disabled={!route.target} onClick={() => navigate({ view: 'explorer' })}>
          <Network size={19} /><span>Xem bằng chứng</span>
        </button>
      </nav>
    </aside>

    <div className="main-shell">
      <main>
        <div className="page-heading">
          <h1>{route.view === 'audit' ? 'Kiểm tra rủi ro' : 'Xem bằng chứng'}</h1>
          <div className="heading-actions">
            <button className="button secondary" onClick={() => setModal('help')}><CircleHelp size={16} /> Hướng dẫn</button>
            {route.view === 'audit' && <a className="button primary" href={`/api/audit/export.csv?${query(filterArgs)}`} download><Download size={16} /> Xuất CSV</a>}
          </div>
        </div>

        {catalog.error ? <ErrorPanel error={catalog.error} retry={catalog.retry} /> : !catalog.data ? <Loading detail="Đang tải bộ dữ liệu…" /> : <>
          <section className="scope-bar" aria-label="Phạm vi kiểm tra">
            <div className="scope-field dataset-field"><Database size={18} /><div>
              <label htmlFor="dataset-select">BỘ DỮ LIỆU</label>
              <select id="dataset-select" value={route.dataset} onChange={event => {
                const dataset = catalog.data!.datasets.find(item => item.id === event.target.value)!;
                resetFilters();
                navigate({ dataset: dataset.id, subject_type: dataset.subject_types[0].id,
                  corpus: dataset.corpora.some(item => item.id === route.corpus) ? route.corpus : dataset.corpora[0].id,
                  target: '', candidate: '', view: 'audit' });
              }}>{catalog.data.datasets.map(dataset => <option key={dataset.id} value={dataset.id}>{dataset.label}</option>)}</select>
            </div></div>
            <div className="scope-field"><Layers3 size={18} /><div>
              <label htmlFor="corpus-select">MỨC LỖI</label>
              <select id="corpus-select" value={route.corpus} onChange={event => navigate({ corpus: event.target.value, target: '', candidate: '', view: 'audit' })}>
                {selectedDataset?.corpora.map(corpus => <option key={corpus.id} value={corpus.id}>{corpusLabel(corpus.id)}</option>)}
              </select>
            </div></div>
            <div className="scope-field"><Activity size={18} /><div>
              <label htmlFor="method-select">PHƯƠNG PHÁP</label>
              <select id="method-select" value={route.method} onChange={event => navigate({ method: event.target.value, candidate: '' })}>
                <optgroup label="Phương pháp phân tích">{catalog.data.methods.filter(method => method.kind === 'attack').map(method => <option key={method.id} value={method.id}>{method.label}</option>)}</optgroup>
                <optgroup label="Phương pháp đối chứng">{catalog.data.methods.filter(method => method.kind === 'control').map(method => <option key={method.id} value={method.id}>{method.label}</option>)}</optgroup>
              </select>
            </div></div>
            <div className="scope-field"><Users size={18} /><div>
              <label htmlFor="subject-select">NHÓM ĐỐI TƯỢNG</label>
              <select id="subject-select" value={route.subject_type} onChange={event => {
                resetFilters(); navigate({ subject_type: event.target.value, target: '', candidate: '', view: 'audit' });
              }}>{selectedDataset?.subject_types.map(type => <option key={type.id} value={type.id}>{type.id === 'person' ? 'Người' : type.label}</option>)}</select>
            </div></div>
          </section>
          <div className="reading-note"><Info size={17} /><p>{presentation.identity
            ? 'Đang xem đáp án từ mapping gốc. Điểm số và dự đoán của phương pháp giữ nguyên.'
            : 'Ứng viên là dự đoán, chưa phải danh tính được xác nhận.'}</p></div>
          {route.dataset === 'fb15k_237' && <p className="reading-note">Trong FB15k-237, IND_ là mã người của bài báo.</p>}

          {route.view === 'audit' ? <>
            <section className="metric-grid" aria-label="Thống kê kiểm tra">
              <Metric title="Tổng đối tượng" value={number(audit.data?.metrics.subjects, 0)} icon={<Users size={18} />} note="Trong nhóm đang chọn" />
              <Metric title="Có dự đoán" value={number(audit.data?.metrics.answered, 0)} icon={<Link2 size={18} />} note={audit.data ? `${percent(audit.data.metrics.coverage)} tổng số${route.method.startsWith('random_') ? ' · Chọn ngẫu nhiên' : ''}` : '—'} accent="green" />
              <Metric title="Chưa xác định" value={number(audit.data?.metrics.abstained, 0)} icon={<GitBranch size={18} />} note="Hòa điểm hoặc không có tín hiệu" accent="amber" />
              <Metric title="Tỷ lệ nối đúng" value={percent(audit.data?.metrics.rho)} icon={<FlaskConical size={18} />} note={audit.data?.metrics.hits !== null && audit.data?.metrics.hits !== undefined ? `${number(audit.data.metrics.hits, 0)} / ${number(audit.data.metrics.subjects, 0)} đối tượng · Đối chiếu đáp án` : 'Chưa có kết quả đánh giá'} accent="violet" />
            </section>

            <section className="audit-table-card">
              <div className="table-title"><div><h2>Kết quả <span>{number(audit.data?.total, 0)}</span></h2><p>Chọn một dòng để xem bằng chứng.</p></div></div>
              <div className="table-toolbar">
                <div className="search-box"><Search size={17} /><input aria-label="Tìm mã ẩn danh hoặc ứng viên" placeholder="Tìm mã ẩn danh hoặc ứng viên…" value={q} onChange={event => setQ(event.target.value)} />{q && <button aria-label="Xóa tìm kiếm" onClick={() => setQ('')}><X size={14} /></button>}</div>
                <select className="status-filter" aria-label="Lọc trạng thái" value={decision} onChange={event => setDecision(event.target.value)}>
                  <option value="all">Tất cả trạng thái</option><option value="predicted">Có dự đoán</option><option value="tie">Hòa điểm</option><option value="no_signal">Không có tín hiệu</option>
                </select>
                <button className={`button filter-button ${filtersOpen || activeFilters ? 'active' : ''}`} onClick={() => setFiltersOpen(!filtersOpen)} aria-expanded={filtersOpen}><SlidersHorizontal size={16} /> Bộ lọc {activeFilters > 0 && <span>{activeFilters}</span>}</button>
                <label className="sort-control"><ArrowDown size={15} /><select aria-label="Sắp xếp kết quả" value={sort} onChange={event => setSort(event.target.value)}>
                  <option value="margin_desc">Chênh lệch điểm giảm dần</option><option value="margin_asc">Chênh lệch điểm tăng dần</option><option value="degree_desc">Nhiều kết nối trước</option><option value="id">Theo mã ẩn danh</option>
                </select></label>
              </div>
              {filtersOpen && <div className="expanded-filters">
                <label>Kết quả dự đoán<select value={correctness} onChange={event => setCorrectness(event.target.value)}>
                  <option value="all">Tất cả</option><option value="correct">Dự đoán đúng</option><option value="incorrect">Dự đoán sai</option>
                </select></label>
                <label>Thông tin nhạy cảm<select value={sensitive} onChange={event => setSensitive(event.target.value)}><option value="">Tất cả</option>{audit.data?.facets.sensitive_relations.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
                <label>Số kết nối tối thiểu<select value={minDegree} onChange={event => setMinDegree(Number(event.target.value))}>{[0, 2, 5, 10, 20].map(value => <option key={value} value={value}>{value === 0 ? 'Không giới hạn' : `Từ ${value} kết nối`}</option>)}</select></label>
                <button onClick={resetFilters}>Đặt lại bộ lọc</button>
              </div>}
              {correctness !== 'all' && <p className="correctness-note">Đang lọc theo đáp án đối chiếu. Chỉ tính đối tượng có dự đoán; các số thống kê phía trên vẫn tính cho toàn bộ nhóm.</p>}
              {audit.error ? <ErrorPanel error={audit.error} retry={audit.retry} /> : audit.loading ? <Loading /> : !audit.data?.rows.length ? <Empty title="Không có đối tượng phù hợp">Thử thay đổi tìm kiếm hoặc bộ lọc.<button className="button secondary" onClick={resetFilters}>Đặt lại bộ lọc</button></Empty> : <>
                <div className="table-scroll"><table className="audit-table">
                  <thead><tr><th>Mã ẩn danh</th><th>Trạng thái</th><th>Ứng viên</th><th title="Chênh lệch điểm giữa hai ứng viên đứng đầu">Chênh lệch điểm</th><th>Số kết nối</th><th>Thông tin nhạy cảm</th><th><span className="sr-only">Chi tiết</span></th></tr></thead>
                  <tbody>{audit.data.rows.map(row => <tr key={row.target} onClick={() => openSubject(row)}>
                    <td><button className="subject-link" onClick={event => { event.stopPropagation(); openSubject(row); }} title={row.target}><span className="subject-mark"><ShieldCheck size={14} /></span><span>{shortId(row.target)}</span></button></td>
                    <td><Badge decision={row.decision} /></td>
                    <td className="mono candidate-cell" title={row.prediction || ''}>{row.prediction ? shortId(row.prediction) : <span className="muted">Chưa xác định</span>}</td>
                    <td><span className="score-value">{number(row.score_margin)}</span></td>
                    <td><span className="degree"><GitBranch size={13} />{row.degree}</span></td>
                    <td><div className="sensitive-tags">{row.sensitive_relations.slice(0, 2).map(relation => <span key={relation.id}>{relation.label}</span>)}{row.sensitive_relations.length > 2 && <span>+{row.sensitive_relations.length - 2}</span>}</div></td>
                    <td><ArrowUpRight className="row-arrow" size={17} /></td>
                  </tr>)}</tbody>
                </table></div>
                <div className="table-footer">
                  <span>{(audit.data.page - 1) * audit.data.page_size + 1}–{Math.min(audit.data.page * audit.data.page_size, audit.data.total)} / {number(audit.data.total, 0)} đối tượng</span>
                  <div><button aria-label="Trang trước" disabled={page <= 1} onClick={() => setPage(value => value - 1)}><ChevronLeft size={17} /></button><span>Trang <strong>{page}</strong> / {audit.data.total_pages}</span><button aria-label="Trang sau" disabled={page >= audit.data.total_pages} onClick={() => setPage(value => value + 1)}><ChevronRight size={17} /></button></div>
                </div>
              </>}
            </section>
          </> : <>
            <div className="explorer-topline"><button className="back-link" onClick={() => navigate({ view: 'audit' }, true)}><ArrowLeft size={16} /> Quay lại danh sách</button></div>
            {explorer.error ? <ErrorPanel error={explorer.error} retry={explorer.retry} /> : explorer.loading || !explorer.data ? <Loading detail="Đang tải đồ thị và ứng viên…" /> : <>
              <section className="subject-banner">
                <div className="large-subject-icon"><ShieldCheck size={24} /></div>
                <div className="subject-banner-name"><span>{presentation.identity ? 'ĐỐI TƯỢNG ĐÃ ĐỐI CHIẾU' : 'MÃ ẨN DANH'}</span><h2 title={route.target}>{presentation.label(route.target)}</h2><small>{explorer.data.subject.degree} kết nối · {explorer.data.context.candidate_count} ứng viên</small></div>
                <div className="subject-banner-status"><Badge decision={methodResult?.decision || 'not_available'} /><span>{selectedMethod?.label}</span></div>
                <div className="subject-banner-margin"><span>CHÊNH LỆCH ĐIỂM</span><strong>{number(methodResult?.score_margin, 6)}</strong></div>
              </section>
              {presentation.panel}
              <div className="explorer-layout">
                <div className="explorer-main">
                  <Graph data={presentation.viewData!} onCandidate={candidate => navigate({ candidate })} />
                  <section className="explanation-card">
                    <div className="explanation-tabs" role="tablist" aria-label="Chi tiết bằng chứng">
                      <button role="tab" aria-selected={explanationTab === 'evidence'} aria-controls="evidence-panel" id="evidence-tab" className={explanationTab === 'evidence' ? 'active' : ''} onClick={() => setExplanationTab('evidence')}><GitBranch size={16} /> Bằng chứng</button>
                      <button role="tab" aria-selected={explanationTab === 'methods'} aria-controls="methods-panel" id="methods-tab" className={explanationTab === 'methods' ? 'active' : ''} onClick={() => setExplanationTab('methods')}><Layers3 size={16} /> So sánh phương pháp</button>
                    </div>
                    {explanationTab === 'evidence' ? <div id="evidence-panel" role="tabpanel" aria-labelledby="evidence-tab"><Evidence data={presentation.viewData!} /></div> : <div className="method-comparison" id="methods-panel" role="tabpanel" aria-labelledby="methods-tab">
                      <p>Chọn phương pháp để xem kết quả tương ứng.</p>
                      <div className="table-scroll"><table><thead><tr><th>Phương pháp</th><th>Ứng viên dự đoán</th><th>Chênh lệch điểm</th><th>Trạng thái</th></tr></thead>
                        <tbody>{explorer.data.methods.map(method => <tr key={method.id} className={method.id === route.method ? 'selected' : ''}>
                          <td><button onClick={() => navigate({ method: method.id, candidate: '' })}>{method.label}</button></td>
                          <td title={method.prediction || ''}>{presentation.label(method.prediction)}</td><td>{number(method.score_margin, 6)}</td><td><Badge decision={method.decision} /></td>
                        </tr>)}</tbody>
                      </table></div>
                    </div>}
                  </section>
                </div>
                <aside className="explorer-aside">
                  <section className="ranking-card">
                    <div className="panel-heading"><h2>Ứng viên</h2><span className="small-count">{methodResult?.ranking.length || 0}</span></div>
                    <p className="ranking-intro">Chọn ứng viên để xem kết nối.</p>
                    {methodResult?.ranking.length ? <div className="ranking-list">{methodResult.ranking.map((item, i) => <button key={item.candidate} aria-pressed={explorer.data!.selected_candidate === item.candidate} className={explorer.data!.selected_candidate === item.candidate ? 'selected' : ''} onClick={() => navigate({ candidate: item.candidate })}>
                      <span className="rank-number">{i + 1}</span><div><strong title={item.candidate}>{presentation.label(item.candidate)}</strong></div><span className="rank-score">{number(item.score, 6)}</span>{explorer.data!.selected_candidate === item.candidate && <Eye size={14} aria-label="Ứng viên đang xem" />}
                    </button>)}</div> : <div className="unranked-candidate">
                      {explorer.data.selected_candidate && <strong title={explorer.data.selected_candidate}>{presentation.label(explorer.data.selected_candidate)}</strong>}
                      <p>Phương pháp này không có bảng điểm.</p>
                    </div>}
                    {(methodResult?.decision === 'tie' || methodResult?.decision === 'no_signal') && <div className="ranking-bottom"><Info size={14} /><span>{methodResult.decision === 'tie' ? `${methodResult.top_ties} ứng viên cùng điểm cao nhất.` : 'Không có ứng viên đạt điểm dương.'}</span></div>}
                  </section>
                  <section className="sensitive-card">
                    <div className="panel-heading"><h2>Thông tin nhạy cảm</h2><ShieldCheck size={18} /></div>
                    {explorer.data.evidence.sensitive_facts.length ? explorer.data.evidence.sensitive_facts.map((fact, i) => <div className="sensitive-fact" key={`${fact.relation}-${i}`}><span>{fact.label}</span><strong>{displayLabel(fact.value_label)}</strong></div>) : <p className="small-note">Không có thông tin trong phạm vi này.</p>}
                  </section>
                  {explorer.data.curation.annotated && <section className="annotation-note"><div><span className="red-dash" /><strong>Cạnh đỏ</strong></div><p>Quan hệ được chuyển khi tạo dữ liệu lỗi. Chỉ dùng để minh họa.</p></section>}
                </aside>
              </div>
            </>}
          </>}
        </>}
      </main>
    </div>

    {modal === 'help' && <Dialog title="Hướng dẫn" onClose={() => setModal(null)}>
      <div className="help-content">
        <h3>Cách xem demo</h3>
        <ol><li>Chọn dữ liệu, mức lỗi, phương pháp và nhóm đối tượng.</li><li>Mở một dòng trong bảng kết quả.</li><li>Chọn ứng viên, xem đồ thị và so sánh phương pháp.</li></ol>
        <h3>Đọc kết quả</h3>
        <div><Badge decision="predicted" /><p>Một ứng viên đứng đầu duy nhất với điểm dương. Với phương pháp ngẫu nhiên, đây là kết quả lấy mẫu.</p></div>
        <div><Badge decision="tie" /><p>Nhiều ứng viên cùng điểm cao nhất nên chưa chọn được một người.</p></div>
        <div><Badge decision="no_signal" /><p>Không có ứng viên đạt điểm dương theo phương pháp đang chọn.</p></div>
        <h3>Điểm số và kết nối</h3>
        <p><strong>Chênh lệch điểm (margin)</strong> là điểm của ứng viên thứ nhất trừ ứng viên thứ hai, không phải xác suất. Các phương pháp có thang điểm khác nhau.</p>
        <p><strong>Tỷ lệ nối đúng (ρ)</strong> là số dự đoán đúng chia tổng đối tượng, được đối chiếu đáp án trước khi trình diễn. Bộ lọc chỉ thay đổi bảng và CSV; bốn số liệu phía trên tính cho toàn bộ nhóm đang chọn.</p>
        <p><strong>Số kết nối</strong> là số hàng xóm khác nhau trên đồ thị. <strong>Điểm kết nối chung (anchor)</strong> là nút nối với cả mã ẩn danh và ứng viên.</p>
        <h3>Dữ liệu lỗi và ca trình diễn</h3>
        <p><strong>Lỗi MOVE</strong> là chuyển một quan hệ từ mã định danh sang mã ẩn danh. Bản 15% giữ lỗi từ mức 10% dùng lại các lỗi của bản 10%, rồi thêm lỗi mới.</p>
        <p>Cạnh đỏ là chú thích chuẩn bị trước, không tham gia tính điểm. Các ca trình diễn được chọn để giải thích kết quả, không đại diện cho toàn bộ dữ liệu.</p>
        <p>Đồ thị chỉ hiển thị một phần kết nối. Không tìm thấy đường đi trong phần này chưa có nghĩa dữ liệu đã an toàn. Thông tin nhạy cảm đang gắn với mã ẩn danh, chưa được xác nhận thuộc về ứng viên.</p>
      </div>
    </Dialog>}
  </div>;
}

function Metric({ title, value, icon, note, accent = '' }: { title: string; value: string; icon: ReactNode; note: string; accent?: string }) {
  return <article className={`metric-card ${accent}`}><div className="metric-top"><span>{title}</span><i>{icon}</i></div><strong>{value}</strong><small>{note}</small></article>;
}

function Evidence({ data }: { data: ExplorerData }) {
  const labels = new Map(data.graph.nodes.map(node => [node.id, node.label]));
  const total = data.evidence.anchor_count ?? data.evidence.anchors.length;
  return <div className="evidence-content">
    <div className="evidence-summary"><div className="evidence-icon"><GitBranch size={21} /></div><h3>{total ? `${total} điểm kết nối chung` : 'Không có điểm kết nối chung'}</h3></div>
    {data.evidence.anchors.length > 0 && <div className="anchor-table"><table><thead><tr><th>Điểm kết nối</th><th>Số kết nối</th><th>Đóng góp điểm</th></tr></thead><tbody>{data.evidence.anchors.map(anchor => <tr key={anchor.id}>
      <td><span className="anchor-dot" /><span title={anchor.id}>{shortId(displayLabel(anchor.label || anchor.id))}</span></td><td>{anchor.degree}</td><td>{number(anchor.contribution, 6)}</td>
    </tr>)}</tbody></table></div>}
    {data.evidence.anchors_truncated && <p className="graph-note">Hiển thị {data.evidence.anchors.length} / {total} điểm kết nối chung.</p>}
    {data.evidence.paths.length > 0 && <div className="path-section"><h3>Đường liên kết</h3>{data.evidence.paths.slice(0, 3).map((path, i) => <div className="evidence-path" key={i}>{path.nodes.map((id, j) => <span key={j}><code title={id}>{shortId(displayLabel(labels.get(id) || id))}</code>{j < path.nodes.length - 1 && <ArrowRight size={13} />}</span>)}</div>)}</div>}
    {!data.evidence.anchors.length && !data.evidence.paths.length && <div className="no-path"><Info size={17} /><span>Chưa tìm thấy đường liên kết trong phạm vi hiển thị.</span></div>}
    {data.evidence.formula && <details className="method-details"><summary>Cách tính điểm</summary><code>{data.evidence.formula}</code></details>}
  </div>;
}

function FilesIcon() { return <Database size={19} />; }

export default function App() {
  const isCompany = () => !/^#\/(audit|explorer)(\?|$)/.test(window.location.hash);
  const [company, setCompany] = useState(isCompany);
  useEffect(() => {
    const update = () => setCompany(isCompany());
    window.addEventListener('hashchange', update);
    window.addEventListener('popstate', update);
    return () => { window.removeEventListener('hashchange', update); window.removeEventListener('popstate', update); };
  }, []);
  return company ? <TwoKeyCompany /> : <LegacyApp />;
}
