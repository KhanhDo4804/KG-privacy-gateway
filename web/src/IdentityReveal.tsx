import { useEffect, useMemo, useRef, useState } from 'react';
import { Eye, EyeOff, LoaderCircle } from 'lucide-react';
import { type ExplorerData, type IdentityData, shortId } from './api';

/** Names exist only in this opt-in presentation state, never in the public cache. */
export function useIdentityPresentation(data: ExplorerData | undefined, scope: string) {
  const [state, setState] = useState<{ scope: string; result?: IdentityData; loading?: boolean; error?: string }>();
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    setState(undefined);
    return () => { controller.current?.abort(); };
  }, [scope]);
  const current = state?.scope === scope ? state : undefined;
  const identity = current?.result;
  const viewData = useMemo(() => {
    if (!data || !identity) return data;
    return {
      ...data,
      graph: { ...data.graph, nodes: data.graph.nodes.map(node => ({ ...node,
        label: identity.labels[node.id]
          ? `${identity.labels[node.id]}${node.id === data.subject.id ? ' (ẩn danh)' : ''}` : node.label,
      })) },
      evidence: { ...data.evidence, anchors: data.evidence.anchors.map(anchor => ({ ...anchor,
        label: identity.labels[anchor.id] || anchor.label,
      })) },
    };
  }, [data, identity]);

  async function reveal() {
    if (!data) return;
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setState({ scope, loading: true });
    try {
      const response = await fetch('/api/explorer/reveal', {
        method: 'POST', cache: 'no-store', signal: request.signal,
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ dataset: data.context.dataset, corpus: data.context.corpus,
          target: data.subject.id, method: data.selected_method, candidate: data.selected_candidate }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Chưa tải được danh tính.');
      if (payload.target !== data.subject.id || payload.context.graph_hash !== data.context.graph_hash
        || payload.context.dataset !== data.context.dataset || payload.context.corpus !== data.context.corpus
        || payload.context.method !== data.selected_method || payload.selected_candidate !== data.selected_candidate) {
        throw new Error('Danh tính trả về không khớp đối tượng đang xem.');
      }
      if (!request.signal.aborted) setState({ scope, result: payload });
    } catch (error) {
      if (!request.signal.aborted) setState({ scope, error: error instanceof Error ? error.message : 'Chưa tải được danh tính.' });
    }
  }

  const panel = <section className={`identity-reveal ${identity ? 'revealed' : ''}`} aria-label="Đối chiếu danh tính">
    <div className="identity-heading"><div><h2>Đối chiếu danh tính</h2><p>{identity
      ? 'Đang hiện tên gốc trên đồ thị để đối chiếu kết quả.'
      : 'Xem tên gốc và đáp án sau khi phương pháp đã đưa ra kết quả.'}</p></div>
      <button className="button secondary" disabled={!data || current?.loading} aria-pressed={Boolean(identity)} onClick={() => {
        if (identity) { controller.current?.abort(); setState(undefined); }
        else void reveal();
      }}>{current?.loading ? <LoaderCircle size={16} className="spin" /> : identity ? <EyeOff size={16} /> : <Eye size={16} />}
        {current?.loading ? 'Đang tải danh tính…' : identity ? 'Ẩn danh tính thật' : 'Hiện danh tính thật'}</button>
    </div>
    {current?.error && <p className="identity-error" role="alert">{current.error} Bấm “Hiện danh tính thật” để thử lại.</p>}
    {identity && <div className="identity-details">
      <div><span>{identity.synthetic ? 'Tên trong dữ liệu giả lập' : 'Tên gốc trong mapping'}</span><strong>{identity.name || 'Nguồn không có tên cho đối tượng này'}</strong>
        <code title={identity.identified}>Khóa định danh: {shortId(identity.identified)}</code></div>
      <div><span>Kết quả của phương pháp</span><strong className={identity.prediction_correct === true ? 'identity-correct' : identity.prediction_correct === false ? 'identity-wrong' : ''}>
        {identity.prediction_correct === null ? 'Chưa đưa ra dự đoán' : identity.prediction_correct ? 'Dự đoán đúng' : 'Dự đoán sai'}</strong>
        {identity.prediction && <small>{identity.labels[identity.prediction] || shortId(identity.prediction)}</small>}</div>
      <div><span>Ứng viên đang xem</span><strong>{identity.selected_correct === null ? 'Chưa chọn ứng viên' : identity.selected_correct ? 'Khớp đáp án' : 'Không khớp đáp án'}</strong>
        <small>Đối chiếu bằng khóa định danh, không chỉ bằng tên.</small></div>
      <p className="identity-note">Tên và đáp án chỉ phục vụ trình diễn, không tham gia tính điểm. {identity.synthetic
        ? 'Tên của Công ty X là dữ liệu giả lập.' : 'Tên lấy từ mapping gốc đang có trên máy.'}</p>
    </div>}
  </section>;
  return { viewData, panel, identity, label: (id: string | null | undefined) => id ? identity?.labels[id] || shortId(id) : '—' };
}
