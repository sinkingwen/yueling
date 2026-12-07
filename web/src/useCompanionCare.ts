import { useEffect, useRef, useState } from "react";

const TIME_KEY = "yueling:companion:greeting-time";
const DAY_KEY = "yueling:companion:greeting-day";
const validTime = (value: string | null) => value && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value) ? value : "";

function savedTime() {
  try { return validTime(localStorage.getItem(TIME_KEY)); }
  catch { return ""; }
}

export function useCompanionCare() {
  const [time, setTime] = useState(savedTime);
  const [due, setDue] = useState(false);
  const delivered = useRef("");

  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key === TIME_KEY || event.key === null) {
        setTime(savedTime());
        setDue(false);
      }
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);

  useEffect(() => {
    if (!time) return;
    let active = true;
    const check = () => {
      if (document.visibilityState === "hidden") return;
      const now = new Date();
      const day = `${now.getFullYear()}-${now.getMonth() + 1}-${now.getDate()}`;
      const minutes = now.getHours() * 60 + now.getMinutes();
      const [hour, minute] = time.split(":").map(Number);
      if (delivered.current && delivered.current !== day) setDue(false);
      if (minutes < hour * 60 + minute || delivered.current === day) return;
      const deliver = () => {
        if (!active || document.visibilityState === "hidden" || delivered.current === day) return;
        try {
          if (savedTime() !== time) return;
          if (localStorage.getItem(DAY_KEY) === day) return;
          localStorage.setItem(DAY_KEY, day);
        } catch { return; }
        delivered.current = day;
        setDue(true);
      };
      if (navigator.locks) void navigator.locks.request(DAY_KEY, deliver).catch(deliver);
      else deliver();
    };
    check();
    const timer = window.setInterval(check, 5000);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [time]);

  const save = (value: string) => {
    if (value && !validTime(value)) return false;
    try {
      if (value) localStorage.setItem(TIME_KEY, value);
      else localStorage.removeItem(TIME_KEY);
    } catch { return false; }
    if (time !== value) setDue(false);
    setTime(value);
    return true;
  };

  return { time, save, due, dismiss: () => setDue(false) };
}
