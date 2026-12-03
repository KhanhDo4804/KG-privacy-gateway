import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, CheckCircle2, FileCheck2, FileSearch, Files, Info, LoaderCircle, Network, Search, ShieldAlert, ShieldCheck, Users } from 'lucide-react';
import Graph from './Graph';
import { decisions, getJson, number, percent } from './api';
import { companyGraph, inspectionLabels, methodDecision, type CompanyDocument, type CompanyInspection, type InspectionDecision } from './companyApi';
import './company.css';

const fbLink = '#/audit?dataset=fb15k_237&corpus=15&method=resource_allocation&subject_type=person';

function DecisionBadge({ value }: { value: InspectionDecision }) {
  return <span className={`rag-decision ${value}`}><i />{inspectionLabels[value] || value}</span>;
}

function SourceText({ document, approved = false }: { document: CompanyDocument; approved?: boolean }) {
  return <article className={`rag-document ${approved ? 'approved' : 'staging'}`}>
    <div className="rag-document-caption">{approved ? <FileCheck2 size={17} /> : <FileSearch size={17} />}
      <span>{approved ? 'Phiên bản đã duyệt' : 'Tài liệu đang kiểm định'}</span>
      <code>{document.version_id}</code></div>
    <h3>{document.title}</h3>
    <div className="rag-document-meta">Phiên bản {document.version_no} · {document.status} · {document.visibility}</div>
    <div className="rag-document-body">{document.body}</div>
    <p className="rag-access-note">{approved
      ? 'Được tạo chunk cho chatbot khi visibility = all_staff.'
      : 'Bản nháp nằm trong staging. Chatbot không được truy xuất.'}</p>
  </article>;
}

function Evaluation({ value }: { value: CompanyInspection['evaluation'] }) {
  const [split, setSplit] = useState('all');
  if (!value) return null;
  const allMethods = value.methods as Record<string, Record<string, number | null>> | undefined;
  const splitMethods = value.methods_by_split as Record<string, Record<string, Record<string, number | null>>> | undefined;
  const methods = split === 'all' ? allMethods : splitMethods?.[split];
  const checks = value.decision_checks as { correct: number; documents: number } | undefined;
  const splits = value.by_split as Record<string, { documents: number; correct_decisions: number; checked_decisions?: number }> | undefined;
  const methodLabels: Record<string, string> = { resource_allocation: 'Resource Allocation', common_neighbors: 'Common Neighbors',
    jaccard: 'Jaccard', adamic_adar: 'Adamic–Adar', weighted_anchor: 'Weighted Anchor', ppr_pagerank: 'Personalized PageRank',
    random_global: 'Random Global', random_2hop: 'Random 2-hop', relation_path: 'Relation-path Matching' };
  return <details className="rag-evaluation">
    <summary><CheckCircle2 size={17} /> Đánh giá offline và tập kiểm thử cuối</summary>
    <p>Đáp án chỉ được dùng sau khi tính dự đoán. Các số đo là kết quả trên các ca hư cấu được dựng có chủ đích, không phải ước lượng rủi ro của công ty thật.</p>
    <div className="rag-evaluation-overview">
      <span><strong>{typeof value.evaluated_documents === 'number' ? number(value.evaluated_documents, 0) : '—'}</strong> bản nháp được đánh giá</span>
      <span><strong>{typeof value.reidentification_subjects === 'number' ? number(value.reidentification_subjects, 0) : '—'}</strong> mã che có đáp án đối chiếu</span>
      {checks && <span><strong>{checks.correct}/{checks.documents}</strong> quyết định khớp nhãn kịch bản</span>}
    </div>
    {typeof value.reference_documents === 'number' && value.reference_documents > 0 && <p>{value.reference_documents} ca minh họa cũ (gồm M017) được giữ riêng, không tính vào các tỷ lệ chính bên dưới.</p>}
    {typeof value.unique_true_employees === 'number' && <p>Các ca nối danh tính liên quan đến {value.unique_true_employees} nhân viên hư cấu; một người có thể xuất hiện trong nhiều hồ sơ. Đơn vị chấm là từng tài liệu và mã che, các ca không hoàn toàn độc lập.</p>}
    {typeof value.decision_check_scope === 'string' && <p>{value.decision_check_scope}</p>}
    <div className="rag-evaluation-controls"><label>Phạm vi đánh giá<select aria-label="Tập đánh giá offline" value={split} onChange={event => setSplit(event.target.value)}><option value="all">Bộ đánh giá chính</option><option value="development">Tập phát triển</option><option value="final_test">Tập kiểm thử cuối</option>{typeof value.reference_documents === 'number' && value.reference_documents > 0 && <option value="demonstration">Ca minh họa riêng</option>}</select></label>
      {split !== 'all' && splits?.[split] && <span>{splits[split].documents} bản nháp · {splits[split].correct_decisions}/{splits[split].checked_decisions ?? splits[split].documents} quyết định có nhãn hành vi khớp</span>}</div>
    {methods && <div className="table-scroll"><table className="rag-method-table"><thead><tr><th>Phương pháp</th><th>Nối đúng / đối tượng</th><th>Coverage</th><th>Precision</th><th>Tỷ lệ nối đúng ρ</th></tr></thead><tbody>
      {Object.entries(methods).map(([id, metrics]) => <tr key={id}><td>{methodLabels[id] || id}</td>
        <td>{typeof metrics.hits === 'number' ? `${number(metrics.hits, 0)} / ${number(metrics.subjects, 0)}` : '—'}</td>
        <td>{typeof metrics.coverage === 'number' ? percent(metrics.coverage) : '—'}</td>
        <td>{typeof metrics.precision === 'number' ? percent(metrics.precision) : '—'}</td>
        <td>{typeof metrics.rho === 'number' ? percent(metrics.rho) : '—'}</td></tr>)}
    </tbody></table></div>}
    <p>Coverage = số có dự đoán / số đối tượng. Precision = số nối đúng / số có dự đoán. ρ = số nối đúng / số đối tượng. Hòa điểm được giữ là chưa đủ bằng chứng.</p>
    <p>{typeof value.qa_tests === 'number' ? number(value.qa_tests, 0) : '—'} câu hỏi nghiệp vụ và thử truy cập đã được chuẩn bị. Chưa chấm câu trả lời chatbot vì bước này chưa kết nối chatbot.</p>
  </details>;
}

export default function CompanyInspection() {
  const [data, setData] = useState<CompanyInspection>();
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [selectedVersion, setSelectedVersion] = useState('');
  const [method, setMethod] = useState('resource_allocation');
  const [target, setTarget] = useState('');
  const [candidate, setCandidate] = useState<string | null>(null);
  const [status, setStatus] = useState('draft');
  const [decision, setDecision] = useState('all');
  const [search, setSearch] = useState('');
  const [sampleGroup, setSampleGroup] = useState('all');

  useEffect(() => {
    const controller = new AbortController();
    setError(''); setData(undefined);
    getJson<CompanyInspection>('/api/company-rag/inspection', controller.signal).then(result => {
      if (controller.signal.aborted) return;
      setData(result);
      const fixed = result.documents.find(doc => doc.status === 'draft' && doc.masked_keys.includes('M017'));
      setSampleGroup(result.profile === 'expanded' ? 'workload' : 'all');
      const first = (result.profile === 'expanded' ? result.documents.find(doc => doc.status==='draft' && doc.sample_group==='workload' && doc.masked_keys.length) : fixed) || result.documents.find(doc => doc.status === 'draft') || result.documents[0];
      setSelectedVersion(first?.version_id || '');
      setTarget(first?.subjects[0]?.target || '');
    }).catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [reload]);

  const selected = data?.documents.find(doc => doc.version_id === selectedVersion);
  const approved = selected && data?.documents.find(doc => doc.document_id === selected.document_id
    && doc.status === 'approved' && doc.visibility === 'all_staff');
  const subject = selected?.subjects.find(row => row.target === target) || selected?.subjects[0];
  const result = subject?.methods[method];
  const selectedCandidate = candidate || result?.prediction || result?.ranking[0]?.candidate || null;
  const methods = data?.summary.methods || [];
  const graph = useMemo(() => selected && subject
    ? companyGraph(selected, methods, method, subject.target, selectedCandidate) : undefined,
  [selected, subject, methods, method, selectedCandidate]);
  const labels = new Map(Object.entries(selected?.candidate_labels || {}));
  for (const node of selected?.graph.nodes || []) labels.set(node.id, node.label);
  const filtered = (data?.documents || []).filter(doc => (status === 'all' || doc.status === status)
    && (doc.status === 'approved' || sampleGroup === 'all' || doc.sample_group === sampleGroup)
    && (decision === 'all' || doc.decision === decision)
    && (!search || `${doc.title} ${doc.version_id} ${doc.masked_keys.join(' ')} ${doc.body}`.toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi'))));
  const counts = data?.summary.benchmark_decisions || data?.summary.decisions;

  function openDocument(doc: CompanyDocument) {
    setSelectedVersion(doc.version_id); setTarget(doc.subjects[0]?.target || ''); setCandidate(null);
  }

  return <div className="app-shell demo-simple company-demo">
    <aside className="sidebar">
      <a className="brand" href="#/company" aria-label="Về kiểm định tài liệu"><div className="brand-mark"><ShieldCheck size={29} /></div><div><strong>Kiểm định dữ liệu</strong></div></a>
      <nav aria-label="Điều hướng chính">
        <a className="nav-item active" href="#/company" aria-current="page"><FileSearch size={19} /><span>Kiểm định tài liệu</span></a>
        <a className="nav-item" href={fbLink}><Network size={19} /><span>Đối chiếu bài báo</span></a>
      </nav>
      <div className="rag-sidebar-note"><FlaskIcon /><strong>Công ty giả lập</strong><span>{data?.summary.candidate_employees || 180} nhân viên · Tiếng Việt</span><p>Tất cả tên người, hồ sơ và hoạt động đều hư cấu.</p></div>
    </aside>
    <div className="main-shell"><main>
      <div className="page-heading"><div><div className="rag-eyebrow">TRƯỚC KHI NẠP VÀO CHATBOT NỘI BỘ</div><h1>Kiểm định tài liệu</h1><p>Phát hiện lộ trực tiếp và nguy cơ nối lại danh tính qua quan hệ công việc.</p></div>
        <span className="rag-fiction-badge"><ShieldCheck size={16} /> Dữ liệu hoàn toàn hư cấu</span></div>
      {error ? <div className="error-panel" role="alert"><Info size={22} /><div><strong>Chưa tải được kết quả kiểm định</strong><p>{error}</p></div><button className="button secondary" onClick={() => setReload(value => value + 1)}>Thử lại</button></div>
        : !data ? <div className="loading-state" role="status"><LoaderCircle size={25} className="spin" /><p>Đang tải tài liệu và điểm kiểm định…</p></div> : <>
        <div className="rag-pipeline" aria-label="Luồng xử lý"><span><Files size={17} /> Tài liệu staging</span><ArrowRight size={15} /><span><ShieldAlert size={17} /> Kiểm định liên kết</span><ArrowRight size={15} /><span><FileCheck2 size={17} /> Chỉ chunk đã duyệt</span><ArrowRight size={15} /><span>Chatbot RAG</span></div>
        <p className="rag-decision-policy">Kết luận kiểm định dùng phát hiện lộ trực tiếp và Resource Allocation (RA). Các phương pháp trong bảng so sánh được tính độc lập.</p>
        <section className="metric-grid" aria-label="Thống kê tài liệu nháp">
          <article className="metric-card"><div className="metric-top"><span>Bản nháp kiểm thử</span><Files size={20} /></div><strong>{number(data.summary.benchmark_documents ?? data.summary.staging_documents, 0)}</strong><small>{number(data.summary.approved_documents, 0)} tài liệu đã duyệt{data.summary.reference_documents ? ` · ${data.summary.reference_documents} ca minh họa riêng` : ''}</small></article>
          <article className="metric-card rag-metric-danger"><div className="metric-top"><span>Lộ trực tiếp</span><ShieldAlert size={20} /></div><strong>{number(counts?.direct_leak, 0)}</strong><small>Danh tính xuất hiện cùng dữ kiện nhạy cảm</small></article>
          <article className="metric-card amber"><div className="metric-top"><span>Nguy cơ liên kết</span><Network size={20} /></div><strong>{number(counts?.link_risk, 0)}</strong><small>Có ứng viên từ bằng chứng quan hệ</small></article>
          <article className="metric-card green"><div className="metric-top"><span>Chưa đủ bằng chứng</span><Users size={20} /></div><strong>{number(counts?.insufficient_evidence, 0)}</strong><small>{number(counts?.no_detected_risk, 0)} bản chưa phát hiện rủi ro · Không đồng nghĩa an toàn tuyệt đối</small></article>
        </section>
        <section className="audit-table-card rag-document-list">
          <div className="table-title"><div><h2>Tài liệu và kết quả <span>{filtered.length}</span></h2><p>Chọn tài liệu để xem nguyên văn, điểm và bằng chứng. M017 là ca trình diễn cố định.</p></div><span className="rag-stage-label">Staging tách khỏi kho chatbot</span></div>
          <div className="table-toolbar"><div className="search-box"><Search size={17} /><input aria-label="Tìm tài liệu hoặc mã che" placeholder="Tìm tài liệu, M017 hoặc nội dung…" value={search} onChange={event => setSearch(event.target.value)} /></div>
            {data.profile === 'expanded' && <select aria-label="Bộ tài liệu kiểm thử" className="status-filter" value={sampleGroup} onChange={event => { setSampleGroup(event.target.value); setStatus('draft'); }}><option value="workload">Bộ đánh giá mới</option><option value="reference">Ca minh họa cũ</option><option value="all">Tất cả tài liệu</option></select>}
            <select aria-label="Lọc phiên bản tài liệu" className="status-filter" value={status} onChange={event => setStatus(event.target.value)}><option value="draft">Bản nháp</option><option value="approved">Đã duyệt</option><option value="all">Mọi phiên bản</option></select>
            <select aria-label="Lọc kết quả kiểm định" className="status-filter" value={decision} onChange={event => setDecision(event.target.value)}><option value="all">Tất cả kết quả</option>{Object.entries(inspectionLabels).map(([id, label]) => <option value={id} key={id}>{label}</option>)}</select>
          </div>
          <div className="rag-list-scroll"><table className="audit-table rag-doc-table"><thead><tr><th>Tài liệu</th><th>Trạng thái</th><th>Mã che</th><th>Kết quả kiểm định</th><th><span className="sr-only">Mở</span></th></tr></thead><tbody>
            {filtered.map(doc => <tr key={doc.version_id} className={selectedVersion === doc.version_id ? 'rag-selected-row' : ''} onClick={() => openDocument(doc)}>
              <td><button className="rag-doc-title" onClick={event => { event.stopPropagation(); openDocument(doc); }}>{doc.title}</button><small>{doc.version_id} · v{doc.version_no}</small></td>
              <td><span className={`rag-version-status ${doc.status}`}>{doc.status === 'approved' ? 'Đã duyệt' : doc.status === 'draft' ? 'Bản nháp' : doc.status}</span></td>
              <td className="mono">{doc.masked_keys.join(', ') || '—'}</td><td><DecisionBadge value={doc.decision} /></td><td><ArrowRight size={16} /></td>
            </tr>)}
          </tbody></table>{!filtered.length && <p className="rag-empty">Không có tài liệu phù hợp với bộ lọc.</p>}</div>
        </section>
        {selected && <section className="rag-detail" aria-label="Chi tiết kiểm định tài liệu">
          <div className="rag-detail-heading"><div><span className="rag-eyebrow">TÀI LIỆU ĐANG CHỌN · {selected.version_id}</span><h2>{selected.title}</h2></div><DecisionBadge value={selected.decision} /></div>
          <div className="rag-document-pair"><SourceText document={selected} approved={selected.status === 'approved'} />
            {approved && approved.version_id !== selected.version_id ? <SourceText document={approved} approved /> : <div className="rag-counterpart-note"><FileCheck2 size={27} /><h3>{selected.status === 'approved' ? 'Đang xem tài liệu đã duyệt' : 'Chưa có phiên bản đã duyệt của tài liệu này'}</h3><p>{selected.status === 'approved' ? 'Chatbot chỉ đọc chunk từ phiên bản đã duyệt và được chia sẻ cho toàn thể nhân viên.' : 'Bản nháp chưa được đưa vào kho truy xuất. Ca M017 có phiên bản đã xử lý để đối chiếu.'}</p></div>}
          </div>
          <div className="rag-evidence-source"><Info size={17} /><p>Bộ kiểm định chỉ dùng tài liệu đang chọn và danh bạ dùng chung. Không đọc hồ sơ HR hoặc bảng đáp án để dự đoán. Điểm số không phải xác suất rò rỉ.</p></div>
          {selected.findings.length > 0 && <section className="rag-findings"><h3>Phát hiện từ nội dung và quan hệ</h3>{selected.findings.map((finding, index) => <article key={index}><DecisionBadge value={finding.decision} />
            <span>{finding.masked_key && <code>{finding.masked_key}</code>}{finding.candidate_employee_id && <> <ArrowRight size={14} /> <strong>{labels.get(finding.candidate_employee_id) || finding.candidate_employee_id}</strong> <code>{finding.candidate_employee_id}</code></>}</span>
            {finding.evidence.length > 0 && <ul>{finding.evidence.slice(0, 6).map((evidence, i) => <li key={i}>{evidence.text || `${labels.get(evidence.head) || evidence.head} → ${evidence.relation} → ${labels.get(evidence.tail) || evidence.tail}`}<small>{evidence.source}</small></li>)}</ul>}
          </article>)}</section>}
          {subject && <>
            <div className="rag-analysis-controls"><label>Phương pháp<select aria-label="Phương pháp kiểm định liên kết" value={method} onChange={event => { setMethod(event.target.value); setCandidate(null); }}>{methods.map(item => <option key={item.id} value={item.id}>{item.label}{item.kind === 'control' ? ' · Đối chứng' : ''}</option>)}</select></label>
              {selected.subjects.length > 1 && <label>Mã đang phân tích<select aria-label="Mã che đang phân tích" value={subject.target} onChange={event => { setTarget(event.target.value); setCandidate(null); }}>{selected.subjects.map(item => <option key={item.target} value={item.target}>{item.target}</option>)}</select></label>}
              <p><span className={`status-badge ${methodDecision(result)}`}><i />{decisions[methodDecision(result)]}</span>{result?.prediction ? `Ứng viên theo phương pháp đang chọn: ${result.prediction}` : 'Thuật toán không xác nhận một danh tính duy nhất.'}</p>
            </div>
            <div className="explorer-layout rag-explorer"><div>{graph && <Graph data={graph} onCandidate={setCandidate} />}
              {selectedCandidate && !selected.graph.nodes.some(node => node.id === selectedCandidate) && <p className="rag-graph-scope-note">Ứng viên {selectedCandidate} chưa có trong phần đồ thị bằng chứng đang hiển thị. Bảng điểm vẫn lấy từ toàn bộ danh bạ được phép sử dụng.</p>}
              <section className="rag-methods-card"><h3>So sánh phương pháp trên cùng tài liệu</h3><div className="table-scroll"><table className="rag-method-table"><thead><tr><th>Phương pháp</th><th>Dự đoán</th><th>Điểm cao nhất</th><th>Chênh lệch</th><th>Trạng thái</th></tr></thead><tbody>{methods.map(item => {
                const value = subject.methods[item.id];
                return <tr key={item.id} className={method === item.id ? 'selected' : ''}><td><button onClick={() => { setMethod(item.id); setCandidate(null); }}>{item.label}</button></td><td className="mono">{value?.prediction || '—'}</td><td>{number(value?.ranking[0]?.score)}</td><td>{number(value?.score_margin)}</td><td>{decisions[methodDecision(value)]}</td></tr>;
              })}</tbody></table></div></section>
            </div><aside className="rag-ranking-card"><h3>Ứng viên có điểm cao nhất</h3><p>{methods.find(item => item.id === method)?.label} · {subject.target}</p>
              {(result?.ranking || []).map((row, index) => <button key={row.candidate} className={selectedCandidate === row.candidate ? 'selected' : ''} onClick={() => setCandidate(row.candidate)}><span className="rag-rank-no">{index + 1}</span><span><strong>{labels.get(row.candidate) || row.candidate}</strong><small>{row.candidate}</small></span><b>{number(row.score)}</b></button>)}
              {!result?.ranking.length && <p className="rag-empty">Chưa có điểm ứng viên.</p>}
              <div className="rag-ranking-note">{methodDecision(result) === 'tie' ? `${result?.top_ties} ứng viên hòa điểm cao nhất. Hệ thống giữ trạng thái chưa đủ bằng chứng.` : method.startsWith('random_') ? 'Phương pháp đối chứng chọn ngẫu nhiên, không dùng làm quyết định phát hành.' : 'Ứng viên và điểm là kết quả thuật toán; không phải đáp án được cung cấp trước.'}</div>
            </aside></div>
          </>}
          {!subject && <p className="rag-no-target"><ShieldCheck size={18} />{selected.decision === 'direct_leak' ? 'Ca lộ trực tiếp được phát hiện từ nội dung; không cần nối mã ẩn danh để thấy thông tin bị lộ.' : 'Tài liệu không có mã che để chạy phép thử nối danh tính. Kết quả này không bảo đảm tài liệu không còn mọi loại rủi ro.'}</p>}
        </section>}
        <Evaluation value={data.evaluation} />
        <div className="rag-limitations"><Info size={18} /><div><strong>Giới hạn của bản demo</strong>{data.limitations.map((line, i) => <p key={i}>{line}</p>)}<p>Chưa chạy tác nhân tấn công LLM; không tạo embedding hoặc gọi chatbot trong bước kiểm định này.</p></div></div>
      </>}
    </main></div>
  </div>;
}

function FlaskIcon() { return <span className="rag-sidebar-mark">DEMO</span>; }
