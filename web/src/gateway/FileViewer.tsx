import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "./api";
import { num } from "./adminFormat";
import { relationLabel } from "./data";

export interface ViewedFile {
  label: string;
  name: string;
  /** Bảng ánh xạ có 2 cột, các file còn lại là triple 3 cột. */
  mapping: boolean;
  load: () => Promise<string>;
}

interface Row { line: number; cells: string[]; valid: boolean; coded: boolean; search: string }

const PAGE_SIZE = 50;
const isCode = (value: string) => value.startsWith("ANO_");
/** Tìm không phân biệt hoa thường và dấu. */
const plain = (value: string) => value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/đ/g, "d");

export function readTable(text: string, mapping: boolean) {
  const width = mapping ? 2 : 3;
  const rows: Row[] = [];
  const seen = new Set<string>();
  const columns = Array.from({ length: width }, () => new Set<string>());
  const relations = new Map<string, { total: number; coded: number }>();
  let wrong = 0, duplicates = 0, coded = 0;
  text.split(/\r?\n/).forEach((content, index) => {
    if (!content.trim()) return;
    const cells = content.split("\t").map((cell) => cell.trim());
    const valid = cells.length === width;
    const row: Row = { line: index + 1, cells, valid, coded: false, search: "" };
    rows.push(row);
    const key = cells.join("\t");
    if (seen.has(key)) duplicates++;
    seen.add(key);
    if (!valid) { wrong++; row.search = plain(key); return; }
    cells.forEach((cell, column) => columns[column].add(cell));
    if (mapping) { row.search = plain(key); return; }
    row.coded = isCode(cells[0]) || isCode(cells[2]);
    row.search = plain(`${key}\t${relationLabel(cells[1])}`);
    const count = relations.get(cells[1]) ?? { total: 0, coded: 0 };
    count.total++;
    if (row.coded) { count.coded++; coded++; }
    relations.set(cells[1], count);
  });
  const nodes = mapping ? 0 : new Set([...columns[0], ...columns[2]]).size;
  return {
    rows, wrong, duplicates, coded, nodes, distinct: columns.map((values) => values.size),
    relations: [...relations].map(([name, count]) => ({ name, ...count })).sort((a, b) => b.total - a.total || a.name.localeCompare(b.name)),
  };
}

/** Nội dung nguyên văn và thống kê của một file, dùng chung cho file vừa chọn và file của lần kiểm định cũ. */
export default function FileViewer({ file, onClose }: { file: ViewedFile; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [relation, setRelation] = useState("");
  const [page, setPage] = useState(0);

  useLayoutEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let live = true;
    file.load().then((value) => { if (live) setText(value); }).catch((failure) => {
      if (!live) return;
      if (failure instanceof ApiError && failure.status === 401) { window.location.assign("/login"); return; }
      setError(failure instanceof ApiError ? failure.message : "Không đọc được file.");
    });
    return () => { live = false; };
  }, [file]);

  const table = useMemo(() => (text === null ? null : readTable(text, file.mapping)), [text, file.mapping]);
  const matches = useMemo(() => {
    const wanted = plain(query.trim());
    return table?.rows.filter((row) => (!relation || (row.valid && row.cells[1] === relation)) && row.search.includes(wanted)) ?? [];
  }, [table, query, relation]);
  const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
  const headers = file.mapping ? ["Mã ẩn danh", "Khóa tên"] : ["Nút đầu", "Quan hệ", "Nút cuối"];
  const stats: [string, number][] = !table ? [] : file.mapping
    ? [["Dòng ánh xạ", table.rows.length], ["Mã ẩn danh khác nhau", table.distinct[0]], ["Khóa tên khác nhau", table.distinct[1]]]
    : [["Dòng dữ liệu", table.rows.length], ["Loại quan hệ", table.relations.length], ["Nút khác nhau", table.nodes],
      ...(table.coded ? [["Dòng gắn mã ANO_", table.coded] as [string, number]] : [])];
  const largest = table?.relations[0]?.total ?? 1;

  return (
    <dialog ref={dialog} className="gw-policy-dialog gw-file-dialog" aria-labelledby="gw-file-title" onClose={onClose}>
      <div className="gw-stack gw-policy-view">
        <div className="gw-row gw-policy-header">
          <div className="gw-stack" style={{ flex: "1 1 200px", gap: 2 }}>
            <h2 id="gw-file-title" className="gw-h2">{file.label}</h2>
            <span className="gw-small">{file.name}</span>
          </div>
          <button type="button" className="gw-btn-sec gw-btn-sm" onClick={() => dialog.current?.close()}>Đóng</button>
        </div>

        {error && <p className="gw-error" role="alert">{error}</p>}
        {!table && !error && <p className="gw-muted" role="status">Đang đọc file…</p>}
        {table && (
          <>
            <dl className="gw-file-stats" aria-label="Thống kê file">
              {stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{num(value)}</dd></div>)}
            </dl>
            {(table.wrong > 0 || table.duplicates > 0) && (
              <div className="gw-banner bad" role="status">
                <span>{[table.wrong > 0 && `${num(table.wrong)} dòng sai số cột`, table.duplicates > 0 && `${num(table.duplicates)} dòng lặp lại`]
                  .filter(Boolean).join(", ")}.</span>
              </div>
            )}
            <div className={table.relations.length ? "gw-file-layout" : "gw-file-layout single"}>
              {table.relations.length > 0 && (
                <section className="gw-stack" style={{ gap: 8 }} aria-label="Số dòng theo quan hệ">
                  <h3 className="gw-h3">Số dòng theo quan hệ</h3>
                  {table.coded > 0 && <div className="gw-file-legend"><span>Gắn mã ANO_</span><span>Không gắn mã</span></div>}
                  <div className="gw-field-chart">
                    {table.relations.map(({ name, total, coded }) => (
                      <button type="button" key={name} className="gw-field-filter" aria-pressed={relation === name}
                        title={table.coded ? `${num(coded)} dòng gắn mã ANO_, ${num(total - coded)} dòng không gắn mã` : undefined}
                        onClick={() => { setRelation(relation === name ? "" : name); setPage(0); }}>
                        <span>{relationLabel(name)}</span> <strong>{num(total)}</strong>
                        <span className="gw-field-track" aria-hidden="true">
                          <span className="gw-track-coded" style={{ width: `${coded / largest * 100}%` }} />
                          <span style={{ width: `${(total - coded) / largest * 100}%` }} />
                        </span>
                      </button>
                    ))}
                  </div>
                </section>
              )}
              <section className="gw-stack" style={{ gap: 10, minWidth: 0 }} aria-label="Nội dung file">
                <div className="gw-row gw-file-tools">
                  <input type="search" className="gw-input" aria-label="Tìm trong file" placeholder="Tìm tên, mã hoặc giá trị"
                    value={query} onChange={(event) => { setQuery(event.target.value); setPage(0); }} />
                  {relation && <button type="button" className="gw-btn-sec gw-btn-sm" onClick={() => { setRelation(""); setPage(0); }}>
                    Bỏ lọc {relationLabel(relation)}</button>}
                </div>
                {/* key: sang trang thì bảng cuộn lại từ đầu */}
                <div className="gw-table-wrap gw-file-rows" key={page} tabIndex={0} role="group" aria-label="Các dòng trong file">
                  <table className="gw-table" aria-label="Nội dung file">
                    <thead><tr><th scope="col">Dòng</th>{headers.map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
                    <tbody>
                      {matches.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((row) => (
                        <tr key={row.line}>
                          <th scope="row">{num(row.line)}</th>
                          {!row.valid
                            ? <td colSpan={headers.length}>{row.cells.join(" | ")} <span className="gw-chip bad">Sai số cột</span></td>
                            : row.cells.map((cell, index) => !file.mapping && index === 1
                              ? <td key={index}>{relationLabel(cell)}{relationLabel(cell) !== cell && <span className="gw-small gw-mono">{cell}</span>}</td>
                              : <td key={index} className={isCode(cell) ? "gw-cell-coded" : undefined}>{cell}</td>)}
                        </tr>
                      ))}
                      {!matches.length && <tr><td colSpan={headers.length + 1}>Không có dòng nào phù hợp.</td></tr>}
                    </tbody>
                  </table>
                </div>
                <div className="gw-row">
                  <span className="gw-small" role="status">
                    {matches.length ? `Dòng ${num(page * PAGE_SIZE + 1)}–${num(Math.min((page + 1) * PAGE_SIZE, matches.length))} trong ${num(matches.length)}` : "0 dòng"}
                  </span>
                  <span className="gw-spacer" />
                  <button type="button" className="gw-btn-sec gw-btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Trang trước</button>
                  <button type="button" className="gw-btn-sec gw-btn-sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Trang sau</button>
                </div>
              </section>
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
