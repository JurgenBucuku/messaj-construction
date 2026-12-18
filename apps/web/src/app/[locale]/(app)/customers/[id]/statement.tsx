import { AlarmClock, Banknote, FileSpreadsheet, FileText, Handshake, Landmark, Wallet } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { PrintButton } from "@/components/print-button";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LinkTabs, StatCard } from "@/components/ui/layout";
import { Lookup } from "@/components/ui/lookup";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { apiOptional, type CustomerStatement, type Project } from "@/lib/api";
import { formatArea, formatDate, formatEuro, localized } from "@/lib/utils";

const TABS = ["properties", "schedule", "payments", "contracts", "clearing", "alpha"] as const;

/**
 * Customer financial card (FR-021): every property the customer holds, collected by
 * method, clearing compensation, outstanding and overdue balances, contracts, Alpha
 * status. Sections are present only if the API returned them for this role.
 */
export async function CustomerStatementView({
  customerId,
  locale,
  tab,
  projectId,
}: {
  customerId: string;
  locale: string;
  tab: string;
  projectId: string;
}) {
  const filter = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  const [t, st, projects] = await Promise.all([
    getTranslations(),
    apiOptional<CustomerStatement>(`/customers/${customerId}/statement${filter}`),
    apiOptional<Project[]>("/projects"),
  ]);
  if (!st || !st.properties) return null;
  const active = (TABS as readonly string[]).includes(tab) ? tab : "properties";
  const T = st.totals;
  const qs = new URLSearchParams({ customer_id: customerId, locale });
  if (projectId) qs.set("project_id", projectId);

  const money = (value: string | number | null | undefined) =>
    formatEuro(value, locale, false, st.currency ?? "EUR");

  return (
    <section className="grid gap-4" aria-labelledby="statement-title">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="statement-title" className="font-display text-2xl font-medium">
            {t("statement.title")}
          </h2>
          <p className="text-sm text-muted-foreground">{t("statement.hint")}</p>
        </div>
        {T && (
          <div className="no-print flex flex-wrap gap-2">
            <a
              href={`/api/reports/customer_statement/xlsx?${qs}`}
              download
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              <FileSpreadsheet aria-hidden /> {t("reports.xlsx")}
            </a>
            <a
              href={`/api/reports/customer_statement/pdf?${qs}`}
              download
              className={buttonVariants({ variant: "outline", size: "sm" })}
            >
              <FileText aria-hidden /> {t("reports.pdf")}
            </a>
            <PrintButton label={t("reports.print")} />
          </div>
        )}
      </div>

      <form method="get" className="no-print flex flex-wrap items-end gap-3">
        <input type="hidden" name="st" value={active} />
        <label className="grid gap-1 text-sm font-medium">
          {t("inventory.project")}
          <Lookup
            name="project_id"
            defaultValue={projectId}
            className="min-w-56"
            emptyOption={t("inventory.allProjects")}
            options={(projects ?? []).map((p) => ({
              value: p.id,
              label: localized(p.name, locale),
              keywords: [p.code],
            }))}
          />
        </label>
        <button type="submit" className={buttonVariants({ variant: "outline" })}>
          {t("statement.applyProject")}
        </button>
      </form>
      {T && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <StatCard
            icon={Wallet}
            label={t("statement.contracted")}
            value={money(T.contracted_value)}
            note={t("statement.properties", { count: T.properties })}
          />
          <StatCard
            icon={Landmark}
            tone="info"
            label={t("statement.collected")}
            value={money(T.collected_total)}
            note={`${t("payment.BANK")}: ${money(T.collected_bank)} · ${t("payment.CASH")}: ${money(T.collected_cash)}`}
          />
          <StatCard
            icon={Handshake}
            tone="brand"
            label={t("statement.clearing")}
            value={money(T.clearing_compensation)}
          />
          <StatCard
            icon={Banknote}
            tone="warning"
            label={t("sales.outstanding")}
            value={money(T.outstanding)}
          />
          <StatCard icon={AlarmClock} tone="danger" label={t("sales.overdue")} value={money(T.overdue)} />
        </div>
      )}

      <LinkTabs
        label={t("statement.title")}
        active={active}
        tabs={TABS.filter((k) => {
          if (k === "payments") return !!st.payments;
          if (k === "schedule") return !!st.upcoming;
          if (k === "contracts") return !!st.contracts;
          if (k === "clearing") return (st.clearing_agreements?.length ?? 0) > 0;
          if (k === "alpha") return st.alpha !== undefined;
          return true;
        }).map((k) => ({
          key: k,
          label: t(`statement.tabs.${k}`),
          href: `/customers/${customerId}?st=${k}${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ""}`,
        }))}
      />

      <Card>
        <CardContent className="pt-5">
          {active === "properties" && (
            <Table label={t("statement.tabs.properties")}>
              <THead>
                <tr>
                  <Th>{t("inventory.unit")}</Th>
                  <Th className="text-right">{t("terms.contractArea")}</Th>
                  <Th className="text-right">{t("statement.contracted")}</Th>
                  <Th className="text-right">{t("payment.BANK")}</Th>
                  <Th className="text-right">{t("payment.CASH")}</Th>
                  <Th className="text-right">{t("payment.CLEARING")}</Th>
                  <Th className="text-right">{t("sales.outstanding")}</Th>
                  <Th className="text-right">{t("sales.overdue")}</Th>
                  <Th>{t("common.status")}</Th>
                </tr>
              </THead>
              <tbody>
                {st.properties.map((p) => (
                  <Tr key={p.sale_id}>
                    <Td>
                      <Link href={`/sales/${p.sale_id}`} className="font-bold hover:text-primary">
                        {p.unit_code}
                      </Link>
                      <span className="block text-[11px] text-muted-foreground">
                        {p.project_code} · {p.building_code} · {p.typology ?? t(`unitType.${p.unit_type}`)}
                      </span>
                    </Td>
                    <Td numeric>{formatArea(p.billable_area, locale)}</Td>
                    <Td numeric>{money(p.contracted_value)}</Td>
                    <Td numeric>{money(p.collected_bank)}</Td>
                    <Td numeric>{money(p.collected_cash)}</Td>
                    <Td numeric>{money(p.clearing)}</Td>
                    <Td numeric className="font-semibold">
                      {money(p.outstanding)}
                    </Td>
                    <Td numeric className={Number(p.overdue) > 0 ? "font-semibold text-destructive" : ""}>
                      {money(p.overdue)}
                    </Td>
                    <Td>
                      <Badge status={p.status}>{t(`status.${p.status}`)}</Badge>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}

          {active === "schedule" && (
            <div className="grid gap-5">
              {[
                ["overdue", st.overdue ?? []],
                ["upcoming", st.upcoming ?? []],
              ].map(([k, rows]) => (
                <div key={k as string}>
                  <CardHeader className="px-0">
                    <CardTitle>{t(`statement.${k}`)}</CardTitle>
                  </CardHeader>
                  {(rows as NonNullable<CustomerStatement["upcoming"]>).length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("statement.none")}</p>
                  ) : (
                    <Table label={t(`statement.${k}`)}>
                      <THead>
                        <tr>
                          <Th>{t("payment.dueDate")}</Th>
                          <Th>{t("inventory.unit")}</Th>
                          <Th>{t("sales.method")}</Th>
                          <Th className="text-right">{t("payment.amount")}</Th>
                          <Th className="text-right">{t("payment.balance")}</Th>
                        </tr>
                      </THead>
                      <tbody>
                        {(rows as NonNullable<CustomerStatement["upcoming"]>).map((i) => (
                          <Tr key={`${i.sale_id}-${i.seq}`}>
                            <Td className="whitespace-nowrap">
                              {formatDate(i.due_date, locale)}
                              {i.days_overdue > 0 && (
                                <span className="block text-[11px] font-semibold text-destructive">
                                  {t("payment.daysLate", { count: i.days_overdue })}
                                </span>
                              )}
                            </Td>
                            <Td>
                              {i.unit_code} · #{i.seq}
                            </Td>
                            <Td>{t(`payment.${i.method}`)}</Td>
                            <Td numeric>{money(i.amount)}</Td>
                            <Td numeric className="font-semibold">
                              {money(i.balance)}
                            </Td>
                          </Tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </div>
              ))}
            </div>
          )}

          {active === "payments" && (
            <Table label={t("statement.tabs.payments")}>
              <THead>
                <tr>
                  <Th>{t("payment.receivedOn")}</Th>
                  <Th>{t("inventory.unit")}</Th>
                  <Th>{t("payment.type")}</Th>
                  <Th>{t("sales.method")}</Th>
                  <Th>{t("payment.reference")}</Th>
                  <Th className="text-right">{t("payment.amount")}</Th>
                </tr>
              </THead>
              <tbody>
                {(st.payments ?? []).map((p) => (
                  <Tr key={p.id}>
                    <Td className="whitespace-nowrap">{formatDate(p.received_on, locale)}</Td>
                    <Td>{p.unit_code}</Td>
                    <Td>
                      <Badge status={p.kind}>{t(`payment.${p.kind}`)}</Badge>
                    </Td>
                    <Td>{t(`payment.${p.method}`)}</Td>
                    <Td className="text-muted-foreground">{p.reference ?? "—"}</Td>
                    <Td numeric className={p.kind === "REVERSAL" ? "text-destructive" : "font-semibold"}>
                      {money(p.amount)}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}

          {active === "contracts" && (
            <Table label={t("statement.tabs.contracts")}>
              <THead>
                <tr>
                  <Th>{t("contracts.contract")}</Th>
                  <Th>{t("contracts.repKol")}</Th>
                  <Th>{t("inventory.unit")}</Th>
                  <Th className="text-right">{t("terms.agreementTotal")}</Th>
                  <Th>{t("common.status")}</Th>
                </tr>
              </THead>
              <tbody>
                {(st.contracts ?? []).map((c) => (
                  <Tr key={c.id}>
                    <Td>
                      {c.sale_id ? (
                        <Link href={`/sales/${c.sale_id}`} className="font-bold hover:text-primary">
                          {c.number}
                        </Link>
                      ) : (
                        <b>{c.number}</b>
                      )}
                      <span className="block text-[11px] text-muted-foreground">
                        {t(`contracts.types.${c.contract_type ?? "PROMISE"}`)}
                      </span>
                    </Td>
                    <Td className="text-xs">
                      {c.rep_number ?? "—"} / {c.kol_number ?? "—"}
                    </Td>
                    <Td>{c.unit_code ?? "—"}</Td>
                    <Td numeric>{c.total_amount ? money(c.total_amount) : "—"}</Td>
                    <Td>
                      <Badge status={c.status}>{t(`status.${c.status}`)}</Badge>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}

          {active === "clearing" && (
            <Table label={t("statement.tabs.clearing")}>
              <THead>
                <tr>
                  <Th>{t("clearing.number")}</Th>
                  <Th className="text-right">{t("clearing.propertyValue")}</Th>
                  <Th className="text-right">{t("clearing.compensationValue")}</Th>
                  <Th className="text-right">{t("clearing.compensationSettled")}</Th>
                  <Th className="text-right">{t("clearing.difference")}</Th>
                  <Th>{t("common.status")}</Th>
                </tr>
              </THead>
              <tbody>
                {(st.clearing_agreements ?? []).map((a) => (
                  <Tr key={a.id}>
                    <Td>
                      <Link href={`/clearing/${a.id}`} className="font-bold hover:text-primary">
                        {a.number}
                      </Link>
                    </Td>
                    <Td numeric>{money(a.property_value)}</Td>
                    <Td numeric>{money(a.compensation_value)}</Td>
                    <Td numeric>{money(a.compensation_settled)}</Td>
                    <Td numeric>{money(a.difference)}</Td>
                    <Td>
                      <Badge status={a.status}>{t(`status.${a.status}`)}</Badge>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}

          {active === "alpha" && (
            <div className="grid gap-2 text-sm">
              <CardDescription>{t("statement.alphaHint")}</CardDescription>
              {st.alpha ? (
                <dl className="grid grid-cols-[minmax(0,auto)_1fr] gap-x-6 gap-y-2">
                  {Object.entries(st.alpha)
                    .filter(([, v]) => v === null || ["string", "number", "boolean"].includes(typeof v))
                    .map(([k, v]) => (
                      <div key={k} className="contents">
                        <dt className="text-muted-foreground">
                          {t.has(`statement.alpha.${k}`) ? t(`statement.alpha.${k}`) : k}
                        </dt>
                        <dd className="font-semibold">{v === null ? "—" : String(v)}</dd>
                      </div>
                    ))}
                </dl>
              ) : (
                <p className="text-muted-foreground">{t("statement.alphaNone")}</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
