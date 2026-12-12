import { Modal } from "@mantine/core";
import { nodeName, type Final, type Trace } from "./model";
import { kindOf, methodGroups, methodLabels, shortId, type DemoMethod } from "./player";

export type CaseComparison = {
  case_id: string;
  methods: Record<DemoMethod, { scores: Record<string, number | null>; final: Final }>;
};

const formatScore = (score: number) => score.toLocaleString("vi-VN", { maximumSignificantDigits: 6 });

export function ComparisonTable({ candidates, labels, result, answer }: {
  candidates: string[];
  labels?: ReadonlyMap<string, string>;
  result: CaseComparison;
  answer?: string;
}) {
  return (
    <div className="comparison-scroll" role="region" aria-label="Điểm theo ứng viên" tabIndex={0}>
      <table className="comparison-table" aria-label="Kết quả ứng viên theo từng thuật toán">
        <thead>
          <tr>
            <th scope="col">Thuật toán</th>
            {candidates.map((id) => (
              <th scope="col" key={id} title={id} className={answer === id ? "score-cell answer-column" : "score-cell"}>
                {labels?.get(id) ?? id}
              </th>
            ))}
            <th scope="col">Ứng viên được chọn</th>
            {answer && <th scope="col">Đối chiếu</th>}
          </tr>
        </thead>
        {methodGroups.map((group) => <tbody key={group.label}>
          <tr className="comparison-group"><th scope="rowgroup" colSpan={candidates.length + (answer ? 3 : 2)}>{group.label}</th></tr>
          {group.methods.map((method) => {
            const { scores, final } = result.methods[method];
            const chosen = final.prediction;
            const random = kindOf(method) === "random";
            return (
              <tr key={method} data-method={method}>
                <th scope="row">{methodLabels[method]}</th>
                {candidates.map((id) => (
                  <td key={id} title={scores[id] === null ? "Mẫu ngẫu nhiên" : String(scores[id])}
                    className={chosen === id && !random ? "score-cell selected-score" : "score-cell"}>
                    {scores[id] === null ? "—" : formatScore(scores[id])}
                  </td>
                ))}
                <td className="comparison-choice">
                  {chosen ? <strong title={chosen}>{labels?.get(chosen) ?? shortId(chosen)}</strong>
                    : random ? "Tập chọn rỗng"
                      : final.scored_candidates
                        ? `Hòa hạng đầu (${final.top_ties} ứng viên)`
                        : "Không có điểm dương"}
                  {random && <small>Tập chọn {(final.population ?? 0).toLocaleString("vi-VN")}</small>}
                  {chosen && !random && !candidates.includes(chosen) && <small>Ngoài các cột điểm</small>}
                </td>
                {answer && <td className="comparison-verdict">
                  {chosen ? <strong className={chosen === answer ? "verdict-correct" : "verdict-wrong"}>
                    {chosen === answer ? "Đúng" : "Sai"}
                  </strong> : "—"}
                </td>}
              </tr>
            );
          })}
        </tbody>)}
      </table>
    </div>
  );
}

export function ComparisonDialog({
  opened, onClose, closeOnEscape, trace, result, error, retry,
  answer, answerError, revealing, onReveal, onHideAnswer,
}: {
  opened: boolean;
  onClose: () => void;
  closeOnEscape: boolean;
  trace: Trace;
  result?: CaseComparison;
  error?: string;
  retry: () => void;
  answer?: string;
  answerError?: string;
  revealing: boolean;
  onReveal: () => void;
  onHideAnswer: () => void;
}) {
  const labels = new Map(trace.subgraph.nodes.map((node) => [node.id, nodeName(node)]));
  const candidates = trace.display.candidates;
  return (
    <Modal
      opened={opened}
      onClose={onClose}
      closeOnEscape={closeOnEscape}
      title="So sánh 9 phương pháp"
      closeButtonProps={{ "aria-label": "Đóng bảng so sánh" }}
      size={1060}
      centered
    >
      <p className="comparison-summary">
        Corpus {trace.corpus} · Mã đích <code title={trace.target}>{labels.get(trace.target)}</code>
      </p>
      {error ? (
        <div className="comparison-error">
          <p role="alert">{error}</p>
          <button className="primary" onClick={retry}>Thử lại</button>
        </div>
      ) : result ? (
        <>
          <p className="comparison-summary">
            So sánh điểm của các ứng viên trong cùng một hàng. Lựa chọn được lấy từ kết quả trên toàn corpus.
            Hai baseline ngẫu nhiên hiện mẫu bốc và kích thước tập chọn.
          </p>
          <div className="comparison-answer">
            {answer ? <div role="status">
              <b>Ứng viên đúng</b> <code>{answer}</code>
              {!candidates.includes(answer) && <p>Ứng viên đúng nằm ngoài các cột điểm đang hiển thị.</p>}
            </div> : <button className="graph-tool" onClick={onReveal} disabled={revealing}>
              {revealing ? "Đang đối chiếu…" : "Hiện đáp án cục bộ"}
            </button>}
            {answer && <button className="graph-tool" onClick={onHideAnswer}>Ẩn đáp án</button>}
            {answerError && <p className="run-error" role="alert">{answerError}</p>}
          </div>
          <ComparisonTable candidates={candidates} labels={labels} result={result} answer={answer} />
        </>
      ) : (
        <p className="comparison-summary" role="status">Đang tổng hợp kết quả của chín phương pháp…</p>
      )}
    </Modal>
  );
}
