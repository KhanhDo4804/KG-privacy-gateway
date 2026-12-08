import { useState } from 'react';
import { number, percent } from './api';

type SourceRow = {key: string; label?: string; degree?: number | null; subjects: number; fraction: number};
type Score = {key: string; label?: string; score: number};
type Change = {
  id: string; strategy: string; relation: string | null; changes: number; gain_per_loss?: number | null;
  delta: {informative: number; rho: Record<string, number>; retained: number; query_error: number | null;
    sensitive_linkage: Record<string, number>; homogeneity: Record<string, number>;
    queries: {query: string; median_relative_error: number | null}[]};
};
export type SourceDashboard = {status: 'pending'} | {
  status: 'ready'; eligible: boolean;
  paths: {subjects: number; strict: number; informative: number; attributes: SourceRow[]; anchors: SourceRow[]; channels: SourceRow[]};
  contributions: Record<string, {hits: number; attributes: Score[]; score_sum: number}>;
  ablation: Change[]; proposals: Change[];
  governance: {channel: string; subjects: number; text: string}[];
};

const tabs = {attributes: 'Thuộc tính', anchors: 'Anchor', channels: 'Kênh'};
const channelLabels: Record<string, string> = {
  company_team: 'Trang đội ngũ', professional: 'Hồ sơ nghề nghiệp', press: 'Bài viết dự án',
  technical: 'Hồ sơ kỹ thuật', social: 'Hồ sơ xã hội',
};
const actions: Record<string, string> = {suppress: 'Bỏ thuộc tính', generalize: 'Tổng quát hóa', rekey: 'Tách khóa', relabel: 'Sửa nhãn'};

function optionName(row: Change, labels: Record<string, string>) {
  if (row.id === 'rare-anchors') return 'Lược bỏ anchor hiếm';
  if (row.id === 'shared-projects') return 'Tách khóa dự án và khách hàng';
  return [actions[row.strategy], labels[row.relation ?? ''] ?? row.relation].filter(Boolean).join(' · ');
}

const signed = (value: number) => (value > 0 ? '+' : '') + number(value, 0);
const points = (value: number | null) => value === null ? '—' : (value > 0 ? '+' : '') + number(100 * value, 2) + ' đ.%';

export default function RiskSources({report, labels, methodLabels, queries, busy, onSelect, onGreedy}: {
  report?: SourceDashboard; labels: Record<string, string>; methodLabels: Record<string, string>;
  queries: Record<string, string>; busy: boolean; onSelect: (id: string) => void; onGreedy: () => void;
}) {
  const [tab, setTab] = useState<keyof typeof tabs>('attributes');
  if (!report || report.status === 'pending') {
    return <section className="v3-panel"><h2>Rủi ro theo nguồn</h2>
      <p role="status">Đang chờ phân tích offline cho ô này ở k = 2.</p></section>;
  }
  const rows = report.paths[tab];
  const label = (row: SourceRow) => row.label ?? labels[row.key] ?? channelLabels[row.key] ?? row.key;
  return <section className="v3-panel" aria-label="Phân tích nguồn rủi ro">
    <h2>Rủi ro theo nguồn</h2>
    <p>{report.paths.strict} trên {report.paths.subjects} hồ sơ có đường vi phạm strict ở k = 2.
      Một hồ sơ có thể được tính ở nhiều nguồn.</p>
    <div className="v3-controls" role="tablist" aria-label="Nhóm nguồn">
      {Object.entries(tabs).map(([key, title]) =>
        <button key={key} className={'button ' + (tab === key ? 'primary' : 'secondary')} type="button"
          role="tab" aria-selected={tab === key} aria-controls="risk-source-tab"
          onClick={() => setTab(key as keyof typeof tabs)}>{title}</button>)}
    </div>
    <div id="risk-source-tab" role="tabpanel" aria-label={tabs[tab]}>
      {rows.length ? <ul className="v3-source-bars">
        {rows.map(row => <li key={row.key}><span>{label(row)}{row.degree != null && ' · bậc ' + row.degree}</span>
          <div className="v3-source-bar" aria-hidden><span style={{width: 100 * row.fraction + '%'}} /></div>
          <strong>{row.subjects} · {percent(row.fraction)}</strong></li>)}
      </ul> : <p>Ô này không có đường vi phạm.</p>}
    </div>
    <details><summary>Đóng góp điểm trong các ca khớp đúng</summary>
      <div className="v3-table"><table><thead><tr><th>Phương pháp</th><th>Khớp đúng</th><th>Điểm theo thuộc tính</th></tr></thead>
        <tbody>{Object.entries(report.contributions).map(([method, row]) =>
          <tr key={method}><td>{methodLabels[method] ?? method}</td><td>{row.hits}</td>
            <td>{row.attributes.map(item => (labels[item.key] ?? item.key) + ' ' + number(item.score)).join(' · ') || '—'}</td></tr>)}</tbody>
      </table></div>
    </details>
    {report.ablation.length > 0 && <>
      <h3>Thử thay đổi từng thuộc tính (ablation)</h3>
      <div className="v3-table"><table><thead><tr><th>Can thiệp</th><th>Δ vi phạm informative</th>
        <th>Δ ρ · RA</th><th>Δ fact thường còn nguyên</th><th>Δ sai số truy vấn trung vị</th></tr></thead>
        <tbody>{report.ablation.map(row => <tr key={row.id}><td>
          <details><summary>{optionName(row, labels)}</summary>
            {Object.entries(row.delta.rho).map(([name, value]) =>
              <div key={name}>{methodLabels[name] ?? name} · Δ ρ {points(value)} · Δ lộ {signed(row.delta.sensitive_linkage[name])}</div>)}
            <div>Δ lộ qua đồng nhất xác nhận {signed(row.delta.homogeneity.confirmed_identity_attributes)}</div>
            {row.delta.queries.map(query => <div key={query.query}>{queries[query.query] ?? query.query} ·
              Δ sai số trung vị {points(query.median_relative_error)}</div>)}
          </details>
        </td><td>{signed(row.delta.informative)}</td><td>{points(row.delta.rho.resource_allocation)}</td>
          <td>{points(row.delta.retained)}</td><td>{points(row.delta.query_error)}</td></tr>)}</tbody>
      </table></div>
      <h3>Đề xuất chờ Steward duyệt</h3>
      {report.proposals.length ? <>
        <ol className="v3-source-proposals">{report.proposals.map(row => <li key={row.id}>
          <p><strong>{optionName(row, labels)}</strong> · Giảm {-row.delta.informative} vi phạm informative ·
            Δ fact thường giữ nguyên {points(row.delta.retained)} · Tỷ lệ giảm rủi ro/hao hụt utility
            {row.gain_per_loss == null ? ' · không hao hụt' : ' ' + number(row.gain_per_loss)}</p>
          <button className="button secondary" disabled={busy || !report.eligible}
            onClick={() => onSelect(row.id)}>{'Chọn để duyệt · ' + optionName(row, labels)}</button>
        </li>)}</ol>
        <button className="button secondary" disabled={busy || !report.eligible} onClick={onGreedy}>
          Tạo chuỗi đề xuất tham lam
        </button>
        {!report.eligible && <p>Ghi kiểm toán cho đúng ô ở k = 2 để chọn đề xuất.</p>}
      </> : <p>Chưa có can thiệp đã đo làm giảm vi phạm theo mục đích chia sẻ đang chọn.</p>}
    </>}
    {report.governance.length > 0 && <><h3>Gợi ý quản trị theo kênh mô phỏng</h3>
      <ul>{report.governance.map(item => <li key={item.channel}>{item.text} · {item.subjects} hồ sơ</li>)}</ul>
    </>}
  </section>;
}
