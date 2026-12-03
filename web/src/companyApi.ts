import type { Decision, ExplorerData, GraphEdge, GraphNode, Method } from './api';

export type InspectionDecision = 'direct_leak' | 'link_risk' | 'insufficient_evidence' | 'no_detected_risk';
export interface CompanyMethod {
  prediction: string | null;
  ranking: { candidate: string; score: number }[];
  score_margin: number | null;
  relative_margin: number | null;
  top_ties: number;
  decision?: Decision;
}
export interface CompanyEvidence { source?: string; head: string; relation: string; tail: string; text?: string }
export interface CompanyFinding {
  masked_key: string | null; candidate_employee_id: string | null;
  score: number | null; evidence: CompanyEvidence[]; decision: InspectionDecision;
}
export interface CompanyDocument {
  sample_group?: 'reference' | 'workload'; candidate_count?: number;
  version_id: string; document_id: string; version_no: number; title: string; body: string;
  status: string; visibility: string; document_type: string; masked_keys: string[];
  decision: InspectionDecision; findings: CompanyFinding[];
  candidate_labels?: Record<string, string>;
  subjects: { target: string; methods: Record<string, CompanyMethod> }[];
  graph: {
    nodes: { id: string; label: string; type: string; key_role?: string; role?: string }[];
    edges: { id?: string; source: string; target: string; relation: string; label?: string; source_kind?: string }[];
    full_node_count?: number; full_edge_count?: number; note?: string;
  };
}
export interface CompanyInspection {
  dataset: string; label: string; profile?: string;
  summary: { documents: number; staging_documents: number; approved_documents: number;
    decisions: Record<InspectionDecision, number>; methods: Method[]; candidate_employees?: number;
    benchmark_documents?: number; reference_documents?: number; benchmark_decisions?: Record<InspectionDecision, number> };
  documents: CompanyDocument[];
  limitations: string[];
  evaluation?: Record<string, unknown>;
}

export const inspectionLabels: Record<InspectionDecision, string> = {
  direct_leak: 'Lộ trực tiếp', link_risk: 'Có nguy cơ liên kết',
  insufficient_evidence: 'Chưa đủ bằng chứng', no_detected_risk: 'Chưa phát hiện rủi ro',
};

export function methodDecision(method: CompanyMethod | undefined): Decision {
  if (!method) return 'not_available';
  if (method.prediction) return 'predicted';
  if (method.ranking.some(row => row.score > 0) && method.top_ties > 1) return 'tie';
  return 'no_signal';
}

/** Display only the selected document's real graph; no evaluation facts enter it. */
export function companyGraph(document: CompanyDocument, methods: Method[], methodId: string,
  target: string, candidate: string | null): ExplorerData {
  const subject = document.subjects.find(row => row.target === target);
  const result = subject?.methods[methodId];
  const ranking = result?.ranking || [];
  const candidates = new Set(ranking.map(row => row.candidate));
  if (candidate) candidates.add(candidate);
  const allEdges = document.graph.edges.map((edge, index): GraphEdge => ({
    id: edge.id || `company_edge_${index}`, source: edge.source, target: edge.target,
    relation: edge.relation, label: edge.label || edge.relation,
    sensitive: /salary|health|reason_category/.test(edge.relation), misfiled: false,
  }));
  const neighborIds = (id: string) => new Set(allEdges.filter(edge => edge.source === id || edge.target === id)
    .map(edge => edge.source === id ? edge.target : edge.source));
  const targetNeighbors = neighborIds(target);
  const candidateNeighbors = candidate ? neighborIds(candidate) : new Set<string>();
  const anchors = [...targetNeighbors].filter(id => candidateNeighbors.has(id));
  const nodes = document.graph.nodes.map((node): GraphNode => ({
    id: node.id, label: node.label || node.id, type: node.type,
    role: node.id === target ? 'masked' : candidates.has(node.id) || node.key_role === 'identified' ? 'candidate'
      : node.type === 'sensitive_value' || node.key_role === 'sensitive' ? 'sensitive'
      : anchors.includes(node.id) || node.key_role === 'anchor' ? 'anchor' : 'context',
    rank: candidates.has(node.id) ? ranking.findIndex(row => row.candidate === node.id) + 1 : undefined,
  }));
  const ids = new Set(nodes.map(node => node.id));
  const edges = allEdges.filter(edge => ids.has(edge.source) && ids.has(edge.target));
  const labels = new Map(nodes.map(node => [node.id, node.label]));
  return {
    context: { dataset: 'company_rag', corpus: document.version_id, method: methodId,
      subject_type: 'employee', graph_hash: '', llm_status: 'pending', candidate_count: document.candidate_count || 180 },
    subject: { id: target, type: 'employee', degree: targetNeighbors.size, sensitive_relations: [] },
    selected_method: methodId, selected_candidate: candidate,
    methods: methods.map(method => {
      const value = subject?.methods[method.id];
      return { ...method, prediction: value?.prediction || null, decision: methodDecision(value),
        ranking: value?.ranking || [], score_margin: value?.score_margin ?? null,
        relative_margin: value?.relative_margin ?? null, top_ties: value?.top_ties || 0 };
    }),
    graph: { nodes, edges },
    graph_counts: { shown_nodes: nodes.length, shown_edges: edges.length,
      truncated: (document.graph.full_node_count || document.graph.nodes.length) > nodes.length },
    evidence: { anchors: anchors.map(id => ({ id, label: labels.get(id) || id,
      degree: neighborIds(id).size, contribution: null })),
      paths: candidate ? anchors.map(id => ({ nodes: [target, id, candidate],
        edges: edges.filter(edge => [target, candidate].includes(edge.source) && edge.target === id
          || [target, candidate].includes(edge.target) && edge.source === id).map(edge => edge.id) })) : [],
      sensitive_facts: [], formula: '', explanation: 'Bằng chứng lấy từ bản tài liệu đang kiểm định và danh bạ dùng chung.' },
    llm: { status: 'pending', message: 'Chưa chạy tác nhân LLM.' },
    curation: { annotated: false, note: '' },
  };
}
