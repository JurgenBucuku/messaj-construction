"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";

/** Production hides server error details; show a friendly message plus the support digest. */
export default function SectionError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const t = useTranslations("common");
  return (
    <div
      role="alert"
      className="grid place-items-center gap-3 rounded-lg border border-destructive/30 bg-destructive-soft px-6 py-14 text-center"
    >
      <AlertTriangle className="size-8 text-destructive" aria-hidden />
      <p className="font-display text-xl font-semibold">{t("errorTitle")}</p>
      <p className="max-w-md text-sm text-muted-foreground">{t("errorText")}</p>
      {error.digest && <p className="font-mono text-[11px] text-muted-foreground">ref: {error.digest}</p>}
      <Button variant="outline" onClick={reset}>
        <RotateCcw aria-hidden /> {t("retry")}
      </Button>
    </div>
  );
}
