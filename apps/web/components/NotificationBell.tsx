"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { NotificationList, Role } from "@/lib/types";
import { BellIcon } from "./Icons";
import { formatTime } from "./status";

const POLL_MS = 15000;

/** In-app notifications (no email in this build): report ready, claim received, decision made. */
export function NotificationBell({ role }: { role: Role }) {
  const [data, setData] = useState<NotificationList | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let stop = false;
    const load = () =>
      api<NotificationList>("/notifications").then(
        (d) => !stop && setData(d),
        () => undefined, // the bell is best effort; pages show their own errors
      );
    void load();
    const t = window.setInterval(load, POLL_MS);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [open]);

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next && data && data.unread > 0) {
      api<NotificationList>("/notifications/read", { method: "POST", json: { ids: [] } }).then(
        (d) => setData({ ...d, items: data.items }), // keep the bold "new" rows visible until closed
        () => undefined,
      );
    }
  };

  const href = (caseId: string) => (role === "reviewer" ? `/review/cases/${caseId}` : `/cases/${caseId}`);
  return (
    <div className="relative" ref={box}>
      <button
        onClick={toggle}
        aria-label={`Notifications${data?.unread ? `, ${data.unread} new` : ""}`}
        aria-expanded={open}
        className="relative flex min-h-10 min-w-10 items-center justify-center rounded-lg hover:bg-white/10"
      >
        <BellIcon className="h-6 w-6" />
        {!!data?.unread && (
          <span className="absolute right-0 top-0.5 min-w-5 rounded-full bg-rose-600 px-1 text-center text-[11px] font-bold leading-5 text-white">
            {data.unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-2 w-80 max-w-[85vw] rounded-2xl bg-popover p-2 text-ink shadow-lg ring-1 ring-line">
          {!data?.items.length && <p className="p-3 text-sm text-muted">No notifications yet.</p>}
          <ul className="max-h-96 divide-y divide-line overflow-y-auto">
            {data?.items.map((n) => (
              <li key={n.notification_id}>
                {n.case_id ? (
                  <Link href={href(n.case_id)} onClick={() => setOpen(false)} className="block rounded-lg p-3 hover:bg-sunken">
                    <Row body={n.body} at={n.created_at} unread={!n.read_at} />
                  </Link>
                ) : (
                  <div className="p-3">
                    <Row body={n.body} at={n.created_at} unread={!n.read_at} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Row({ body, at, unread }: { body: string; at: string; unread: boolean }) {
  return (
    <>
      <p className={`text-sm ${unread ? "font-semibold" : ""}`}>{body}</p>
      <p className="mt-0.5 text-xs text-muted">{formatTime(at)}</p>
    </>
  );
}
