/** Interaction checks for the actual Audit/Explorer component tree.
 * Only the graph canvas is replaced: these are DOM tests, not visual QA.
 */
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { type AuditData, type AuditRow, type Catalog, type ExplorerData } from './api';

vi.mock('./Graph', () => ({
  default: ({ data, onCandidate }: { data: ExplorerData; onCandidate: (id: string) => void }) => (
    <section aria-label="Graph bằng chứng đã nạp">
      <span data-testid="graph-selected-candidate">{data.selected_candidate}</span>
      <span data-testid="graph-subject-label">{data.graph.nodes.find(node => node.id === data.subject.id)?.label}</span>
      <button onClick={() => onCandidate(data.methods[0].ranking[1].candidate)}>Chọn ứng viên từ graph</button>
    </section>
  ),
}));

const DATASET = 'company_x_workflow_v2';
const T1 = 'EMP_M_1111111111111111';
const T2 = 'EMP_M_2222222222222222';
const T3 = 'EMP_M_3333333333333333';
const A = 'EMP_I_AAAAAAAAAAAAAAAA';
const B = 'EMP_I_BBBBBBBBBBBBBBBB';
const FB_TARGET = 'MASK_4444444444444444';
const FB_A = 'IND_CCCCCCCCCCCCCCCC';
const FB_B = 'IND_DDDDDDDDDDDDDDDD';
const X = 'PRJ_5555555555555555';
const Z = 'VAL_6666666666666666';
const sensitive = [{ id: 'monthly_salary', label: 'Lương tháng' }];

const catalog: Catalog = {
  default_dataset: DATASET,
  datasets: [
    { id: DATASET, label: 'Công ty X · Workflow', description: '200 nhân viên · Có ngữ cảnh hoạt động',
      corpora: [{ id: '00', label: '0% · Không lỗi' }, { id: '15', label: '15% · Ngẫu nhiên' },
        { id: 'systematic_project', label: 'Lỗi có hệ thống · Dự án' }],
      subject_types: [{ id: 'employee', label: 'Nhân viên' }, { id: 'contract', label: 'Hợp đồng' }] },
    { id: 'fb15k_237', label: 'FB15k-237', description: 'Corpus paper · Mã giả cho người',
      corpora: [{ id: '05', label: '5% · Ngẫu nhiên' }, { id: '15', label: '15% · Ngẫu nhiên' }],
      subject_types: [{ id: 'person', label: 'Person' }] },
  ],
  methods: [
    { id: 'resource_allocation', label: 'Resource Allocation', kind: 'attack' },
    { id: 'ppr_pagerank', label: 'Personalized PageRank', kind: 'attack' },
    { id: 'random_global', label: 'Random Global', kind: 'control' },
  ],
};

function context(url: URL, subjectType?: string) {
  const dataset = url.searchParams.get('dataset') || DATASET;
  return { dataset, corpus: url.searchParams.get('corpus') || '15',
    method: url.searchParams.get('method') || 'resource_allocation',
    subject_type: subjectType || url.searchParams.get('subject_type') || 'employee',
    graph_hash: 'a'.repeat(64), llm_status: 'pending', candidate_count: dataset === 'fb15k_237' ? 4699 : 200 };
}

function auditData(url: URL): AuditData {
  const ctx = context(url);
  const isFB = ctx.dataset === 'fb15k_237';
  const rows: AuditRow[] = [
    { target: isFB ? FB_TARGET : T1, subject_type: ctx.subject_type, decision: 'predicted', prediction: isFB ? FB_A : A,
      score: .75, score_margin: .5, relative_margin: 2 / 3, top_ties: 1, degree: 3,
      common_anchor_count: 2, sensitive_relations: sensitive },
    { target: T2, subject_type: ctx.subject_type, decision: 'tie', prediction: null, score: .25,
      score_margin: 0, relative_margin: 0, top_ties: 2, degree: 2,
      common_anchor_count: 0, sensitive_relations: sensitive },
    { target: T3, subject_type: ctx.subject_type, decision: 'no_signal', prediction: null, score: 0,
      score_margin: 0, relative_margin: 0, top_ties: 200, degree: 1,
      common_anchor_count: 0, sensitive_relations: sensitive },
  ];
  const search = (url.searchParams.get('q') || '').toLowerCase();
  const decision = url.searchParams.get('decision') || 'all';
  const correctness = url.searchParams.get('correctness') || 'all';
  const filtered = rows.filter(row => (!search || `${row.target} ${row.prediction || ''}`.toLowerCase().includes(search))
    && (decision === 'all' || row.decision === decision)
    && (correctness === 'all' || correctness === 'correct' && row.prediction !== null));
  return {
    context: ctx, metrics: { subjects: 3, answered: 1, abstained: 2, coverage: 1 / 3,
      rho: 1 / 3, precision: 1, hits: 1, median_margin: 0 },
    total: filtered.length, page: 1, page_size: 15, total_pages: 1, rows: filtered,
    facets: { sensitive_relations: sensitive },
  };
}

function explorerData(url: URL): ExplorerData {
  const ctx = context(url, url.searchParams.get('dataset') === 'fb15k_237' ? 'person' : 'employee');
  const target = url.searchParams.get('target') || T1;
  const first = ctx.dataset === 'fb15k_237' ? FB_A : A;
  const second = ctx.dataset === 'fb15k_237' ? FB_B : B;
  const selected = url.searchParams.get('candidate') || first;
  return {
    context: ctx, subject: { id: target, type: ctx.subject_type, degree: 3, sensitive_relations: sensitive },
    selected_method: ctx.method, selected_candidate: selected,
    methods: catalog.methods.map(method => ({ ...method, prediction: first, decision: 'predicted',
      ranking: [{ candidate: first, score: .75 }, { candidate: second, score: .25 }],
      score_margin: .5, relative_margin: 2 / 3, top_ties: 1 })),
    evidence: {
      anchors: [{ id: X, label: 'Dự án chung', degree: 4, contribution: .25 }],
      paths: [{ nodes: [target, X, selected], edges: ['edge_t_x', 'edge_a_x'] }],
      sensitive_facts: [{ relation: 'monthly_salary', label: 'Lương tháng', value: Z, value_label: 'Money:VND:20000000' }],
      formula: 'RA(u,v) = Σ 1 / degree(anchor)', explanation: 'Graph chỉ thể hiện các fact của corpus; không xác nhận danh tính.' },
    graph: { nodes: [{ id: target, label: target, type: ctx.subject_type, role: 'masked' },
      { id: selected, label: selected, type: ctx.subject_type, role: 'candidate', rank: selected === first ? 1 : 2 },
      { id: X, label: 'Dự án chung', type: 'project', role: 'anchor' }],
      edges: [{ id: 'edge_t_x', source: target, target: X, relation: 'works_on_project',
        label: 'tham gia dự án', sensitive: false, misfiled: true },
      { id: 'edge_a_x', source: selected, target: X, relation: 'leads_project',
        label: 'dẫn dắt dự án', sensitive: false, misfiled: false }] },
    graph_counts: { shown_nodes: 3, shown_edges: 2, truncated: false },
    llm: { status: 'pending', message: 'Chưa có cache derivation LLM cho ca này.' },
    curation: { annotated: true, note: 'Cạnh MOVE tô đỏ là chú thích trình diễn chuẩn bị offline.' },
  };
}

let requests: URL[];
let auditFailures: number;
let revealFailures: number;
let revealDelay: Promise<void> | undefined;
let revealRequests: RequestInit[];
const originalShowModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal');

beforeAll(() => {
  // jsdom has no native dialog rendering; preserve the browser's open semantics.
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true, value() { this.setAttribute('open', ''); },
  });
});
afterAll(() => {
  if (originalShowModal) Object.defineProperty(HTMLDialogElement.prototype, 'showModal', originalShowModal);
  else Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal');
});
beforeEach(() => {
  window.history.replaceState({}, '', '/#/audit');
  requests = [];
  auditFailures = 0;
  revealFailures = 0;
  revealDelay = undefined;
  revealRequests = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    requests.push(url);
    let data: unknown;
    let status = 200;
    if (url.pathname === '/api/datasets') data = catalog;
    else if (url.pathname === '/api/audit') {
      if (auditFailures > 0) { auditFailures--; status = 409; data = { detail: 'Cache chưa sẵn sàng.' }; }
      else data = auditData(url);
    } else if (url.pathname === '/api/explorer') data = explorerData(url);
    else if (url.pathname === '/api/explorer/reveal') {
      revealRequests.push(init!);
      if (revealDelay) await revealDelay;
      const values = JSON.parse(String(init?.body));
      const source = new URL('http://localhost/api/explorer');
      Object.entries(values).forEach(([key, value]) => { if (value) source.searchParams.set(key, String(value)); });
      const view = explorerData(source);
      const first = view.methods[0].prediction!;
      const second = view.methods[0].ranking[1].candidate;
      data = { context: view.context, target: view.subject.id, identified: first, name: 'Nguyễn Minh An',
        labels: { [view.subject.id]: 'Nguyễn Minh An', [first]: 'Nguyễn Minh An', [second]: 'Trần Bình' },
        prediction: first, prediction_correct: true, selected_candidate: view.selected_candidate,
        selected_correct: view.selected_candidate === first, synthetic: true };
      if (revealFailures > 0) { revealFailures--; status = 409; data = { detail: 'Chưa có mapping trình diễn.' }; }
    }
    else throw new Error(`Unexpected API path in component test: ${url.pathname}`);
    return { ok: status < 400, status, json: async () => structuredClone(data) } as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function lastRequest(path: string) {
  return requests.filter(item => item.pathname === path).at(-1);
}

async function loadedAudit() {
  render(<App />);
  await screen.findByTitle(T1);
}

describe('Audit and Explorer interactions', () => {
  it('filters prediction correctness, includes it in CSV, and resets it with the other filters', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    await user.click(screen.getByRole('button', { name: 'Bộ lọc' }));
    const selector = screen.getByLabelText('Kết quả dự đoán');
    await user.selectOptions(selector, 'correct');
    await waitFor(() => {
      expect(lastRequest('/api/audit')?.searchParams.get('correctness')).toBe('correct');
      expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(1);
    });
    expect(new URL(screen.getByRole('link', { name: 'Xuất CSV' }).getAttribute('href')!, 'http://localhost').searchParams.get('correctness')).toBe('correct');
    expect(screen.getByRole('region', { name: 'Thống kê kiểm tra' }).textContent).toContain('Tổng đối tượng3');
    await user.selectOptions(selector, 'incorrect');
    await screen.findByRole('heading', { name: 'Không có đối tượng phù hợp' });
    expect(lastRequest('/api/audit')?.searchParams.get('correctness')).toBe('incorrect');
    await user.selectOptions(selector, 'all');
    await screen.findByTitle(T1);
    await user.selectOptions(selector, 'correct');
    await waitFor(() => expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(1));
    await user.click(screen.getByRole('button', { name: 'Đặt lại bộ lọc' }));
    await waitFor(() => expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(3));
    expect((selector as HTMLSelectElement).value).toBe('all');
  });

  it('reveals names only on request and restores anonymous labels when hidden', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    await user.click(screen.getByTitle(T1));
    await screen.findByRole('heading', { name: 'Ứng viên' });
    expect(revealRequests).toHaveLength(0);
    expect(screen.getByTestId('graph-subject-label').textContent).toBe(T1);
    await user.click(screen.getByRole('button', { name: 'Hiện danh tính thật' }));
    await screen.findByText('Dự đoán đúng');
    expect(screen.getByTestId('graph-subject-label').textContent).toBe('Nguyễn Minh An (ẩn danh)');
    expect(revealRequests).toHaveLength(1);
    expect(revealRequests[0].method).toBe('POST');
    expect(revealRequests[0].cache).toBe('no-store');
    expect(JSON.parse(String(revealRequests[0].body))).toMatchObject({ dataset: DATASET, target: T1, method: 'resource_allocation' });
    await user.click(screen.getByRole('button', { name: 'Ẩn danh tính thật' }));
    expect(screen.getByTestId('graph-subject-label').textContent).toBe(T1);
    expect(screen.queryByText('Dự đoán đúng')).toBeNull();
    expect(screen.queryByText('Nguyễn Minh An')).toBeNull();
  });

  it('discards a delayed identity response after changing method', async () => {
    const user = userEvent.setup();
    let finish!: () => void;
    revealDelay = new Promise(resolve => { finish = resolve; });
    await loadedAudit();
    await user.click(screen.getByTitle(T1));
    await screen.findByRole('heading', { name: 'Ứng viên' });
    await user.click(screen.getByRole('button', { name: 'Hiện danh tính thật' }));
    await user.selectOptions(screen.getByLabelText('PHƯƠNG PHÁP'), 'ppr_pagerank');
    await screen.findByRole('heading', { name: 'Ứng viên' });
    finish();
    await waitFor(() => expect(lastRequest('/api/explorer')?.searchParams.get('method')).toBe('ppr_pagerank'));
    expect(screen.getByTestId('graph-subject-label').textContent).toBe(T1);
    expect(screen.queryByText('Dự đoán đúng')).toBeNull();
    expect(screen.getByRole('button', { name: 'Hiện danh tính thật' })).not.toBeNull();
  });

  it('reports a missing mapping and retries without inventing names', async () => {
    const user = userEvent.setup();
    revealFailures = 1;
    await loadedAudit();
    await user.click(screen.getByTitle(T1));
    await screen.findByRole('heading', { name: 'Ứng viên' });
    await user.click(screen.getByRole('button', { name: 'Hiện danh tính thật' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Chưa có mapping trình diễn.');
    expect(screen.getByTestId('graph-subject-label').textContent).toBe(T1);
    await user.click(screen.getByRole('button', { name: 'Hiện danh tính thật' }));
    await screen.findByText('Dự đoán đúng');
    expect(revealRequests).toHaveLength(2);
  });

  it('loads the public catalog, aggregate metrics and three distinct audit decisions', async () => {
    await loadedAudit();
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Kiểm tra rủi ro');
    expect((screen.getByLabelText('BỘ DỮ LIỆU') as HTMLSelectElement).value).toBe(DATASET);
    expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(3);
    expect(within(screen.getByRole('table')).getByText('Có dự đoán')).not.toBeNull();
    expect(within(screen.getByRole('table')).getByText('Hòa điểm')).not.toBeNull();
    expect(within(screen.getByRole('table')).getByText('Không có tín hiệu')).not.toBeNull();
    const metrics = screen.getByRole('region', { name: 'Thống kê kiểm tra' });
    expect(metrics.textContent).toContain('Tổng đối tượng3');
    expect(metrics.textContent).toContain('Có dự đoán1');
    expect(metrics.textContent).toContain('Chưa xác định2');
    expect(metrics.textContent).toContain('Tỷ lệ nối đúng');
    expect(metrics.textContent).toContain('33,3%');
    expect(lastRequest('/api/audit')?.searchParams.get('subject_type')).toBe('employee');
    expect((screen.getByLabelText('NHÓM ĐỐI TƯỢNG') as HTMLSelectElement).value).toBe('employee');
    expect(screen.getAllByText('Ứng viên là dự đoán, chưa phải danh tính được xác nhận.')).toHaveLength(1);
  });

  it('applies debounced search and status filters to both audit results and the CSV URL', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    await user.type(screen.getByLabelText('Tìm mã ẩn danh hoặc ứng viên'), '222222');
    await user.selectOptions(screen.getByLabelText('Lọc trạng thái'), 'tie');
    await waitFor(() => {
      const params = lastRequest('/api/audit')?.searchParams;
      expect(params?.get('q')).toBe('222222');
      expect(params?.get('decision')).toBe('tie');
      expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(1);
    });
    expect(screen.getByTitle(T2)).not.toBeNull();
    const csv = screen.getByRole('link', { name: 'Xuất CSV' });
    const url = new URL(csv.getAttribute('href')!, 'http://localhost');
    expect(url.pathname).toBe('/api/audit/export.csv');
    expect(url.searchParams.get('q')).toBe('222222');
    expect(url.searchParams.get('decision')).toBe('tie');
    expect(url.searchParams.get('dataset')).toBe(DATASET);
    expect(url.searchParams.has('page')).toBe(false);
  });

  it('opens a subject, switches candidates and methods, and returns to the audit list', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    await user.click(screen.getByTitle(T1));
    await screen.findByRole('heading', { name: 'Ứng viên' });
    expect(window.location.hash).toContain('/explorer?');
    expect(lastRequest('/api/explorer')?.searchParams.get('target')).toBe(T1);
    expect(screen.getByTestId('graph-selected-candidate').textContent).toBe(A);
    const ranking = screen.getByTitle(B).closest('button');
    expect(ranking).not.toBeNull();
    await user.click(ranking!);
    await waitFor(() => {
      expect(lastRequest('/api/explorer')?.searchParams.get('candidate')).toBe(B);
      expect(screen.getByTestId('graph-selected-candidate').textContent).toBe(B);
    });
    expect(screen.queryByRole('tab', { name: /LLM/ })).toBeNull();
    await user.click(screen.getByRole('tab', { name: 'So sánh phương pháp' }));
    await user.click(screen.getByRole('button', { name: 'Personalized PageRank' }));
    await waitFor(() => {
      expect(lastRequest('/api/explorer')?.searchParams.get('method')).toBe('ppr_pagerank');
      expect((screen.getByLabelText('PHƯƠNG PHÁP') as HTMLSelectElement).value).toBe('ppr_pagerank');
    });
    await user.click(screen.getByRole('button', { name: 'Quay lại danh sách' }));
    await screen.findByRole('table');
    expect(lastRequest('/api/audit')?.searchParams.get('method')).toBe('ppr_pagerank');
    expect(window.location.hash).toContain('/audit?');
  });

  it('keeps the dataset, corpus, method and subject type consistent when an FB subject opens from the table', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    await user.selectOptions(screen.getByLabelText('BỘ DỮ LIỆU'), 'fb15k_237');
    await screen.findByTitle(FB_TARGET);
    await user.selectOptions(screen.getByLabelText('MỨC LỖI'), '05');
    await screen.findByTitle(FB_TARGET);
    await user.selectOptions(screen.getByLabelText('PHƯƠNG PHÁP'), 'ppr_pagerank');
    await waitFor(() => expect(lastRequest('/api/audit')?.searchParams.get('method')).toBe('ppr_pagerank'));
    await user.click(await screen.findByTitle(FB_TARGET));
    await screen.findByRole('heading', { name: 'Ứng viên' });
    const params = lastRequest('/api/explorer')!.searchParams;
    expect(params.get('dataset')).toBe('fb15k_237');
    expect(params.get('corpus')).toBe('05');
    expect(params.get('method')).toBe('ppr_pagerank');
    expect(params.get('target')).toBe(FB_TARGET);
    expect((screen.getByLabelText('BỘ DỮ LIỆU') as HTMLSelectElement).value).toBe('fb15k_237');
    expect((screen.getByLabelText('MỨC LỖI') as HTMLSelectElement).value).toBe('05');
    expect((screen.getByLabelText('PHƯƠNG PHÁP') as HTMLSelectElement).value).toBe('ppr_pagerank');
    expect(window.location.hash).toContain('subject_type=person');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('can reset an empty search back to the complete audit table', async () => {
    const user = userEvent.setup();
    await loadedAudit();
    const input = screen.getByLabelText('Tìm mã ẩn danh hoặc ứng viên');
    await user.type(input, 'does-not-exist');
    await screen.findByRole('heading', { name: 'Không có đối tượng phù hợp' });
    await user.click(screen.getByRole('button', { name: 'Đặt lại bộ lọc' }));
    await screen.findByTitle(T1);
    expect((input as HTMLInputElement).value).toBe('');
    expect(screen.getByRole('table').querySelectorAll('tbody tr')).toHaveLength(3);
    expect(lastRequest('/api/audit')?.searchParams.has('q')).toBe(false);
    expect(lastRequest('/api/audit')?.searchParams.get('decision')).toBe('all');
  });

  it('retries a failed public-cache request without replacing it with fabricated results', async () => {
    const user = userEvent.setup();
    auditFailures = 1;
    render(<App />);
    const error = await screen.findByRole('alert');
    expect(error.textContent).toContain('Cache chưa sẵn sàng.');
    expect(screen.queryByTitle(T1)).toBeNull();
    await user.click(within(error).getByRole('button', { name: 'Thử lại' }));
    await screen.findByTitle(T1);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(requests.filter(item => item.pathname === '/api/audit')).toHaveLength(2);
  });
});
