/** Scene tests use real Three.js objects and math, but do not verify GPU rendering. */
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest';
import * as THREE from 'three';
import { createGraph3D } from './Graph3D';
import { type GraphNode } from './api';
import { type GraphScene, type GraphSceneData } from './graphScene';

interface RendererDouble {
  domElement: HTMLCanvasElement;
  render: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
  forceContextLoss: ReturnType<typeof vi.fn>;
}

const doubles = vi.hoisted(() => ({ renderers: [] as RendererDouble[] }));
vi.mock('three', async () => {
  const actual = await vi.importActual<typeof import('three')>('three');
  class Renderer {
    domElement = document.createElement('canvas');
    render = vi.fn((scene: THREE.Scene, camera: THREE.Camera) => {
      // The real renderer updates matrices before ray casting / rendering.
      scene.updateMatrixWorld(true);
      camera.updateMatrixWorld(true);
    });
    setPixelRatio = vi.fn();
    setClearColor = vi.fn();
    setSize = vi.fn((width: number, height: number) => {
      this.domElement.width = width; this.domElement.height = height;
    });
    dispose = vi.fn();
    forceContextLoss = vi.fn();
    constructor() { doubles.renderers.push(this); }
  }
  return { ...actual, WebGLRenderer: Renderer };
});

const MASKED = 'EMP_M_1';
const CANDIDATE = 'EMP_I_1';
const PROJECT = 'PRJ_1';
const SALARY = 'VAL_1';
const ISOLATED = 'EMP_I_2';
function graph(): GraphSceneData {
  return {
    subjectId: MASKED, selectedCandidate: CANDIDATE,
    pathEdgeIds: new Set(['m-project', 'c-project']),
    nodes: [
      { id: MASKED, label: MASKED, type: 'employee', role: 'masked' },
      { id: CANDIDATE, label: CANDIDATE, type: 'employee', role: 'candidate' },
      { id: PROJECT, label: 'Shared project', type: 'project', role: 'anchor' },
      { id: SALARY, label: 'Money:VND:20000000', type: 'money', role: 'sensitive' },
      { id: ISOLATED, label: ISOLATED, type: 'employee', role: 'candidate' },
    ],
    edges: [
      { id: 'm-project', source: MASKED, target: PROJECT, relation: 'works_on_project', label: 'joins project', sensitive: false, misfiled: true },
      { id: 'c-project', source: CANDIDATE, target: PROJECT, relation: 'leads_project', label: 'leads project', sensitive: false, misfiled: false },
      { id: 'm-salary', source: MASKED, target: SALARY, relation: 'monthly_salary', label: 'salary', sensitive: true, misfiled: false },
    ],
  };
}

let host: HTMLDivElement;
let views: GraphScene[];
let scheduled: Map<number, FrameRequestCallback>;
let requestFrame: ReturnType<typeof vi.fn>;
let cancelFrame: ReturnType<typeof vi.fn>;
let capture: MockInstance<HTMLCanvasElement['toDataURL']>;
let downloads: { href: string; filename: string }[];

beforeEach(() => {
  doubles.renderers.length = 0;
  views = []; scheduled = new Map(); downloads = [];
  let nextFrame = 1;
  requestFrame = vi.fn((callback: FrameRequestCallback) => {
    const id = nextFrame++; scheduled.set(id, callback); return id;
  });
  cancelFrame = vi.fn((id: number) => scheduled.delete(id));
  vi.stubGlobal('requestAnimationFrame', requestFrame);
  vi.stubGlobal('cancelAnimationFrame', cancelFrame);
  // Exercise the resize-listener fallback and verify its cleanup explicitly.
  vi.stubGlobal('ResizeObserver', undefined);
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
  const context = {
    font: '', fillStyle: '', textAlign: '', textBaseline: '',
    measureText: (text: string) => ({ width: text.length * 14 }),
    fillRect: vi.fn(), fillText: vi.fn(),
  } as unknown as CanvasRenderingContext2D;
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context);
  capture = vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/png;base64,scene');
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    downloads.push({ href: this.href, filename: this.download });
  });
  host = document.createElement('div');
  Object.defineProperty(host, 'clientWidth', { value: 640 });
  Object.defineProperty(host, 'clientHeight', { value: 480 });
  document.body.appendChild(host);
});
afterEach(() => {
  views.forEach(view => view.dispose());
  host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals();
});

function create(data = graph()) {
  const view = createGraph3D(host, data, { labels: true, onNodeClick: vi.fn() });
  views.push(view);
  const renderer = doubles.renderers[0];
  const [scene, camera] = renderer.render.mock.calls.at(-1)! as [THREE.Scene, THREE.PerspectiveCamera];
  return { view, renderer, scene, camera };
}

function publicMeshes(scene: THREE.Scene): THREE.Mesh[] {
  return scene.children.filter((object): object is THREE.Mesh => object instanceof THREE.Mesh && Boolean(object.userData.node));
}

describe('3D scene with a mocked WebGL renderer', () => {
  it('builds spatial public nodes and directed facts with MOVE styling without mutating input', () => {
    const data = graph();
    const before = structuredClone(data);
    data.nodes.forEach(Object.freeze); data.edges.forEach(Object.freeze);
    const { scene } = create(data);
    const nodes = publicMeshes(scene);
    expect(nodes.map(mesh => (mesh.userData.node as GraphNode).id).sort()).toEqual(data.nodes.map(node => node.id).sort());
    expect(nodes.some(mesh => Math.abs(mesh.position.z) > .1)).toBe(true);
    expect(nodes.every(mesh => [mesh.position.x, mesh.position.y, mesh.position.z].every(Number.isFinite))).toBe(true);
    const byId = new Map(nodes.map(mesh => [(mesh.userData.node as GraphNode).id, mesh]));
    const lines = scene.children.filter((object): object is THREE.Line => object instanceof THREE.Line);
    const arrows = scene.children.filter((object): object is THREE.Mesh => object instanceof THREE.Mesh && object.geometry instanceof THREE.ConeGeometry);
    expect(lines).toHaveLength(data.edges.length);
    expect(arrows).toHaveLength(data.edges.length);
    expect(lines[0].material).toBeInstanceOf(THREE.LineDashedMaterial);
    expect(lines[0].geometry.getAttribute('lineDistance')).toBeDefined();
    data.edges.forEach((edge, index) => {
      const positions = lines[index].geometry.getAttribute('position');
      const start = new THREE.Vector3().fromBufferAttribute(positions, 0);
      const end = new THREE.Vector3().fromBufferAttribute(positions, positions.count - 1);
      const source = byId.get(edge.source)!.position, target = byId.get(edge.target)!.position;
      expect(start.distanceTo(source)).toBeLessThan(start.distanceTo(target));
      expect(end.distanceTo(target)).toBeLessThan(end.distanceTo(source));
      const arrowDirection = new THREE.Vector3(0, 1, 0).applyQuaternion(arrows[index].quaternion);
      expect(arrowDirection.dot(target.clone().sub(source).normalize())).toBeGreaterThan(.9);
    });
    expect(data).toEqual(before);
  });

  it('keeps an isolated subject visible and renders a fresh frame before exporting PNG', () => {
    const data = graph();
    data.nodes = data.nodes.filter(node => node.id === MASKED);
    data.edges = []; data.selectedCandidate = null; data.pathEdgeIds = new Set();
    const { view, renderer, scene, camera } = create(data);
    expect(publicMeshes(scene)).toHaveLength(1);
    expect(publicMeshes(scene)[0].userData.node.id).toBe(MASKED);
    expect(camera.position.toArray().every(Number.isFinite)).toBe(true);
    const rendersBeforeExport = renderer.render.mock.calls.length;
    view.download();
    expect(renderer.render).toHaveBeenCalledTimes(rendersBeforeExport + 1);
    expect(capture).toHaveBeenCalledWith('image/png');
    expect(renderer.render.mock.invocationCallOrder.at(-1)!).toBeLessThan(capture.mock.invocationCallOrder[0]);
    expect(downloads).toEqual([{ href: 'data:image/png;base64,scene', filename: `explorer-${MASKED}-3d.png` }]);
  });

  it('disposes GPU resources, animation and listeners once and leaves no canvas behind', () => {
    const addResize = vi.spyOn(window, 'addEventListener');
    const removeResize = vi.spyOn(window, 'removeEventListener');
    const { view, renderer, scene } = create();
    const removeCanvasListener = vi.spyOn(renderer.domElement, 'removeEventListener');
    const resources = new Set<{ dispose(): void }>();
    scene.traverse(object => {
      const drawable = object as THREE.Mesh;
      // Sprite geometry is shared internally by Three.js, not owned by this scene.
      if (object instanceof THREE.Mesh || object instanceof THREE.Line) resources.add(object.geometry);
      const materials = drawable.material ? Array.isArray(drawable.material) ? drawable.material : [drawable.material] : [];
      materials.forEach(material => {
        resources.add(material);
        if (material instanceof THREE.SpriteMaterial && material.map) resources.add(material.map);
      });
    });
    const releases = [...resources].map(resource => vi.spyOn(resource, 'dispose'));
    expect(releases.length).toBeGreaterThan(0);
    const staleFrame = [...scheduled.values()][0];
    const requestedBeforeDispose = requestFrame.mock.calls.length;
    const renderedBeforeDispose = renderer.render.mock.calls.length;
    const resizeListener = addResize.mock.calls.find(([type]) => type === 'resize')![1];
    view.dispose(); view.dispose();
    expect(renderer.dispose).toHaveBeenCalledTimes(1);
    expect(renderer.forceContextLoss).toHaveBeenCalledTimes(1);
    releases.forEach(release => expect(release).toHaveBeenCalledTimes(1));
    expect(cancelFrame).toHaveBeenCalledTimes(1);
    expect(scheduled.size).toBe(0);
    expect(removeResize).toHaveBeenCalledWith('resize', resizeListener);
    expect(removeCanvasListener).toHaveBeenCalledWith('webglcontextlost', expect.any(Function));
    expect(host.querySelector('canvas')).toBeNull();
    expect(scene.children).toHaveLength(0);
    staleFrame(100);
    expect(requestFrame).toHaveBeenCalledTimes(requestedBeforeDispose);
    expect(renderer.render).toHaveBeenCalledTimes(renderedBeforeDispose);
    view.download();
    expect(downloads).toHaveLength(0);
  });
});
