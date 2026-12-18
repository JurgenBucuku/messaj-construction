"use client";

import { useLayoutEffect } from "react";

/** Inside a modal iframe the public page drops its site chrome (theme: see ThemeSync). */
export function EmbedGuard() {
  useLayoutEffect(() => {
    if (window.self !== window.top) document.documentElement.dataset.embed = "1";
  }, []);
  return null;
}
