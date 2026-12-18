"use client";

import { useEffect, useRef, type ComponentProps } from "react";

/** A <details> disclosure in the persistent layout: closes when one of its links is followed
 * or on a click outside it, so a menu does not stay open over the page it just opened. */
export function ClosingDetails(props: ComponentProps<"details">) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const onDown = (e: PointerEvent) => {
      const el = ref.current;
      if (el?.open && !el.contains(e.target as Node)) el.open = false;
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, []);

  return (
    <details
      ref={ref}
      {...props}
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a") && ref.current) ref.current.open = false;
        props.onClick?.(e);
      }}
    />
  );
}
