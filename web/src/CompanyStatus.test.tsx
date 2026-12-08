import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import App from './App';
import LegacyCompanyStatus from './CompanyStatus';

declare const process: {env: Record<string, string | undefined>};

vi.mock('./Graph', () => ({default: () => <div aria-label="Đồ thị kiểm toán" />}));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('shows the v3 status at the company route and links to the paper comparison', () => {
  window.history.replaceState(null, '', '#/company');
  render(<App />);
  expect(screen.getByRole('heading', { name: 'Công ty Minh Hòa' })).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Đối chiếu bài báo' }).getAttribute('href')).toBe('#/audit');
});

it.runIf(process.env.MACH_V31_REACT_HTTP === '1')('approves a ranked R8 option and re-audits L3 against local storage', async () => {
  const localFetch = globalThis.fetch;
  const request = vi.fn((path: string, init?: RequestInit) =>
    localFetch(new URL(path, process.env.MACH_V31_HTTP_URL ?? 'http://127.0.0.1:8080'), init));
  vi.stubGlobal('fetch', request);
  window.history.replaceState(null, '', '#/company');
  render(<LegacyCompanyStatus />);

  async function click(name: string) {
    const match = {name};
    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', match).disabled).toBe(false),
      {timeout: 10000});
    fireEvent.click(screen.getByRole('button', match));
  }

  await click('Quản lý dữ liệu');
  await click('Lưu cấu hình');
  await click('Duyệt chính sách');
  await screen.findByText(/^Đã duyệt v3-/);
  await click('Knowledge Graph');
  fireEvent.change(screen.getByLabelText('Mức thuộc tính L'), {target: {value: 'L3'}});
  const attacker = screen.getByRole<HTMLInputElement>('checkbox', {name: 'KG của kẻ tấn công'});
  if (attacker.checked) fireEvent.click(attacker);
  expect(screen.getByLabelText<HTMLSelectElement>('Mức phơi bày e').disabled).toBe(true);
  fireEvent.click(attacker);
  fireEvent.change(screen.getByLabelText('Mức phơi bày e'), {target: {value: 'mid'}});
  await click('Dựng Knowledge Graph');
  await waitFor(() => expect(request.mock.calls.some(([path]) => path === '/api/v3/build')).toBe(true));
  await screen.findByText(/Snapshot đã sẵn sàng.*L3.*mid/, {}, {timeout: 15000});
  await screen.findByLabelText('Đồ thị kiểm toán', {}, {timeout: 10000});
  await click('Đánh giá rủi ro');
  await click('Ghi kết quả kiểm toán');
  await screen.findByRole('img', {name: /Tỷ lệ tái định danh xác nhận/});
  await screen.findByRole('img', {name: /Tỷ lệ fact thường giữ nguyên/});
  await click('Điều tra và giảm thiểu');
  await screen.findByLabelText('Đồ thị kiểm toán');
  await screen.findByRole('heading', {name: 'Rủi ro theo nguồn'});
  fireEvent.click(await screen.findByRole('tab', {name: 'Kênh'}));
  await screen.findByRole('tabpanel', {name: 'Kênh'});
  await click('Chọn để duyệt · Tách khóa dự án và khách hàng');
  await screen.findByText(/fact đề xuất sửa/, {}, {timeout: 25000});
  await click('Duyệt giảm thiểu');
  await screen.findByText(/Đã phê duyệt/);
  await click('Báo cáo và phát hành');
  await click('Kiểm toán lại');
  await screen.findByRole('heading', {name: 'So sánh trước và sau'}, {timeout: 35000});
  expect(screen.getByRole<HTMLButtonElement>('button', {name: 'Phát hành'}).disabled).toBe(true);
  expect(request.mock.calls.some(([path]) => path.includes('/explorer?') && path.includes('level=L3'))).toBe(true);
  expect(request.mock.calls.some(([path, init]) => path.endsWith('/propose')
    && JSON.parse(String(init?.body)).choice === 'shared-projects')).toBe(true);
}, 90000);

it('requests classification explicitly and leaves the relation label for the steward', async () => {
  const state = {revision: 0, configuration: null, policy: null, graph: null, audit: null, proposal: null,
    approval: null, publication: null, reaudit: null};
  const labels = {salary_band: 'sensitive', has_skill: 'regular'};
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/v3/project') return Response.json({state, definition: {relation_labels: labels}, seeds: [4242], methods: [], levels: ['L3']});
    if (url === '/api/v3/llm/classify') {
      expect(JSON.parse(String(init?.body))).toEqual({revision: 0, seed: 4242, relation: 'has_skill'});
      return Response.json({...state, revision: 1, llm_jobs: {classification: {
        status: 'completed', scope: {seed: 4242, relation: 'has_skill'},
        result: {provider: 'mock', model: 'mock', label: 'sensitive', reason: 'Gợi ý kiểm thử.'},
      }}});
    }
    return Response.json({}, {status: 404});
  });
  vi.stubGlobal('fetch', fetchMock);
  window.history.replaceState(null, '', '#/company');
  render(<LegacyCompanyStatus />);
  fireEvent.click(screen.getByRole('button', {name: 'Quản lý dữ liệu'}));
  await waitFor(() => expect(screen.getByRole('option', {name: 'Kỹ năng'})).toBeTruthy());
  fireEvent.change(screen.getByLabelText('Quan hệ cần gợi ý'), {target: {value: 'has_skill'}});
  expect(fetchMock.mock.calls.some(([url]) => url.includes('/llm/'))).toBe(false);
  fireEvent.click(screen.getByRole('button', {name: 'Gợi ý bằng LLM'}));
  await screen.findByText(/Gợi ý kiểm thử/);
  expect((screen.getByLabelText('Nhãn Kỹ năng') as HTMLSelectElement).value).toBe('regular');
});
