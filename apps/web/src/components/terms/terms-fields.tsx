"use client";

import { ShieldAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Field, FieldRow, Input } from "@/components/ui/form";
import { agreementCents, discount, fromCents, type Line } from "@/lib/terms";
import { formatArea, formatEuro } from "@/lib/utils";
import { ScheduleEditor } from "./schedule-editor";

/** Display-only hint; the API applies the configured threshold (DISCOUNT_APPROVAL_THRESHOLD_PCT). */
export const DISCOUNT_APPROVAL_PCT = 5;

/**
 * Negotiated price per m² (FR-014) + agreed schedule (FR-015). The total is
 * contract area x negotiated price, never typed by hand; expected_total lets the API
 * detect a tampered or stale total.
 */
export function TermsFields({
  area,
  listPrice,
  initialPpm2,
  initialSchedule,
  firstDue,
  onValidChange,
}: {
  area: string;
  listPrice: string | null;
  initialPpm2?: string | null;
  initialSchedule?: Line[];
  firstDue: string;
  onValidChange?: (valid: boolean) => void;
}) {
  const t = useTranslations("terms");
  const locale = useLocale();
  const listPpm2 = listPrice && Number(area) > 0 ? (Number(listPrice) / Number(area)).toFixed(2) : "";
  const [ppm2, setPpm2] = useState(initialPpm2 ?? listPpm2);
  const total = agreementCents(area, ppm2);
  const d = discount(listPrice, total);

  return (
    <div className="grid gap-4">
      <FieldRow className="sm:grid-cols-3">
        <Field label={t("contractArea")}>
          <Input value={formatArea(area, locale)} readOnly disabled />
        </Field>
        <Field label={t("listPpm2")}>
          <Input value={listPpm2 ? formatEuro(listPpm2, locale) : "—"} readOnly disabled />
        </Field>
        <Field label={t("negotiatedPpm2")} required>
          <Input
            name="negotiated_price_per_m2"
            type="number"
            min={0.01}
            step="0.01"
            required
            value={ppm2}
            onChange={(e) => setPpm2(e.target.value)}
          />
        </Field>
      </FieldRow>
      <input type="hidden" name="expected_total" value={fromCents(total)} />
      <div className="grid gap-2 rounded-md bg-muted/60 p-3 text-sm sm:grid-cols-3">
        <p>
          <span className="block text-[11px] text-muted-foreground">{t("agreementTotal")}</span>
          <b className="tabular text-base">{formatEuro(total / 100, locale)}</b>
          <span className="block text-[10px] text-muted-foreground">{t("formula")}</span>
        </p>
        <p>
          <span className="block text-[11px] text-muted-foreground">{t("listPrice")}</span>
          <b className="tabular">{formatEuro(listPrice, locale)}</b>
        </p>
        <p>
          <span className="block text-[11px] text-muted-foreground">{t("discount")}</span>
          <b className={d.amount > 0 ? "tabular text-warning" : "tabular"}>
            {formatEuro(d.amount, locale)} ({d.pct.toFixed(2)}%)
          </b>
        </p>
      </div>
      {d.pct > DISCOUNT_APPROVAL_PCT && (
        <p className="flex items-center gap-2 rounded-md bg-warning-soft px-3 py-2 text-xs font-semibold text-warning">
          <ShieldAlert className="size-4" aria-hidden /> {t("needsApproval", { pct: DISCOUNT_APPROVAL_PCT })}
        </p>
      )}
      <div>
        <p className="mb-2 text-xs font-bold">{t("schedule")}</p>
        <ScheduleEditor
          totalCents={total}
          firstDue={firstDue}
          initial={initialSchedule}
          onValidChange={onValidChange}
        />
      </div>
    </div>
  );
}
