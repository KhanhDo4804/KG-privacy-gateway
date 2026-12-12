import { count, percent } from "./companyModel";
import { methodGroups, methodLabels, type DemoMethod } from "./player";

/** One audited cell: confirmed hits when the offline answer key scored it, otherwise structural signals. */
export type AuditCount = { value: number | null; subjects: number; unit: "hits" | "signals" };
export type ComparisonColumn = { id: string; label: string };

/** Read a saved pre-fix audit. Storage may be blocked or hold an older shape: both mean "no baseline". */
export function readBaseline<T>(key: string): T | undefined {
  try {
    const saved = sessionStorage.getItem(key);
    return saved ? JSON.parse(saved) as T : undefined;
  } catch {
    return undefined;
  }
}

export function writeBaseline(key: string, value: unknown) {
  try {
    if (value === undefined) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The comparison is then only missing after a reload.
  }
}

export const auditBaselineKey = "gateway.twoKeyAuditBaseline";
export const auditFixedKey = "gateway.twoKeyAuditFixed";

/** Forget the two-key pre-fix audit when a new MOVE scenario replaces the working release. */
export function clearAuditBaseline() {
  writeBaseline(auditBaselineKey, undefined);
  writeBaseline(auditFixedKey, undefined);
}

function Value({ cell }: { cell?: AuditCount }) {
  if (!cell || cell.value === null) return <td>—</td>;
  return <td><strong>{count(cell.value)} / {count(cell.subjects)}</strong><small>{cell.unit === "signals" ? "Mã có tín hiệu cấu trúc" : percent(cell.value / cell.subjects)}</small></td>;
}

function Change({ before, after }: { before?: AuditCount; after?: AuditCount }) {
  if (!before || !after || before.value === null || after.value === null || before.unit !== after.unit) {
    return <td className="audit-change">—</td>;
  }
  const delta = after.value - before.value;
  const points = (after.value / after.subjects - before.value / before.subjects) * 100;
  const sign = (value: number) => value > 0 ? "+" : value < 0 ? "−" : "±";
  const tone = delta < 0 ? "audit-change-down" : delta > 0 ? "audit-change-up" : "audit-change-same";
  return (
    <td className={`audit-change ${tone}`}>
      <strong>{sign(delta)}{count(Math.abs(delta))}</strong>
      <small>{sign(points)}{Math.abs(points).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} điểm %</small>
    </td>
  );
}

export function AuditComparison({ id, title, beforeLabel, afterLabel, columns, before, after, note }: {
  id: string;
  title: string;
  beforeLabel: string;
  afterLabel: string;
  columns: ComparisonColumn[];
  before: (column: string, method: DemoMethod) => AuditCount | undefined;
  after: (column: string, method: DemoMethod) => AuditCount | undefined;
  note?: string;
}) {
  return (
    <section className="source-build-results auditoring-corpus-summary audit-comparison" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <p>Mỗi ô là số mã <code>ANO_</code> dự đoán đúng trên tổng số mã. Cột Thay đổi lấy Sau trừ Trước; số âm là
        ít danh tính bị lộ hơn. Tỉ lệ là tỉ lệ đúng top-1 trên tập mã, không phải xác suất.{note && ` ${note}`}</p>
      <div className="source-build-table-wrap">
        <table className="source-build-table">
          <thead>
            <tr>
              <th scope="col" rowSpan={2}>Thuật toán</th>
              {columns.map((column) => <th key={column.id} scope="colgroup" colSpan={3}>{column.label}</th>)}
            </tr>
            <tr>
              {columns.map((column) => [
                <th key={`${column.id}-before`} scope="col">{beforeLabel}</th>,
                <th key={`${column.id}-after`} scope="col">{afterLabel}</th>,
                <th key={`${column.id}-change`} scope="col">Thay đổi</th>,
              ])}
            </tr>
          </thead>
          {methodGroups.map((group) => <tbody key={group.label}>
            <tr><th scope="rowgroup" colSpan={columns.length * 3 + 1}>{group.label}</th></tr>
            {group.methods.map((method) => <tr key={method} data-method={method}>
              <th scope="row">{methodLabels[method]}</th>
              {columns.map((column) => {
                const was = before(column.id, method);
                const now = after(column.id, method);
                return [
                  <Value key={`${column.id}-before`} cell={was} />,
                  <Value key={`${column.id}-after`} cell={now} />,
                  <Change key={`${column.id}-change`} before={was} after={now} />,
                ];
              })}
            </tr>)}
          </tbody>)}
        </table>
      </div>
    </section>
  );
}
