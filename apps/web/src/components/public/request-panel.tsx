"use client";

import { CalendarDays, KeyRound, MessageSquareText } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ActionForm } from "@/components/ui/action-form";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { portalRequest, publicInquiry } from "@/lib/actions";
import { cn } from "@/lib/utils";

type Mode = "reserve" | "visit" | "info";

/**
 * Apartment actions. Visitors explore and send information / visit requests without an
 * account; a reservation request requires the unified login and returns to this apartment.
 * Nothing here reserves inventory: staff approve requests in the ERP.
 */
export function RequestPanel({
  unitId,
  projectCode,
  available,
  viewer,
  initial,
}: {
  unitId: string;
  projectCode: string;
  available: boolean;
  viewer: "anonymous" | "customer" | "staff";
  initial?: Mode;
}) {
  const t = useTranslations("public.request");
  const [mode, setMode] = useState<Mode>(initial ?? (available ? "reserve" : "visit"));
  const today = new Date().toISOString().slice(0, 10);
  const next = `/apartments/${unitId}?intent=reserve`;
  const field = "h-10 rounded-md border border-input bg-background px-3 text-sm";
  const tabs: [Mode, React.ReactNode][] = [
    [
      "reserve",
      <>
        <KeyRound className="size-4" aria-hidden /> {t("reserve")}
      </>,
    ],
    [
      "visit",
      <>
        <CalendarDays className="size-4" aria-hidden /> {t("visit")}
      </>,
    ],
    [
      "info",
      <>
        <MessageSquareText className="size-4" aria-hidden /> {t("info")}
      </>,
    ],
  ];

  const contactFields = viewer !== "customer" && (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1.5 text-xs font-semibold">
          {t("name")}
          <input name="name" required minLength={2} maxLength={200} autoComplete="name" className={field} />
        </label>
        <label className="grid gap-1.5 text-xs font-semibold">
          {t("email")}
          <input name="email" type="email" required autoComplete="email" className={field} />
        </label>
      </div>
      <label className="grid gap-1.5 text-xs font-semibold">
        {t("phone")}
        <input name="phone" type="tel" maxLength={32} autoComplete="tel" className={field} />
      </label>
      <input type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden className="hidden" />
      <label className="flex items-start gap-2 text-xs text-muted-foreground">
        <input type="checkbox" name="consent" required className="mt-0.5 size-4 accent-[var(--primary)]" />
        {t("consent")}
      </label>
    </>
  );

  return (
    <section
      aria-labelledby="req-title"
      className="grid gap-4 rounded-2xl border border-border bg-card p-5 shadow-card"
    >
      <h3 id="req-title" className="font-display text-xl font-medium">
        {t("title")}
      </h3>
      <div
        role="tablist"
        aria-label={t("title")}
        className="inline-flex flex-wrap gap-1 rounded-full bg-muted p-1"
      >
        {tabs.map(([m, label]) => (
          <button
            key={m}
            type="button"
            role="tab"
            aria-selected={mode === m}
            disabled={m === "reserve" && !available}
            onClick={() => setMode(m)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold disabled:opacity-40",
              mode === m ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {viewer === "staff" ? (
        <p className="text-sm text-muted-foreground">{t("staffHint")}</p>
      ) : mode === "reserve" ? (
        viewer === "anonymous" ? (
          <div className="grid gap-3">
            <p className="text-sm text-muted-foreground">{t("loginToReserve")}</p>
            <div className="flex flex-wrap gap-2">
              <Link href={`/login?next=${encodeURIComponent(next)}`} className={buttonVariants()}>
                {t("loginContinue")}
              </Link>
              <Link
                href={`/login?mode=register&next=${encodeURIComponent(next)}`}
                className={buttonVariants({ variant: "outline" })}
              >
                {t("register")}
              </Link>
            </div>
          </div>
        ) : (
          <ActionForm
            action={portalRequest}
            submitLabel={t("sendReservation")}
            successMessage={t("reservationSent")}
          >
            <input type="hidden" name="kind" value="RESERVATION" />
            <input type="hidden" name="unit_id" value={unitId} />
            <label className="grid gap-1.5 text-xs font-semibold">
              {t("message")}
              <textarea
                name="message"
                rows={3}
                maxLength={4000}
                className="rounded-md border border-input bg-background p-3 text-sm"
              />
            </label>
            <p className="text-[11px] text-muted-foreground">{t("reserveNote")}</p>
          </ActionForm>
        )
      ) : (
        <ActionForm
          action={viewer === "customer" ? portalRequest : publicInquiry}
          submitLabel={mode === "visit" ? t("sendVisit") : t("sendInfo")}
        >
          <input type="hidden" name="kind" value={mode === "visit" ? "VISIT" : "INFORMATION"} />
          <input type="hidden" name="unit_id" value={unitId} />
          <input type="hidden" name="project" value={projectCode} />
          {contactFields}
          {mode === "visit" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1.5 text-xs font-semibold">
                {t("date")}
                <input name="preferred_date" type="date" min={today} required className={field} />
              </label>
              <label className="grid gap-1.5 text-xs font-semibold">
                {t("slot")}
                <select name="preferred_slot" className={field} defaultValue="morning">
                  {(["morning", "afternoon", "evening"] as const).map((s) => (
                    <option key={s} value={s}>
                      {t(`slots.${s}`)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          <label className="grid gap-1.5 text-xs font-semibold">
            {t("message")}
            <textarea
              name="message"
              rows={3}
              maxLength={4000}
              className="rounded-md border border-input bg-background p-3 text-sm"
            />
          </label>
          <p className="text-[11px] text-muted-foreground">{t("reviewNote")}</p>
        </ActionForm>
      )}
    </section>
  );
}
