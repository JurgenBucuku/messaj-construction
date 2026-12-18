"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useTranslations } from "next-intl";
import { Children, useId, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

/**
 * A long list that starts short: the first `limit` items, then "Show more (n)" / "Show less".
 * Keeps side panels from pushing the page down; the rest stays one click away.
 */
export function ShowMore({
  children,
  limit = 8,
  className,
}: {
  children: ReactNode;
  limit?: number;
  className?: string;
}) {
  const t = useTranslations("common");
  const [open, setOpen] = useState(false);
  const id = useId();
  const items = Children.toArray(children);
  const hidden = items.length - limit;
  if (hidden <= 0) return <ul className={className}>{items}</ul>;
  return (
    <>
      <ul id={id} className={className}>
        {open ? items : items.slice(0, limit)}
      </ul>
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="justify-self-start"
      >
        {open ? <ChevronUp aria-hidden /> : <ChevronDown aria-hidden />}
        {open ? t("showLess") : t("showMore", { count: hidden })}
      </Button>
    </>
  );
}
