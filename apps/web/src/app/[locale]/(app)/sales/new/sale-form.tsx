"use client";

import { CalendarDays, Loader2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useActionState, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldRow, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { createSale } from "@/lib/actions";
import type { ActionState } from "@/lib/action-state";
import type { CustomerRow, Unit } from "@/lib/api";
import { ScheduleEditor } from "@/components/terms/schedule-editor";
import { buildSchedule } from "@/lib/schedule";
import { agreementCents, discount as termsDiscount } from "@/lib/terms";
import { formatArea, formatDate, formatEuro } from "@/lib/utils";

export function SaleForm({
  units,
  customers,
  defaultUnit,
  defaultCustomer,
  firstDue,
}: {
  units: Unit[];
  customers: CustomerRow[];
  defaultUnit?: string;
  defaultCustomer?: string;
  firstDue: string;
}) {
  const t = useTranslations();
  const locale = useLocale();
  const [state, action, pending] = useActionState<ActionState, FormData>(createSale, {});
  const [unitId, setUnitId] = useState(defaultUnit ?? "");
  const unit = units.find((u) => u.id === unitId);
  const [price, setPrice] = useState(unit?.list_price ? Number(unit.list_price) : 0);
  const [priceMode, setPriceMode] = useState<"ppm2" | "total">("ppm2");
  const [planMode, setPlanMode] = useState<"auto" | "custom">("auto");
  const [customValid, setCustomValid] = useState(false);
  const areaOf = (u?: Unit) => (u ? (u.contract_area ?? u.gross_area) : "0");
  const listPpm2 = (u?: Unit) =>
    u?.list_price && Number(areaOf(u)) > 0 ? (Number(u.list_price) / Number(areaOf(u))).toFixed(2) : "";
  const [ppm2, setPpm2] = useState(listPpm2(unit));
  const ppm2Total = agreementCents(areaOf(unit), ppm2) / 100;
  const effective = priceMode === "ppm2" ? ppm2Total : price;
  const [downPct, setDownPct] = useState(30);
  const [n, setN] = useState(12);
  const [interval, setInterval] = useState(1);
  const [due, setDue] = useState(firstDue);

  const down = Math.round(effective * downPct) / 100;
  const schedule = useMemo(
    () =>
      buildSchedule({
        total: effective,
        downPayment: down,
        installments: n,
        firstDue: due,
        intervalMonths: interval,
      }),
    [effective, down, n, due, interval],
  );
  const discount = unit?.list_price ? Number(unit.list_price) - effective : 0;
  const discountPct = termsDiscount(unit?.list_price, Math.round(effective * 100)).pct;
  const grouped = Object.entries(
    units.reduce<Record<string, Unit[]>>((acc, u) => {
      (acc[u.project_code ?? "-"] ??= []).push(u);
      return acc;
    }, {}),
  );

  return (
    <form action={action} className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
      <div className="grid content-start gap-5">
        <Card>
          <CardHeader>
            <CardTitle>{t("sales.step1")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            <FieldRow>
              <Field label={t("inventory.unit")} required>
                <Lookup
                  name="unit_id"
                  required
                  value={unitId}
                  placeholder={t("sales.chooseUnit")}
                  onChange={(v) => {
                    setUnitId(v);
                    const u = units.find((x) => x.id === v);
                    if (u?.list_price) setPrice(Number(u.list_price));
                    setPpm2(listPpm2(u));
                  }}
                  options={grouped.flatMap(([code, list]) =>
                    list.map((u) => ({
                      value: u.id,
                      label: `${code} · ${u.code}`,
                      description:
                        `${u.typology ?? t(`unitType.${u.unit_type}`)} · ` +
                        formatArea(u.contract_area ?? u.gross_area, locale) +
                        (u.status === "RESERVED" ? ` · ${t("status.RESERVED")}` : ""),
                    })),
                  )}
                />
              </Field>
              <Field
                label={t("common.customer")}
                required
                hint={unit?.status === "RESERVED" ? t("sales.reservedHint") : undefined}
              >
                <Lookup
                  name="customer_id"
                  required
                  defaultValue={defaultCustomer ?? ""}
                  placeholder={t("common.chooseCustomer")}
                  options={customers.map((c) => ({
                    value: c.id,
                    label: c.display_name,
                    description: c.phone ?? undefined,
                    keywords: [c.email ?? ""],
                  }))}
                />
              </Field>
            </FieldRow>
            <div
              role="radiogroup"
              aria-label={t("terms.priceMode")}
              className="inline-flex gap-1 rounded-lg bg-muted p-1"
            >
              {(["ppm2", "total"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={priceMode === m}
                  onClick={() => setPriceMode(m)}
                  className={
                    priceMode === m
                      ? "rounded-md bg-card px-3 py-1.5 text-xs font-bold shadow-sm"
                      : "rounded-md px-3 py-1.5 text-xs font-bold text-muted-foreground"
                  }
                >
                  {t(m === "ppm2" ? "terms.byPpm2" : "terms.byTotal")}
                </button>
              ))}
            </div>
            <input type="hidden" name="price_mode" value={priceMode} />
            <FieldRow>
              {priceMode === "ppm2" ? (
                <Field
                  label={t("terms.negotiatedPpm2")}
                  required
                  hint={
                    unit
                      ? `${t("terms.contractArea")}: ${formatArea(areaOf(unit), locale)} · ${t("terms.listPpm2")}: ${
                          listPpm2(unit) ? formatEuro(listPpm2(unit), locale) : "—"
                        }`
                      : undefined
                  }
                >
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
              ) : (
                <Field
                  label={t("sales.finalPrice")}
                  required
                  hint={
                    unit?.list_price
                      ? `${t("sales.listPrice")}: ${formatEuro(unit.list_price, locale)}`
                      : undefined
                  }
                >
                  <Input
                    name="final_price"
                    type="number"
                    min={1}
                    step="0.01"
                    required
                    value={price || ""}
                    onChange={(e) => setPrice(Number(e.target.value))}
                  />
                </Field>
              )}
              <div className="grid content-end gap-2">
                {priceMode === "ppm2" && (
                  <p className="rounded-md bg-muted px-3 py-2.5 text-xs">
                    {t("terms.agreementTotal")}: <b className="tabular">{formatEuro(ppm2Total, locale)}</b>
                    <span className="block text-[10px] text-muted-foreground">{t("terms.formula")}</span>
                  </p>
                )}
                {discount > 0 && (
                  <p className="rounded-md bg-warning-soft px-3 py-2.5 text-xs font-semibold text-warning">
                    {t("sales.discount")}: {formatEuro(discount, locale)} ({discountPct.toFixed(2)}%)
                    {discountPct > 5 && (
                      <span className="block font-normal">{t("terms.needsApproval", { pct: 5 })}</span>
                    )}
                  </p>
                )}
              </div>
            </FieldRow>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("sales.step2")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            <div
              role="radiogroup"
              aria-label={t("terms.planMode")}
              className="inline-flex gap-1 justify-self-start rounded-lg bg-muted p-1"
            >
              {(["auto", "custom"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={planMode === m}
                  onClick={() => setPlanMode(m)}
                  className={
                    planMode === m
                      ? "rounded-md bg-card px-3 py-1.5 text-xs font-bold shadow-sm"
                      : "rounded-md px-3 py-1.5 text-xs font-bold text-muted-foreground"
                  }
                >
                  {t(m === "auto" ? "terms.planAuto" : "terms.planCustom")}
                </button>
              ))}
            </div>
            <input type="hidden" name="plan_mode" value={planMode} />
            {planMode === "custom" ? (
              <ScheduleEditor
                totalCents={Math.round(effective * 100)}
                firstDue={due}
                onValidChange={setCustomValid}
              />
            ) : (
              <>
                <FieldRow>
                  <Field label={`${t("sales.downPayment")} · ${downPct}%`}>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      value={downPct}
                      onChange={(e) => setDownPct(Number(e.target.value))}
                      className="mt-3 accent-[var(--primary)]"
                    />
                    <input type="hidden" name="down_payment" value={down} />
                  </Field>
                  <Field label={t("sales.installments")}>
                    <Input
                      name="installments"
                      type="number"
                      min={0}
                      max={120}
                      value={n}
                      onChange={(e) => setN(Number(e.target.value))}
                    />
                  </Field>
                </FieldRow>
                <FieldRow className="sm:grid-cols-3">
                  <Field label={t("sales.firstDue")}>
                    <Input
                      name="first_due"
                      type="date"
                      required
                      value={due}
                      onChange={(e) => setDue(e.target.value)}
                    />
                  </Field>
                  <Field label={t("sales.interval")}>
                    <Select
                      name="interval_months"
                      value={interval}
                      onChange={(e) => setInterval(Number(e.target.value))}
                    >
                      {[1, 2, 3, 6, 12].map((m) => (
                        <option key={m} value={m}>
                          {t("sales.everyMonths", { count: m })}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label={t("sales.method")}>
                    <Select name="method" defaultValue="BANK">
                      <option value="BANK">{t("payment.BANK")}</option>
                      <option value="CASH">{t("payment.CASH")}</option>
                    </Select>
                  </Field>
                </FieldRow>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="sticky top-20 h-fit overflow-hidden">
        <div className="bg-blueprint-dark bg-nav p-5 text-white">
          <p className="text-[11px] font-bold tracking-[0.14em] text-[#8fe9d8] uppercase">
            {t("sales.summary")}
          </p>
          <p className="font-display tabular mt-1 text-[34px] font-semibold">
            {formatEuro(effective, locale)}
          </p>
          <p className="text-sm text-white/70">
            {unit ? `${unit.project_code} · ${unit.code}` : t("sales.chooseUnit")}
          </p>
        </div>
        <CardContent className="grid gap-4 pt-4">
          {!unit ? (
            <p className="rounded-md bg-muted px-3 py-6 text-center text-sm text-muted-foreground">
              {t("sales.chooseUnit")}
            </p>
          ) : planMode === "custom" ? (
            <p className="rounded-md bg-muted px-3 py-4 text-center text-sm text-muted-foreground">
              {customValid ? t("terms.customReady") : t("terms.customPending")}
            </p>
          ) : schedule ? (
            <ol className="grid max-h-80 gap-1 overflow-y-auto pr-1 text-sm">
              {schedule.map((s) => (
                <li
                  key={s.seq}
                  className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 odd:bg-muted/60"
                >
                  <span className="inline-flex items-center gap-2 text-muted-foreground">
                    <CalendarDays className="size-3.5" aria-hidden />
                    <span className="tabular w-5 text-right text-[11px]">{s.seq}</span>
                    {formatDate(s.due, locale)}
                  </span>
                  <b className="tabular">{formatEuro(s.amount, locale)}</b>
                </li>
              ))}
            </ol>
          ) : (
            <p className="rounded-md bg-destructive-soft px-3 py-2 text-sm text-destructive">
              {t("sales.invalidPlan")}
            </p>
          )}
          {state.error && (
            <p
              role="alert"
              className="rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm font-medium text-destructive"
            >
              {state.error}
            </p>
          )}
          <Button
            type="submit"
            size="lg"
            disabled={pending || !unit || (planMode === "custom" ? !customValid : !schedule)}
          >
            {pending && <Loader2 className="animate-spin" aria-hidden />}
            {t("sales.create")}
          </Button>
          <p className="text-[11px] text-muted-foreground">{t("sales.createHint")}</p>
        </CardContent>
      </Card>
    </form>
  );
}
