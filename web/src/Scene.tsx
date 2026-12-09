import { useCallback, useEffect, useMemo, useRef } from "react";
import {
  GraphCanvas,
  darkTheme,
  type GraphCanvasRef,
  type InternalGraphPosition,
} from "reagraph";
import { useFrame, useThree } from "@react-three/fiber";
import type { RefObject } from "react";
import {
  BufferGeometry,
  Float32BufferAttribute,
  Color,
  Mesh,
  SphereGeometry,
  MeshBasicMaterial,
  LineSegments,
  LineBasicMaterial,
  PerspectiveCamera,
} from "three";
import { palette, type Dimension, type Frame, type prepare } from "./model";

type Model = NonNullable<ReturnType<typeof prepare>>;
class DisplayStore {
  listeners = new Set<() => void>();
  constructor(public current: Frame | null) {}
  update(next: Frame | null) {
    this.current = next;
    this.listeners.forEach((f) => f());
  }
}
const sphere = new SphereGeometry(1, 12, 10);
const emptyEdges: Model["edges"] = [];
const theme = {
  ...darkTheme,
  canvas: { ...darkTheme.canvas, background: "#101c2a" },
  edge: { ...darkTheme.edge, fill: "#668997", opacity: 0.34 },
  arrow: { ...darkTheme.arrow, fill: "#668997" },
};
function Dot({
  id,
  kind,
  store,
  overview,
}: {
  id: string;
  kind: string;
  store: DisplayStore;
  overview: boolean;
}) {
  const ref = useRef<Mesh<SphereGeometry, MeshBasicMaterial>>(null);
  useEffect(() => {
    const apply = () => {
      const mesh = ref.current;
      if (!mesh) return;
      const f = store.current;
      mesh.visible = overview || !!f?.ids.has(id);
      const target = id === f?.target,
        anchor = f?.step === 4 && f.anchors.has(id);
      mesh.scale.setScalar(
        f?.sizes?.get(id) ?? (overview ? 6.5 : target ? 6 : 4),
      );
      mesh.material.color.set(
        f?.tints?.get(id) ??
          (anchor
            ? palette.anchor
            : palette[kind as keyof typeof palette] || palette.entity),
      );
    };
    apply();
    store.listeners.add(apply);
    return () => {
      store.listeners.delete(apply);
    };
  }, [id, kind, store, overview]);
  return (
    <mesh ref={ref} geometry={sphere} userData={{ type: "node", id }}>
      <meshBasicMaterial />
    </mesh>
  );
}
function Lines({
  store,
  model,
  dim,
  hover,
}: {
  store: DisplayStore;
  model: Model;
  dim: Dimension;
  hover: (s: string) => void;
}) {
  const { invalidate } = useThree();
  const line = useMemo(() => {
    const geometry = new BufferGeometry();
    const capacity = Math.max(
      model.edges.length,
      model.nodes.length * 2,
      ...model.evolutionSizes,
    );
    for (const key of ["position", "color"])
      geometry.setAttribute(
        key,
        new Float32BufferAttribute(new Float32Array(capacity * 6), 3),
      );
    geometry.setDrawRange(0, 0);
    const mesh = new LineSegments(
      geometry,
      new LineBasicMaterial({ vertexColors: true }),
    );
    mesh.frustumCulled = false;
    return mesh;
  }, [model]);
  useEffect(() => {
    const update = () => {
      const f = store.current;
      if (!f) return;
      const points = line.geometry.getAttribute("position"),
        colors = line.geometry.getAttribute("color");
      let index = 0;
      f.edges.forEach((e, i) => {
        const color = new Color(f.colors[i]);
        for (const id of [e.source, e.target]) {
          const p = model.positions[dim][id];
          points.setXYZ(index, p.x, p.y, p.z);
          colors.setXYZ(index++, color.r, color.g, color.b);
        }
      });
      points.needsUpdate = true;
      colors.needsUpdate = true;
      line.geometry.setDrawRange(0, index);
      line.geometry.computeBoundingSphere();
      invalidate();
    };
    update();
    store.listeners.add(update);
    return () => {
      store.listeners.delete(update);
    };
  }, [model, dim, store, line, invalidate]);
  useEffect(
    () => () => {
      line.geometry.dispose();
      line.material.dispose();
    },
    [line],
  );
  return (
    <primitive
      object={line}
      onPointerMove={(event: { index: number }) =>
        hover(store.current?.edges[Math.floor(event.index / 2)]?.relation || "")
      }
      onPointerOut={() => hover("")}
    />
  );
}
function CameraFrame({ graph, model, view, dim, fitKey }: {
  graph: RefObject<GraphCanvasRef | null>; model: Model; view: Frame | null; dim: Dimension; fitKey: string;
}) {
  const remaining = useRef(3);
  const { invalidate } = useThree();
  // Refit only when the visible node set changes, so animation steps keep the user's camera.
  useEffect(() => { remaining.current = 3; invalidate(); }, [dim, model, fitKey, invalidate]);
  useFrame(({camera}) => {
    if (!remaining.current || !(camera instanceof PerspectiveCamera)) return;
    const controls = graph.current?.getControls();
    if (!controls || !graph.current?.getGraph()?.order) { invalidate(); return; }
    if (--remaining.current) { invalidate(); return; }
    const points = (view ? [...view.ids] : model.nodes.map(n => n.id)).map(id => model.positions[dim][id]);
    const bounds = (axis: "x" | "y" | "z") => {
      const values = points.map(p => p[axis]).sort((a,b) => a-b);
      const trim = view ? 0 : Math.floor(values.length * 0.035);
      return [values[trim], values[values.length - trim - 1]];
    };
    const [left,right] = bounds("x"), [bottom,top] = bounds("y"), [back,front] = bounds("z");
    const x=(left+right)/2, y=(bottom+top)/2, z=(front+back)/2;
    const halfHeight = Math.max(24,(top-bottom)/2,(right-left)/(2*camera.aspect));
    const distance = halfHeight * 1.25 / Math.tan(camera.fov*Math.PI/360) + (front-back)/2;
    controls.setLookAt(x,y,z+distance,x,y,z,false);
    controls.update(0);
    invalidate();
  });
  return null;
}

export default function Scene({
  model,
  view,
  dim,
  hover,
}: {
  model: Model;
  view: Frame | null;
  dim: Dimension;
  hover: (s: string) => void;
}) {
  const ref = useRef<GraphCanvasRef | null>(null);
  const store = useMemo(() => new DisplayStore(null), [model]);
  // Reagraph's custom layout consumes xyz; its type includes fields used by force layouts.
  const overrides = useMemo(
    () => ({
      getNodePosition: (id: string) =>
        model.positions[dim][id] as InternalGraphPosition,
    }),
    [model, dim],
  );
  const nodes = useMemo(
    () => model.nodes.map((n) => ({ ...n, label: "", data: { kind: n.kind } })),
    [model],
  );
  const overview = !view;
  const fitKey = useMemo(
    () => (view ? [...view.ids].sort().join("\u0001") : ""),
    [view],
  );
  const render = useCallback(
    ({ node }: { node: { id: string; data?: { kind: string } } }) => (
      <Dot
        id={node.id}
        kind={node.data?.kind || "entity"}
        store={store}
        overview={overview}
      />
    ),
    [store, overview],
  );
  useEffect(() => {
    store.update(view);
  }, [view, store]);
  return (
    <GraphCanvas
      key={dim}
      ref={ref}
      nodes={nodes}
      edges={overview ? model.edges : emptyEdges}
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
      <CameraFrame graph={ref} model={model} view={view} dim={dim} fitKey={fitKey}/>
      {!overview && (
        <Lines model={model} store={store} dim={dim} hover={hover} />
      )}
    </GraphCanvas>
  );
}
