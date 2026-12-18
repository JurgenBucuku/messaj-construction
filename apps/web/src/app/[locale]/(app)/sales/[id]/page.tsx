import { Ban, FilePlus2, Handshake, HandCoins, LockKeyhole, Printer, Undo2 } from "lucide-react";
import { ContractActions } from "@/components/contract-actions";
import { DocumentsPanel } from "@/components/documents-panel";
import { NotesPanel } from "@/components/notes-panel";
import { guardSection } from "@/components/no-access";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Ring } from "@/components/charts";
import { PaymentForm } from "@/components/payment-form";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { CoverImage, DefinitionList, EmptyState } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  cancelSale,
  generateContract,
  releaseSaleUnit,
  reverseReceipt,
  settleClearingInstallment,
} from "@/lib/actions";
import { api, ApiError, projectCovers, type SaleDetail } from "@/lib/api";
import { methodTotals, type PayMethod } from "@/lib/terms";
import { can, getMe } from "@/lib/session";
import { cn, formatArea, formatDate, formatDateTime, formatEuro, localized, pct } from "@/lib/utils";

export default async function SalePage({ params }: PageProps<"/[locale]/sales/[id]">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("sales");
  if (denied) return denied;
  const t = await getTranslations();
  let s: SaleDetail;
  try {
    s = await api<SaleDetail>(`/sales/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const me = await getMe();
  const covers = await projectCovers();
  const open = s.status === "DRAFT" || s.status === "CONTRACTED";
  const paidPct = pct(Number(s.collected), Number(s.final_price));
  const promises = s.contracts.filter((c) => (c.contract_type ?? "PROMISE") === "PROMISE");
  const issued = promises.find((c) => c.status === "ISSUED");
  const signed = s.contracts.find((c) => c.status === "SIGNED" || c.status === "FINALIZED");
  const revoked = s.status === "REVOKED";
  const canPay = open && can(me, "payments:record");
  const totals = methodTotals(s.installments);
  const showClearing = totals.CLEARING > 0;
  const methodCols: PayMethod[] = showClearing ? ["BANK", "CASH", "CLEARING"] : ["BANK", "CASH"];
  const nextOpen = s.installments.find(
    (i) => i.status !== "CANCELLED" && i.planned_method !== "CLEARING" && Number(i.paid) < Number(i.amount),
  );

  return (
    <div className="bn-enter grid gap-6">
      <Link href="/sales" className="text-xs font-semibold text-muted-foreground hover:text-foreground">
        ← {t("sales.title")}
      </Link>

      <section className="relative overflow-hidden rounded-[22px] bg-nav text-white shadow-card">
        <CoverImage
          src={covers.get(s.project_code) ?? null}
          alt=""
          className="absolute inset-0 size-full object-cover opacity-35"
        />
        <div className="absolute inset-0 bg-[linear-gradient(100deg,#07161f_35%,rgb(7_22_31/0.6))]" />
        <div className="bg-blueprint-dark absolute inset-0 opacity-50" />
        <div className="relative grid gap-6 p-6 sm:p-8 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="glass rounded-full px-3 py-1 text-[11px] font-bold tracking-[0.1em] uppercase">
                {localized(s.project_name, locale)} · {s.unit_code}
              </span>
              <Badge status={s.status}>{t(`status.${s.status}`)}</Badge>
              {s.contract_number && <span className="text-xs text-white/70">{s.contract_number}</span>}
            </div>
            <h1 className="font-display mt-3 text-[38px] leading-tight font-medium">{s.customer_name}</h1>
            <div className="mt-5 grid max-w-2xl grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                [t("sales.price"), formatEuro(s.final_price, locale)],
                [t("sales.collected"), formatEuro(s.collected, locale)],
                [t("sales.outstanding"), formatEuro(s.outstanding, locale)],
                [t("sales.overdue"), formatEuro(s.overdue, locale)],
              ].map(([l, v], i) => (
                <div
                  key={l}
                  className={cn(
                    "glass rounded-xl px-3.5 py-2.5",
                    i === 3 && Number(s.overdue) > 0 && "border-[#f08c86]/60",
                  )}
                >
                  <p className="text-[11px] text-white/70">{l}</p>
                  <p className="tabular text-[17px] font-bold">{v}</p>
                </div>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-4">
            <Ring value={paidPct} label={t("sales.paidRatio")} />
            <div className="no-print grid gap-2">
              {canPay && (
                <Modal
                  title={t("payment.record")}
                  description={`${s.unit_code} · ${s.customer_name}`}
                  trigger={
                    <Button>
                      <HandCoins aria-hidden /> {t("payment.record")}
                    </Button>
                  }
                >
                  <PaymentForm
                    saleId={s.id}
                    amount={
                      nextOpen ? (Number(nextOpen.amount) - Number(nextOpen.paid)).toFixed(2) : undefined
                    }
                  />
                </Modal>
              )}
              {(signed || issued) && (
                <Link
                  href={`/sales/${s.id}/contract`}
                  className={buttonVariants({
                    variant: "outline",
                    className: "border-white/25 bg-white/10 text-white hover:bg-white/20",
                  })}
                >
                  <Printer aria-hidden /> {t("sales.printContract")}
                </Link>
              )}
            </div>
          </div>
        </div>
      </section>

      {s.status === "CANCELLED" && (
        <p role="status" className="rounded-md border border-border bg-muted px-4 py-3 text-sm">
          <b>{t("sales.cancelledNote")}</b> {s.cancel_reason}
        </p>
      )}
      {revoked && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-destructive/30 bg-destructive-soft px-4 py-3 text-sm"
        >
          <p>
            <b>{t("contracts.revokedNote")}</b>{" "}
            {s.unit_released_at
              ? t("contracts.unitReleasedOn", { date: formatDate(s.unit_released_at, locale) })
              : t("contracts.unitStillBlocked")}
          </p>
          {!s.unit_released_at && can(me, "contracts:revoke_approve") && (
            <Modal
              title={t("contracts.releaseUnit")}
              description={`${s.unit_code} · ${s.customer_name}`}
              trigger={
                <Button size="sm" variant="destructive-soft" className="no-print">
                  <LockKeyhole aria-hidden /> {t("contracts.releaseUnit")}
                </Button>
              }
            >
              <ActionForm
                action={releaseSaleUnit}
                submitLabel={t("contracts.releaseUnit")}
                submitVariant="destructive"
              >
                <input type="hidden" name="id" value={s.id} />
                <p className="text-sm text-muted-foreground">{t("contracts.releaseHint")}</p>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" name="refunds_settled" className="size-4 accent-[var(--primary)]" />
                  {t("contracts.refundsSettled")}
                </label>
                <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                  <Textarea name="reason" required minLength={3} />
                </Field>
              </ActionForm>
            </Modal>
          )}
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle id="payment-schedule">{t("sales.installmentPlan")}</CardTitle>
              <CardDescription>{t("sales.installmentHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <Table label={t("sales.installmentPlan")}>
              <THead>
                <tr>
                  <Th>#</Th>
                  <Th>{t("payment.dueDate")}</Th>
                  {methodCols.map((m) => (
                    <Th key={m} className="text-right">
                      {t(`payment.${m}`)}
                    </Th>
                  ))}
                  <Th className="min-w-32">{t("payment.paid")}</Th>
                  <Th>{t("common.status")}</Th>
                  {canPay && <Th className="sr-only">{t("common.actions")}</Th>}
                </tr>
              </THead>
              <tbody>
                {s.installments.map((i) => {
                  const balance = Number(i.amount) - Number(i.paid);
                  const late = i.days_overdue > 0;
                  return (
                    <Tr key={i.id} className={cn(late && "bg-destructive-soft/40")}>
                      <Td className="tabular text-muted-foreground">{i.seq}</Td>
                      <Td className="whitespace-nowrap">
                        {formatDate(i.due_date, locale)}
                        {late && (
                          <span className="block text-[11px] font-semibold text-destructive">
                            {t("payment.daysLate", { count: i.days_overdue })}
                          </span>
                        )}
                      </Td>
                      {methodCols.map((m) => (
                        <Td
                          key={m}
                          numeric
                          className={cn(
                            "font-semibold",
                            i.status === "CANCELLED" && "text-muted-foreground line-through",
                          )}
                        >
                          {i.planned_method === m ? formatEuro(i.amount, locale) : ""}
                          {i.planned_method === m && i.description && (
                            <span className="block text-[11px] font-normal text-muted-foreground">
                              {i.description}
                            </span>
                          )}
                        </Td>
                      ))}
                      <Td>
                        <div className="flex items-center gap-2">
                          <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                            <span
                              className="block h-full rounded-full bg-series-1"
                              style={{ width: `${pct(Number(i.paid), Number(i.amount))}%` }}
                            />
                          </span>
                          <span className="tabular text-[11px]">{formatEuro(i.paid, locale)}</span>
                        </div>
                      </Td>
                      <Td>
                        <Badge status={late ? "OVERDUE" : i.status}>
                          {t(`status.${late ? "OVERDUE" : i.status}`)}
                        </Badge>
                      </Td>
                      {canPay && (
                        <Td className="text-right">
                          {balance > 0 &&
                            i.status !== "CANCELLED" &&
                            i.planned_method === "CLEARING" &&
                            can(me, "clearing:settle") && (
                              <Modal
                                title={t("clearing.settleInstallment")}
                                description={`#${i.seq} · ${formatEuro(balance, locale)}`}
                                trigger={
                                  <Button size="sm" variant="soft">
                                    <Handshake aria-hidden /> {t("clearing.settle")}
                                  </Button>
                                }
                              >
                                <ActionForm
                                  action={settleClearingInstallment}
                                  submitLabel={t("clearing.settle")}
                                >
                                  <input type="hidden" name="id" value={i.id} />
                                  <p className="text-sm text-muted-foreground">{t("clearing.settleHint")}</p>
                                  <Field label={t("clearing.reference")} required>
                                    <Input name="reference" required minLength={2} maxLength={64} />
                                  </Field>
                                  <Field label={t("payment.note")}>
                                    <Textarea name="note" maxLength={1000} />
                                  </Field>
                                </ActionForm>
                              </Modal>
                            )}
                          {balance > 0 && i.status !== "CANCELLED" && i.planned_method !== "CLEARING" && (
                            <Modal
                              title={t("payment.record")}
                              description={`#${i.seq} · ${formatDate(i.due_date, locale)}`}
                              trigger={
                                <Button size="sm" variant="soft">
                                  {t("payment.pay")}
                                </Button>
                              }
                            >
                              <PaymentForm
                                saleId={s.id}
                                installmentId={i.id}
                                amount={balance.toFixed(2)}
                                method={i.planned_method === "CASH" ? "CASH" : "BANK"}
                              />
                            </Modal>
                          )}
                        </Td>
                      )}
                    </Tr>
                  );
                })}
              </tbody>
              <tfoot className="bg-muted/60 text-[13px]">
                <tr className="border-t border-border">
                  <th scope="row" colSpan={2} className="px-3 py-2.5 text-left font-bold">
                    {t("terms.totals")}
                  </th>
                  {methodCols.map((m) => (
                    <Td key={m} numeric className="font-bold">
                      {formatEuro(totals[m] / 100, locale)}
                    </Td>
                  ))}
                  <Td colSpan={canPay ? 3 : 2} className="text-right text-xs">
                    <span className="text-muted-foreground">{t("terms.grandTotal")}</span>{" "}
                    <b className="tabular text-[13px]">{formatEuro(totals.total / 100, locale)}</b>
                  </Td>
                </tr>
              </tfoot>
            </Table>
          </CardContent>
        </Card>

        <div className="grid content-start gap-5">
          <Card>
            <CardHeader>
              <CardTitle>{t("sales.contract")}</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {s.contracts.length === 0 && (
                <p className="text-sm text-muted-foreground">{t("sales.noContract")}</p>
              )}
              <ul className="grid gap-2">
                {s.contracts.map((c) => (
                  <li
                    key={c.id}
                    className={cn(
                      "grid gap-2 rounded-md border border-border px-3 py-2",
                      ["VOID", "SUPERSEDED", "CANCELLED"].includes(c.status) && "opacity-60",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span>
                        <b className="block text-sm">{c.number}</b>
                        <small className="text-muted-foreground">
                          {t(`contracts.types.${c.contract_type ?? "PROMISE"}`)} · v{c.version} ·{" "}
                          {c.locale.toUpperCase()} · {formatDateTime(c.signed_at ?? c.issued_at, locale)}
                        </small>
                        {(c.rep_number || c.kol_number) && (
                          <small className="block font-semibold">
                            {t("contracts.rep")} {c.rep_number ?? "—"} · {t("contracts.kol")}{" "}
                            {c.kol_number ?? "—"}
                            {c.notarized_on && ` · ${formatDate(c.notarized_on, locale)}`}
                          </small>
                        )}
                        {c.reason && <small className="block text-muted-foreground italic">{c.reason}</small>}
                      </span>
                      <Badge status={c.status}>{t(`status.${c.status}`)}</Badge>
                    </div>
                    <ContractActions c={c} me={me} all={s.contracts} saleStatus={s.status} />
                  </li>
                ))}
              </ul>
              <div className="no-print flex flex-wrap gap-2">
                {open && !signed && can(me, "contracts:generate") && (
                  <Modal
                    title={t("sales.generateContract")}
                    description={t("sales.generateHint")}
                    trigger={
                      <Button variant="outline" size="sm">
                        <FilePlus2 aria-hidden />{" "}
                        {issued ? t("sales.newVersion") : t("sales.generateContract")}
                      </Button>
                    }
                  >
                    <ActionForm action={generateContract} submitLabel={t("sales.generateContract")}>
                      <input type="hidden" name="id" value={s.id} />
                      <Field label={t("sales.contractLanguage")}>
                        <Select name="locale" defaultValue={locale}>
                          <option value="sq">Shqip</option>
                          <option value="en">English</option>
                        </Select>
                      </Field>
                    </ActionForm>
                  </Modal>
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("terms.title")}</CardTitle>
            </CardHeader>
            <CardContent>
              <DefinitionList
                items={[
                  [t("terms.contractArea"), formatArea(s.contract_area ?? s.unit.gross_area, locale)],
                  [t("terms.listPpm2"), s.list_price_per_m2 ? formatEuro(s.list_price_per_m2, locale) : "—"],
                  [
                    t("terms.negotiatedPpm2"),
                    s.negotiated_price_per_m2 ? formatEuro(s.negotiated_price_per_m2, locale) : "—",
                  ],
                  [t("terms.agreementTotal"), formatEuro(s.final_price, locale)],
                  [t("sales.discount"), formatEuro(s.discount, locale)],
                  [
                    t("terms.settlement"),
                    s.settlement_method ? t(`terms.methods.${s.settlement_method}`) : "—",
                  ],
                  [t("payment.BANK"), formatEuro(s.planned_bank_amount, locale)],
                  [t("payment.CASH"), formatEuro(s.planned_cash_amount, locale)],
                  [t("payment.CLEARING"), formatEuro(s.planned_clearing_amount, locale)],
                ]}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("sales.parties")}</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              <DefinitionList
                items={[
                  [
                    t("common.customer"),
                    <Link key="c" href={`/customers/${s.customer_id}`} className="hover:text-primary">
                      {s.customer.name}
                    </Link>,
                  ],
                  [t("customers.idNumber"), s.customer.id_number ?? "—"],
                  [t("customers.phone"), s.customer.phone ?? "—"],
                  [
                    t("inventory.unit"),
                    <Link key="u" href={`/inventory/${s.unit_id}`} className="hover:text-primary">
                      {s.unit.code}
                    </Link>,
                  ],
                  [t("inventory.area"), formatArea(s.unit.gross_area, locale)],
                  [t("sales.listPrice"), formatEuro(s.list_price, locale)],
                  [t("sales.agent"), s.agent_name ?? "—"],
                ]}
              />
              {open && can(me, "sales:cancel") && (
                <Modal
                  title={t("sales.cancel")}
                  description={t("sales.cancelHint")}
                  trigger={
                    <Button variant="destructive-soft" size="sm" className="no-print justify-self-start">
                      <Ban aria-hidden /> {t("sales.cancel")}
                    </Button>
                  }
                >
                  <ActionForm action={cancelSale} submitLabel={t("sales.cancel")} submitVariant="destructive">
                    <input type="hidden" name="id" value={s.id} />
                    <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                      <Textarea name="reason" required minLength={3} />
                    </Field>
                  </ActionForm>
                </Modal>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>{t("payment.receipts")}</CardTitle>
            <CardDescription>{t("payment.receiptsHint")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {s.receipts.length === 0 ? (
            <EmptyState icon={HandCoins} title={t("payment.none")} />
          ) : (
            <Table label={t("payment.receipts")}>
              <THead>
                <tr>
                  <Th>{t("payment.receivedOn")}</Th>
                  <Th>{t("payment.type")}</Th>
                  <Th>{t("sales.method")}</Th>
                  <Th>{t("payment.reference")}</Th>
                  <Th className="text-right">{t("payment.amount")}</Th>
                  <Th>{t("payment.recordedBy")}</Th>
                  <Th className="sr-only">{t("common.actions")}</Th>
                </tr>
              </THead>
              <tbody>
                {s.receipts.map((r) => (
                  <Tr key={r.id} className={cn(r.reversed && "opacity-55")}>
                    <Td className="whitespace-nowrap">{formatDate(r.received_on, locale)}</Td>
                    <Td>
                      <Badge status={r.kind}>{t(`payment.${r.kind}`)}</Badge>
                    </Td>
                    <Td>{t(`payment.${r.method}`)}</Td>
                    <Td className="text-muted-foreground">{r.bank_reference ?? r.note ?? "—"}</Td>
                    <Td
                      numeric
                      className={cn(
                        "font-semibold",
                        r.kind === "REVERSAL" && "text-destructive",
                        r.reversed && "line-through",
                      )}
                    >
                      {r.kind === "REVERSAL" ? "−" : ""}
                      {formatEuro(r.amount, locale)}
                    </Td>
                    <Td className="text-muted-foreground">{r.recorded_by_name ?? "—"}</Td>
                    <Td className="text-right">
                      {r.kind === "PAYMENT" && !r.reversed && can(me, "payments:correct") && (
                        <Modal
                          title={t("payment.reverse")}
                          description={`${formatEuro(r.amount, locale)} · ${formatDate(r.received_on, locale)}`}
                          trigger={
                            <Button size="sm" variant="ghost">
                              <Undo2 aria-hidden /> {t("payment.reverse")}
                            </Button>
                          }
                        >
                          <ActionForm
                            action={reverseReceipt}
                            submitLabel={t("payment.reverse")}
                            submitVariant="destructive"
                          >
                            <input type="hidden" name="id" value={r.id} />
                            <p className="text-sm text-muted-foreground">{t("payment.reverseHint")}</p>
                            <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                              <Textarea name="reason" required minLength={3} />
                            </Field>
                          </ActionForm>
                        </Modal>
                      )}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        <DocumentsPanel
          owner={{ sale_id: s.id }}
          defaultType="PROMISE_CONTRACT"
          contracts={s.contracts.map((c) => ({ id: c.id, number: c.number }))}
        />
        <NotesPanel entityType="sale" entityId={s.id} />
      </div>
    </div>
  );
}
