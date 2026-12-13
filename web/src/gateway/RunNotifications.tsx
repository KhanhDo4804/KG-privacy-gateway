import { useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { KIND_LABEL, REQUEST_CHIP } from "./adminFormat";
import type { MyRun, PolicyRequestView } from "./api";
import { EXCEPTION_CHIP, runHref, when } from "./RunHistory";

export default function RunNotifications({ account, runs, requests = [] }: { account: string; runs: MyRun[]; requests?: PolicyRequestView[] }) {
  const storageKey = `gateway.notifications.read.${account}`;
  const [read, setRead] = useState<string[]>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
      return Array.isArray(saved) ? saved.filter((id): id is string => typeof id === "string") : [];
    } catch {
      return [];
    }
  });
  const [open, setOpen] = useState(false);
  const [showPreview, setShowPreview] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const notices = [
    ...runs.flatMap(({ run_id, kind, created_at, exception }) => {
      if (!exception) return [];
      const date = exception.decided_at ?? exception.requested_at;
      return [{ run_id, kind, created_at, date, title: "Yêu cầu ngoại lệ", chip: EXCEPTION_CHIP[exception.status], note: exception.note,
        id: `${run_id}:${exception.status}:${date}` }];
    }),
    // Yêu cầu kiểm định chỉ báo khi Bảo vệ dữ liệu đã quyết.
    ...requests.flatMap(({ run_id, kind, created_at, status, decided_at, reason }) => (decided_at
      ? [{ run_id, kind, created_at, date: decided_at, title: "Yêu cầu kiểm định", chip: REQUEST_CHIP[status], note: reason,
        id: `${run_id}:${status}:${decided_at}` }] : [])),
  ].sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
  const unread = notices.filter(({ id }) => !read.includes(id));
  const newest = unread[0];
  const newestId = newest?.id;

  useEffect(() => {
    if (!newestId) return;
    setShowPreview(true);
    const timer = window.setTimeout(() => setShowPreview(false), 5000);
    return () => window.clearTimeout(timer);
  }, [newestId, unread.length]);

  useEffect(() => {
    if (!open) return;
    const dismissOutside = (event: PointerEvent) => {
      if (!wrapper.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismissOutside);
    return () => document.removeEventListener("pointerdown", dismissOutside);
  }, [open]);

  const toggle = () => {
    if (!open && unread.length) {
      const next = [...unread.map(({ id }) => id), ...read].slice(0, 300);
      setRead(next);
      try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* giữ trạng thái trong phiên hiện tại */ }
    }
    setOpen(!open);
  };

  return (
    <div className="gw-notifications" ref={wrapper} onKeyDown={(event) => {
      if (event.key === "Escape" && open) {
        setOpen(false);
        button.current?.focus();
      }
    }}>
      <button ref={button} type="button" className="gw-btn-sec gw-btn-sm gw-notification-button"
        aria-label={unread.length ? `Thông báo (${unread.length} mới)` : "Thông báo"}
        aria-expanded={open} aria-controls="gw-notification-panel" onClick={toggle}>
        <Bell size={19} aria-hidden="true" />
        {unread.length > 0 && <span className="gw-notification-count" aria-hidden="true">{unread.length}</span>}
      </button>
      <span className="gw-sr-only" role="status">{unread.length > 0 ? `Bạn có ${unread.length} thông báo mới.` : ""}</span>
      {!open && showPreview && newest && (
        <div className="gw-notification-preview" aria-hidden="true">
          <strong>Thông báo mới</strong>
          <span>{newest.title} · {newest.chip.text}</span>
        </div>
      )}
      {open && <section id="gw-notification-panel" className="gw-notification-panel" aria-labelledby="gw-notification-title">
        <h2 id="gw-notification-title" className="gw-h2">Thông báo</h2>
        {notices.length === 0 ? <p className="gw-small">Bạn chưa có thông báo nào.</p> : (
          <ul>
            {notices.map(({ run_id, kind, created_at, title, chip, note, date, id }) => (
              <li key={id}>
                <a href={runHref(run_id)} className="gw-notification-link">
                  <strong>{title} · {KIND_LABEL[kind]}</strong>
                  <span className={chip.cls}>{chip.text}</span>
                  <span className="gw-small">{when(date)} · Gửi lúc {when(created_at)}</span>
                  {note && <span>{note}</span>}
                </a>
              </li>
            ))}
          </ul>
        )}
      </section>}
    </div>
  );
}
