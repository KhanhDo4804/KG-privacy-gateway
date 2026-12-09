import {
  Eye,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  StepBack,
  StepForward,
  Trophy,
} from "lucide-react";
import type { Trace } from "./model";
import {
  hiddenAt,
  kindOf,
  methodFormulas,
  methodLabels,
  methodOrder,
  methodShortLabels,
  ranking,
  scoresAt,
  shortId,
  shortRelation,
  stepCount,
  type Method,
} from "./player";

export type RevealResult = {
  identified: string;
  name?: string | null;
  labels?: Record<string, string>;
};
export type RhoRow = { rho: number | null; hits: number | null; subjects: number };

export const speeds = [0.5, 1, 2, 4];

export function fmt(value: number | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value === 0) return "0";
  return value.toLocaleString("vi-VN", { maximumSignificantDigits: 3 });
}

function percent(value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  return (
    (value * 100).toLocaleString("vi-VN", { maximumFractionDigits: 2 }) + "%"
  );
}

function nameOf(id: string, labels: Map<string, string>) {
  // Only opaque person codes are shortened; entity names stay readable.
  return labels.get(id) ?? (/^(IND|MASK|PERS)_/.test(id) ? shortId(id) : id);
}

function StepCard({
  trace,
  method,
  position,
  labels,
}: {
  trace: Trace;
  method: Method;
  position: number;
  labels: Map<string, string>;
}) {
  const m = trace.methods?.[method];
  const kind = kindOf(method);
  const n = stepCount(trace, method);
  if (!m) return null;
  if (position === 0)
    return (
      <div className="step-card">
        <strong>Chưa áp dụng bước nào</strong>
        <p>Bấm Phát hoặc Tiến một bước để bắt đầu.</p>
      </div>
    );
  if (kind === "ppr") {
    const frame = m.frames?.[position - 1];
    return (
      <div className="step-card">
        <strong>
          Vòng {frame?.iteration ?? position} / {n}
        </strong>
        <p>
          Khối lượng trên các ứng viên hiển thị:{" "}
          <b>{fmt(frame?.candidate_mass)}</b>. Node càng lớn thì càng nhận nhiều
          khối lượng ở vòng này.
        </p>
      </div>
    );
  }
  if (kind === "random") {
    const population = m.final.population ?? m.population ?? 0;
    const shown = trace.subgraph.nodes.some(
      (node) => node.id === m.final.prediction,
    );
    return (
      <div className="step-card">
        <strong>Chọn ngẫu nhiên 1 trong {population.toLocaleString("vi-VN")}</strong>
        <p>
          Xác suất chọn trúng một người cụ thể là 1/
          {population.toLocaleString("vi-VN")}. Lựa chọn đã ghi:{" "}
          <code>{m.final.prediction ? shortId(m.final.prediction) : "—"}</code>
          {m.final.prediction && !shown ? " (nằm ngoài vùng hiển thị)" : ""}.
        </p>
      </div>
    );
  }
  const step = m.steps?.[position - 1];
  if (!step) return null;
  if (step.phase === "normalization")
    return (
      <div className="step-card">
        <strong>Bước chuẩn hóa</strong>
        <p>
          Chia số anchor chung cho số láng giềng của mã + bậc ứng viên − số
          anchor chung. Ứng viên bậc cao bị co lại.
        </p>
      </div>
    );
  const hidden = step.hidden ?? { count: 0, total: 0 };
  return (
    <div className="step-card">
      <strong>
        Anchor: {step.anchor ? nameOf(step.anchor, labels) : "—"}
      </strong>
      {step.relation && (
        <p className="relation">
          {shortRelation(step.relation)}
          {step.direction ? ` · chiều ${step.direction === "in" ? "vào" : "ra"}` : ""}
        </p>
      )}
      <p>
        {step.weight !== undefined && (
          <>
            Trọng số anchor <b>{fmt(step.weight)}</b>.{" "}
          </>
        )}
        {step.idf !== undefined && (
          <>
            idf <b>{fmt(step.idf)}</b>.{" "}
          </>
        )}
        Cộng điểm cho <b>{step.contributions?.length ?? 0}</b> ứng viên hiển thị
        {hidden.count > 0
          ? ` và ${hidden.count.toLocaleString("vi-VN")} lượt ngoài vùng hiển thị`
          : ""}
        .
      </p>
    </div>
  );
}

export function AlgorithmPanel({
  trace,
  method,
  setMethod,
  position,
  setPosition,
  playing,
  setPlaying,
  speed,
  setSpeed,
  focus,
  setFocus,
  labels,
}: {
  trace: Trace;
  method: Method;
  setMethod: (m: Method) => void;
  position: number;
  setPosition: (p: number) => void;
  playing: boolean;
  setPlaying: (p: boolean) => void;
  speed: number;
  setSpeed: (s: number) => void;
  focus?: string;
  setFocus: (id?: string) => void;
  labels: Map<string, string>;
}) {
  const n = stepCount(trace, method);
  const scores = scoresAt(trace, method, position);
  const { rows, ties } = ranking(scores);
  const top = rows.slice(0, 8);
  const max = top[0]?.score ?? 0;
  const hidden = hiddenAt(trace, method, position);
  const final = trace.methods?.[method]?.final;
  const done = position >= n && n > 0;
  const go = (p: number) => {
    setPlaying(false);
    setPosition(Math.max(0, Math.min(n, p)));
  };
  return (
    <div className="algorithm">
      <label className="rate-filter" htmlFor="method">
        Thuật toán
        <select
          id="method"
          value={method}
          onChange={(e) => setMethod(e.target.value as Method)}
        >
          {methodOrder.map((m) => (
            <option key={m} value={m}>
              {methodLabels[m]}
            </option>
          ))}
        </select>
      </label>
      <p className="formula">{methodFormulas[method]}</p>
      <div className="player" role="group" aria-label="Điều khiển phát">
        <button aria-label="Về đầu" onClick={() => go(0)} disabled={position === 0}>
          <SkipBack size={14} />
        </button>
        <button aria-label="Lùi một bước" onClick={() => go(position - 1)} disabled={position === 0}>
          <StepBack size={14} />
        </button>
        <button
          className="primary"
          aria-label={playing ? "Tạm dừng" : "Phát"}
          onClick={() => {
            if (!playing && position >= n) setPosition(0);
            setPlaying(!playing);
          }}
          disabled={n === 0}
        >
          {playing ? <Pause size={14} /> : <Play size={14} />}
        </button>
        <button aria-label="Tiến một bước" onClick={() => go(position + 1)} disabled={position >= n}>
          <StepForward size={14} />
        </button>
        <button aria-label="Tới cuối" onClick={() => go(n)} disabled={position >= n}>
          <SkipForward size={14} />
        </button>
        <select
          aria-label="Tốc độ"
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
        >
          {speeds.map((s) => (
            <option key={s} value={s}>
              {s.toLocaleString("vi-VN")}×
            </option>
          ))}
        </select>
      </div>
      <label className="scrub" htmlFor="position">
        Bước <strong>{position}</strong> / {n}
        <input
          id="position"
          type="range"
          min={0}
          max={n}
          value={position}
          onChange={(e) => go(Number(e.target.value))}
        />
      </label>
      <StepCard trace={trace} method={method} position={position} labels={labels} />
      <div className="board" aria-label="Bảng xếp hạng">
        <div className="board-title">
          <Trophy size={14} /> Bảng xếp hạng hiện tại
        </div>
        {top.length === 0 ? (
          <p className="empty">Chưa có ứng viên nào có điểm dương.</p>
        ) : (
          <ol>
            {top.map((row, i) => (
              <li
                key={row.candidate}
                className={
                  (i === 0 && ties === 1 ? "leader " : "") +
                  (focus === row.candidate ? "focus" : "")
                }
                onMouseEnter={() => setFocus(row.candidate)}
                onMouseLeave={() => setFocus(undefined)}
              >
                <span className="rank">{i + 1}</span>
                <span className="who" title={row.candidate}>
                  {nameOf(row.candidate, labels)}
                </span>
                <span className="bar">
                  <i style={{ width: `${max > 0 ? (row.score / max) * 100 : 0}%` }} />
                </span>
                <span className="score">{fmt(row.score)}</span>
              </li>
            ))}
          </ol>
        )}
        {ties > 1 && (
          <p className="tie">
            {ties} ứng viên đang hòa điểm cao nhất: chưa có dự đoán.
          </p>
        )}
        {hidden.count > 0 && (
          <p className="hidden-note">
            Ngoài vùng hiển thị: {hidden.count.toLocaleString("vi-VN")} lượt cộng,
            tổng {fmt(hidden.total)}.
          </p>
        )}
      </div>
      {done && final && (
        <div className="official">
          <small>Kết quả chính thức (attacks.jsonl)</small>
          <strong>
            {final.prediction
              ? `Dự đoán: ${nameOf(final.prediction, labels)}`
              : final.top_ties && final.top_ties > 1
                ? `Không dự đoán: ${final.top_ties} ứng viên hòa điểm cao nhất`
                : "Không dự đoán"}
          </strong>
          {final.score_margin !== null && (
            <span>Margin {fmt(final.score_margin)}</span>
          )}
        </div>
      )}
      <p className="caveat">Score và margin không phải xác suất.</p>
    </div>
  );
}

export function ResultPanel({
  trace,
  method,
  setMethod,
  labels,
  rho,
  reveal,
  onReveal,
  truthShown,
}: {
  trace: Trace;
  method: Method;
  setMethod: (m: Method) => void;
  labels: Map<string, string>;
  rho: { rows?: Record<string, RhoRow>; error?: string };
  reveal: { data?: RevealResult; error?: string; loading?: boolean };
  onReveal: () => void;
  truthShown: boolean;
}) {
  const identified = reveal.data?.identified;
  return (
    <div className="results">
      <p>
        Bấm một dòng để xem kết quả cuối của thuật toán đó trên đồ thị. Chỉ tính
        là dự đoán khi đúng một ứng viên có điểm cao nhất.
      </p>
      <table className={identified ? "with-truth" : ""}>
        <thead>
          <tr>
            <th>Thuật toán</th>
            <th>Dự đoán</th>
            <th>Margin</th>
            <th title={`ρ toàn corpus ${trace.corpus}`}>ρ</th>
            {identified && <th>Đúng?</th>}
          </tr>
        </thead>
        <tbody>
          {methodOrder.map((m) => {
            const final = trace.methods?.[m]?.final;
            const prediction = final?.prediction ?? null;
            const r = rho.rows?.[m];
            return (
              <tr
                key={m}
                className={m === method ? "active" : ""}
                onClick={() => setMethod(m)}
              >
                <th title={methodLabels[m]}>{methodShortLabels[m]}</th>
                <td title={prediction ?? ""}>
                  {prediction
                    ? nameOf(prediction, labels)
                    : final?.top_ties && final.top_ties > 1
                      ? `Hòa ${final.top_ties}`
                      : "Không"}
                </td>
                <td>
                  {kindOf(m) === "random"
                    ? `1/${(final?.population ?? 0).toLocaleString("vi-VN")}`
                    : fmt(final?.score_margin)}
                </td>
                <td>{r ? percent(r.rho) : rho.error ? "—" : "…"}</td>
                {identified && (
                  <td className={prediction === identified ? "yes" : "no"}>
                    {prediction ? (prediction === identified ? "Đúng" : "Sai") : "—"}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
      {rho.error && <p className="hidden-note">{rho.error}</p>}
      <div className="reveal">
        <button onClick={onReveal} disabled={reveal.loading || !!identified}>
          <Eye size={14} /> Hiện đáp án
        </button>
        <small>Chỉ hoạt động trên máy trình diễn.</small>
        {reveal.error && <p className="hidden-note">{reveal.error}</p>}
        {identified && (
          <div className="truth">
            <strong>
              Mã đích là {reveal.data?.name ?? shortId(identified)}
            </strong>
            <code>{identified}</code>
            {!truthShown && (
              <p>
                Ứng viên đúng nằm ngoài vùng đang hiển thị: không nằm trong các
                ứng viên có anchor chung được hiển thị, cũng không thuộc top-30
                PPR. Điểm cao và margin lớn không phải xác suất đúng; thuật
                toán có thể rất chắc chắn mà vẫn sai.
              </p>
            )}
          </div>
        )}
      </div>
      <p className="caveat">
        Ca chọn có chủ đích để minh họa. ρ là tỷ lệ khớp đúng strict top-1 trên
        toàn corpus.
      </p>
    </div>
  );
}
