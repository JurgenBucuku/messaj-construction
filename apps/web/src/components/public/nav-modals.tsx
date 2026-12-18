"use client";

import { Modal } from "@/components/ui/modal";

type Item = { href: string; label: string };

/** Top-right links of the all-buildings page: each opens its page in a modal. */
export function NavModals({ items }: { items: Item[] }) {
  return (
    <>
      {items.map((i) => (
        <Modal
          key={i.href}
          wide
          title={i.label}
          trigger={
            <button type="button" className="xa-navbtn">
              {i.label}
            </button>
          }
        >
          <iframe
            src={i.href}
            title={i.label}
            className="h-[70vh] w-full rounded-md border-0 bg-background"
          />
        </Modal>
      ))}
    </>
  );
}
