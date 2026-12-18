"use client";

import { useEffect } from "react";
import { useRouter } from "@/i18n/navigation";

const ACTIVITY_INTERVAL_MS = 10_000;
const RETRY_MS = 5_000;
const EVENTS = ["pointerdown", "keydown", "input", "wheel"] as const;

/** Report user interaction and verify the server deadline before clearing the current view. */
export function SessionActivity({
  remainingMs,
  publicPage = false,
}: {
  remainingMs: number;
  publicPage?: boolean;
}) {
  const router = useRouter();
  useEffect(() => {
    const controller = new AbortController();
    let checkTimer: number;
    let activityTimer: number | undefined;
    let lastReport = -Infinity;
    let inFlight = false;

    function checkAfter(ms: number) {
      window.clearTimeout(checkTimer);
      checkTimer = window.setTimeout(() => void sync(false), ms);
    }

    async function sync(activity: boolean) {
      if (controller.signal.aborted) return;
      if (inFlight) {
        if (activity) reportAfter(250);
        else checkAfter(250);
        return;
      }
      inFlight = true;
      if (activity) lastReport = performance.now();
      try {
        const res = await fetch("/api/session", {
          method: activity ? "POST" : "GET",
          headers: activity ? { "Content-Type": "application/json" } : undefined,
          cache: "no-store",
          signal: controller.signal,
        });
        if (res.status === 401 && !controller.signal.aborted) {
          controller.abort();
          if (publicPage) router.refresh();
          else {
            const next = window.location.pathname + window.location.search;
            router.replace(`/login?${new URLSearchParams({ expired: "1", next })}`);
          }
          return;
        }
        if (!res.ok) throw new Error("Session status unavailable");
        const status: { remainingMs: number } = await res.json();
        if (!controller.signal.aborted) checkAfter(Math.max(250, status.remainingMs));
      } catch {
        if (!controller.signal.aborted) checkAfter(RETRY_MS);
      } finally {
        inFlight = false;
      }
    }

    function reportAfter(ms: number) {
      activityTimer = window.setTimeout(() => {
        activityTimer = undefined;
        void sync(true);
      }, ms);
    }

    function track(event: Event) {
      if (event.isTrusted && activityTimer === undefined && !controller.signal.aborted) {
        reportAfter(Math.max(0, ACTIVITY_INTERVAL_MS - (performance.now() - lastReport)));
      }
    }

    function checkVisible() {
      if (document.visibilityState === "visible") void sync(false);
    }

    checkAfter(Math.max(0, remainingMs));
    for (const event of EVENTS) window.addEventListener(event, track, { capture: true, passive: true });
    document.addEventListener("visibilitychange", checkVisible);
    window.addEventListener("pageshow", checkVisible);
    return () => {
      controller.abort();
      window.clearTimeout(checkTimer);
      window.clearTimeout(activityTimer);
      for (const event of EVENTS) window.removeEventListener(event, track, true);
      document.removeEventListener("visibilitychange", checkVisible);
      window.removeEventListener("pageshow", checkVisible);
    };
  }, [remainingMs, publicPage, router]);

  return null;
}
