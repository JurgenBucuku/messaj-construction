"use client";

import { CheckCircle2, Info, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

type Kind = "success" | "error" | "info";
type Item = { id: number; message: string; kind: Kind };

const EVENT = "messaj:toast";

export function toast(message: string, kind: Kind = "info") {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { message, kind } }));
}

/** Toast stack; polite live region (errors are announced assertively). */
export function Toaster() {
  const [items, setItems] = useState<Item[]>([]);
  useEffect(() => {
    let n = 0;
    const onToast = (e: Event) => {
      const { message, kind } = (e as CustomEvent<{ message: string; kind: Kind }>).detail;
      const id = ++n;
      setItems((xs) => [...xs.slice(-2), { id, message, kind }]);
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4200);
    };
    window.addEventListener(EVENT, onToast);
    return () => window.removeEventListener(EVENT, onToast);
  }, []);
  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed inset-x-3 bottom-4 z-50 grid justify-items-end gap-2 sm:inset-x-auto sm:right-5"
    >
      {items.map((it) => {
        const Icon = it.kind === "success" ? CheckCircle2 : it.kind === "error" ? XCircle : Info;
        return (
          <div
            key={it.id}
            role={it.kind === "error" ? "alert" : "status"}
            className={cn(
              "bn-enter pointer-events-auto flex max-w-sm items-start gap-2.5 rounded-lg border border-border bg-elevated px-4 py-3 text-sm font-medium shadow-card",
              it.kind === "success" && "border-l-4 border-l-success",
              it.kind === "error" && "border-l-4 border-l-destructive",
            )}
          >
            <Icon
              aria-hidden
              className={cn(
                "mt-0.5 size-4 shrink-0",
                it.kind === "success"
                  ? "text-success"
                  : it.kind === "error"
                    ? "text-destructive"
                    : "text-info",
              )}
            />
            {it.message}
          </div>
        );
      })}
    </div>
  );
}
