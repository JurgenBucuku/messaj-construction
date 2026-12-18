"use client";

import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

type Item = { href: string; label: string };

/** Top-right links of the all-buildings page: each opens its page in a dark glass modal. */
export function NavModals({ items }: { items: Item[] }) {
  const t = useTranslations("common");
  const refs = React.useRef<Record<string, HTMLDialogElement | null>>({});
  const [open, setOpen] = React.useState<string | null>(null);

  return (
    <>
      {items.map((i) => (
        <React.Fragment key={i.href}>
          <button
            type="button"
            className="xa-navbtn"
            onClick={() => {
              setOpen(i.href);
              refs.current[i.href]?.showModal();
            }}
          >
            {i.label}
          </button>
          <dialog
            ref={(el) => {
              refs.current[i.href] = el;
            }}
            aria-label={i.label}
            className="xa-modal"
            onClose={() => setOpen(null)}
            onClick={(e) => e.target === refs.current[i.href] && refs.current[i.href]?.close()}
          >
            <button
              type="button"
              className="xa-modal-x"
              aria-label={t("close")}
              onClick={() => refs.current[i.href]?.close()}
            >
              <X className="size-4" aria-hidden />
            </button>
            {open === i.href && <iframe src={i.href} title={i.label} className="xa-modal-frame" />}
          </dialog>
        </React.Fragment>
      ))}
    </>
  );
}
