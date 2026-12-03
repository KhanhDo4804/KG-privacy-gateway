import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { type CompanyDocument, type CompanyInspection } from './companyApi';

vi.mock('./Graph', () => ({ default: () => <div aria-label="Đồ thị bằng chứng tài liệu" /> }));

const methods = [
  { id: 'resource_allocation', label: 'Resource Allocation', kind: 'attack' as const },
  { id: 'jaccard', label: 'Jaccard', kind: 'attack' as const },
];
const fixed: CompanyDocument = {
  version_id: 'V017-D', document_id: 'D017', version_no: 1, title: 'FAQ đổi ca – bản nháp',
  body: 'M017, người phụ trách ca tối S031, từng xin đổi ca vì lý do sức khỏe.',
  status: 'draft', visibility: 'staging', document_type: 'faq', masked_keys: ['M017'],
  decision: 'link_risk', findings: [{ masked_key: 'M017', candidate_employee_id: 'E042', score: .5,
    decision: 'link_risk', evidence: [{ source: 'directory', head: 'E042', relation: 'responsible_for', tail: 'S031', text: 'An phụ trách ca tối S031.' }] }],
  subjects: [{ target: 'M017', methods: {
    resource_allocation: { prediction: 'E042', ranking: [{ candidate: 'E042', score: .5 }, { candidate: 'E014', score: 0 }], score_margin: .5, relative_margin: 1, top_ties: 1 },
    jaccard: { prediction: null, ranking: [{ candidate: 'E042', score: .25 }, { candidate: 'E014', score: .25 }], score_margin: 0, relative_margin: 0, top_ties: 2 },
  } }],
  graph: { nodes: [{ id: 'M017', label: 'M017', type: 'employee', key_role: 'masked' },
    { id: 'E042', label: 'An · E042', type: 'employee', key_role: 'identified' },
    { id: 'E014', label: 'Bình · E014', type: 'employee', key_role: 'identified' },
    { id: 'S031', label: 'Ca tối S031', type: 'shift' }],
    edges: [{ source: 'M017', target: 'S031', relation: 'responsible_for' }, { source: 'E042', target: 'S031', relation: 'responsible_for' }] },
};
const approved: CompanyDocument = {
  ...fixed, version_id: 'V017-A', version_no: 2, title: 'Hướng dẫn đổi ca đã duyệt', status: 'approved', visibility: 'all_staff',
  body: 'Gửi đề nghị đổi ca cho quản lý trực tiếp, chờ xác nhận rồi cập nhật lịch trực.',
  masked_keys: [], decision: 'no_detected_risk', findings: [], subjects: [], graph: { nodes: [], edges: [] },
};
const clean: CompanyDocument = {
  ...approved, version_id: 'V001-D', document_id: 'D001', version_no: 1, title: 'Hướng dẫn nghỉ phép', status: 'draft', visibility: 'staging',
};
const response: CompanyInspection = {
  dataset: 'company_rag', label: 'Công ty giả lập · Kiểm định RAG',
  summary: { documents: 3, staging_documents: 2, approved_documents: 1,
    decisions: { direct_leak: 0, link_risk: 1, insufficient_evidence: 0, no_detected_risk: 1 }, methods },
  documents: [clean, fixed, approved], limitations: ['Điểm số không phải xác suất.'],
};

beforeEach(() => {
  window.history.replaceState({}, '', '/');
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(response), { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('Kiểm định tài liệu công ty', () => {
  it('mở trang mới mặc định và đối chiếu bản M017 với bản đã duyệt', async () => {
    render(<App />);
    await screen.findByRole('heading', { name: 'Tài liệu và kết quả 2' });
    const detail = screen.getByRole('region', { name: 'Chi tiết kiểm định tài liệu' });
    expect(within(detail).getByText(fixed.body)).toBeTruthy();
    expect(within(detail).getByText(approved.body)).toBeTruthy();
    expect(within(detail).getByText('An phụ trách ca tối S031.')).toBeTruthy();
    expect(screen.getByLabelText('Đồ thị bằng chứng tài liệu')).toBeTruthy();
    expect(vi.mocked(fetch).mock.calls.every(call => String(call[0]) === '/api/company-rag/inspection')).toBe(true);
  });

  it('giữ trạng thái hòa điểm và không xác nhận danh tính khi đổi phương pháp', async () => {
    const user = userEvent.setup();
    render(<App />);
    const method = await screen.findByRole('combobox', { name: 'Phương pháp kiểm định liên kết' });
    await user.selectOptions(method, 'jaccard');
    expect(screen.getByText('2 ứng viên hòa điểm cao nhất. Hệ thống giữ trạng thái chưa đủ bằng chứng.')).toBeTruthy();
    expect(screen.getByText('Thuật toán không xác nhận một danh tính duy nhất.')).toBeTruthy();
  });

  it('lọc danh sách đã duyệt và mở tài liệu không có mã che', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Lọc phiên bản tài liệu' }), 'approved');
    const title = screen.getByRole('button', { name: approved.title });
    await user.click(title);
    expect(screen.queryByText(fixed.body)).toBeNull();
    expect(screen.queryByLabelText('Đồ thị bằng chứng tài liệu')).toBeNull();
    expect(screen.getByText(/Tài liệu không có mã che để chạy phép thử/)).toBeTruthy();
  });

  it('tách số đo của tập kiểm thử cuối và nói rõ QA chưa được thực thi', async () => {
    const user = userEvent.setup();
    const evaluated = { ...response, evaluation: { evaluated_documents: 24, reidentification_subjects: 14,
      decision_checks: { correct: 24, documents: 24 }, qa_tests: 60,
      by_split: { final_test: { documents: 6, correct_decisions: 6 } },
      methods: { resource_allocation: { subjects: 14, hits: 11, coverage: 11 / 14, precision: 1, rho: 11 / 14 } },
      methods_by_split: { final_test: { resource_allocation: { subjects: 3, hits: 2, coverage: 2 / 3, precision: 1, rho: 2 / 3 } } },
    } };
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(evaluated), { status: 200 })));
    render(<App />);
    await user.click(await screen.findByText('Đánh giá offline và tập kiểm thử cuối'));
    await user.selectOptions(screen.getByRole('combobox', { name: 'Tập đánh giá offline' }), 'final_test');
    expect(screen.getByText('2 / 3')).toBeTruthy();
    expect(screen.getByText('6 bản nháp · 6/6 quyết định có nhãn hành vi khớp')).toBeTruthy();
    expect(screen.getByText(/Chưa chấm câu trả lời chatbot vì bước này chưa kết nối chatbot/)).toBeTruthy();
  });

  it('mở bộ mở rộng trước và giữ ca minh họa ngoài bộ đánh giá chính', async () => {
    const user=userEvent.setup();
    const workload: CompanyDocument={...fixed,version_id:'V125',document_id:'D1125',title:'Bản nháp đánh giá mới',body:'M017 tham gia một nhóm công việc có nhiều ứng viên.',sample_group:'workload'};
    const expanded: CompanyInspection={...response,profile:'expanded',documents:[{...fixed,sample_group:'reference'},workload,approved],
      summary:{...response.summary,candidate_employees:600,staging_documents:384,benchmark_documents:360,reference_documents:24,
        benchmark_decisions:{direct_leak:40,link_risk:4,insufficient_evidence:226,no_detected_risk:90}}};
    vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify(expanded),{status:200})));
    render(<App/>);
    const group=await screen.findByRole('combobox',{name:'Bộ tài liệu kiểm thử'});
    expect((group as HTMLSelectElement).value).toBe('workload');
    expect(screen.getByText('600 nhân viên · Tiếng Việt')).toBeTruthy();
    expect(screen.getByText(workload.body)).toBeTruthy();
    expect(screen.queryByRole('button',{name:fixed.title})).toBeNull();
    await user.selectOptions(group,'reference');
    await user.click(screen.getByRole('button',{name:fixed.title}));
    expect(screen.getByText(fixed.body)).toBeTruthy();
  });
});
