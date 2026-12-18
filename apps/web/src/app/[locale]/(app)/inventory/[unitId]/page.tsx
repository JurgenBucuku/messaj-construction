import { Ban, CalendarPlus, FileSignature, LockOpen, PencilRuler, Tag } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { DocumentsPanel } from "@/components/documents-panel";
import { HistoryPanel } from "@/components/history-panel";
import type { HistoryEvent } from "@/lib/authoring";
import { Drawing } from "@/components/public/explorer";
import type { PublishedAsset } from "@/lib/public-types";
import { CustomerSelect } from "@/components/customer-select";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldRow, Input, Textarea } from "@/components/ui/form";
import { CoverImage, DefinitionList, EmptyState, LinkTabs } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Link } from "@/i18n/navigation";
import { changePrice, createDesign, reserveUnit, toggleBlock } from "@/lib/actions";
import {
  api,
  ApiError,
  apiOptional,
  type ClearingRow,
  type Contract,
  type CustomerRow,
  type DesignRequest,
  type SaleDetail,
  type UnitDetail,
  projectCovers,
} from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { resolveDrawing } from "@/lib/architecture-resolution";
import { formatArea, formatDate, formatEuro, localized } from "@/lib/utils";
import { floorName } from "@/lib/floor-name";
import { SplitButton } from "@/components/authoring/forms";

export default async function UnitPage({ params, searchParams }: PageProps<"/[locale]/inventory/[unitId]">) {
  const { locale, unitId } = await params;
  setRequestLocale(locale);
  const t = await getTranslations();
  let unit: UnitDetail;
  try {
    unit = await api<UnitDetail>(`/units/${unitId}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const me = await getMe();
  const tabs = [
    ["overview", true],
    ["plans", true],
    ["reservations", can(me, "reservations:read")],
    ["sales", can(me, "sales:read")],
    ["schedule", can(me, "payments:read")],
    ["collections", can(me, "payments:read")],
    ["invoices", can(me, "payments:read")],
    ["changes", can(me, "design:read")],
    ["clearing", can(me, "clearing:read")],
    ["documents", can(me, "documents:read")],
    ["activity", can(me, "audit:read") || can(me, "projects:write")],
  ] as const;
  const requestedTab = (await searchParams).tab;
  const tab = tabs.find(([key, allowed]) => allowed && key === requestedTab)?.[0] ?? "overview";
  const [contracts, sales, changes, clearing, history] = await Promise.all([
    tab === "sales" || (tab === "documents" && can(me, "sales:read"))
      ? apiOptional<Contract[]>(`/contracts?unit_id=${unit.id}`)
      : null,
    tab === "schedule" || tab === "collections"
      ? Promise.all(unit.sales_history.map((deal) => apiOptional<SaleDetail>(`/sales/${deal.id}`)))
      : [],
    tab === "changes" ? apiOptional<DesignRequest[]>(`/design-requests?unit_id=${unit.id}`) : null,
    tab === "clearing" ? apiOptional<ClearingRow[]>(`/clearing-agreements?unit_id=${unit.id}`) : null,
    tab === "activity"
      ? apiOptional<HistoryEvent[]>(
          `/projects/${unit.project_id}/history?entity_type=units&entity_id=${unit.id}`,
        )
      : null,
  ]);
  const [customers, assets, covers] = await Promise.all([
    can(me, "customers:read") ? apiOptional<CustomerRow[]>("/customers") : null,
    apiOptional<PublishedAsset[]>(`/architecture/${unit.project_id}/explorer`),
    projectCovers(),
  ]);
  const { asset: plan } = resolveDrawing(assets ?? [], {
    kind: "UNIT_PLAN",
    unitId: unit.id,
    buildingId: unit.building_id,
    entrance: unit.entrance_code,
  });
  const floorLabel = floorName(unit.floor_level ?? 0, unit.floor_label, locale, {
    ground: t("plan.ground"),
    basement: t("plan.basement"),
    floor: t("inventory.floor"),
  });
  const mergedFrom = unit.merged_from ?? [];
  const area = unit.contract_area ?? unit.gross_area;
  const pricePerM2 = Number(unit.list_price ?? 0) / Number(area || 1);
  const available = unit.status === "AVAILABLE";

  return (
    <div className="bn-enter grid gap-6">
      <Link
        href={`/inventory?project=${unit.project_id}&building=${unit.building_id}&view=plan&floor=${unit.floor_level}&entrance=${encodeURIComponent(unit.entrance_code ?? "")}`}
        className="text-xs font-semibold text-muted-foreground hover:text-foreground"
      >
        ← {t("inventory.backToFloor", { floor: floorLabel })}
      </Link>

      {unit.merged_into && (
        <p className="rounded-md border border-border bg-muted px-4 py-3 text-sm">
          {t("authoring.mergedBanner")}{" "}
          <Link href={`/inventory/${unit.merged_into.id}`} className="font-bold text-primary hover:underline">
            {t("authoring.mergedInto", { code: unit.merged_into.code })} →
          </Link>
        </p>
      )}
      {mergedFrom.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-muted px-4 py-3 text-sm">
          <span>{t("authoring.mergedFromBanner")}</span>
          <span className="text-muted-foreground">{t("authoring.mergedFrom")}:</span>
          {mergedFrom.map((m) => (
            <Link key={m.id} href={`/inventory/${m.id}`} className="font-bold text-primary hover:underline">
              {m.code}
            </Link>
          ))}
          {can(me, "units:write") && !unit.is_archived && (
            <span className="ml-auto">
              <SplitButton id={unit.id} code={unit.code} />
            </span>
          )}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <section className="relative min-h-[360px] overflow-hidden rounded-[22px] bg-nav text-white shadow-card">
          <CoverImage
            src={(unit.project_id && covers.get(unit.project_id)) || null}
            alt=""
            className="absolute inset-y-0 right-0 hidden w-2/5 object-cover opacity-90 [mask-image:linear-gradient(90deg,transparent,black_40%)] sm:block"
          />
          <div className="absolute inset-0 bg-[linear-gradient(0deg,#06161d_10%,rgb(6_22_29/0.25)_70%)]" />
          <div className="absolute right-7 bottom-7 left-7">
            <div className="flex flex-wrap items-center gap-2">
              <span className="glass rounded-full px-3 py-1 text-[11px] font-bold tracking-[0.1em] uppercase">
                {localized(unit.project_name, locale)}
              </span>
              <Badge status={unit.status}>{t(`status.${unit.status}`)}</Badge>
            </div>
            <h1 className="font-display mt-3 text-[56px] leading-none font-medium">{unit.code}</h1>
            <p className="mt-2 text-white/75">
              {floorLabel} · {t("inventory.entrance")} {unit.entrance_code} · {unit.typology}
            </p>
          </div>
        </section>

        <Card className="flex flex-col">
          <CardContent className="grid flex-1 content-start gap-5 pt-6">
            {unit.list_price !== null && (
              <div>
                <p className="text-xs text-muted-foreground">{t("inventory.price")}</p>
                <p className="font-display tabular text-[40px] leading-tight font-semibold">
                  {formatEuro(unit.list_price, locale)}
                </p>
                <p className="tabular text-sm text-muted-foreground">{formatEuro(pricePerM2, locale)} / m²</p>
              </div>
            )}
            <DefinitionList
              items={[
                [t("architecture.building_id"), unit.building_code],
                [t("property.kind"), t(`unitType.${unit.unit_type}`)],
                [t("inventory.typology"), unit.typology ?? "—"],
                [t("inventory.netArea"), formatArea(unit.net_area, locale)],
                [t("inventory.area"), formatArea(unit.gross_area, locale)],
                [t("property.contractualArea"), formatArea(area, locale)],
                [t("property.planVersion"), plan?.version ? `v${plan.version}` : "—"],
                [t("inventory.orientation"), unit.orientation ?? "—"],
                [t("inventory.version"), `v${unit.version}`],
              ]}
            />
            {unit.reservation && (
              <div className="rounded-md border border-warning/30 bg-warning-soft p-3 text-sm text-warning">
                <b>{t("inventory.reservedFor", { name: unit.reservation.customer_name ?? "" })}</b>
                <p className="text-xs">
                  {t("inventory.until", { date: formatDate(unit.reservation.expires_at, locale) })}
                </p>
              </div>
            )}
            {unit.sale && (
              <Link
                href={`/sales/${unit.sale.id}`}
                className="rounded-md border border-info/30 bg-info-soft p-3 text-sm text-info hover:border-info/60"
              >
                <b>{t("inventory.soldTo", { name: unit.sale.customer_name ?? "" })}</b>
                <p className="text-xs">
                  {formatEuro(unit.sale.final_price, locale)} · {t(`status.${unit.sale.status}`)} →
                </p>
              </Link>
            )}

            <div className="mt-auto grid gap-2 sm:grid-cols-2">
              {available && can(me, "reservations:create") && (
                <Modal
                  title={t("reservations.new")}
                  description={`${unit.project_code} · ${unit.code}`}
                  trigger={
                    <Button variant="outline" className="w-full">
                      <CalendarPlus aria-hidden /> {t("reservations.reserve")}
                    </Button>
                  }
                >
                  <ActionForm action={reserveUnit} submitLabel={t("reservations.reserve")}>
                    <input type="hidden" name="unit_id" value={unit.id} />
                    <Field label={t("common.customer")} required>
                      <CustomerSelect customers={customers ?? []} placeholder={t("common.chooseCustomer")} />
                    </Field>
                    <FieldRow>
                      <Field label={t("reservations.days")} hint={t("reservations.daysHint")}>
                        <Input name="days" type="number" min={1} max={90} defaultValue={7} />
                      </Field>
                      <Field label={t("reservations.deposit")}>
                        <Input name="deposit_amount" type="number" min={0} step="0.01" placeholder="3000" />
                      </Field>
                    </FieldRow>
                  </ActionForm>
                </Modal>
              )}
              {(available || unit.status === "RESERVED") && can(me, "sales:create") && (
                <Link
                  href={`/sales/new?unit=${unit.id}${unit.reservation ? `&customer=${unit.reservation.customer_id}` : ""}`}
                  className={buttonVariants({ className: "w-full" })}
                >
                  <FileSignature aria-hidden /> {t("sales.sell")}
                </Link>
              )}
              {can(me, "prices:write") && (
                <Modal
                  title={t("inventory.changePrice")}
                  description={t("inventory.changePriceHint")}
                  trigger={
                    <Button variant="outline" className="w-full">
                      <Tag aria-hidden /> {t("inventory.changePrice")}
                    </Button>
                  }
                >
                  <ActionForm action={changePrice} submitLabel={t("common.save")}>
                    <input type="hidden" name="unit_id" value={unit.id} />
                    <input type="hidden" name="version" value={unit.version} />
                    <Field label={t("inventory.newPrice")} required>
                      <Input
                        name="list_price"
                        type="number"
                        min={1}
                        step="0.01"
                        required
                        defaultValue={unit.list_price ?? ""}
                      />
                    </Field>
                    <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                      <Textarea name="reason" required minLength={3} />
                    </Field>
                  </ActionForm>
                </Modal>
              )}
              {can(me, "units:block") && (available || unit.status === "BLOCKED") && (
                <Modal
                  title={available ? t("inventory.block") : t("inventory.unblock")}
                  trigger={
                    <Button variant={available ? "destructive-soft" : "outline"} className="w-full">
                      {available ? <Ban aria-hidden /> : <LockOpen aria-hidden />}
                      {available ? t("inventory.block") : t("inventory.unblock")}
                    </Button>
                  }
                >
                  <ActionForm
                    action={toggleBlock}
                    submitLabel={t("common.confirm")}
                    submitVariant={available ? "destructive" : "default"}
                  >
                    <input type="hidden" name="unit_id" value={unit.id} />
                    <input type="hidden" name="version" value={unit.version} />
                    <input type="hidden" name="op" value={available ? "block" : "unblock"} />
                    <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                      <Textarea name="reason" required minLength={3} />
                    </Field>
                  </ActionForm>
                </Modal>
              )}
              {can(me, "design:create") && (
                <Modal
                  title={t("design.new")}
                  description={`${unit.project_code} · ${unit.code}`}
                  trigger={
                    <Button variant="soft" className="w-full">
                      <PencilRuler aria-hidden /> {t("design.new")}
                    </Button>
                  }
                >
                  <ActionForm action={createDesign} submitLabel={t("design.submit")}>
                    <input type="hidden" name="unit_id" value={unit.id} />
                    {(customers?.length ?? 0) > 0 && (
                      <Field label={t("common.customer")}>
                        <CustomerSelect
                          customers={customers ?? []}
                          required={false}
                          defaultValue={unit.sale?.customer_id ?? unit.reservation?.customer_id ?? undefined}
                          placeholder={t("common.optional")}
                        />
                      </Field>
                    )}
                    <Field label={t("design.titleLabel")} required>
                      <Input name="title" required minLength={3} maxLength={200} />
                    </Field>
                    <Field label={t("design.description")} required>
                      <Textarea name="description" required minLength={3} />
                    </Field>
                  </ActionForm>
                </Modal>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <LinkTabs
        label={t("property.tabs")}
        active={tab}
        tabs={tabs
          .filter(([, allowed]) => allowed)
          .map(([key]) => ({
            key,
            label: t(`property.${key}`),
            href: `/inventory/${unit.id}?tab=${key}`,
          }))}
      />
      {tab === "plans" &&
        (plan ? (
          <div className="grid gap-3">
            <Drawing asset={plan} targets={{}} title={unit.code} internal />
            <a href={`/api/architecture/${plan.id}/pdf?draft`} className="text-sm font-medium text-primary">
              {t("public.unit.downloadPlan")}
            </a>
            {can(me, "architectural_assets:upload") && (
              <Link
                href={`/studio/apartments?project=${unit.project_id}`}
                className="text-sm font-medium text-primary"
              >
                {t("architecture.upload")}
              </Link>
            )}
          </div>
        ) : (
          <EmptyState title={t("property.empty")} />
        ))}
      {(tab === "reservations" || tab === "sales") && (
        <Card>
          <CardHeader>
            <CardTitle>{t(`property.${tab}`)}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            {(tab === "reservations" ? unit.reservation_history : unit.sales_history).map((deal) => (
              <div key={deal.id} className="flex flex-wrap items-center gap-3 border-b border-border py-2">
                <Badge status={deal.status}>{t(`status.${deal.status}`)}</Badge>
                {deal.customer_id && (
                  <Link href={`/customers/${deal.customer_id}`}>{deal.customer_name}</Link>
                )}
                {deal.kind === "sale" && (
                  <Link className="ml-auto text-primary" href={`/sales/${deal.id}`}>
                    {formatEuro(deal.final_price, locale)}
                  </Link>
                )}
                {deal.expires_at && <span className="ml-auto">{formatDate(deal.expires_at, locale)}</span>}
              </div>
            ))}
            {(contracts ?? []).map((c) => (
              <div className="flex flex-wrap items-center gap-3 text-sm" key={c.id}>
                <Link href={`/contracts?project_id=${unit.project_id}&q=${encodeURIComponent(c.number)}`}>
                  {c.number}
                </Link>
                <Badge status={c.status}>{c.status}</Badge>
                {c.rep_number && <span>Rep. {c.rep_number}</span>}
                {c.kol_number && <span>Kol. {c.kol_number}</span>}
              </div>
            ))}
            {(tab === "sales" ? unit.sales_history : unit.reservation_history).length === 0 && (
              <p className="text-sm text-muted-foreground">{t("property.empty")}</p>
            )}
          </CardContent>
        </Card>
      )}
      {(tab === "schedule" || tab === "collections") && (
        <Card>
          <CardHeader>
            <CardTitle>{t(`property.${tab}`)}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            {sales
              .flatMap((sale) => (sale ? [sale] : []))
              .map((sale) => (
                <section key={sale.id} className="grid gap-2">
                  <Link href={`/sales/${sale.id}#payment-schedule`} className="font-medium text-primary">
                    {sale.contract_number ?? sale.customer_name} · {sale.currency}
                  </Link>
                  {tab === "schedule"
                    ? sale.installments.map((i) => (
                        <div
                          key={i.id}
                          className="flex flex-wrap items-center gap-3 border-b border-border py-2 text-sm"
                        >
                          <span>{formatDate(i.due_date, locale)}</span>
                          <Badge status={i.status}>{t(`status.${i.status}`)}</Badge>
                          <span className="ml-auto">{formatEuro(i.amount, locale, true, sale.currency)}</span>
                        </div>
                      ))
                    : sale.receipts.map((r) => (
                        <div
                          key={r.id}
                          className="flex flex-wrap items-center gap-3 border-b border-border py-2 text-sm"
                        >
                          <span>{formatDate(r.received_on, locale)}</span>
                          <span>{r.bank_reference}</span>
                          <span className="ml-auto">
                            {formatEuro(
                              r.kind === "REVERSAL" ? -Number(r.amount) : r.amount,
                              locale,
                              true,
                              sale.currency,
                            )}
                          </span>
                        </div>
                      ))}
                </section>
              ))}
            {!sales.some(
              (sale) => sale && (tab === "schedule" ? sale.installments : sale.receipts).length,
            ) && <p className="text-sm text-muted-foreground">{t("property.empty")}</p>}
          </CardContent>
        </Card>
      )}
      {tab === "invoices" && <EmptyState title={t("property.invoicesPending")} />}
      {tab === "changes" &&
        ((changes ?? []).length > 0 ? (
          <Card>
            <CardContent className="grid gap-2 pt-5">
              {(changes ?? []).map((change) => (
                <Link className="text-primary" key={change.id} href={`/design/${change.id}`}>
                  {change.title}
                </Link>
              ))}
            </CardContent>
          </Card>
        ) : (
          <EmptyState title={t("property.empty")} />
        ))}
      {tab === "clearing" &&
        ((clearing ?? []).length > 0 ? (
          <Card>
            <CardContent className="grid gap-2 pt-5">
              {(clearing ?? []).map((deal) => (
                <Link className="text-primary" key={deal.id} href={`/clearing/${deal.id}`}>
                  {deal.number} · {deal.partner_name}
                </Link>
              ))}
            </CardContent>
          </Card>
        ) : (
          <EmptyState title={t("property.empty")} />
        ))}
      {tab === "documents" && <DocumentsPanel owner={{ unit_id: unit.id }} contracts={contracts ?? []} />}
      {tab === "activity" && (
        <>
          {can(me, "projects:write") && (
            <Link
              href={`/projects/${unit.project_id}/structure?history=units:${unit.id}#history`}
              className="text-xs font-semibold text-primary"
            >
              {t("authoring.editInStructure")}
            </Link>
          )}
          <HistoryPanel events={history ?? []} labels={{ [unit.id]: unit.code }} />
        </>
      )}
    </div>
  );
}
