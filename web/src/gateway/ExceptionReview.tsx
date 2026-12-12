import { useState } from "react";
import { ApiError, decideException, type RunSummary, type StageBrief } from "./api";
import { KIND_LABEL, shortTime, stageText } from "./adminFormat";

const STATE_TEXT = {
  pending: { chip: "gw-chip warn", text: "Chờ duyệt" },
  approved: { chip: "gw-chip ok", text: "Đã duyệt" },
  rejected: { chip: "gw-chip bad", text: "Đã từ chối" },
} as const;

type ReviewRun = Pick<RunSummary, "run_id" | "kind" | "account" | "exception"> & { fix: Pick<StageBrief, "result" | "metrics"> | null };

/** Một yêu cầu ngoại lệ: lý do của nhân viên, kết quả sau Fix, và nút duyệt / từ chối kèm ghi chú (chỉ khi đang chờ). */
export default function ExceptionReview({ run, showRun = false, onDecided }: {
  run: ReviewRun; showRun?: boolean; onDecided: (run: RunSummary) => void;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const exception = run.exception;
  if (!exception) return null;
  const decide = async (decision: "approve" | "reject") => {
    setBusy(true);
    setError("");
    try {
      onDecided(await decideException(run.run_id, decision, note.trim()));
      setNote("");
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Có lỗi không mong muốn.");
    } finally {
      setBusy(false);
    }
  };
  const noteId = `gw-note-${run.run_id}`;
  return (
    <div className="gw-stack" role="group" aria-label={`Ngoại lệ của ${run.account.name}`}
      style={{ border: "1px solid #E2E8F0", borderRadius: 12, padding: "14px 16px", gap: 8, fontSize: 14 }}>
      <div className="gw-row" style={{ gap: 10, alignItems: "baseline" }}>
        <span className={STATE_TEXT[exception.status].chip}>{STATE_TEXT[exception.status].text}</span>
        <span><b style={{ fontWeight: 600 }}>{run.account.name}</b> · {KIND_LABEL[run.kind]} · gửi {shortTime(exception.requested_at)}</span>
        <span className="gw-spacer" />
        {showRun && <a href={`/admin/run?id=${run.run_id}`}>Xem lần kiểm định</a>}
      </div>
      <span><span className="gw-muted">Sau Fix:</span> {run.fix ? `${run.fix.result} · ${stageText(run.fix)}` : "chưa Fix"}{run.fix?.metrics.wilson_95 ? ` · cận trên ${(run.fix.metrics.wilson_95[1] * 100).toFixed(1).replace(".", ",")}%` : ""}</span>
      <span><span className="gw-muted">Lý do:</span> {exception.reason}</span>
      {exception.status !== "pending" && (
        <span><span className="gw-muted">{exception.status === "approved" ? "Duyệt" : "Từ chối"} bởi {exception.decided_by} lúc {shortTime(exception.decided_at)}:</span> {exception.note || "Không ghi chú."}</span>
      )}
      {exception.status === "pending" && (
        <div className="gw-field">
          <label htmlFor={noteId}>Ghi chú gửi nhân viên (ghi vào nhật ký)</label>
          <textarea id={noteId} className="gw-input" rows={2} maxLength={1000} style={{ height: "auto", padding: "8px 12px" }}
            value={note} onChange={(event) => setNote(event.target.value)} />
          <div className="gw-row" style={{ gap: 8 }}>
            <button type="button" className="gw-btn gw-btn-sm" disabled={busy} onClick={() => decide("approve")}>Duyệt ngoại lệ</button>
            <button type="button" className="gw-btn-sec gw-btn-sm" disabled={busy} onClick={() => decide("reject")}>Từ chối</button>
            <span className="gw-small">Duyệt thì nhân viên xuất được bản đã sửa, file ghi rõ là xuất theo ngoại lệ.</span>
          </div>
        </div>
      )}
      {error && <p className="gw-error" role="alert">{error}</p>}
    </div>
  );
}
