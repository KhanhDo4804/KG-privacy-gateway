import type { LadderReference } from "./api";
import { EXPOSURE_LABELS, LADDER_STEPS, fullGatePasses, fullMaskLadder, interval, ladderSteps, pct, queriesText } from "./gates";

const fmt = (value: number) => value.toFixed(1).replace(".", ",");
const EXPOSURES = ["low", "mid", "high"];

/**
 * Thang Fix của bản che hết ở ba mức KG công khai, theo cổng mới (cận trên Wilson ≤ ngưỡng), kèm cổng cũ ở mức
 * chính để tham khảo. Số tính sẵn của bộ demo (reports/v3/full_mask_gate_percent.json), lấy qua API admin.
 */
export default function FullMaskGateTable({ reference, threshold, seed }: {
  reference: LadderReference | null;
  threshold: number;
  seed?: number;
}) {
  if (!reference) {
    return (
      <section className="gw-card" aria-label="Bản che hết theo cổng">
        <h2 className="gw-h2">Bản che hết · thang Fix (số tham khảo)</h2>
        <span className="gw-muted" role="status">Đang tải số tham khảo…</span>
      </section>
    );
  }
  const seeds = Object.keys(reference.reference.seeds);
  const chosen = seed !== undefined && seeds.includes(String(seed)) ? String(seed) : seeds[0];
  const main = reference.reference.seeds[chosen]?.main_exposure ?? "mid";
  const columns = EXPOSURES.map((exposure) => {
    const steps = ladderSteps(reference.reference, chosen, exposure);
    return { exposure, steps, stop: steps.length ? fullMaskLadder(threshold, steps).stop : null };
  });
  const mainColumn = columns.find((column) => column.exposure === main);

  return (
    <section className="gw-card" aria-label="Bản che hết theo cổng">
      <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
        <h2 className="gw-h2">Bản che hết · thang Fix (số tham khảo)</h2>
        <span className="gw-small">Bộ demo Minh Hòa · seed {chosen} · 600 người · cổng cận trên ≤ {pct(threshold)}</span>
      </div>
      <div className="gw-table-wrap">
        <table className="gw-table">
          <thead><tr>
            <th scope="col" style={{ width: "19%" }}>Bản</th>
            {columns.map(({ exposure }) => (
              <th key={exposure} scope="col" style={{ width: "19%" }}>{EXPOSURE_LABELS[exposure]}{exposure === main ? " (chính)" : ""}</th>
            ))}
            <th scope="col" style={{ width: "12%" }}>Truy vấn</th>
            <th scope="col" style={{ width: "12%" }}>Cổng cũ · {EXPOSURE_LABELS[main]?.toLowerCase()}</th>
          </tr></thead>
          <tbody>
            {LADDER_STEPS.map(({ step, label }) => {
              const mainStats = mainColumn?.steps.find((stats) => stats.step === step);
              return (
                <tr key={step}>
                  <th scope="row">{label}</th>
                  {columns.map(({ exposure, steps, stop }) => {
                    const stats = steps.find((item) => item.step === step);
                    if (!stats) return <td key={exposure} className="gw-muted">—</td>;
                    const passed = fullGatePasses(stats, threshold);
                    return (
                      <td key={exposure}>
                        <span className="gw-stack" style={{ gap: 4 }}>
                          <span>{stats.strongest} · {stats.hits} ({pct(stats.hits / stats.total)})</span>
                          <span className="gw-small">KTC 95%: {interval(stats)}</span>
                          <span className="gw-row" style={{ gap: 6 }}>
                            <span className={`gw-chip ${passed ? "ok" : "bad"}`}>{passed ? "Đạt" : "Chưa đạt"}</span>
                            {stop?.step === step && <span className="gw-small">thang dừng ở đây</span>}
                          </span>
                        </span>
                      </td>
                    );
                  })}
                  <td className="gw-muted">{mainStats ? queriesText(mainStats.queries) : "—"}</td>
                  <td className="gw-muted">{mainStats ? `${mainStats.hits} so với ngẫu nhiên ${fmt(mainStats.control)} · ${mainStats.oldGate ? "đạt" : "chưa đạt"}` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <span className="gw-small">
        {reference.note} Nguồn: {reference.source}. Cổng theo % chốt ngày 12/12/2026, sau khi đã xem kết quả thang Fix. Cổng cũ
        (không đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước) không còn quyết định phát hành, chỉ giữ làm số tham khảo.
      </span>
    </section>
  );
}
