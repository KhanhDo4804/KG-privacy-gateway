import { useEffect, useMemo, useRef, useState } from 'react';
import { Download, Focus, LoaderCircle, Minus, Plus, ScanLine } from 'lucide-react';
import { type ExplorerData, type GraphNode, displayLabel } from './api';
import { createGraph2D } from './Graph2D';
import { selectGraph, type GraphScene } from './graphScene';

interface Props { data: ExplorerData; onCandidate: (id: string) => void; twoKey?: boolean }
const defaultLabels: Record<string, string> = { masked: 'Mã ẩn danh', candidate: 'Ứng viên', anchor: 'Kết nối chung', sensitive: 'Thông tin nhạy cảm', context: 'Ngữ cảnh', public: 'Hồ sơ công khai' };

export default function Graph({ data, onCandidate, twoKey = false }: Props) {
  const roleLabel = twoKey ? {...defaultLabels, candidate: 'Node tên', context: 'Thực thể'} : defaultLabels;
  const legendRoles = twoKey ? ['masked', 'candidate', 'context', 'public'] : ['masked', 'candidate', 'anchor', 'sensitive'];
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<GraphScene | null>(null);
  const [mode, setMode] = useState<'3d' | '2d'>(twoKey ? '2d' : '3d');
  const [edgeLabels, setEdgeLabels] = useState(true);
  const [evidenceOnly, setEvidenceOnly] = useState(false);
  const [picked, setPicked] = useState<GraphNode | null>(null);
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState('');
  const [failed, setFailed] = useState(false);
  const onCandidateRef = useRef(onCandidate);
  onCandidateRef.current = onCandidate;
  const graph = useMemo(() => selectGraph(data, evidenceOnly), [data, evidenceOnly]);

  useEffect(() => {
    if (!host.current) return;
    const container = host.current;
    let active = true;
    let instance: GraphScene | undefined;
    setReady(false); setPicked(null); setFailed(false);
    function fallback() {
      if (!active) return;
      setNotice('Chưa mở được 3D trên trình duyệt này. Đang hiển thị 2D.');
      setMode('2d');
    }
    const options = {
      labels: edgeLabels,
      onNodeClick(node: GraphNode) {
        if (!active) return;
        if (!twoKey && node.role === 'candidate' && node.id !== graph.selectedCandidate) onCandidateRef.current(node.id);
        else setPicked(node);
      },
      onError: fallback,
    };
    async function initialise() {
      try {
        if (mode === '3d') {
          const { createGraph3D } = await import('./Graph3D');
          if (!active) return;
          instance = createGraph3D(container, graph, options);
        } else instance = createGraph2D(container, graph, options);
        if (!active) { instance.dispose(); return; }
        scene.current = instance;
        setReady(true);
      } catch {
        if (!active) return;
        if (mode === '3d') fallback();
        else { setFailed(true); setNotice('Chưa mở được đồ thị. Bạn vẫn có thể chọn ứng viên và xem bảng bằng chứng.'); }
      }
    }
    void initialise();
    return () => {
      active = false;
      if (scene.current === instance) scene.current = null;
      instance?.dispose();
    };
  }, [graph, mode, edgeLabels, twoKey]);

  function switchMode(next: '3d' | '2d') {
    if (next === mode) return;
    setNotice(''); setMode(next);
  }

  return <section className="graph-card">
    <div className="panel-heading"><h2>Đồ thị kết nối</h2><div className="graph-heading-actions">
      <div className="graph-mode" role="group" aria-label="Chế độ đồ thị">
        <button aria-pressed={mode === '3d'} onClick={() => switchMode('3d')}>3D</button>
        <button aria-pressed={mode === '2d'} onClick={() => switchMode('2d')}>2D</button>
      </div>
      <button className="icon-button" disabled={!ready} onClick={() => scene.current?.download()} title="Tải ảnh PNG" aria-label="Tải ảnh PNG"><Download size={17} /></button>
    </div></div>
    <div className="graph-options"><label><input type="checkbox" checked={edgeLabels} onChange={event => setEdgeLabels(event.target.checked)} /> Tên quan hệ</label>
      {!twoKey && <label><input type="checkbox" checked={evidenceOnly} onChange={event => setEvidenceOnly(event.target.checked)} /> Chỉ kết nối chính</label>}
      <span>{graph.nodes.length} nút · {graph.edges.length} cạnh</span></div>
    {notice && <p className="graph-status" role="status">{notice}</p>}
    <div className={`graph-canvas-wrap ${mode === '3d' ? 'graph-space' : ''}`}>
      <div className="graph-canvas" ref={host} role="img" aria-busy={!ready && !failed} aria-label={`Đồ thị ${mode === '3d' ? '3D' : '2D'} kết nối của mã ẩn danh và các ứng viên.`} />
      {!ready && !failed && <div className="graph-loading" role="status"><LoaderCircle className="spin" size={22} /> Đang mở đồ thị {mode === '3d' ? '3D' : '2D'}…</div>}
      <div className="graph-watermark"><ScanLine size={16} /> {mode === '3d' ? 'Kéo để xoay · Cuộn để phóng to · Chuột phải để di chuyển' : 'Kéo để sắp xếp · Cuộn để phóng to'}</div>
      <div className="graph-controls"><button disabled={!ready} aria-label="Phóng to đồ thị" title="Phóng to" onClick={() => scene.current?.zoom(1.2)}><Plus size={17} /></button>
        <button disabled={!ready} aria-label="Thu nhỏ đồ thị" title="Thu nhỏ" onClick={() => scene.current?.zoom(1 / 1.2)}><Minus size={17} /></button>
        <button disabled={!ready} aria-label="Vừa khung đồ thị" title="Vừa khung" onClick={() => scene.current?.fit()}><Focus size={17} /></button></div>
      {picked && <div className="node-inspector"><span className={`legend-dot ${picked.role}`} /><div><small>{roleLabel[picked.role]}</small><strong title={picked.id}>{displayLabel(picked.label || picked.id)}</strong></div>
        <button className="close-small" aria-label="Đóng thông tin nút" onClick={() => setPicked(null)}>×</button></div>}
    </div>
    <div className="graph-legend">{legendRoles.map(role => <span key={role}><i className={`legend-dot ${role}`} />{roleLabel[role]}</span>)}{graph.edges.some(edge => edge.misfiled) && <span><i className="legend-line" />{twoKey ? 'Quan hệ thường trên ANO_' : 'Quan hệ đã chuyển'}</span>}</div>
    {data.graph_counts.truncated && <p className="graph-note">Đang hiển thị một phần đồ thị.</p>}
  </section>;
}
