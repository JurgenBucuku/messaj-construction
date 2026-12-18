"use client";

import { Plus, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ActionForm } from "@/components/ui/action-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldRow, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { createClearing } from "@/lib/actions";
import type { CustomerRow, Project, Unit } from "@/lib/api";
import { CLEARING_CATEGORIES } from "@/lib/enums";
import { cn, formatArea, formatEuro, localized, todayIso } from "@/lib/utils";

type Item = { category: (typeof CLEARING_CATEGORIES)[number]; description: string; agreed_value: string };

/** New clearing agreement (FR-025): units given in exchange + works/goods/services received. */
export function ClearingForm({
  projects,
  units,
  customers,
}: {
  projects: Project[];
  units: Unit[];
  customers: CustomerRow[];
}) {
  const t = useTranslations();
  const locale = useLocale();
  const [projectId, setProjectId] = useState(projects[0]?.id ?? "");
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [items, setItems] = useState<Item[]>([
    { category: "CONSTRUCTION_WORKS", description: "", agreed_value: "" },
  ]);
  const available = units.filter((u) => u.project_id === projectId && u.status === "AVAILABLE");
  const propertyValue = Object.values(picked).reduce((a, v) => a + Number(v || 0), 0);
  const compensation = items.reduce((a, i) => a + Number(i.agreed_value || 0), 0);
  const diff = propertyValue - compensation;

  return (
    <ActionForm action={createClearing} submitLabel={t("clearing.create")}>
      <Card>
        <CardHeader>
          <CardTitle>{t("clearing.partner")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4">
          <FieldRow>
            <Field label={t("clearing.partnerName")} required>
              <Input name="partner_name" required minLength={2} maxLength={200} />
            </Field>
            <Field label={t("clearing.taxId")}>
              <Input name="partner_tax_id" maxLength={32} placeholder="K00000000A" />
            </Field>
          </FieldRow>
          <FieldRow className="sm:grid-cols-3">
            <Field label={t("inventory.project")} required>
              <Lookup
                name="project_id"
                required
                value={projectId}
                onChange={(v) => {
                  setProjectId(v);
                  setPicked({});
                }}
                options={projects.map((p) => ({
                  value: p.id,
                  label: p.code,
                  description: localized(p.name, locale),
                }))}
              />
            </Field>
            <Field label={t("clearing.agreementDate")} required>
              <Input name="agreement_date" type="date" required defaultValue={todayIso()} />
            </Field>
            <Field label={t("clearing.expectedCompletion")}>
              <Input name="expected_completion" type="date" />
            </Field>
          </FieldRow>
          <FieldRow>
            <Field label={t("clearing.linkedCustomer")} hint={t("clearing.linkedCustomerHint")}>
              <Lookup
                name="customer_id"
                defaultValue=""
                emptyOption="—"
                options={customers.map((c) => ({
                  value: c.id,
                  label: c.display_name,
                  description: c.phone ?? undefined,
                  keywords: [c.email ?? ""],
                }))}
              />
            </Field>
            <Field label={t("clearing.differenceMethod")}>
              <Select name="difference_settlement_method" defaultValue="BANK">
                {(["BANK", "CASH", "MIXED"] as const).map((m) => (
                  <option key={m} value={m}>
                    {t(`terms.methods.${m}`)}
                  </option>
                ))}
              </Select>
            </Field>
          </FieldRow>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("clearing.units")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-2">
          {available.length === 0 && <p className="text-sm text-muted-foreground">{t("clearing.noUnits")}</p>}
          <div className="grid max-h-80 gap-1 overflow-y-auto pr-1">
            {available.map((u) => {
              const on = u.id in picked;
              return (
                <div
                  key={u.id}
                  className={cn(
                    "grid grid-cols-[auto_1fr_auto] items-center gap-3 rounded-md border border-border px-3 py-1.5",
                    on && "border-primary bg-secondary/40",
                  )}
                >
                  <input
                    type="checkbox"
                    checked={on}
                    aria-label={u.code}
                    className="size-4 accent-[var(--primary)]"
                    onChange={(e) =>
                      setPicked((p) => {
                        const next = { ...p };
                        if (e.target.checked) next[u.id] = u.list_price ?? "";
                        else delete next[u.id];
                        return next;
                      })
                    }
                  />
                  <span className="text-sm">
                    <b>{u.code}</b> · {u.typology ?? t(`unitType.${u.unit_type}`)} ·{" "}
                    {formatArea(u.contract_area ?? u.gross_area, locale)}
                    <span className="block text-[11px] text-muted-foreground">
                      {t("sales.listPrice")}: {formatEuro(u.list_price, locale)}
                    </span>
                  </span>
                  {on && (
                    <Input
                      type="number"
                      min={0.01}
                      step="0.01"
                      value={picked[u.id]}
                      aria-label={t("clearing.agreedValue")}
                      onChange={(e) => setPicked((p) => ({ ...p, [u.id]: e.target.value }))}
                      className="h-8 w-36 text-right"
                    />
                  )}
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("clearing.items")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-2">
          {items.map((it, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[200px_1fr_160px_auto]">
              <Select
                value={it.category}
                aria-label={t("clearing.category")}
                onChange={(e) =>
                  setItems((xs) =>
                    xs.map((x, k) => (k === i ? { ...x, category: e.target.value as Item["category"] } : x)),
                  )
                }
              >
                {CLEARING_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {t(`clearing.categories.${c}`)}
                  </option>
                ))}
              </Select>
              <Input
                value={it.description}
                required
                maxLength={500}
                placeholder={t("clearing.itemDescription")}
                aria-label={t("clearing.itemDescription")}
                onChange={(e) =>
                  setItems((xs) => xs.map((x, k) => (k === i ? { ...x, description: e.target.value } : x)))
                }
              />
              <Input
                type="number"
                min={0.01}
                step="0.01"
                required
                value={it.agreed_value}
                aria-label={t("clearing.agreedValue")}
                onChange={(e) =>
                  setItems((xs) => xs.map((x, k) => (k === i ? { ...x, agreed_value: e.target.value } : x)))
                }
                className="text-right"
              />
              <Button
                type="button"
                size="icon"
                variant="ghost"
                aria-label={t("terms.remove")}
                onClick={() => setItems((xs) => xs.filter((_, k) => k !== i))}
              >
                <Trash2 aria-hidden />
              </Button>
            </div>
          ))}
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="justify-self-start"
            onClick={() =>
              setItems((xs) => [...xs, { category: "MATERIALS", description: "", agreed_value: "" }])
            }
          >
            <Plus aria-hidden /> {t("terms.addLine")}
          </Button>
        </CardContent>
      </Card>

      <dl className="grid grid-cols-3 gap-3 rounded-lg border border-border bg-card p-4 text-sm shadow-card">
        <div>
          <dt className="text-xs text-muted-foreground">{t("clearing.propertyValue")}</dt>
          <dd className="tabular text-lg font-bold">{formatEuro(propertyValue, locale)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{t("clearing.compensationValue")}</dt>
          <dd className="tabular text-lg font-bold">{formatEuro(compensation, locale)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{t("clearing.difference")}</dt>
          <dd className={cn("tabular text-lg font-bold", diff < 0 && "text-destructive")}>
            {formatEuro(diff, locale)}
          </dd>
          <dd className="text-[11px] text-muted-foreground">
            {diff > 0
              ? t("clearing.partnerPays")
              : diff < 0
                ? t("clearing.messajPays")
                : t("clearing.balanced")}
          </dd>
        </div>
      </dl>
      <input
        type="hidden"
        name="units_json"
        value={JSON.stringify(
          Object.entries(picked).map(([unit_id, agreed_value]) => ({ unit_id, agreed_value })),
        )}
      />
      <input type="hidden" name="items_json" value={JSON.stringify(items)} />
    </ActionForm>
  );
}
