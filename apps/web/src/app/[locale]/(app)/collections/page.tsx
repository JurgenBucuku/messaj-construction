import { AlarmClock, BellRing, CalendarDays, CheckCheck, HandCoins, Inbox, Undo2 } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notificationHref, notificationText, requestTitle } from "@/components/shell/notifications";
import { PaymentForm } from "@/components/payment-form";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, Textarea } from "@/components/ui/form";
import { EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { ExportLink } from "@/components/export-link";
import { ForecastView } from "./forecast";
import { Link } from "@/i18n/navigation";
import { markAllRead, reverseReceipt, runReminders } from "@/lib/actions";
import { api, type AppNotification, type InstallmentRow, type ReceiptLine } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { methodTotals, type PayMethod } from "@/lib/terms";
import { cn, formatDate, formatDateTime, formatEuro, todayIso } from "@/lib/utils";

const TABS = ["overdue", "today", "month", "upcoming", "forecast", "receipts", "notifications"] as const;
type Tab = (typeof TABS)[number];

export default async function CollectionsPage({ params, searchParams }: PageProps<"/[locale]/collections">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("collections");
  if (denied) return denied;
  const sp = await searchParams;
  const tab: Tab = TABS.find((x) => x === sp.tab) ?? "overdue";
  const [t, me, installments, receipts, notifications] = await Promise.all([
    getTranslations(),
    getMe(),
    api<InstallmentRow[]>("/installments"),
    api<ReceiptLine[]>("/receipts?limit=100"),
    api<AppNotification[]>("/notifications?limit=100"),
  ]);
  const today = todayIso();
  const month = today.slice(0, 7);
  const groups: Record<string, InstallmentRow[]> = {
    overdue: installments.filter((i) => i.days_overdue > 0),
    today: installments.filter((i) => i.due_date === today),
    month: installments.filter((i) => i.due_date.startsWith(month)),
    upcoming: installments.filter((i) => i.due_date >= today),
  };
  const sum = (xs: InstallmentRow[]) => xs.reduce((a, i) => a + Number(i.balance), 0);
  const collectedMonth = receipts
    .filter((r) => r.received_on.startsWith(month))
    .reduce((a, r) => a + (r.kind === "PAYMENT" ? 1 : -1) * Number(r.amount), 0);
  const canPay = can(me, "payments:record");
  const rows = tab in groups ? groups[tab] : [];
  const totals = methodTotals(rows);
  const methodCols: PayMethod[] = totals.CLEARING > 0 ? ["BANK", "CASH", "CLEARING"] : ["BANK", "CASH"];
  const sumOf = (key: "paid" | "balance") => rows.reduce((a, i) => a + Number(i[key]), 0);
  const unread = notifications.filter((n) => !n.read_at).length;

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("collections.eyebrow")}
        title={t("collections.title")}
        description={t("collections.subtitle")}
        actions={
          <>
            <ExportLink kind="installments" variant="outline" label={t("common.exportCsv")} />
            {canPay && (
              <ActionForm
                action={runReminders}
                submitLabel={
                  <>
                    <BellRing aria-hidden /> {t("collections.runReminders")}
                  </>
                }
                inline
              />
            )}
          </>
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={AlarmClock}
          tone="danger"
          label={t("collections.overdue")}
          value={formatEuro(sum(groups.overdue), locale)}
          note={t("collections.items", { count: groups.overdue.length })}
        />
        <StatCard
          icon={CalendarDays}
          tone="warning"
          label={t("collections.today")}
          value={formatEuro(sum(groups.today), locale)}
          note={t("collections.items", { count: groups.today.length })}
        />
        <StatCard
          icon={CalendarDays}
          tone="info"
          label={t("collections.month")}
          value={formatEuro(sum(groups.month), locale)}
          note={t("collections.items", { count: groups.month.length })}
        />
        <StatCard
          icon={HandCoins}
          label={t("collections.collectedMonth")}
          value={formatEuro(collectedMonth, locale)}
        />
      </div>

      <LinkTabs
        label={t("collections.title")}
        active={tab}
        tabs={TABS.map((k) => ({
          key: k,
          label: t(`collections.tab.${k}`),
          href: `/collections?tab=${k}`,
          count:
            k === "receipts" || k === "forecast"
              ? undefined
              : k === "notifications"
                ? unread
                : groups[k].length,
        }))}
      />

      {tab === "forecast" ? (
        <ForecastView
          locale={locale}
          period={typeof sp.period === "string" ? sp.period : "current_month"}
          from={typeof sp.from === "string" ? sp.from : ""}
          to={typeof sp.to === "string" ? sp.to : ""}
          project={typeof sp.project === "string" ? sp.project : ""}
        />
      ) : tab === "receipts" ? (
        <ReceiptsTable receipts={receipts} canCorrect={can(me, "payments:correct")} locale={locale} t={t} />
      ) : tab === "notifications" ? (
        <Card>
          <CardContent className="grid gap-3 pt-5">
            <div className="flex justify-end">
              {unread > 0 && (
                <ActionForm
                  action={markAllRead}
                  submitLabel={
                    <>
                      <CheckCheck aria-hidden /> {t("notifications.markAll")}
                    </>
                  }
                  submitVariant="outline"
                  inline
                />
              )}
            </div>
            {notifications.length === 0 ? (
              <EmptyState
                icon={Inbox}
                title={t("notifications.empty")}
                description={t("notifications.emptyHint")}
              />
            ) : (
              <ul className="divide-y divide-border">
                {notifications.map((n) => {
                  const href = notificationHref(n);
                  const subject = requestTitle(n, (k) => t(`requests.${k}`));
                  return (
                    <li key={n.id} className={cn("flex items-start gap-3 py-3", !n.read_at && "font-medium")}>
                      <span
                        className={cn(
                          "mt-1.5 size-2 shrink-0 rounded-full",
                          n.read_at ? "bg-border" : "bg-primary",
                        )}
                        aria-hidden
                      />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm">
                          <b>{t(`notifications.kind.${n.kind}`)}</b>
                          {subject && <> · {subject}</>} ·{" "}
                          <span className="text-muted-foreground">{notificationText(n, locale)}</span>
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {formatDateTime(n.created_at, locale)}
                        </p>
                      </div>
                      {href && (
                        <Link
                          href={href}
                          className="text-xs font-semibold text-primary dark:text-secondary-foreground"
                        >
                          {t("common.open")} →
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : groups[tab].length === 0 ? (
        <EmptyState
          icon={CheckCheck}
          title={t("collections.allClear")}
          description={t("collections.allClearHint")}
        />
      ) : (
        <Table label={t(`collections.tab.${tab}`)}>
          <THead>
            <tr>
              <Th>{t("payment.dueDate")}</Th>
              <Th>{t("common.customer")}</Th>
              <Th>{t("inventory.unit")}</Th>
              {methodCols.map((m) => (
                <Th key={m} className="text-right">
                  {t(`payment.${m}`)}
                </Th>
              ))}
              <Th className="text-right">{t("payment.paid")}</Th>
              <Th className="text-right">{t("payment.balance")}</Th>
              <Th>{t("common.status")}</Th>
              {canPay && <Th className="sr-only">{t("common.actions")}</Th>}
            </tr>
          </THead>
          <tbody>
            {groups[tab].map((i) => (
              <Tr key={i.id} className={cn(i.days_overdue > 30 && "bg-destructive-soft/40")}>
                <Td className="whitespace-nowrap">
                  {formatDate(i.due_date, locale)}
                  {i.days_overdue > 0 && (
                    <span className="block text-[11px] font-semibold text-destructive">
                      {t("payment.daysLate", { count: i.days_overdue })}
                    </span>
                  )}
                </Td>
                <Td>
                  <Link href={`/customers/${i.customer_id}`} className="font-medium hover:text-primary">
                    {i.customer_name}
                  </Link>
                </Td>
                <Td>
                  <Link href={`/sales/${i.sale_id}`} className="font-semibold hover:text-primary">
                    {i.project_code} · {i.unit_code}
                  </Link>
                  <span className="block text-[11px] text-muted-foreground">#{i.seq}</span>
                </Td>
                {methodCols.map((m) => (
                  <Td key={m} numeric>
                    {i.planned_method === m ? formatEuro(i.amount, locale) : ""}
                  </Td>
                ))}
                <Td numeric className="text-muted-foreground">
                  {formatEuro(i.paid, locale)}
                </Td>
                <Td numeric className="font-bold">
                  {formatEuro(i.balance, locale)}
                </Td>
                <Td>
                  <Badge status={i.days_overdue > 0 ? "OVERDUE" : i.status}>
                    {t(`status.${i.days_overdue > 0 ? "OVERDUE" : i.status}`)}
                  </Badge>
                </Td>
                {canPay && (
                  <Td className="text-right">
                    {i.planned_method === "CLEARING" ? (
                      <Link
                        href={`/sales/${i.sale_id}`}
                        className="text-xs font-semibold text-muted-foreground hover:text-primary"
                      >
                        {t("clearing.settleOnSale")}
                      </Link>
                    ) : (
                      <Modal
                        title={t("payment.record")}
                        description={`${i.customer_name} · ${i.unit_code} · #${i.seq}`}
                        trigger={
                          <Button size="sm" variant="soft">
                            <HandCoins aria-hidden /> {t("payment.pay")}
                          </Button>
                        }
                      >
                        <PaymentForm
                          saleId={i.sale_id}
                          installmentId={i.id}
                          amount={i.balance}
                          method={i.planned_method === "CASH" ? "CASH" : "BANK"}
                        />
                      </Modal>
                    )}
                  </Td>
                )}
              </Tr>
            ))}
          </tbody>
          <tfoot className="bg-muted/60 text-[13px]">
            <tr className="border-t border-border">
              <th scope="row" colSpan={3} className="px-3 py-2.5 text-left font-bold">
                {t("terms.totals")}{" "}
                <span className="font-normal text-muted-foreground">
                  · {t("terms.grandTotal")}{" "}
                  <b className="tabular">{formatEuro(totals.total / 100, locale)}</b>
                </span>
              </th>
              {methodCols.map((m) => (
                <Td key={m} numeric className="font-bold">
                  {formatEuro(totals[m] / 100, locale)}
                </Td>
              ))}
              <Td numeric className="text-muted-foreground">
                {formatEuro(sumOf("paid"), locale)}
              </Td>
              <Td numeric className="font-bold">
                {formatEuro(sumOf("balance"), locale)}
              </Td>
              <Td colSpan={canPay ? 2 : 1} />
            </tr>
          </tfoot>
        </Table>
      )}
    </div>
  );
}

function ReceiptsTable({
  receipts,
  canCorrect,
  locale,
  t,
}: {
  receipts: ReceiptLine[];
  canCorrect: boolean;
  locale: string;
  t: Awaited<ReturnType<typeof getTranslations>>;
}) {
  const reversed = new Set(receipts.map((r) => r.reverses_receipt_id).filter(Boolean));
  if (receipts.length === 0) return <EmptyState icon={HandCoins} title={t("payment.none")} />;
  return (
    <Table label={t("payment.receipts")}>
      <THead>
        <tr>
          <Th>{t("payment.receivedOn")}</Th>
          <Th>{t("common.customer")}</Th>
          <Th>{t("inventory.unit")}</Th>
          <Th>{t("payment.type")}</Th>
          <Th>{t("payment.reference")}</Th>
          <Th className="text-right">{t("payment.amount")}</Th>
          <Th className="sr-only">{t("common.actions")}</Th>
        </tr>
      </THead>
      <tbody>
        {receipts.map((r) => {
          const isReversed = reversed.has(r.id);
          return (
            <Tr key={r.id} className={cn(isReversed && "opacity-55")}>
              <Td className="whitespace-nowrap">{formatDate(r.received_on, locale)}</Td>
              <Td>{r.customer_name}</Td>
              <Td>
                <Link href={`/sales/${r.sale_id}`} className="font-semibold hover:text-primary">
                  {r.project_code} · {r.unit_code}
                </Link>
              </Td>
              <Td>
                <Badge status={r.kind}>{t(`payment.${r.kind}`)}</Badge>{" "}
                <span className="text-xs text-muted-foreground">{t(`payment.${r.method}`)}</span>
              </Td>
              <Td className="text-muted-foreground">{r.bank_reference ?? r.note ?? "—"}</Td>
              <Td
                numeric
                className={cn(
                  "font-semibold",
                  r.kind === "REVERSAL" && "text-destructive",
                  isReversed && "line-through",
                )}
              >
                {r.kind === "REVERSAL" ? "−" : ""}
                {formatEuro(r.amount, locale)}
              </Td>
              <Td className="text-right">
                {canCorrect && r.kind === "PAYMENT" && !isReversed && (
                  <Modal
                    title={t("payment.reverse")}
                    description={`${formatEuro(r.amount, locale)} · ${r.customer_name}`}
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
          );
        })}
      </tbody>
    </Table>
  );
}
