import {readFileSync} from 'node:fs';
import {forceCenter, forceLink, forceManyBody, forceSimulation} from 'd3-force-3d';

const graph = JSON.parse(readFileSync(0, 'utf8'));
const positions = {};
for (const dimensions of [2, 3]) {
  const nodes = graph.nodes.map(({id}) => ({id}));
  const links = graph.edges.map(edge => ({...edge}));
  const simulation = forceSimulation(nodes, dimensions).stop()
    .force('charge', forceManyBody().strength(-95))
    .force('links', forceLink(links).id(node => node.id).distance(35).strength(0.17))
    .force('centre', forceCenter(0, 0, 0));
  simulation.tick(45);
  positions[dimensions] = Object.fromEntries(nodes.map(({id, x, y, z}) =>
    [id, {x, y, z: dimensions === 2 ? 1 : z}]));
}
process.stdout.write(JSON.stringify(positions));
