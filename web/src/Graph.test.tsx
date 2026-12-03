/** Wrapper interactions with mocked renderers; this does not verify GPU rendering. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { type ExplorerData } from './api';
import { type GraphScene, type GraphSceneData, type GraphSceneOptions } from './graphScene';
import Graph from './Graph';

const factories = vi.hoisted(() => ({
  two: vi.fn<(host: HTMLDivElement, data: GraphSceneData, options: GraphSceneOptions) => GraphScene>(),
  three: vi.fn<(host: HTMLDivElement, data: GraphSceneData, options: GraphSceneOptions) => GraphScene>(),
}));
vi.mock('./Graph2D', () => ({ createGraph2D: factories.two }));
vi.mock('./Graph3D', () => ({ createGraph3D: factories.three }));

const MASKED = 'EMP_M_1111111111111111';
const SELECTED = 'EMP_I_2222222222222222';
const OTHER = 'EMP_I_3333333333333333';
const PROJECT = 'PRJ_4444444444444444';

function fixture(): ExplorerData {
  return {
    context: { dataset: 'company_x_workflow_v2', corpus: '15', method: 'resource_allocation',
      subject_type: 'employee', graph_hash: 'a'.repeat(64), llm_status: 'pending', candidate_count: 200 },
    subject: { id: MASKED, type: 'employee', degree: 1, sensitive_relations: [] },
    selected_method: 'resource_allocation', selected_candidate: SELECTED, methods: [],
    evidence: {
      anchors: [{ id: PROJECT, label: 'Dự án chung', degree: 2, contribution: .5 }],
      paths: [{ nodes: [MASKED, PROJECT, SELECTED], edges: ['masked-project', 'selected-project'] }],
      sensitive_facts: [], formula: '', explanation: '',
    },
    graph: {
      nodes: [
        { id: MASKED, label: MASKED, type: 'employee', role: 'masked' },
        { id: SELECTED, label: SELECTED, type: 'employee', role: 'candidate', rank: 1 },
        { id: OTHER, label: OTHER, type: 'employee', role: 'candidate', rank: 2 },
        { id: PROJECT, label: 'Dự án chung', type: 'project', role: 'anchor' },
      ],
      edges: [
        { id: 'masked-project', source: MASKED, target: PROJECT, relation: 'works_on_project',
          label: 'tham gia dự án', sensitive: false, misfiled: true },
        { id: 'selected-project', source: SELECTED, target: PROJECT, relation: 'leads_project',
          label: 'dẫn dắt dự án', sensitive: false, misfiled: false },
      ],
    },
    graph_counts: { shown_nodes: 4, shown_edges: 2, truncated: false },
    llm: { status: 'pending', message: '' }, curation: { annotated: true, note: '' },
  };
}

interface RenderRecord {
  mode: '2D' | '3D';
  data: GraphSceneData;
  options: GraphSceneOptions;
  scene: GraphScene;
}
let records: RenderRecord[];

function createScene(mode: RenderRecord['mode'], data: GraphSceneData, options: GraphSceneOptions): GraphScene {
  const scene: GraphScene = { zoom: vi.fn(), fit: vi.fn(), download: vi.fn(), dispose: vi.fn() };
  records.push({ mode, data, options, scene });
  return scene;
}

beforeEach(() => {
  records = [];
  factories.two.mockReset().mockImplementation((_host, data, options) => createScene('2D', data, options));
  factories.three.mockReset().mockImplementation((_host, data, options) => createScene('3D', data, options));
});
afterEach(cleanup);

async function renderReady(data = fixture(), onCandidate = vi.fn()) {
  const rendered = render(<Graph data={data} onCandidate={onCandidate} />);
  await waitFor(() => expect(factories.three).toHaveBeenCalledTimes(1));
  return { ...rendered, record: records[0], onCandidate };
}

describe('3D graph wrapper', () => {
  it('opens in 3D with the same directed public facts and selected candidate', async () => {
    const data = fixture();
    const { record } = await renderReady(data);
    expect(screen.getByRole('group', { name: 'Chế độ đồ thị' })).not.toBeNull();
    expect(screen.getByRole('button', { name: '3D' }).getAttribute('aria-pressed')).toBe('true');
    expect(factories.two).not.toHaveBeenCalled();
    expect(record.data.subjectId).toBe(MASKED);
    expect(record.data.selectedCandidate).toBe(SELECTED);
    expect(record.data.edges).toEqual(data.graph.edges);
  });

  it('disposes each renderer when switching modes and when the graph unmounts', async () => {
    const user = userEvent.setup();
    const { record: three, unmount } = await renderReady();
    await user.click(screen.getByRole('button', { name: '2D' }));
    await waitFor(() => expect(factories.two).toHaveBeenCalledTimes(1));
    expect(three.scene.dispose).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: '2D' }).getAttribute('aria-pressed')).toBe('true');
    const two = records.at(-1)!;
    unmount();
    expect(two.scene.dispose).toHaveBeenCalledTimes(1);
  });

  it('recovers to the 2D renderer when 3D initialization fails', async () => {
    factories.three.mockImplementation(() => { throw new Error('WebGL unavailable'); });
    render(<Graph data={fixture()} onCandidate={vi.fn()} />);
    await waitFor(() => expect(factories.two).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('button', { name: '2D' }).getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByRole('status').textContent).toContain('2D');
    expect(records[0].data.subjectId).toBe(MASKED);
  });

  it('selects candidate nodes and shows context nodes in the inspector', async () => {
    const { record, onCandidate } = await renderReady();
    const other = record.data.nodes.find(item => item.id === OTHER)!;
    const project = record.data.nodes.find(item => item.id === PROJECT)!;
    act(() => record.options.onNodeClick(other));
    expect(onCandidate).toHaveBeenCalledWith(OTHER);
    expect(onCandidate).toHaveBeenCalledTimes(1);
    act(() => record.options.onNodeClick(project));
    expect(screen.getByText('Dự án chung')).not.toBeNull();
    expect(onCandidate).toHaveBeenCalledTimes(1);
    const selected = record.data.nodes.find(item => item.id === SELECTED)!;
    act(() => record.options.onNodeClick(selected));
    expect(onCandidate).toHaveBeenCalledTimes(1);
  });

  it('disposes a lost 3D context and recovers to the same public graph in 2D', async () => {
    const { record } = await renderReady();
    act(() => record.options.onError?.());
    await waitFor(() => expect(factories.two).toHaveBeenCalledTimes(1));
    expect(record.scene.dispose).toHaveBeenCalledTimes(1);
    expect(records.at(-1)!.data.edges).toEqual(record.data.edges);
    expect(screen.getByRole('status').textContent).toContain('2D');
  });

  it('forwards zoom, fit and image download controls to the active renderer', async () => {
    const user = userEvent.setup();
    const { record } = await renderReady();
    await user.click(screen.getByRole('button', { name: 'Phóng to đồ thị' }));
    await user.click(screen.getByRole('button', { name: 'Thu nhỏ đồ thị' }));
    const zoom = vi.mocked(record.scene.zoom);
    expect(zoom.mock.calls[0][0]).toBeGreaterThan(1);
    expect(zoom.mock.calls[1][0]).toBeLessThan(1);
    await user.click(screen.getByRole('button', { name: 'Vừa khung đồ thị' }));
    expect(record.scene.fit).toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Tải ảnh PNG' }));
    expect(record.scene.download).toHaveBeenCalledTimes(1);
  });

  it('keeps renderer layout mutations outside the original API graph', async () => {
    const data = fixture();
    const before = structuredClone(data);
    data.graph.nodes.forEach(Object.freeze);
    data.graph.edges.forEach(Object.freeze);
    const { record } = await renderReady(data);
    Object.assign(record.data.nodes[0], { x: 100, y: 20, z: 40, label: 'Layout copy' });
    record.data.edges[0].source = 'Layout endpoint';
    expect(data).toEqual(before);
    expect(record.data.nodes[0]).not.toBe(data.graph.nodes[0]);
    expect(record.data.edges[0]).not.toBe(data.graph.edges[0]);
    expect(record.options.labels).toBe(true);
  });
});
