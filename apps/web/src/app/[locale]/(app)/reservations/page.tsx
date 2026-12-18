import {
  ArrowRightLeft,
  Calculator,
  CalendarClock,
  CalendarPlus,
  FileSignature,
  History,
  ShieldCheck,
  TimerReset,
  Unlock,
} from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CustomerSelect } from "@/components/customer-select";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Field, FieldRow, Input, Select, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { TermsFields } from "@/components/terms/terms-fields";
import {
  convertReservation,
  decideDiscount,
  extendReservation,
  releaseReservation,
  reserveUnit,
  updateTerms,
} from "@/lib/actions";
import { api, type CustomerRow, type Reservation, type Unit } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { cn, daysFrom, formatDate, formatEuro, todayIso } from "@/lib/utils";

export default async function ReservationsPage({
  params,
  searchParams,
}: PageProps<"/[locale]/reservations">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("reservations");
  if (denied) return denied;
  const sp = await searchParams;
  const tab = sp.tab === "history" ? "history" : "active";
  const [t, me, all] = await Promise.all([getTranslations(), getMe(), api<Reservation[]>("/reservations")]);
  const canCreate = can(me, "reservations:create");
  const [units, customers] = canCreate
    ? await Promise.all([api<Unit[]>("/units?status=AVAILABLE"), api<CustomerRow[]>("/customers")])
    : [[], []];
  const active = all.filter((r) => r.status === "ACTIVE");
  const history = all
    .filter((r) => r.status !== "ACTIVE")
    .sort((a, b) => (b.closed_at ?? "").localeCompare(a.closed_at ?? ""));
  const rows = tab === "active" ? active : history;
  const expiring = active.filter((r) => daysFrom(r.expires_at) <= 2);
  const deposits = active.reduce((a, r) => a + Number(r.deposit_amount ?? 0), 0);
  const pendingApproval = active.filter((r) => r.approval_status === "PENDING").length;

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("reservations.eyebrow")}
        title={t("reservations.title")}
        description={t("reservations.subtitle")}
        actions={
          canCreate && (
            <Modal
              title={t("reservations.new")}
              trigger={
                <Button size="sm">
                  <CalendarPlus aria-hidden /> {t("reservations.new")}
                </Button>
              }
            >
              <ActionForm action={reserveUnit} submitLabel={t("reservations.reserve")}>
                <Field label={t("inventory.unit")} required>
                  <Lookup
                    name="unit_id"
                    required
                    defaultValue=""
                    placeholder={t("sales.chooseUnit")}
                    options={units.map((u) => ({
                      value: u.id,
                      label: `${u.project_code} · ${u.code}`,
                      description: `${u.typology} · ${formatEuro(u.list_price, locale)}`,
                    }))}
                  />
                </Field>
                <Field label={t("common.customer")} required>
                  <CustomerSelect customers={customers} placeholder={t("common.chooseCustomer")} />
                </Field>
                <FieldRow>
                  <Field label={t("reservations.days")} hint={t("reservations.daysHint")}>
                    <Input name="days" type="number" min={1} max={90} defaultValue={7} />
                  </Field>
                  <Field label={t("reservations.deposit")}>
                    <Input name="deposit_amount" type="number" min={0} step="0.01" placeholder="3000" />
                  </Field>
                </FieldRow>
                <Field label={t("notes.internal")} hint={t("reservations.termsLater")}>
                  <Textarea name="note" maxLength={4000} />
                </Field>
              </ActionForm>
            </Modal>
          )
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={CalendarClock}
          tone="warning"
          label={t("reservations.active")}
          value={active.length}
        />
        <StatCard
          icon={TimerReset}
          tone="danger"
          label={t("reservations.expiringSoon")}
          value={expiring.length}
          note={t("reservations.within48h")}
        />
        <StatCard
          icon={FileSignature}
          label={t("reservations.deposits")}
          value={formatEuro(deposits, locale)}
        />
        <StatCard icon={ShieldCheck} tone="info" label={t("terms.pendingApproval")} value={pendingApproval} />
      </div>

      <LinkTabs
        label={t("reservations.title")}
        active={tab}
        tabs={[
          { key: "active", label: t("reservations.active"), href: "/reservations", count: active.length },
          {
            key: "history",
            label: (
              <>
                <History className="size-3.5" aria-hidden /> {t("reservations.history")}
              </>
            ),
            href: "/reservations?tab=history",
            count: history.length,
          },
        ]}
      />

      {rows.length === 0 ? (
        <EmptyState icon={CalendarClock} title={t("reservations.empty")} />
      ) : (
        <Table label={t("reservations.title")}>
          <THead>
            <tr>
              <Th>{t("inventory.unit")}</Th>
              <Th>{t("common.customer")}</Th>
              <Th>{t("reservations.agent")}</Th>
              <Th className="text-right">{t("terms.negotiatedPpm2")}</Th>
              <Th className="text-right">{t("terms.agreementTotal")}</Th>
              <Th className="text-right">{t("reservations.deposit")}</Th>
              <Th>{tab === "active" ? t("reservations.expires") : t("reservations.closed")}</Th>
              <Th>{t("common.status")}</Th>
              {tab === "active" && <Th className="sr-only">{t("common.actions")}</Th>}
            </tr>
          </THead>
          <tbody>
            {rows.map((r) => {
              const left = daysFrom(r.expires_at);
              return (
                <Tr key={r.id}>
                  <Td>
                    <Link href={`/inventory/${r.unit_id}`} className="font-bold hover:text-primary">
                      {r.unit_code}
                    </Link>
                    <span className="block text-[11px] text-muted-foreground">
                      {[r.project_code, r.building_code, r.unit_type ? t(`unitType.${r.unit_type}`) : null]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                    {r.latest_note && (
                      <span
                        className="block max-w-56 truncate text-[11px] text-muted-foreground italic"
                        title={r.latest_note}
                      >
                        {r.latest_note}
                      </span>
                    )}
                  </Td>
                  <Td>
                    <Link href={`/customers/${r.customer_id}`} className="font-medium hover:text-primary">
                      {r.customer_name}
                    </Link>
                  </Td>
                  <Td className="text-muted-foreground">{r.agent_name ?? "—"}</Td>
                  <Td numeric>
                    {r.negotiated_price_per_m2 ? formatEuro(r.negotiated_price_per_m2, locale) : "—"}
                    {r.list_price_per_m2 && (
                      <span className="block text-[11px] text-muted-foreground">
                        {t("terms.list")}: {formatEuro(r.list_price_per_m2, locale)}
                      </span>
                    )}
                  </Td>
                  <Td numeric>
                    {r.agreement_total ? formatEuro(r.agreement_total, locale) : "—"}
                    {r.discount_pct && Number(r.discount_pct) !== 0 && (
                      <span className="block text-[11px] text-warning">
                        −{Number(r.discount_pct).toFixed(2)}%
                      </span>
                    )}
                    {r.approval_status && r.approval_status !== "NOT_REQUIRED" && (
                      <Badge status={r.approval_status} className="mt-1">
                        {t(`status.${r.approval_status}`)}
                      </Badge>
                    )}
                  </Td>
                  <Td numeric>{r.deposit_amount ? formatEuro(r.deposit_amount, locale) : "—"}</Td>
                  <Td className="whitespace-nowrap">
                    {tab === "active" ? (
                      <>
                        {formatDate(r.expires_at, locale)}
                        <span
                          className={cn(
                            "block text-[11px] font-semibold",
                            left <= 2 ? "text-destructive" : "text-muted-foreground",
                          )}
                        >
                          {left < 0 ? t("reservations.expired") : t("reservations.daysLeft", { count: left })}
                        </span>
                      </>
                    ) : (
                      <>
                        {formatDate(r.closed_at, locale)}
                        <span className="block max-w-56 truncate text-[11px] text-muted-foreground">
                          {r.close_reason}
                        </span>
                      </>
                    )}
                  </Td>
                  <Td>
                    <Badge status={r.status}>{t(`status.${r.status}`)}</Badge>
                  </Td>
                  {tab === "active" && (
                    <Td>
                      <div className="flex flex-wrap justify-end gap-1">
                        {can(me, "reservations:create") && (
                          <Modal
                            wide
                            title={t("terms.title")}
                            description={`${r.project_code} · ${r.unit_code} · ${r.customer_name}`}
                            trigger={
                              <Button size="sm" variant="outline">
                                <Calculator aria-hidden /> {t("terms.edit")}
                              </Button>
                            }
                          >
                            <ActionForm action={updateTerms} submitLabel={t("common.save")}>
                              <input type="hidden" name="id" value={r.id} />
                              <TermsFields
                                area={r.contract_area ?? r.gross_area ?? "0"}
                                listPrice={r.list_price ?? null}
                                initialPpm2={r.negotiated_price_per_m2}
                                firstDue={todayIso()}
                                initialSchedule={(r.schedule ?? []).map((l) => ({
                                  due_date: l.due_date,
                                  amount: l.amount,
                                  method: l.planned_method,
                                  description: l.description ?? "",
                                }))}
                              />
                              <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                                <Textarea name="reason" required minLength={3} />
                              </Field>
                            </ActionForm>
                          </Modal>
                        )}
                        {r.approval_status === "PENDING" && can(me, "pricing:approve") && (
                          <Modal
                            title={t("terms.decision")}
                            description={`${r.unit_code} · −${Number(r.discount_pct ?? 0).toFixed(2)}% · ${formatEuro(r.discount_amount, locale)}`}
                            trigger={
                              <Button size="sm" variant="soft">
                                <ShieldCheck aria-hidden /> {t("terms.decide")}
                              </Button>
                            }
                          >
                            <ActionForm action={decideDiscount} submitLabel={t("common.confirm")}>
                              <input type="hidden" name="id" value={r.id} />
                              <p className="text-xs text-muted-foreground">{t("terms.fourEyes")}</p>
                              <Field label={t("terms.decision")} required>
                                <Select name="decision" required defaultValue="approve">
                                  <option value="approve">{t("terms.approve")}</option>
                                  <option value="reject">{t("terms.reject")}</option>
                                </Select>
                              </Field>
                              <Field label={t("payment.note")}>
                                <Textarea name="note" maxLength={1000} />
                              </Field>
                            </ActionForm>
                          </Modal>
                        )}
                        {can(me, "sales:create") && r.agreement_total && (
                          <ActionForm
                            inline
                            action={convertReservation}
                            submitVariant="soft"
                            confirm={t("terms.convertConfirm")}
                            submitLabel={
                              <>
                                <ArrowRightLeft aria-hidden /> {t("terms.convert")}
                              </>
                            }
                          >
                            <input type="hidden" name="id" value={r.id} />
                          </ActionForm>
                        )}
                        {can(me, "sales:create") && !r.agreement_total && (
                          <Link
                            href={`/sales/new?unit=${r.unit_id}&customer=${r.customer_id}`}
                            className={buttonVariants({ size: "sm", variant: "soft" })}
                          >
                            {t("sales.sell")}
                          </Link>
                        )}
                        {can(me, "reservations:extend") && (
                          <Modal
                            title={t("reservations.extend")}
                            description={`${r.unit_code} · ${r.customer_name}`}
                            trigger={
                              <Button size="sm" variant="ghost">
                                <TimerReset aria-hidden /> {t("reservations.extend")}
                              </Button>
                            }
                          >
                            <ActionForm action={extendReservation} submitLabel={t("reservations.extend")}>
                              <input type="hidden" name="id" value={r.id} />
                              <Field label={t("reservations.extraDays")} required>
                                <Input name="days" type="number" min={1} max={60} defaultValue={7} required />
                              </Field>
                              <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                                <Textarea name="reason" required minLength={3} />
                              </Field>
                            </ActionForm>
                          </Modal>
                        )}
                        {can(me, "reservations:release") && (
                          <Modal
                            title={t("reservations.release")}
                            description={`${r.unit_code} · ${r.customer_name}`}
                            trigger={
                              <Button size="sm" variant="ghost" className="text-destructive">
                                <Unlock aria-hidden /> {t("reservations.release")}
                              </Button>
                            }
                          >
                            <ActionForm
                              action={releaseReservation}
                              submitLabel={t("reservations.release")}
                              submitVariant="destructive"
                            >
                              <input type="hidden" name="id" value={r.id} />
                              <p className="text-sm text-muted-foreground">{t("reservations.releaseHint")}</p>
                              <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                                <Textarea name="reason" required minLength={3} />
                              </Field>
                            </ActionForm>
                          </Modal>
                        )}
                      </div>
                    </Td>
                  )}
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </div>
  );
}
