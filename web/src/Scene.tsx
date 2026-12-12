import { useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState, type PointerEvent, type Ref, type RefObject } from "react";
import { GraphCanvas, darkTheme, type GraphCanvasRef, type InternalGraphPosition } from "reagraph";
import { useFrame, useThree } from "@react-three/fiber";
import {
  BufferGeometry, Color, Float32BufferAttribute, LineBasicMaterial,
  LineSegments, Mesh, MeshBasicMaterial, PerspectiveCamera, QuadraticBezierCurve3, SphereGeometry, Vector3, type Camera,
} from "three";
import {
  nodeName, palette, relationName, tripleKey, type Dimension, type Edge, type Frame,
  type MethodStep, type Point, type prepare,
} from "./model";
import { fmt } from "./Algorithms";

type Model = ReturnType<typeof prepare>;
export type SceneControls = { zoom: (factor: number) => void };
type Label = {
  key: string; points: Point[]; text: string; title: string; color: string; node?: boolean;
};
type Drag = {
  id: string;
  pointerId: number;
  clientX: number;
  clientY: number;
  origin: Vector3;
};

class DisplayStore {
  listeners = new Set<() => void>();

  constructor(public current: Frame, public positions: Record<string, Point>) {}

  update(frame: Frame, positions: Record<string, Point>) {
    this.current = frame;
    this.positions = positions;
    this.listeners.forEach((listener) => listener());
  }
}

const sphere = new SphereGeometry(1, 16, 12);
const theme = {
  ...darkTheme,
  canvas: { ...darkTheme.canvas, background: "#101c2a" },
};
const emptyEdges: never[] = [];
const noRaycast = () => {};
const curveSegments = 12;

function edgeCurve(edge: Edge, view: Frame, positions: Record<string, Point>, bend: number) {
  const { [edge.source]: source, [edge.target]: target } = positions;
  const from = new Vector3(source.x, source.y, source.z);
  const to = new Vector3(target.x, target.y, target.z);
  const direction = to.clone().sub(from);
  const normal = new Vector3(-direction.y, direction.x, 0).normalize();
  const orientation = edge.source < edge.target ? 1 : -1;
  const control = from.clone().lerp(to, 0.5).addScaledVector(normal, 2 * bend * orientation);
  const startDirection = control.clone().sub(from).normalize();
  const endDirection = to.clone().sub(control).normalize();
  from.addScaledVector(startDirection, (view.sizes?.get(edge.source) ?? 6) + 2);
  to.addScaledVector(endDirection, -(view.sizes?.get(edge.target) ?? 6) - 3);
  return { curve: new QuadraticBezierCurve3(from, control, to), endDirection };
}

function Dot({ id, kind, origin, store }: {
  id: string; kind: string; origin: Point; store: DisplayStore;
}) {
  const ref = useRef<Mesh<SphereGeometry, MeshBasicMaterial>>(null);
  useEffect(() => {
    const apply = () => {
      const mesh = ref.current;
      if (!mesh) return;
      const frame = store.current;
      const point = store.positions[id];
      mesh.visible = frame.ids.has(id);
      mesh.position.set(point.x - origin.x, point.y - origin.y, point.z - origin.z);
      mesh.scale.setScalar(frame.sizes?.get(id) ?? (id === frame.target ? 8 : 5));
      mesh.material.color.set(frame.tints?.get(id)
        ?? palette[kind as keyof typeof palette] ?? palette.entity);
    };
    apply();
    store.listeners.add(apply);
    return () => { store.listeners.delete(apply); };
  }, [id, kind, origin, store]);
  return (
    <mesh ref={ref} geometry={sphere} raycast={noRaycast}>
      <meshBasicMaterial />
    </mesh>
  );
}

function Lines({ store, model }: { store: DisplayStore; model: Model }) {
  const { invalidate } = useThree();
  const line = useMemo(() => {
    const geometry = new BufferGeometry();
    for (const attribute of ["position", "color"]) {
      geometry.setAttribute(attribute, new Float32BufferAttribute(model.edgeCapacity * (curveSegments + 2) * 6, 3));
    }
    geometry.setDrawRange(0, 0);
    const mesh = new LineSegments(geometry, new LineBasicMaterial({ vertexColors: true }));
    mesh.frustumCulled = false;
    return mesh;
  }, [model.edgeCapacity]);

  useEffect(() => {
    const apply = () => {
      const frame = store.current;
      const positions = line.geometry.getAttribute("position");
      const colors = line.geometry.getAttribute("color");
      let vertex = 0;
      for (const [i, edge] of frame.edges.entries()) {
        const bend = model.bends.get(tripleKey(edge)) ?? 0;
        const { curve, endDirection } = edgeCurve(edge, frame, store.positions, bend);
        const end = curve.v2;
        const base = end.clone().addScaledVector(endDirection, -7);
        const wing = new Vector3(-endDirection.y, endDirection.x, 0).normalize().multiplyScalar(3);
        const tint = new Color(frame.colors[i]);
        const write = (point: Vector3) => {
          positions.setXYZ(vertex, point.x, point.y, point.z);
          colors.setXYZ(vertex++, tint.r, tint.g, tint.b);
        };
        const points = curve.getPoints(bend ? curveSegments : 1);
        for (let j = 1; j < points.length; j++) {
          write(points[j - 1]);
          write(points[j]);
        }
        for (const point of [end, base.clone().add(wing), end, base.sub(wing)]) write(point);
      }
      positions.needsUpdate = true;
      colors.needsUpdate = true;
      line.geometry.setDrawRange(0, vertex);
      invalidate();
    };
    apply();
    store.listeners.add(apply);
    return () => { store.listeners.delete(apply); };
  }, [invalidate, line, model.bends, store]);

  useEffect(() => () => {
    line.geometry.dispose();
    line.material.dispose();
  }, [line]);
  return <primitive object={line} />;
}

function CameraAndLabels({
  graph, model, labels, layer, cameraRef, layoutReset,
}: {
  graph: RefObject<GraphCanvasRef | null>;
  model: Model;
  labels: Label[];
  layer: RefObject<HTMLDivElement | null>;
  cameraRef: RefObject<Camera | null>;
  layoutReset: number;
}) {
  const remaining = useRef(3);
  const point = useMemo(() => new Vector3(), []);
  const { camera, invalidate, size } = useThree();
  useEffect(() => {
    cameraRef.current = camera;
    return () => { cameraRef.current = null; };
  }, [camera, cameraRef]);
  useEffect(() => {
    remaining.current = 3;
    invalidate();
  }, [model, size.width, size.height, invalidate, layoutReset]);
  useEffect(() => { invalidate(); }, [labels, invalidate]);

  useFrame(({ camera }) => {
    if (remaining.current && camera instanceof PerspectiveCamera) {
      const controls = graph.current?.getControls();
      if (controls && graph.current?.getGraph()?.order && --remaining.current === 0) {
        const height = Math.max(model.halfHeight + 47, model.halfWidth / camera.aspect);
        const distance = height / Math.tan(camera.fov * Math.PI / 360) + 18;
        controls.setLookAt(0, 0, distance, 0, 0, 0, false);
        controls.update(0);
      } else {
        invalidate();
      }
    }
    if (!layer.current) return;
    camera.updateMatrixWorld();
    const placed: { left: number; top: number; right: number; bottom: number }[] = [];
    const projections = labels.flatMap((label, i) => {
      const element = layer.current?.children[i] as HTMLElement | undefined;
      if (!element || element.dataset.key !== label.key) return [];
      const width = element.offsetWidth, height = element.offsetHeight;
      const options = label.points.map((p) => {
        point.set(p.x, p.y, p.z).project(camera);
        const x = (point.x + 1) * size.width / 2, y = (1 - point.y) * size.height / 2;
        const left = x - width / 2, top = label.node ? y + 9 : y - height / 2;
        return { x, y, z: point.z, left, top, right: left + width, bottom: top + height };
      });
      let option = options[0], minimum = Infinity;
      // A small offset keeps a relation label next to its curve in a dense cluster.
      for (const offset of label.node ? [0] : [0, -4, 4, -8, 8]) {
        for (const candidate of options) {
          const top = candidate.top + offset, bottom = candidate.bottom + offset;
          const overlap = placed.reduce((area, other) => area +
            Math.max(0, Math.min(candidate.right, other.right) - Math.max(candidate.left, other.left) + 1) *
            Math.max(0, Math.min(bottom, other.bottom) - Math.max(top, other.top) + 1), 0);
          if (overlap < minimum) {
            option = { ...candidate, top, bottom, y: candidate.y + offset };
            minimum = overlap;
          }
          if (minimum === 0) break;
        }
        if (minimum === 0) break;
      }
      placed.push(option);
      return [{ element, ...option }];
    });
    for (const { element, x, y, z } of projections) {
      element.style.left = `${x}px`;
      element.style.top = `${y}px`;
      element.style.visibility = z >= -1 && z <= 1 ? "visible" : "hidden";
    }
  });
  return null;
}

function graphLabels(
  model: Model, view: Frame, positions: Record<string, Point>, scores: Map<string, number>, step?: MethodStep,
) {
  // Reserve space for node names first. Each relation label can slide along its edge.
  const labels: Label[] = [];
  for (const node of model.nodes) {
    if (!view.ids.has(node.id)) continue;
    const isTarget = node.id === view.target;
    const degree = isTarget ? view.anchors.size : node.degree;
    const degreeCorpus = isTarget && view.step === 1 ? "00" : model.corpus;
    const score = scores.get(node.id);
    const calculation = node.id === step?.anchor ? step.calculation : undefined;
    const note = calculation?.kind === "allocation" || calculation?.kind === "adamic" || calculation?.kind === "weighted"
      ? ` · bậc ${calculation.anchor_degree.toLocaleString("vi-VN")}`
      : calculation?.kind === "relation" && step?.idf !== undefined ? ` · IDF ${fmt(step.idf)}` : "";
    labels.push({
      key: node.id,
      points: [positions[node.id]],
      text: nodeName(node) + (score === undefined ? "" : ` · ${fmt(score)}`) + note,
      title: (node.label ?? node.id) + (degree !== undefined ? ` · bậc ${degree} (corpus ${degreeCorpus})` : ""),
      color: view.tints?.get(node.id) ?? palette[node.kind as keyof typeof palette] ?? palette.entity,
      node: true,
    });
  }
  for (const [index, edge] of view.edges.entries()) {
    if (edge.quiet) continue;
    const alongTarget = edge.source === view.target || edge.target === view.target;
    const reversed = positions[edge.source].x > positions[edge.target].x;
    const bend = model.bends.get(tripleKey(edge)) ?? 0;
    const { curve } = edgeCurve(edge, view, positions, bend);
    const ratios = alongTarget
      ? [0.5, 0.48, 0.52, 0.45, 0.55, 0.4, 0.6, 0.35, 0.65, 0.3, 0.7]
      : [0.6, 0.56, 0.64, 0.52, 0.68, 0.48, 0.72, 0.44, 0.76, 0.4, 0.8, 0.36, 0.84, 0.32, 0.88, 0.28];
    const points = ratios.map((ratio) => curve.getPoint(reversed ? 1 - ratio : ratio));
    labels.push({
      key: edge.id, points, text: relationName(edge.relation),
      title: `${edge.source} → ${edge.target}\n${edge.relation}`,
      color: view.colors[index],
    });
  }
  return labels;
}

export default function Scene({
  ref, model, view, dim, scores, step, layoutReset,
}: {
  ref?: Ref<SceneControls>;
  model: Model; view: Frame; dim: Dimension; scores: Map<string, number>;
  step?: MethodStep;
  layoutReset: number;
}) {
  const graph = useRef<GraphCanvasRef>(null);
  useImperativeHandle(ref, () => ({
    zoom(factor) {
      const controls = graph.current?.getControls();
      if (controls) {
        void controls.dollyTo(controls.distance / factor, false);
        controls.update(0);
      }
    },
  }), []);
  const layer = useRef<HTMLDivElement>(null);
  const camera = useRef<Camera>(null);
  const drag = useRef<Drag>(null);
  const [dragged, setDragged] = useState<string>();
  const [placed, setPlaced] = useState<Partial<Record<Dimension, Record<string, Point>>>>({});
  const base = model.positions[dim];
  const positions = useMemo(() => ({ ...base, ...placed[dim] }), [base, placed, dim]);
  const store = useMemo(() => new DisplayStore(view, positions), [model, dim]);
  const overrides = useMemo(() => ({
    getNodePosition: (id: string) => base[id] as InternalGraphPosition,
  }), [base]);
  const render = useCallback(({ node }: { node: { id: string; kind?: string } }) =>
    <Dot id={node.id} kind={node.kind ?? "entity"} origin={base[node.id]} store={store} />, [base, store]);
  const labels = useMemo(() => graphLabels(model, view, positions, scores, step), [model, view, positions, scores, step]);
  useEffect(() => { store.update(view, positions); }, [view, positions, store]);
  useEffect(() => {
    setPlaced({});
  }, [layoutReset, model]);
  useEffect(() => {
    drag.current = null;
    setDragged(undefined);
  }, [dim, view.step, layoutReset]);

  function startDrag(event: PointerEvent<HTMLSpanElement>, id: string) {
    if (event.button !== 0 || !event.isPrimary || !camera.current) return;
    const point = positions[id];
    drag.current = {
      id, pointerId: event.pointerId, clientX: event.clientX, clientY: event.clientY,
      origin: new Vector3(point.x, point.y, point.z).project(camera.current),
    };
    event.currentTarget.setPointerCapture(event.pointerId);
    setDragged(id);
  }

  function moveDrag(event: PointerEvent<HTMLSpanElement>) {
    const active = drag.current;
    const bounds = layer.current?.getBoundingClientRect();
    if (active?.pointerId !== event.pointerId || !bounds?.width || !bounds.height || !camera.current) return;
    // Unproject at the node's original depth so dragging follows the screen in 2D and 3D.
    const x = active.origin.x + 2 * (event.clientX - active.clientX) / bounds.width;
    const y = active.origin.y - 2 * (event.clientY - active.clientY) / bounds.height;
    const point = new Vector3(x, y, active.origin.z).unproject(camera.current);
    setPlaced((previous) => ({
      ...previous,
      [dim]: { ...previous[dim], [active.id]: { x: point.x, y: point.y, z: dim === "2" ? 0 : point.z } },
    }));
  }

  function endDrag(event: PointerEvent<HTMLSpanElement>) {
    if (drag.current?.pointerId !== event.pointerId) return;
    drag.current = null;
    setDragged(undefined);
  }

  return (
    <>
      <GraphCanvas
        key={dim}
        ref={graph}
        nodes={model.nodes}
        edges={emptyEdges}
        animated={false}
        labelType="none"
        theme={theme}
        renderNode={render}
        layoutType="custom"
        layoutOverrides={overrides}
        cameraMode={dim === "2" ? "pan" : "rotate"}
        minDistance={5}
        maxDistance={15000}
        edgeArrowPosition="none"
      >
        <CameraAndLabels graph={graph} model={model}
          labels={labels} layer={layer} cameraRef={camera} layoutReset={layoutReset} />
        <Lines model={model} store={store} />
      </GraphCanvas>
      <div className="graph-labels" ref={layer}>
        {labels.map((label) => (
          <span key={label.key} data-key={label.key} title={label.title}
            className={label.node ? "node-label" : "edge-label"}
            data-dragging={dragged === label.key ? "true" : undefined}
            onPointerDown={label.node ? (event) => startDrag(event, label.key) : undefined}
            onPointerMove={label.node ? moveDrag : undefined}
            onPointerUp={label.node ? endDrag : undefined}
            onPointerCancel={label.node ? endDrag : undefined}
            onLostPointerCapture={label.node ? endDrag : undefined}
            style={{ "--tint": label.color } as React.CSSProperties}>
            {label.text}
          </span>
        ))}
      </div>
    </>
  );
}
