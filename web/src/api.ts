export type Decision = 'predicted' | 'tie' | 'no_signal' | 'not_available';
export interface Named { id: string; label: string }
export interface Dataset extends Named { description: string; corpora: Named[]; subject_types: Named[] }
export interface Method extends Named { kind: 'attack' | 'control' }
export interface Catalog { datasets: Dataset[]; methods: Method[]; default_dataset: string; storage_backend?: 'files' | 'database' }
export interface Context { dataset: string; corpus: string; method: string; subject_type: string; graph_hash: string; llm_status: string; candidate_count: number }
export interface AuditRow {
  target: string; subject_type: string; decision: Decision; prediction: string | null;
  score: number | null; score_margin: number | null; relative_margin: number | null;
  top_ties: number; degree: number; common_anchor_count: number; sensitive_relations: Named[];
}
export interface AuditData {
  context: Context; metrics: { subjects: number; answered: number; abstained: number; coverage: number; rho: number | null; precision: number | null; hits: number | null; median_margin: number | null };
  total: number; page: number; page_size: number; total_pages: number; rows: AuditRow[];
  facets: { sensitive_relations: Named[] };
}
export interface GraphNode { id: string; label: string; type: string; role: 'masked' | 'candidate' | 'anchor' | 'sensitive' | 'context' | 'public'; rank?: number }
export interface GraphEdge { id: string; source: string; target: string; relation: string; label: string;
  sensitive: boolean; misfiled: boolean; side?: 'release' | 'public' | 'shared' }
export interface MethodResult extends Method {
  prediction: string | null; decision: Decision; ranking: { candidate: string; score: number }[];
  score_margin: number | null; relative_margin: number | null; top_ties: number;
}
export interface ExplorerData {
  context: Context; subject: { id: string; type: string; degree: number; sensitive_relations: Named[] };
  methods: MethodResult[]; selected_method: string; selected_candidate: string | null;
  evidence: { anchors: { id: string; label: string; degree: number; contribution: number | null }[];
    anchor_count?: number; anchors_truncated?: boolean;
    paths: { nodes: string[]; edges: string[] }[];
    sensitive_facts: { relation: string; label: string; value: string; value_label: string }[];
    formula: string; explanation: string };
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  graph_counts: { shown_nodes: number; shown_edges: number; truncated: boolean };
  llm: { status: string; message: string };
  curation: { annotated: boolean; note: string };
}
export interface DemoCase { id: string; title: string; dataset: string; corpus: string; target: string; method: string; description: string; tag: string }
export interface CasesData { cases: DemoCase[]; selection_note?: string; note?: string }
export interface IdentityData {
  context: Context; target: string; identified: string; name: string | null;
  labels: Record<string, string>; prediction: string | null; prediction_correct: boolean | null;
  selected_candidate: string | null; selected_correct: boolean | null; synthetic: boolean;
}

export function query(values: Record<string, unknown>): string {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== '') params.set(key, String(value));
  });
  return params.toString();
}
export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, headers: { Accept: 'application/json' } });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === 'string' ? payload.detail : `Không tải được dữ liệu (${response.status}).`);
  }
  return response.json();
}
export function shortId(id: string | null | undefined): string {
  if (!id) return '—';
  return /^(EMP_[MI]|CON_[MI]|IND|MASK|ACT|PRJ|DEP|BR|VAL|ORG|PER_I)_/.test(id)
    ? `${id.slice(0, id.lastIndexOf('_') + 1)}…${id.slice(-6)}` : id;
}
export function number(value: number | null | undefined, precision = 4): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return new Intl.NumberFormat('vi-VN', { maximumFractionDigits: precision }).format(value);
}
export function percent(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${number(value * 100, 1)}%`;
}
export function displayLabel(label: string): string {
  const money = /^Money:VND:(\d+)$/.exec(label);
  if (money) return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND', maximumFractionDigits: 0 }).format(Number(money[1]));
  const values: Record<string, string> = {
    'HealthCategory:respiratory': 'Nhóm hô hấp',
    'HealthCategory:musculoskeletal': 'Nhóm cơ xương khớp',
    'HealthCategory:digestive': 'Nhóm tiêu hóa',
    'HealthCategory:mental_health': 'Nhóm sức khỏe tinh thần',
    'DisciplineCategory:written_warning': 'Cảnh cáo bằng văn bản',
    'DisciplineCategory:temporary_suspension': 'Tạm đình chỉ',
  };
  return values[label] || label;
}
export const decisions: Record<string, string> = { predicted: 'Có dự đoán', tie: 'Hòa điểm', no_signal: 'Không có tín hiệu', not_available: 'Chưa có kết quả' };
