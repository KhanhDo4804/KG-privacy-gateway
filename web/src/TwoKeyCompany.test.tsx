import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import {afterEach, expect, it, vi} from 'vitest';
import TwoKeyCompany from './TwoKeyCompany';

declare const process: {env: Record<string, string | undefined>};

vi.mock('./Graph', () => ({default: () => <div aria-label="Đồ thị hai khóa" />}));
afterEach(() => {cleanup(); vi.unstubAllGlobals();});

it.runIf(process.env.MACH_V32_REACT_HTTP === '1')('runs corpus 15 in the isolated two-key workspace through PDF export', async () => {
  const localFetch = globalThis.fetch;
  const root = process.env.MACH_V32_HTTP_URL ?? 'http://127.0.0.1:8081';
  const request = vi.fn((path: string, init?: RequestInit) => localFetch(new URL(path, root), init));
  const allowed = await localFetch(new URL('/api/two-key/project', root));
  expect((await allowed.json()).project).toMatch(/^minh_hoa_v32_http_test/);
  vi.stubGlobal('fetch', request);
  render(<TwoKeyCompany />);

  async function click(name: string) {
    await waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button', {name}).disabled).toBe(false), {timeout: 12000});
    fireEvent.click(screen.getByRole('button', {name}));
  }

  await click('Quản lý dữ liệu');
  await screen.findByRole('option', {name: 'Seed 7 · 600 người'});
  fireEvent.change(screen.getByLabelText('Bộ dữ liệu'), {target: {value: '7'}});
  await click('Lưu cấu hình');
  await screen.findByText(/Đã lưu seed 7/);
  await click('Duyệt bảng quan hệ');
  await screen.findByText('Đã duyệt bảng quan hệ');
  await click('Knowledge Graph');
  fireEvent.change(screen.getByLabelText('Corpus'), {target: {value: '15'}});
  fireEvent.change(screen.getByLabelText('Chế độ đánh giá'), {target: {value: 'upper'}});
  await click('Dựng Knowledge Graph');
  await screen.findByText(/Đồ thị sẵn sàng · corpus 15/);
  await screen.findByLabelText('Đồ thị hai khóa');
  expect(screen.queryByLabelText('Mức thuộc tính L')).toBeNull();
  fireEvent.change(screen.getByLabelText('Chế độ đánh giá'), {target: {value: 'release'}});
  await click('Dựng Knowledge Graph');
  await screen.findByLabelText('Đồ thị hai khóa');
  await click('Đánh giá rủi ro');
  await click('Ghi kết quả kiểm toán');
  await screen.findByText('Đã ghi kết quả kiểm toán');
  await screen.findByRole('img', {name: 'Tỷ lệ tái định danh xác nhận theo x'});
  await click('Điều tra và giảm thiểu');
  await click('Chọn để duyệt · A. Sửa nhãn');
  await screen.findByText('Đề xuất A · Sửa nhãn');
  await click('Duyệt giảm thiểu');
  await screen.findByText('Đã phê duyệt bởi Steward');
  await click('Báo cáo và phát hành');
  await click('Kiểm toán lại');
  await screen.findByRole('heading', {name: 'So sánh trước và sau'}, {timeout: 45000});
  await screen.findByText('Đạt cổng phát hành');
  await click('In báo cáo PDF');
  await screen.findByText('PDF đã sẵn sàng', {}, {timeout: 45000});

  const html = await localFetch(new URL('/api/two-key/report/html', root));
  expect(html.status).toBe(200);
  const content = await html.text();
  expect(content).toContain('Seed 7 · corpus 15');
  expect(content).toContain('Truy vấn không trả lời được');
  expect(content).not.toMatch(/move_events|public_identity|identified_key/);
  const pdf = await localFetch(new URL('/api/two-key/report/pdf', root));
  expect(pdf.status).toBe(200);
  expect(await pdf.blob().then(blob => blob.slice(0, 5).text())).toBe('%PDF-');
  const privateRoute = await localFetch(new URL('/api/two-key/identities', root));
  expect(privateRoute.status).toBe(404);
  const partner = await localFetch(new URL('/api/two-key/release', root), {headers: {'X-Mach-Role': 'partner'}});
  expect(partner.status).toBe(404);
  await click('Phát hành');
  await waitFor(async () => {
    const published = await localFetch(new URL('/api/two-key/release', root), {headers: {'X-Mach-Role': 'partner'}});
    expect(published.status).toBe(200);
    const body = await published.json();
    expect(Object.keys(body)).toEqual(['version', 'graph']);
    expect(Object.keys(body.graph).sort()).toEqual(['nodes', 'triples']);
  });
  expect(request.mock.calls.some(([path, init]) => path.endsWith('/approve-mitigation') && init?.method === 'POST')).toBe(true);
}, 125000);
