import { useState, type ReactNode } from "react";
import { ChartNoAxesColumn, CircleAlert, CircleCheck, ListChecks, ScanFace, Users } from "lucide-react";
import type { ExposedPerson, RunResult, TwoKeyMetrics } from "./api";
import { relationLabel } from "./data";
import { TWO_KEY_MAX_MEDIAN_ERROR_PERCENT, TWO_KEY_MIN_RETAINED_PERCENT, pct } from "./gates";

const number = (value: number) => value.toLocaleString("vi-VN");
const STEP_LABELS: Record<string, string> = {
  relabel: "Đưa thông tin thường về hồ sơ có tên",
};

function auditChecks(metrics: TwoKeyMetrics) {
  const { checks, violations, schema_flags, named_sensitive_facts, retained_ordinary_fraction, median_relative_error } = metrics;
  const skipError = checks?.relative_error === "khong_ap_dung";
  return [
    {
      label: "Mã ẩn danh vi phạm", limit: "0", value: number(violations),
      ok: checks?.strict ?? violations === 0,
      reason: `${number(violations)} mã ẩn danh có ít nhất một chi tiết chung với hồ sơ có tên của đúng người. Chính sách yêu cầu không có trường hợp nào như vậy.`,
    },
    {
      label: "Thông tin thường gán nhầm", limit: "0", value: number(schema_flags),
      ok: checks?.schema ?? schema_flags === 0,
      reason: `Có ${number(schema_flags)} chỗ gắn thông tin thường với mã ẩn danh. Những chỗ này cần được sửa.`,
    },
    {
      label: "Thông tin nhạy cảm trên tên thật", limit: "0",
      value: named_sensitive_facts === undefined ? "Chưa đo" : number(named_sensitive_facts),
      ok: named_sensitive_facts === undefined ? null : checks?.named_sensitive ?? named_sensitive_facts === 0,
      reason: `Có ${number(named_sensitive_facts ?? 0)} thông tin nhạy cảm nằm ngay trên tên thật. Nút sửa không che thay được. Hãy xuất lại bản nháp từ hệ thống che dữ liệu.`,
    },
    {
      reasonOnly: true, label: "Thông tin thường giữ lại", limit: "≥ " + TWO_KEY_MIN_RETAINED_PERCENT + "%",
      value: pct(retained_ordinary_fraction),
      ok: checks?.retained ?? retained_ordinary_fraction >= TWO_KEY_MIN_RETAINED_PERCENT / 100,
      reason: `Bản này chỉ giữ nguyên ${pct(retained_ordinary_fraction)} thông tin thường. Chính sách yêu cầu ít nhất ${TWO_KEY_MIN_RETAINED_PERCENT}%.`,
    },
    {
      reasonOnly: true, label: "Sai số trung vị của truy vấn", limit: skipError ? "—" : "≤ " + TWO_KEY_MAX_MEDIAN_ERROR_PERCENT + "%",
      value: skipError ? "Không áp dụng" : median_relative_error == null ? "Chưa đo" : pct(median_relative_error),
      ok: skipError ? null : checks?.relative_error ?? (median_relative_error != null && median_relative_error <= TWO_KEY_MAX_MEDIAN_ERROR_PERCENT / 100),
      reason: median_relative_error == null
        ? "Gateway chưa tính được mức sai lệch so với bản gốc."
        : `Sai số trung vị của truy vấn là ${pct(median_relative_error)}. Chính sách cho phép tối đa ${TWO_KEY_MAX_MEDIAN_ERROR_PERCENT}%.`,
    },
  ];
}

function RecognizedPeople({ people }: { people: ExposedPerson[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const counts = new Map<string, number>();
  for (const person of people) {
    for (const field of new Set(person.shared_fields)) {
      counts.set(field, (counts.get(field) ?? 0) + 1);
    }
  }
  const fields = [...counts].sort(([, a], [, b]) => b - a);
  const visible = selected === null ? people : people.filter(person => person.shared_fields.includes(selected));

  return (
    <div className={fields.length ? "gw-audit-split" : undefined}>
      {fields.length > 0 && (
        <section className="gw-card gw-audit-card" aria-labelledby="gw-audit-fields">
          <h3 id="gw-audit-fields" className="gw-h2"><ChartNoAxesColumn aria-hidden="true" />Thông tin làm lộ danh tính</h3>
          <p className="gw-small">Gateway tìm các chi tiết chung giữa mã ẩn danh và hồ sơ có tên, chẳng hạn cùng tham gia một dự án. Chọn một mục để xem những người đã được nhận ra và có chi tiết chung đó.</p>
          <div className="gw-field-chart">
            {fields.map(([field, count]) => (
              <button type="button" key={field} aria-pressed={selected === field} aria-controls="gw-recognized-list"
                className="gw-field-filter" onClick={() => setSelected(selected === field ? null : field)}>
                <span>{relationLabel(field)}</span>
                <strong>{number(count)} người</strong>
                <span className="gw-field-track" aria-hidden="true"><span style={{ width: `${100 * count / people.length}%` }} /></span>
              </button>
            ))}
          </div>
        </section>
      )}
      <section id="gw-recognized-list" tabIndex={-1} className="gw-card gw-audit-card" aria-labelledby="gw-exposed-people-title">
        <div className="gw-row">
          <h3 id="gw-exposed-people-title" className="gw-h2"><Users aria-hidden="true" />Nhân viên bị nhận ra</h3>
          <span className="gw-chip teal" aria-live="polite">{number(visible.length)} người</span>
          {selected !== null && (
            <button type="button" className="gw-btn-sec gw-btn-sm gw-clear-field" onClick={() => setSelected(null)}>
              Bỏ lọc
            </button>
          )}
        </div>
        {people.length > 0 ? (
          <>
            <p className="gw-small">{selected === null
              ? "Gateway đã đối chiếu danh tính với bảng ánh xạ."
              : `Đang lọc theo ${relationLabel(selected)} · ${number(visible.length)}/${number(people.length)} người`}</p>
            <div className="gw-table-wrap gw-audit-table-wrap" tabIndex={0} key={selected}>
              <table className="gw-table" aria-labelledby="gw-exposed-people-title">
                <thead>
                  <tr><th scope="col">Họ tên</th><th scope="col">Thông tin giúp nhận ra</th></tr>
                </thead>
                <tbody>
                  {visible.map((person) => (
                    <tr key={person.name}>
                      <th scope="row">{person.name}</th>
                      <td>{person.shared_fields.length > 0
                        ? `Gán nhầm sang phần nhạy cảm ở các mục ${person.shared_fields.map(relationLabel).join(", ")}.`
                        : "Gateway nối được hồ sơ qua các mối liên hệ trong dữ liệu."}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="gw-muted">Gateway không nhận ra ai trong lần thử này.</p>
        )}
      </section>
    </div>
  );
}

export default function AuditSummary({ audit, fixed, history = false, children }: {
  audit: RunResult; fixed: RunResult | null; history?: boolean; children: ReactNode;
}) {
  const [showBefore, setShowBefore] = useState(false);
  const after = showBefore ? null : fixed;
  const result = after ?? audit;
  const { metrics } = result;
  const checks = auditChecks(metrics);
  const before = after ? auditChecks(audit.metrics).filter(check => !check.reasonOnly) : null;
  const reasons = checks.filter(check => check.ok === false).map(check => check.reason);
  const steps = after?.steps ?? [];
  const multipleSteps = steps.length > 1;
  const Steps = multipleSteps ? "ol" : "div";
  const Step = multipleSteps ? "li" : "div";
  const VerdictIcon = result.passed ? CircleCheck : CircleAlert;

  return (
    <>
      <div className="gw-row gw-audit-heading">
        <h2 id="gw-audit-title" className="gw-h2">{after ? "Kết quả sau khi sửa" : "Kết quả kiểm định"}</h2>
        <span className={result.passed ? "gw-chip ok" : "gw-chip bad"}>
          <VerdictIcon size={16} aria-hidden="true" />{result.result}
        </span>
      </div>
      {history && fixed && (
        <div className="gw-row">
          <div className="gw-seg" role="group" aria-label="Giai đoạn kiểm định">
            <button type="button" aria-pressed={showBefore} onClick={() => setShowBefore(true)}>Trước khi sửa</button>
            <button type="button" aria-pressed={!showBefore} onClick={() => setShowBefore(false)}>Sau khi sửa</button>
          </div>
        </div>
      )}
      <div className="gw-audit-split">
        <section className="gw-card gw-audit-card" aria-labelledby="gw-guess-title">
          <h3 id="gw-guess-title" className="gw-h2"><ScanFace aria-hidden="true" />Thử đoán danh tính</h3>
          <div className="gw-guess-chart">
            <div className="gw-guess-ring" role="meter" aria-label="Tỷ lệ đoán đúng" aria-valuenow={metrics.rate * 100}
              aria-valuetext={pct(metrics.rate, 2)} style={{ backgroundImage: `conic-gradient(var(--gw-hit) ${metrics.rate * 360}deg, var(--gw-miss) 0)` }}>
              <strong>{pct(metrics.rate, 2)}</strong>
            </div>
            <div className="gw-guess-legend">
              <div><span>Đoán đúng</span><strong>{number(metrics.hits)} trên {number(metrics.subjects)} người</strong></div>
              <div><span>Chưa đoán đúng</span><strong>{number(metrics.subjects - metrics.hits)} người</strong></div>
            </div>
          </div>
          {after && <p className="gw-previous-hits">Trước khi sửa, Gateway đoán đúng <strong>{number(audit.metrics.hits)} trên {number(audit.metrics.subjects)} người</strong> ({pct(audit.metrics.rate, 2)}).</p>}
          <div className="gw-guess-note">
            <p className="gw-small">Tỷ lệ đoán đúng chỉ dùng để tham khảo.</p>
          </div>
          {!!result.exposed_people?.length && (
            <a href="#gw-recognized-list">Xem danh sách người bị nhận ra</a>
          )}
        </section>

        <section className="gw-card gw-audit-card" aria-labelledby="gw-check-title">
          <h3 id="gw-check-title" className="gw-h2"><ListChecks aria-hidden="true" />Điều kiện kiểm định</h3>
          <table className="gw-check-table" aria-labelledby="gw-check-title">
            <thead>
              <tr>
                <th scope="col">Chỉ số</th>
                <th scope="col">Yêu cầu</th>
                {before && <th scope="col">Trước sửa</th>}
                <th scope="col">{before ? "Sau sửa" : "Kết quả"}</th>
              </tr>
            </thead>
            <tbody>
              {checks.filter(check => !check.reasonOnly).map((check, index) => (
                <tr key={check.label}>
                  <th scope="row">{check.label}</th>
                  <td>{check.limit}</td>
                  {before && <td>{before[index].value}</td>}
                  <td>
                    <span className="gw-check-value" data-ok={check.ok}>
                      {check.value}
                      {check.ok === true && <CircleCheck size={16} role="img" aria-label="Đạt" />}
                      {check.ok === false && <CircleAlert size={16} role="img" aria-label="Chưa đạt" />}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!result.passed && (
            <details className="gw-audit-details" open={(metrics.named_sensitive_facts ?? 0) > 0}>
              <summary>Vì sao chưa đạt?</summary>
              <ul className="gw-audit-list" aria-label="Lý do chưa đạt">
                {(reasons.length ? reasons : result.reasons).map(reason => <li key={reason}>{reason}</li>)}
              </ul>
            </details>
          )}
        </section>
      </div>

      {children}

      {result.exposed_people && (
        <RecognizedPeople key={result.stage} people={result.exposed_people} />
      )}

      {steps.length > 0 && (
        <details className="gw-audit-steps">
          <summary className="gw-h2">{multipleSteps ? "Xem từng bước Gateway đã sửa" : "Cách sửa"}</summary>
          <Steps className={multipleSteps ? "gw-audit-list" : undefined}>
            {steps.map((step) => (
              <Step key={step.step}>
                <strong>{STEP_LABELS[step.step] ?? step.label}</strong>
                <p>{number(step.changed)} chỗ đã sửa.
                  {multipleSteps && ` Sau bước này, bản dữ liệu ${step.passed ? "đạt" : "chưa đạt"}.`}
                </p>
                {multipleSteps && <p className="gw-muted">Gateway đoán đúng {number(step.metrics.hits)} trên {number(step.metrics.subjects)} người.</p>}
              </Step>
            ))}
          </Steps>
        </details>
      )}
    </>
  );
}
