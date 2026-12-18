"use client";

import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Accessible modal on the native <dialog>: focus is trapped and restored by the browser,
 * Esc closes it, the page behind is inert. Any <ActionForm> inside closes it on success.
 */
export function Modal({
  trigger,
  title,
  description,
  wide,
  children,
}: {
  trigger: React.ReactNode;
  title: React.ReactNode;
  description?: React.ReactNode;
  wide?: boolean;
  children: React.ReactNode;
}) {
  const t = useTranslations("common");
  const ref = React.useRef<HTMLDialogElement>(null);
  const titleId = React.useId();
  const [open, setOpen] = React.useState(false);

  return (
    <>
      <span className="contents" onClick={() => (setOpen(true), ref.current?.showModal())}>
        {trigger}
      </span>
      <dialog
        ref={ref}
        aria-labelledby={titleId}
        className={cn("bn-dialog", wide && "wide")}
        onClose={() => setOpen(false)}
        onClick={(e) => e.target === ref.current && ref.current?.close()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div>
            <h2 id={titleId} className="text-lg font-bold tracking-tight">
              {title}
            </h2>
            {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
          </div>
          <button
            type="button"
            onClick={() => ref.current?.close()}
            aria-label={t("close")}
            className="grid size-9 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground hover:text-foreground"
          >
            <X className="size-4" aria-hidden />
          </button>
        </div>
        {/* Children mount only while open, so forms start fresh each time. */}
        <div className="max-h-[calc(90vh-80px)] overflow-y-auto px-6 py-5">{open && children}</div>
      </dialog>
    </>
  );
}
