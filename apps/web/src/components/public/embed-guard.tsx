"use client";

import { useLayoutEffect } from "react";

/** Inside a modal iframe the public page drops its own header and footer. */
export function EmbedGuard() {
  useLayoutEffect(() => {
    if (window.self !== window.top) document.documentElement.dataset.embed = "1";
  }, []);
  return null;
}
