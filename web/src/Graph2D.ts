import cytoscape, { type ElementDefinition } from 'cytoscape';
import { displayLabel, shortId } from './api';
import type { GraphScene, GraphSceneData, GraphSceneOptions } from './graphScene';

const MIN_ZOOM = 0.2;
const MAX_ZOOM = 2.7;

/** The original public-graph renderer, retained as the 2D fallback. */
export function createGraph2D(host: HTMLDivElement, data: GraphSceneData, options: GraphSceneOptions): GraphScene {
  const nodeById = new Map(data.nodes.map(node => [node.id, node]));
  const elements: ElementDefinition[] = [
    ...data.nodes.map((node, index) => ({
      data: {
        ...node,
        display: shortId(displayLabel(node.label || node.id)),
        selectedCandidate: node.id === data.selectedCandidate ? 'yes' : 'no',
      },
      position: { x: 180 + (index % 6) * 140, y: 80 + Math.floor(index / 6) * 100 },
      classes: node.role,
    })),
    ...data.edges.map(edge => ({
      data: {
        ...edge,
        display: edge.label,
        marked: edge.misfiled ? 'yes' : 'no',
        sensitiveFlag: edge.sensitive ? 'yes' : 'no',
        pathFlag: data.pathEdgeIds.has(edge.id) ? 'yes' : 'no',
      },
    })),
  ];

  const instance = cytoscape({
    container: host,
    elements,
    minZoom: MIN_ZOOM,
    maxZoom: MAX_ZOOM,
    wheelSensitivity: 0.18,
    style: [
      { selector: 'node', style: {
        'background-color': '#dbe3e7', 'border-width': 2, 'border-color': '#fff', width: 36, height: 36,
        label: 'data(display)', 'font-family': '"Be Vietnam Pro", "Segoe UI", sans-serif', 'font-size': 10,
        color: '#445c66', 'text-valign': 'bottom', 'text-margin-y': 8, 'text-wrap': 'wrap',
        'text-max-width': '120px', 'overlay-padding': '6px',
      } },
      { selector: 'node.masked', style: {
        'background-color': '#e67c67', shape: 'round-rectangle', width: 48, height: 48,
        color: '#a24433', 'font-weight': 'bold', 'font-size': 11,
      } },
      { selector: 'node.candidate', style: {
        'background-color': '#79aa9b', width: 39, height: 39, color: '#245d4d',
      } },
      { selector: 'node.public', style: {
        'background-color': '#8677bf', shape: 'hexagon', width: 39, height: 39, color: '#51427e',
      } },
      { selector: 'node[selectedCandidate="yes"]', style: {
        'background-color': '#237b65', 'border-color': '#b7dccb', 'border-width': 6,
        width: 48, height: 48, 'font-weight': 'bold',
      } },
      { selector: 'node.anchor', style: {
        'background-color': '#7c9ec0', 'border-color': '#e0ebf5', 'border-width': 5,
        color: '#395a7d', shape: 'round-rectangle',
      } },
      { selector: 'node.sensitive', style: {
        'background-color': '#b6a1c5', shape: 'diamond', width: 34, height: 34, color: '#755c8b',
      } },
      { selector: 'edge', style: {
        width: 1.2, 'line-color': '#ced8db', 'target-arrow-color': '#bdcccf',
        'target-arrow-shape': 'triangle', 'arrow-scale': 0.65, 'curve-style': 'bezier',
        label: options.labels ? 'data(display)' : '',
        'font-family': '"Be Vietnam Pro", "Segoe UI", sans-serif', 'font-size': 8, color: '#7b8d93',
        'text-background-color': '#fafcfb', 'text-background-opacity': 0.9,
        'text-background-padding': '2px', 'text-rotation': 'autorotate',
      } },
      { selector: 'edge[pathFlag="yes"]', style: {
        'line-color': '#6e9d8d', 'target-arrow-color': '#6e9d8d', width: 2.1,
      } },
      { selector: 'edge[side="release"]', style: { 'line-color': '#b4533d', 'target-arrow-color': '#b4533d' } },
      { selector: 'edge[side="public"]', style: { 'line-color': '#207660', 'target-arrow-color': '#207660' } },
      { selector: 'edge[sensitiveFlag="yes"]', style: {
        'line-color': '#bba5cb', 'target-arrow-color': '#bba5cb', width: 1.8,
      } },
      { selector: 'edge[marked="yes"]', style: {
        'line-color': '#dc7862', 'target-arrow-color': '#dc7862', 'line-style': 'dashed',
        width: 2.5, color: '#b65642',
      } },
      { selector: ':selected', style: { 'border-color': '#233e47', 'border-width': 3 } },
    ],
    layout: {
      name: 'cose', animate: false, randomize: false, fit: true, padding: 48,
      nodeRepulsion: () => 10000, idealEdgeLength: () => 115,
      edgeElasticity: () => 90, numIter: 700, gravity: 0.15,
    } as cytoscape.LayoutOptions,
  });

  let disposed = false;
  instance.on('tap', 'node', event => {
    const node = nodeById.get(event.target.id());
    if (!disposed && node) options.onNodeClick(node);
  });

  // Keep the user's pan and zoom when the surrounding layout changes size.
  const resize = () => { if (!disposed) instance.resize(); };
  const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize);
  if (observer) observer.observe(host);
  else window.addEventListener('resize', resize);

  return {
    zoom(factor) {
      if (disposed || !Number.isFinite(factor) || factor <= 0) return;
      instance.zoom(Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, instance.zoom() * factor)));
    },
    fit() {
      if (!disposed) instance.fit(undefined, 45);
    },
    download() {
      if (disposed) return;
      const anchor = document.createElement('a');
      anchor.href = instance.png({ full: true, scale: 2, bg: '#fafcfb' });
      anchor.download = `explorer-${data.subjectId}-2d.png`;
      anchor.click();
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      observer?.disconnect();
      window.removeEventListener('resize', resize);
      instance.destroy();
    },
  };
}
