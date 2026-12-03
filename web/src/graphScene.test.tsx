import { describe, expect, it } from 'vitest';
import { type ExplorerData, type GraphEdge, type GraphNode } from './api';
import { selectGraph } from './graphScene';

function node(id: string, role: GraphNode['role']): GraphNode {
  return { id, role, type: role === 'candidate' || role === 'masked' ? 'employee' : 'project', label: id };
}

function edge(id: string, source: string, target: string, sensitive = false): GraphEdge {
  return { id, source, target, relation: 'works_on_project', label: 'Project membership', sensitive, misfiled: id === 'anchor-in' };
}

function fixture(): ExplorerData {
  return {
    context: { dataset: 'company_x_workflow_v2', corpus: '15', method: 'resource_allocation',
      subject_type: 'employee', graph_hash: 'a'.repeat(64), llm_status: 'pending', candidate_count: 2 },
    subject: { id: 'masked', type: 'employee', degree: 3, sensitive_relations: [] },
    selected_method: 'resource_allocation', selected_candidate: 'selected', methods: [],
    evidence: {
      anchors: [{ id: 'anchor', label: 'Shared project', degree: 3, contribution: 1 / 3 }],
      paths: [{ nodes: ['masked', 'path', 'selected'], edges: ['path-start', 'path-end'] }],
      sensitive_facts: [], formula: '', explanation: '',
    },
    graph: {
      nodes: [node('masked', 'masked'), node('selected', 'candidate'), node('other', 'candidate'),
        node('anchor', 'anchor'), node('path', 'context'), node('context', 'context'),
        node('sensitive', 'sensitive'), node('isolated', 'candidate')],
      edges: [edge('path-start', 'masked', 'path'), edge('path-end', 'path', 'selected'),
        edge('sensitive-fact', 'masked', 'sensitive', true), edge('anchor-in', 'anchor', 'masked'),
        edge('anchor-out', 'selected', 'anchor'), edge('other-anchor', 'other', 'anchor'),
        edge('other-context', 'context', 'other')],
    },
    graph_counts: { shown_nodes: 8, shown_edges: 7, truncated: false },
    llm: { status: 'pending', message: '' }, curation: { annotated: true, note: '' },
  };
}

describe('published graph selection for 2D and 3D', () => {
  it('keeps path, sensitive and shared-anchor facts while excluding unrelated context', () => {
    const graph = selectGraph(fixture(), true);
    expect(graph.edges.map(item => item.id)).toEqual([
      'path-start', 'path-end', 'sensitive-fact', 'anchor-in', 'anchor-out',
    ]);
    expect(graph.nodes.map(item => item.id)).toEqual(['masked', 'selected', 'anchor', 'path', 'sensitive']);
    expect([...graph.pathEdgeIds]).toEqual(['path-start', 'path-end']);
  });

  it('preserves isolated subject and selected candidate even when no facts are visible', () => {
    const data = fixture();
    data.graph.edges = [];
    expect(selectGraph(data, true).nodes.map(item => item.id)).toEqual(['masked', 'selected']);
    data.selected_candidate = null;
    expect(selectGraph(data, true).nodes.map(item => item.id)).toEqual(['masked']);
    expect(selectGraph(data, false).nodes).toHaveLength(8);
  });

  it('retains directed facts and presentation flags without adding inferred links', () => {
    const data = fixture();
    const graph = selectGraph(data, false);
    expect(graph.edges).toEqual(data.graph.edges);
    expect(graph.edges.find(item => item.id === 'anchor-in')).toMatchObject({
      source: 'anchor', target: 'masked', misfiled: true, sensitive: false,
    });
    expect(graph.selectedCandidate).toBe('selected');
    expect(graph.subjectId).toBe('masked');
  });

  it('gives renderers independent objects so layout changes cannot alter API graph data', () => {
    const data = fixture();
    const before = structuredClone(data);
    data.graph.nodes.forEach(Object.freeze);
    data.graph.edges.forEach(Object.freeze);
    Object.freeze(data.graph.nodes);
    Object.freeze(data.graph.edges);
    const first = selectGraph(data, false);
    const second = selectGraph(data, false);
    Object.assign(first.nodes[0], { x: 50, y: 20, z: 100, label: 'Renderer label' });
    first.edges[0].source = 'Renderer endpoint';
    expect(data).toEqual(before);
    expect(second.nodes[0]).toEqual(before.graph.nodes[0]);
    expect(second.edges[0]).toEqual(before.graph.edges[0]);
    expect(first.nodes[0]).not.toBe(data.graph.nodes[0]);
    expect(first.edges[0]).not.toBe(data.graph.edges[0]);
  });
});
