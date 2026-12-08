import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { displayLabel, shortId, type GraphNode } from './api';
import { type GraphScene, type GraphSceneData, type GraphSceneOptions } from './graphScene';

const colors: Record<GraphNode['role'], string> = {
  masked: '#ed927c', candidate: '#79c6aa', anchor: '#8cb7e3',
  sensitive: '#c5a8e2', context: '#a6bdb8', public: '#9c92db',
};

/** Deterministic spatial layout; only presentation coordinates are calculated here. */
function layout(data: GraphSceneData): Map<string, THREE.Vector3> {
  const nodes = [...data.nodes].sort((a, b) => a.id.localeCompare(b.id));
  const positions = new Map<string, THREE.Vector3>();
  const radius = 35 + Math.sqrt(nodes.length) * 5;
  nodes.forEach((node, index) => {
    const y = 1 - 2 * (index + .5) / Math.max(1, nodes.length);
    const angle = index * Math.PI * (3 - Math.sqrt(5));
    const ring = Math.sqrt(1 - y * y);
    positions.set(node.id, new THREE.Vector3(Math.cos(angle) * ring, y, Math.sin(angle) * ring).multiplyScalar(radius));
  });
  const pinned = new Set([data.subjectId, data.selectedCandidate]);
  positions.get(data.subjectId)?.set(-24, 0, 0);
  if (data.selectedCandidate) positions.get(data.selectedCandidate)?.set(24, 0, 0);

  for (let step = 0; step < 150; step++) {
    const forces = nodes.map(() => new THREE.Vector3());
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const delta = positions.get(nodes[i].id)!.clone().sub(positions.get(nodes[j].id)!);
        const distance = Math.max(1, delta.length());
        delta.multiplyScalar(280 / (distance * distance * distance));
        forces[i].add(delta); forces[j].sub(delta);
      }
    }
    const indexById = new Map(nodes.map((node, index) => [node.id, index]));
    for (const edge of data.edges) {
      const a = indexById.get(edge.source), b = indexById.get(edge.target);
      if (a === undefined || b === undefined || a === b) continue;
      const delta = positions.get(edge.target)!.clone().sub(positions.get(edge.source)!);
      const length = Math.max(.1, delta.length());
      delta.multiplyScalar(.035 * (length - 28) / length);
      forces[a].add(delta); forces[b].sub(delta);
    }
    nodes.forEach((node, index) => {
      if (pinned.has(node.id)) return;
      const point = positions.get(node.id)!;
      forces[index].addScaledVector(point, -.004);
      point.add(forces[index].clampLength(0, 2).multiplyScalar(1 - step / 190));
    });
  }
  return positions;
}

export function createGraph3D(host: HTMLDivElement, data: GraphSceneData, options: GraphSceneOptions): GraphScene {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: 'low-power' });
  const resources = new Set<{ dispose(): void }>();
  const cleanups: (() => void)[] = [];
  let disposed = false;
  let frame = 0;
  let dirty = true;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, .1, 4000);

  const own = <T extends { dispose(): void }>(resource: T): T => { resources.add(resource); return resource; };
  function dispose() {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(frame);
    cleanups.forEach(cleanup => cleanup());
    resources.forEach(resource => resource.dispose());
    scene.clear();
    renderer.dispose();
    renderer.forceContextLoss();
    renderer.domElement.remove();
    host.style.cursor = '';
    host.removeAttribute('title');
  }

  try {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor('#10232c');
    renderer.domElement.setAttribute('aria-hidden', 'true');
    host.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight('#e5f0ff', 1.6));
    const key = new THREE.DirectionalLight('#ffffff', 2.2);
    key.position.set(60, 90, 100); scene.add(key);
    const rim = new THREE.DirectionalLight('#6bacd3', 1.2);
    rim.position.set(-70, -20, -80); scene.add(rim);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = .09;
    controls.minDistance = 12;
    controls.maxDistance = 2000;
    controls.enablePan = true;
    cleanups.push(() => controls.dispose());

    let labelPadding = 0;
    function label(text: string, color: string, height: number): THREE.Sprite {
      const canvas = document.createElement('canvas');
      const context = canvas.getContext('2d');
      if (!context) throw new Error('Canvas text is unavailable');
      const font = '500 28px "Be Vietnam Pro", "Segoe UI", sans-serif';
      context.font = font;
      canvas.width = Math.min(960, Math.ceil(context.measureText(text).width) + 28);
      canvas.height = 58;
      context.font = font;
      context.fillStyle = 'rgba(12, 28, 36, 0.88)';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.fillStyle = color;
      context.textAlign = 'center'; context.textBaseline = 'middle';
      context.fillText(text, canvas.width / 2, canvas.height / 2, canvas.width - 18);
      const texture = own(new THREE.CanvasTexture(canvas));
      texture.colorSpace = THREE.SRGBColorSpace;
      const material = own(new THREE.SpriteMaterial({ map: texture, transparent: true, depthWrite: false }));
      const sprite = new THREE.Sprite(material);
      sprite.scale.set(height * canvas.width / canvas.height, height, 1);
      labelPadding = Math.max(labelPadding, Math.hypot(sprite.scale.x, sprite.scale.y) / 2);
      return sprite;
    }

    const positions = layout(data);
    const fitPoints = [...positions.values()];
    const pickables: THREE.Mesh[] = [];
    const nodeRadius = new Map<string, number>();
    for (const node of data.nodes) {
      const selected = node.id === data.selectedCandidate;
      const radius = node.role === 'masked' || selected ? 4.1 : node.role === 'context' ? 2.7 : 3.3;
      nodeRadius.set(node.id, radius);
      const geometry = own(node.role === 'masked' ? new THREE.BoxGeometry(6.7, 6.7, 6.7)
        : node.role === 'sensitive' ? new THREE.OctahedronGeometry(radius)
        : node.role === 'anchor' ? new THREE.IcosahedronGeometry(radius, 0)
        : new THREE.SphereGeometry(radius, 20, 14));
      const color = selected ? '#9de6bf' : colors[node.role];
      const material = own(new THREE.MeshStandardMaterial({ color, roughness: .32, metalness: .12,
        emissive: color, emissiveIntensity: selected ? .24 : .06 }));
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.copy(positions.get(node.id)!);
      mesh.userData.node = node;
      scene.add(mesh); pickables.push(mesh);
      if (selected) {
        const halo = new THREE.Mesh(own(new THREE.SphereGeometry(radius + 1.3, 20, 14)),
          own(new THREE.MeshBasicMaterial({ color: '#a0e7ba', transparent: true, opacity: .14, depthWrite: false })));
        mesh.add(halo);
      }
      const name = label(shortId(displayLabel(node.label || node.id)), color, 4.8);
      name.position.copy(mesh.position).add(new THREE.Vector3(0, -radius - 4.4, 0));
      scene.add(name);
    }

    const groups = new Map<string, string[]>();
    for (const edge of data.edges) {
      const pair = [edge.source, edge.target].sort().join('\0');
      groups.set(pair, [...(groups.get(pair) || []), edge.id]);
    }
    for (const edge of data.edges) {
      const source = positions.get(edge.source), target = positions.get(edge.target);
      if (!source || !target) continue;
      const siblings = groups.get([edge.source, edge.target].sort().join('\0'))!;
      const index = siblings.indexOf(edge.id);
      const color = edge.misfiled ? '#ef957d' : edge.sensitive ? '#bba1d6'
        : edge.side === 'release' ? '#e98d76' : edge.side === 'public' ? '#80cdb1'
        : data.pathEdgeIds.has(edge.id) ? '#80cdb1' : '#658695';
      let curve: THREE.Curve<THREE.Vector3>;
      if (edge.source === edge.target) {
        const r = 9 + index * 4;
        curve = new THREE.CatmullRomCurve3([source.clone().add(new THREE.Vector3(3, 0, 0)),
          source.clone().add(new THREE.Vector3(r, r, r / 2)), source.clone().add(new THREE.Vector3(-r, r, r / 2)),
          source.clone().add(new THREE.Vector3(-3, 0, 0))]);
      } else {
        const direction = target.clone().sub(source).normalize();
        const start = source.clone().addScaledVector(direction, nodeRadius.get(edge.source) || 3.3);
        const end = target.clone().addScaledVector(direction, -(nodeRadius.get(edge.target) || 3.3) - .5);
        // Canonical side keeps reverse-direction and parallel facts separated.
        const canonical = edge.source < edge.target ? direction : direction.clone().negate();
        let side = canonical.clone().cross(new THREE.Vector3(0, 1, 0));
        if (side.lengthSq() < .01) side = canonical.clone().cross(new THREE.Vector3(1, 0, 0));
        side.normalize().multiplyScalar((index - (siblings.length - 1) / 2) * 7);
        curve = new THREE.QuadraticBezierCurve3(start, start.clone().add(end).multiplyScalar(.5).add(side), end);
      }
      const points = curve.getPoints(32);
      fitPoints.push(...points);
      const geometry = own(new THREE.BufferGeometry().setFromPoints(points));
      const material = own(edge.misfiled
        ? new THREE.LineDashedMaterial({ color, dashSize: 2.2, gapSize: 1.4, transparent: true, opacity: .95 })
        : new THREE.LineBasicMaterial({ color, transparent: true, opacity: .8 }));
      const line = new THREE.Line(geometry, material);
      if (edge.misfiled) line.computeLineDistances();
      scene.add(line);
      const arrow = new THREE.Mesh(own(new THREE.ConeGeometry(1.2, 3.4, 10)), own(new THREE.MeshBasicMaterial({ color })));
      arrow.position.copy(curve.getPoint(.9));
      arrow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), curve.getTangent(.9).normalize());
      scene.add(arrow);
      if (options.labels) {
        const name = label(edge.label, edge.misfiled ? '#ffc1ad' : '#cfdee6', 3.6);
        name.position.copy(curve.getPoint(.5)).add(new THREE.Vector3(0, 1.8, 0));
        scene.add(name);
      }
    }

    const bounds = new THREE.Box3().setFromPoints(fitPoints);
    const center = bounds.isEmpty() ? new THREE.Vector3() : bounds.getCenter(new THREE.Vector3());
    const radius = bounds.isEmpty() ? 30 : Math.max(22, ...fitPoints.map(point => point.distanceTo(center)));
    function fit() {
      const direction = camera.position.clone().sub(controls.target);
      if (direction.lengthSq() < 1) direction.set(.6, .35, 1.1);
      const vertical = THREE.MathUtils.degToRad(camera.fov);
      const horizontal = 2 * Math.atan(Math.tan(vertical / 2) * camera.aspect);
      const distance = (radius + Math.max(14, labelPadding)) / Math.sin(Math.min(vertical, horizontal) / 2) * 1.08;
      controls.target.copy(center);
      camera.position.copy(center).addScaledVector(direction.normalize(), distance);
      camera.far = Math.max(4000, distance * 10);
      camera.updateProjectionMatrix(); controls.update(); dirty = true;
    }
    function resize() {
      const width = Math.max(1, host.clientWidth), height = Math.max(1, host.clientHeight);
      renderer.setSize(width, height);
      camera.aspect = width / height;
      camera.updateProjectionMatrix(); dirty = true;
    }
    resize(); fit();
    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(resize); observer.observe(host);
      cleanups.push(() => observer.disconnect());
    } else {
      window.addEventListener('resize', resize);
      cleanups.push(() => window.removeEventListener('resize', resize));
    }

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let down: { x: number; y: number; pointerId: number } | undefined;
    let hovered: THREE.Mesh | undefined;
    function hit(event: PointerEvent): THREE.Mesh | undefined {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.set((event.clientX - rect.left) / Math.max(1, rect.width) * 2 - 1,
        -((event.clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1);
      raycaster.setFromCamera(pointer, camera);
      return raycaster.intersectObjects(pickables, false)[0]?.object as THREE.Mesh | undefined;
    }
    function hover(event: PointerEvent) {
      if (event.isPrimary === false) return;
      const next = hit(event);
      if (next === hovered) return;
      hovered?.scale.setScalar(1); hovered = next; hovered?.scale.setScalar(1.15);
      host.style.cursor = next ? 'pointer' : 'grab';
      host.title = next ? displayLabel((next.userData.node as GraphNode).label) : '';
      dirty = true;
    }
    function pointerDown(event: PointerEvent) {
      down = event.button === 0 && event.isPrimary !== false
        ? { x: event.clientX, y: event.clientY, pointerId: event.pointerId } : undefined;
    }
    function pointerUp(event: PointerEvent) {
      if (event.button === 0 && event.isPrimary !== false && down && down.pointerId === event.pointerId
        && Math.hypot(event.clientX - down.x, event.clientY - down.y) < 5) {
        const mesh = hit(event);
        if (mesh) options.onNodeClick(mesh.userData.node as GraphNode);
      }
      down = undefined;
    }
    function leave() { hovered?.scale.setScalar(1); hovered = undefined; host.style.cursor = 'grab'; host.title = ''; dirty = true; }
    function pointerCancel() { down = undefined; leave(); }
    function contextLost(event: Event) { event.preventDefault(); if (!disposed) options.onError?.(); }
    renderer.domElement.addEventListener('pointerdown', pointerDown);
    renderer.domElement.addEventListener('pointerup', pointerUp);
    renderer.domElement.addEventListener('pointermove', hover);
    renderer.domElement.addEventListener('pointerleave', leave);
    renderer.domElement.addEventListener('pointercancel', pointerCancel);
    renderer.domElement.addEventListener('webglcontextlost', contextLost);
    cleanups.push(() => {
      renderer.domElement.removeEventListener('pointerdown', pointerDown);
      renderer.domElement.removeEventListener('pointerup', pointerUp);
      renderer.domElement.removeEventListener('pointermove', hover);
      renderer.domElement.removeEventListener('pointerleave', leave);
      renderer.domElement.removeEventListener('pointercancel', pointerCancel);
      renderer.domElement.removeEventListener('webglcontextlost', contextLost);
    });
    host.style.cursor = 'grab';
    function animate() {
      if (disposed) return;
      const changed = controls.update();
      if (!document.hidden && (dirty || changed)) { renderer.render(scene, camera); dirty = false; }
      frame = requestAnimationFrame(animate);
    }
    animate();

    return {
      fit,
      zoom(factor) {
        if (disposed || !Number.isFinite(factor) || factor <= 0) return;
        const offset = camera.position.clone().sub(controls.target);
        const distance = THREE.MathUtils.clamp(offset.length() / factor, controls.minDistance, controls.maxDistance);
        camera.position.copy(controls.target).addScaledVector(offset.normalize(), distance);
        controls.update(); dirty = true;
      },
      download() {
        if (disposed) return;
        renderer.render(scene, camera);
        const anchor = document.createElement('a');
        anchor.href = renderer.domElement.toDataURL('image/png');
        anchor.download = `explorer-${data.subjectId}-3d.png`;
        anchor.click();
      },
      dispose,
    };
  } catch (error) { dispose(); throw error; }
}
