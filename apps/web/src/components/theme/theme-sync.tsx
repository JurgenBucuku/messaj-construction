"use client";

import { useLayoutEffect } from "react";
import { THEME_KEY, THEME_SCRIPT } from "./theme-script";

function wanted(): "dark" | "light" {
  // Pages shown inside the modal iframes of the all-buildings page are always dark.
  if (window.self !== window.top) return "dark";
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "dark" || saved === "light") return saved;
  } catch {}
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/**
 * Keeps the colour theme independent of the language. The head script sets `data-theme` once,
 * but switching language re-renders the root layout and React drops the attribute, which sent
 * a dark screen back to light. This puts the saved choice back whenever that happens.
 */
export function ThemeSync() {
  useLayoutEffect(() => {
    const root = document.documentElement;
    const restore = () => {
      const theme = wanted();
      if (root.dataset.theme !== theme) root.dataset.theme = theme;
    };
    restore();
    const observer = new MutationObserver(restore);
    observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  // Server render only: it sets the theme before first paint. React warns when a script is
  // rendered on the client (e.g. after a language switch), so the client never renders it.
  if (typeof window !== "undefined") return null;
  return <script suppressHydrationWarning dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />;
}
