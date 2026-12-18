import { AlarmClock, FileSignature, HandCoins, Plus, Search, Wallet } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { ExportLink } from "@/components/export-link";
import { Link } from "@/i18n/navigation";
import { api, type Project, type SaleRow } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDate, formatEuro, localized, pct } from "@/lib/utils";

const TABS = ["all", "DRAFT", "CONTRACTED", "COMPLETED", "CANCELLED"] as const;

export default async function SalesPage({ params, searchParams }: PageProps<"/[locale]/sales">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("sales");
  if (denied) return denied;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const [t, me, all, projects] = await Promise.all([
    getTranslations(),
    getMe(),
    api<SaleRow[]>("/sales"),
    api<Project[]>("/projects"),
  ]);
  const tab = TABS.find((x) => x === one("status")) ?? "all";
  const q = one("q").toLowerCase();
  const project = one("project");
  const rows = all.filter(
    (s) =>
      (tab === "all" || s.status === tab) &&
      (!project || s.project_id === project) &&
      (!q ||
        [s.unit_code, s.customer_name, s.contract_number ?? ""].some((v) => v.toLowerCase().includes(q))),
  );
  const live = all.filter((s) => s.status !== "CANCELLED");
  const sum = (xs: SaleRow[], k: keyof SaleRow) => xs.reduce((a, s) => a + Number(s[k]), 0);
  const href = (status: string) => {
    const p = new URLSearchParams({ status, q: one("q"), project });
    for (const [k, v] of [...p.entries()]) if (!v || v === "all") p.delete(k);
    return `/sales${p.size ? `?${p}` : ""}`;
  };

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("sales.eyebrow")}
        title={t("sales.title")}
        description={t("sales.subtitle")}
        actions={
          <>
            <ExportLink kind="sales" variant="outline" label={t("common.exportCsv")} />
            {can(me, "sales:create") && (
              <Link href="/sales/new" className={buttonVariants({ size: "sm" })}>
                <Plus aria-hidden /> {t("sales.new")}
              </Link>
            )}
          </>
        }
      />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={FileSignature}
          label={t("sales.contractedValue")}
          value={formatEuro(sum(live, "final_price"), locale)}
          note={t("sales.count", { count: live.length })}
        />
        <StatCard
          icon={HandCoins}
          label={t("sales.collected")}
          value={formatEuro(sum(live, "collected"), locale)}
          note={`${pct(sum(live, "collected"), sum(live, "final_price"))}%`}
        />
        <StatCard
          icon={Wallet}
          tone="info"
          label={t("sales.outstanding")}
          value={formatEuro(sum(live, "outstanding"), locale)}
        />
        <StatCard
          icon={AlarmClock}
          tone="danger"
          label={t("sales.overdue")}
          value={formatEuro(sum(live, "overdue"), locale)}
          note={t("sales.overdueSales", { count: live.filter((s) => Number(s.overdue) > 0).length })}
        />
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <LinkTabs
          label={t("sales.filterStatus")}
          active={tab}
          tabs={TABS.map((k) => ({
            key: k,
            label: k === "all" ? t("common.all") : t(`status.${k}`),
            href: href(k),
            count: k === "all" ? all.length : all.filter((s) => s.status === k).length,
          }))}
        />
        <FilterForm action={`/${locale}/sales`}>
          {tab !== "all" && <input type="hidden" name="status" value={tab} />}
          <Field label={<span className="sr-only">{t("inventory.project")}</span>}>
            <Lookup
              name="project"
              defaultValue={project}
              className="min-w-48"
              inputClassName="h-9"
              aria-label={t("inventory.project")}
              emptyOption={t("common.allProjects")}
              options={projects.map((p) => ({
                value: p.id,
                label: localized(p.name, locale),
                keywords: [p.code],
              }))}
            />
          </Field>
          <Field label={<span className="sr-only">{t("common.search")}</span>}>
            <span className="relative">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden
              />
              <Input
                name="q"
                type="search"
                defaultValue={one("q")}
                placeholder={t("sales.searchPlaceholder")}
                className="h-9 w-64 pl-9"
              />
            </span>
          </Field>
        </FilterForm>
      </div>

      {rows.length === 0 ? (
        <EmptyState icon={FileSignature} title={t("sales.empty")} description={t("sales.emptyHint")} />
      ) : (
        <Table label={t("sales.title")}>
          <THead>
            <tr>
              <Th>{t("inventory.unit")}</Th>
              <Th>{t("common.customer")}</Th>
              <Th className="text-right">{t("sales.price")}</Th>
              <Th className="min-w-40">{t("sales.collected")}</Th>
              <Th className="text-right">{t("sales.outstanding")}</Th>
              <Th>{t("sales.nextDue")}</Th>
              <Th>{t("sales.contract")}</Th>
              <Th>{t("common.status")}</Th>
            </tr>
          </THead>
          <tbody>
            {rows.map((s) => {
              const p = pct(Number(s.collected), Number(s.final_price));
              return (
                <Tr key={s.id}>
                  <Td>
                    <Link href={`/sales/${s.id}`} className="font-bold hover:text-primary">
                      {s.unit_code}
                    </Link>
                    <span className="block text-[11px] text-muted-foreground">{s.project_code}</span>
                  </Td>
                  <Td>
                    <Link href={`/customers/${s.customer_id}`} className="font-medium hover:text-primary">
                      {s.customer_name}
                    </Link>
                    <span className="block text-[11px] text-muted-foreground">
                      {formatDate(s.created_at, locale)}
                    </span>
                  </Td>
                  <Td numeric className="font-semibold">
                    {formatEuro(s.final_price, locale)}
                    {Number(s.discount) > 0 && (
                      <span className="block text-[11px] font-normal text-muted-foreground">
                        −{formatEuro(s.discount, locale)}
                      </span>
                    )}
                  </Td>
                  <Td>
                    <div className="flex items-center gap-2">
                      <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                        <span className="block h-full rounded-full bg-series-1" style={{ width: `${p}%` }} />
                      </span>
                      <span className="tabular w-9 text-right text-[11px] font-semibold">{p}%</span>
                    </div>
                  </Td>
                  <Td numeric>
                    {formatEuro(s.outstanding, locale)}
                    {Number(s.overdue) > 0 && (
                      <span className="block text-[11px] font-semibold text-destructive">
                        {t("sales.overdueShort", { amount: formatEuro(s.overdue, locale) })}
                      </span>
                    )}
                  </Td>
                  <Td className="whitespace-nowrap">{formatDate(s.next_due_date, locale)}</Td>
                  <Td>
                    {s.contract_status ? (
                      <Badge status={s.contract_status}>{t(`status.${s.contract_status}`)}</Badge>
                    ) : (
                      "—"
                    )}
                  </Td>
                  <Td>
                    <Badge status={s.status}>{t(`status.${s.status}`)}</Badge>
                  </Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </div>
  );
}
