import type { ReactNode } from "react";
import type { RunResult } from "./api";
import { relationLabel } from "./data";
import { TWO_KEY_MAX_MEDIAN_ERROR_PERCENT, TWO_KEY_MIN_RETAINED_PERCENT, pct } from "./gates";

const number = (value: number) => value.toLocaleString("vi-VN");
const STEP_LABELS: Record<string, string> = {
  relabel: "Đưa thông tin thường về hồ sơ có tên",
  generalize: "Giảm độ chi tiết",
  rare_values: "Bỏ chi tiết hiếm",
};

function reasonsToReview(result: RunResult) {
  const { metrics } = result;
  if (result.kind === "che_het") {
    return [
      metrics.wilson_95[1] > metrics.threshold && "Tỷ lệ đoán đúng sau khi tính phần dự phòng vượt mức cho phép.",
      metrics.queries.lost > 0 && `Có ${number(metrics.queries.lost)} câu hỏi thống kê không còn trả lời được.`,
    ].filter((reason) => typeof reason === "string");
  }

  const { checks, violations, schema_flags, named_sensitive_facts = 0, retained_ordinary_fraction, median_relative_error } = metrics;
  return [
    named_sensitive_facts > 0 &&
      `Có ${number(named_sensitive_facts)} thông tin nhạy cảm nằm ngay trên tên thật. Nút sửa không che thay được. Hãy xuất lại bản nháp từ hệ thống che dữ liệu.`,
    !(checks?.strict ?? violations === 0) &&
      `${number(violations)} mã ẩn danh có ít nhất một chi tiết chung với hồ sơ có tên của đúng người. Chính sách yêu cầu không có trường hợp nào như vậy.`,
    !(checks?.schema ?? schema_flags === 0) &&
      `Có ${number(schema_flags)} chỗ gắn thông tin thường với mã ẩn danh. Những chỗ này cần được sửa.`,
    !(checks?.retained ?? retained_ordinary_fraction >= TWO_KEY_MIN_RETAINED_PERCENT / 100) &&
      `Bản này chỉ giữ nguyên ${pct(retained_ordinary_fraction)} thông tin thường. Chính sách yêu cầu ít nhất ${TWO_KEY_MIN_RETAINED_PERCENT}%.`,
    !(checks?.relative_error ?? (median_relative_error !== null && median_relative_error <= TWO_KEY_MAX_MEDIAN_ERROR_PERCENT / 100)) &&
      (median_relative_error === null
        ? "Gateway chưa tính được mức sai lệch so với bản gốc."
        : `Mức sai lệch ở giữa khi so số liệu với bản gốc là ${pct(median_relative_error)}. Chính sách cho phép tối đa ${TWO_KEY_MAX_MEDIAN_ERROR_PERCENT}%.`),
  ].filter((reason) => typeof reason === "string");
}

export default function AuditSummary({ audit, fixed, children }: { audit: RunResult; fixed: RunResult | null; children: ReactNode }) {
  const result = fixed ?? audit;
  const { metrics } = result;
  const fullyMasked = result.kind === "che_het";
  const sharedFieldsMessage = fullyMasked ? "Trùng thông tin về" : "Gán nhầm sang phần nhạy cảm ở các mục";
  const reasons = result.passed ? [] : reasonsToReview(result);
  const steps = fixed?.steps ?? [];
  const multipleSteps = steps.length > 1;
  const Steps = multipleSteps ? "ol" : "div";
  const Step = multipleSteps ? "li" : "div";

  return (
    <>
      <h2 id="gw-audit-title" className="gw-h2">{fixed ? "Kết quả sau khi sửa" : "Kết quả kiểm định"}</h2>
      <div className="gw-grid gw-grid-2">
        <div className="gw-card gw-audit-card gw-verdict-card" data-passed={result.passed}>
          <h3 className="gw-h2">Kết luận</h3>
          <span className={result.passed ? "gw-chip ok gw-audit-status" : "gw-chip bad gw-audit-status"}>{result.result}</span>
          {result.passed ? (
            <p>Bản này đáp ứng các điều kiện kiểm định hiện hành.</p>
          ) : (
            <ul className="gw-audit-list" aria-label="Lý do chưa đạt">
              {(reasons.length ? reasons : result.reasons).map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
          )}
          <p className="gw-muted gw-small">Gateway đã đọc đủ 3 file và áp dụng chính sách hiện hành.</p>
        </div>

        <div className="gw-card gw-audit-card">
          <h3 className="gw-h2">Thử đoán danh tính</h3>
          <strong className="gw-audit-value">{pct(metrics.rate)}</strong>
          <progress className="gw-audit-meter" aria-label="Tỷ lệ đoán đúng" max={1} value={metrics.rate} />
          <p>Trong lần thử, Gateway đoán đúng danh tính của <strong>{number(metrics.hits)} trên {number(metrics.subjects)} người</strong>.</p>
          {fixed && <p className="gw-muted">Trước khi sửa, Gateway đoán đúng {number(audit.metrics.hits)} trên {number(audit.metrics.subjects)} người.</p>}
          {fullyMasked ? (
            <p className="gw-muted">Kết quả đoán có thể dao động. Gateway tính thêm phần dự phòng rồi dùng mức <strong>{pct(metrics.wilson_95[1])}</strong> để so với giới hạn <strong>{pct(metrics.threshold)}</strong>.</p>
          ) : (
            <p className="gw-muted">Kết quả thử đoán chỉ dùng để tham khảo đối với bản chỉ che nhạy cảm.</p>
          )}
          <details className="gw-audit-details">
            <summary>Xem cách Gateway đoán</summary>
            <p>Gateway thử nhiều cách đoán dựa vào mối liên hệ giữa các thông tin. Số người đoán đúng ở trên là kết quả của cách đoán đúng nhiều nhất.</p>
          </details>
        </div>
      </div>

      {children}

      {result.exposed_people && (
        <section className="gw-card" aria-labelledby="gw-exposed-people-title">
          <h3 id="gw-exposed-people-title" className="gw-h2">Nhân viên bị nhận ra</h3>
          {result.exposed_people.length > 0 ? (
            <>
              <p className="gw-muted gw-small">Gateway đối chiếu với bảng ánh xạ để xác nhận những người được đoán đúng trong lần thử.</p>
              <div className="gw-table-wrap gw-audit-table-wrap" tabIndex={0}>
                <table className="gw-table" aria-labelledby="gw-exposed-people-title">
                  <thead>
                    <tr><th scope="col">Họ tên</th><th scope="col">Thông tin giúp nhận ra</th></tr>
                  </thead>
                  <tbody>
                    {result.exposed_people.map((person) => (
                      <tr key={person.name}>
                        <th scope="row">{person.name}</th>
                        <td>{person.shared_fields.length > 0
                          ? `${sharedFieldsMessage} ${person.shared_fields.map(relationLabel).join(", ")}.`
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
