import { FULL_MASK_MID_4242 } from "./data";
import { fullGatePasses, fullMaskLadder, interval, pct, queriesText } from "./gates";

const fmt = (value: number) => value.toFixed(1).replace(".", ",");

/** Thang Fix của bản che hết theo cổng mới (cận trên Wilson ≤ ngưỡng), kèm cổng cũ chỉ để tham khảo. */
export default function FullMaskGateTable({ threshold }: { threshold: number }) {
  const { stop } = fullMaskLadder(threshold, FULL_MASK_MID_4242);
  return (
    <section className="gw-card" aria-label="Bản che hết theo cổng">
      <div className="gw-row" style={{ alignItems: "baseline", gap: 10 }}>
        <h2 className="gw-h2">Bản che hết · thang Fix</h2>
        <span className="gw-small">Số nghiên cứu Phase FM · seed 4242 · KG công khai mức vừa · 600 người</span>
      </div>
      <div className="gw-table-wrap">
        <table className="gw-table">
          <thead><tr>
            <th scope="col" style={{ width: "22%" }}>Bản</th>
            <th scope="col" style={{ width: "16%" }}>Mạnh nhất · đúng</th>
            <th scope="col" style={{ width: "16%" }}>Tỉ lệ (KTC 95%)</th>
            <th scope="col" style={{ width: "14%" }}>Cổng · cận trên ≤ {pct(threshold)}</th>
            <th scope="col" style={{ width: "14%" }}>Truy vấn</th>
            <th scope="col" style={{ width: "18%" }}>Tham khảo · cổng cũ</th>
          </tr></thead>
          <tbody>
            {FULL_MASK_MID_4242.map((stats) => {
              const passed = fullGatePasses(stats, threshold);
              return (
                <tr key={stats.step}>
                  <th scope="row">{stats.label}{stop?.step === stats.step && <span className="gw-small"> · thang dừng ở đây</span>}</th>
                  <td>{stats.strongest} · {stats.hits}</td>
                  <td>{pct(stats.hits / stats.total)} ({interval(stats)})</td>
                  <td><span className={`gw-chip ${passed ? "ok" : "bad"}`}>{passed ? "Đạt" : "Chưa đạt"}</span></td>
                  <td className="gw-muted">{queriesText(stats.queries)}</td>
                  <td className="gw-muted">{stats.hits} so với ngẫu nhiên {fmt(stats.control)} · {stats.oldGate ? "đạt" : "chưa đạt"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <span className="gw-small">
        Cổng theo % chốt ngày 12/12/2026, sau khi đã xem kết quả thang Fix. Cổng cũ (không đúng nhiều hơn kỳ vọng đoán ngẫu nhiên
        hai bước) không còn quyết định phát hành, chỉ giữ làm số tham khảo.
      </span>
    </section>
  );
}
