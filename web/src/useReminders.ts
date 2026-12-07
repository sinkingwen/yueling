import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Reminder } from "./types";

const SYNC_MS = 15000;
const CATCH_UP_MS = 5 * 60 * 1000;

function notificationPermission() {
  return typeof Notification === "undefined" || !navigator.serviceWorker
    ? "unsupported" : Notification.permission;
}

export function useReminders() {
  const [snapshot, setSnapshot] = useState({ reminders: [] as Reminder[], checkedAt: 0 });
  const [alerts, setAlerts] = useState<Reminder[]>([]);
  const [permission, setPermission] = useState(notificationPermission);
  const [syncError, setSyncError] = useState(false);
  const revision = useRef(0);
  const request = useRef(0);
  const applied = useRef(0);
  const shown = useRef(new Set<string>());

  const refresh = useCallback(async () => {
    const currentRevision = revision.current;
    const sequence = ++request.current;
    try {
      const reminders = await api.reminders();
      if (currentRevision !== revision.current || sequence < applied.current) return;
      applied.current = sequence;
      setSnapshot({ reminders, checkedAt: Date.now() });
      setSyncError(false);
    } catch {
      if (currentRevision === revision.current && sequence >= applied.current) setSyncError(true);
    }
  }, []);

  const changed = useCallback((cancelled: string[] = []) => {
    ++revision.current;
    if (cancelled.length) {
      setSnapshot((current) => ({ ...current, checkedAt: 0, reminders: current.reminders.map((reminder) =>
        cancelled.includes(reminder.id) ? { ...reminder, status: "cancelled" } : reminder) }));
      setAlerts((items) => items.filter((item) => !cancelled.includes(item.id)));
    }
    return refresh();
  }, [refresh]);

  useEffect(() => {
    const sync = () => {
      setPermission(notificationPermission());
      void refresh();
    };
    sync();
    const interval = window.setInterval(sync, SYNC_MS);
    window.addEventListener("focus", sync);
    window.addEventListener("online", sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("focus", sync);
      window.removeEventListener("online", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [refresh]);

  useEffect(() => {
    if (!snapshot.checkedAt) return;
    const freshRevision = revision.current;
    const active = snapshot.reminders.filter((reminder) => reminder.status === "active");
    for (const reminder of active) {
      const lateBy = snapshot.checkedAt - Date.parse(reminder.due_at);
      if (!(lateBy >= 0 && lateBy <= CATCH_UP_MS) || shown.current.has(reminder.id)) continue;
      const key = `yueling:reminder:shown:${reminder.id}`;
      const deliver = () => {
        if (freshRevision !== revision.current || shown.current.has(reminder.id)) return;
        shown.current.add(reminder.id);
        try {
          if (localStorage.getItem(key)) return;
          localStorage.setItem(key, "1");
        } catch {}
        setAlerts((items) => [...items, reminder]);
        if (notificationPermission() === "granted") {
          void navigator.serviceWorker.getRegistration().then((registration) =>
            registration?.showNotification("悦龄提醒", { body: reminder.title, tag: key }),
          ).catch(() => undefined);
        }
      };
      if (navigator.locks) void navigator.locks.request(key, deliver).catch(deliver);
      else deliver();
    }
    const next = Math.min(...active.map((reminder) => Date.parse(reminder.due_at))
      .filter((due) => due > snapshot.checkedAt));
    if (!Number.isFinite(next) || next - Date.now() > SYNC_MS) return;
    const timeout = window.setTimeout(refresh, Math.max(0, next - Date.now()));
    return () => window.clearTimeout(timeout);
  }, [refresh, snapshot]);

  const enable = async () => {
    if (notificationPermission() === "default") {
      try { await Notification.requestPermission(); } catch {}
    }
    setPermission(notificationPermission());
  };

  const dismiss = (id: string) => setAlerts((items) => items.filter((item) => item.id !== id));
  return { ...snapshot, syncError, alerts, permission, changed, enable, dismiss };
}
