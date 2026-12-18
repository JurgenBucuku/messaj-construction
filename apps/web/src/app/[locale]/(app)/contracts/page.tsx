import { ScrollText, Search } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ContractActions } from "@/components/contract-actions";
import { guardSection } from "@/components/no-access";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FilterForm } from "@/components/ui/filter-form";
import { Field, Input, Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { api, CONTRACT_STATUSES, CONTRACT_TYPES, type ContractRow, type Project } from "@/lib/api";
import { getMe } from "@/lib/session";
import { formatDate, formatEuro, localized } from "@/lib/utils";

/** Rep./Kol. contract register (FR-016): search by notarial numbers, customer, unit, project. */
export default async function ContractsPage({ params, searchParams }: PageProps<"/[locale]/contracts">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("contracts");
  if (denied) return denied;
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  const qs = new URLSearchParams();
  for (const [k, api_k] of [
    ["q", "q"],
    ["rep", "rep"],
    ["kol", "kol"],
    ["project", "project_id"],
    ["type", "contract_type"],
    ["status", "status_filter"],
  ] as const) {
    if (one(k)) qs.set(api_k, one(k));
  }
  const [t, me, rows, projects] = await Promise.all([
    getTranslations(),
    getMe(),
    api<ContractRow[]>(`/contracts?${qs}`),
    api<Project[]>("/projects"),
  ]);
  const missing = rows.filter(
    (r) => ["SIGNED", "FINALIZED"].includes(r.status) && (!r.rep_number || !r.kol_number),
  ).length;

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("contracts.eyebrow")}
        title={t("contracts.title")}
        description={t("contracts.subtitle")}
        actions={
          <a
            href={`/api/reports/contracts_register/xlsx?locale=${locale}`}
            download
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            {t("reports.xlsx")}
          </a>
        }
      />
      <Card>
        <CardContent className="pt-5">
          <FilterForm action={`/${locale}/contracts`}>
            <Field label={t("common.search")} className="min-w-56 flex-1">
              <span className="relative">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  name="q"
                  type="search"
                  defaultValue={one("q")}
                  placeholder={t("contracts.searchPlaceholder")}
                  className="pl-9"
                />
              </span>
            </Field>
            <Field label={t("contracts.rep")}>
              <Input name="rep" defaultValue={one("rep")} className="w-32" />
            </Field>
            <Field label={t("contracts.kol")}>
              <Input name="kol" defaultValue={one("kol")} className="w-28" />
            </Field>
            <Field label={t("inventory.project")}>
              <Lookup
                name="project"
                defaultValue={one("project")}
                className="min-w-40"
                emptyOption={t("common.all")}
                options={projects.map((p) => ({
                  value: p.id,
                  label: p.code,
                  description: localized(p.name, locale),
                }))}
              />
            </Field>
            <Field label={t("contracts.type")}>
              <Select name="type" defaultValue={one("type")}>
                <option value="">{t("common.all")}</option>
                {CONTRACT_TYPES.map((c) => (
                  <option key={c} value={c}>
                    {t(`contracts.types.${c}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t("common.status")}>
              <Select name="status" defaultValue={one("status")}>
                <option value="">{t("common.all")}</option>
                {CONTRACT_STATUSES.map((c) => (
                  <option key={c} value={c}>
                    {t(`status.${c}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <button type="submit" className={buttonVariants({ size: "sm" })}>
              {t("common.search")}
            </button>
            {[...qs.keys()].length > 0 && (
              <Link href="/contracts" className={buttonVariants({ variant: "ghost", size: "sm" })}>
                {t("common.clear")}
              </Link>
            )}
          </FilterForm>
          {missing > 0 && (
            <p className="mt-3 rounded-md bg-warning-soft px-3 py-2 text-xs font-semibold text-warning">
              {t("contracts.missingRepKol", { count: missing })}
            </p>
          )}
        </CardContent>
      </Card>

      {rows.length === 0 ? (
        <EmptyState icon={ScrollText} title={t("contracts.empty")} />
      ) : (
        <Table label={t("contracts.title")}>
          <THead>
            <tr>
              <Th>{t("contracts.contract")}</Th>
              <Th>{t("contracts.repKol")}</Th>
              <Th>{t("common.customer")}</Th>
              <Th>{t("inventory.unit")}</Th>
              <Th className="text-right">{t("terms.agreementTotal")}</Th>
              <Th>{t("common.status")}</Th>
              <Th className="sr-only">{t("common.actions")}</Th>
            </tr>
          </THead>
          <tbody>
            {rows.map((c) => (
              <Tr key={c.id}>
                <Td>
                  {c.sale_id ? (
                    <Link href={`/sales/${c.sale_id}`} className="font-bold hover:text-primary">
                      {c.number}
                    </Link>
                  ) : c.clearing_agreement_id ? (
                    <Link
                      href={`/clearing/${c.clearing_agreement_id}`}
                      className="font-bold hover:text-primary"
                    >
                      {c.number}
                    </Link>
                  ) : (
                    <b>{c.number}</b>
                  )}
                  <span className="block text-[11px] text-muted-foreground">
                    <Badge status={c.contract_type ?? "PROMISE"} className="mr-1">
                      {t(`contracts.types.${c.contract_type ?? "PROMISE"}`)}
                    </Badge>
                    v{c.version} · {formatDate(c.signed_at ?? c.issued_at, locale)}
                    {c.documents ? ` · ${t("contracts.docs", { count: c.documents })}` : ""}
                  </span>
                  {c.latest_note && (
                    <span
                      className="block max-w-64 truncate text-[11px] italic text-muted-foreground"
                      title={c.latest_note}
                    >
                      {c.latest_note}
                    </span>
                  )}
                </Td>
                <Td className="text-xs whitespace-nowrap">
                  <span className="block">
                    {t("contracts.rep")} <b>{c.rep_number ?? "—"}</b>
                  </span>
                  <span className="block">
                    {t("contracts.kol")} <b>{c.kol_number ?? "—"}</b>
                  </span>
                  {c.notarized_on && (
                    <span className="block text-muted-foreground">
                      {formatDate(c.notarized_on, locale)} · {c.notary_name ?? ""}
                    </span>
                  )}
                </Td>
                <Td>
                  {c.customer_id ? (
                    <Link href={`/customers/${c.customer_id}`} className="hover:text-primary">
                      {c.customer_name}
                    </Link>
                  ) : (
                    (c.clearing_number ?? "—")
                  )}
                </Td>
                <Td>
                  {c.unit_id ? (
                    <Link href={`/inventory/${c.unit_id}`} className="font-medium hover:text-primary">
                      {c.unit_code}
                    </Link>
                  ) : (
                    "—"
                  )}
                  <span className="block text-[11px] text-muted-foreground">{c.project_code}</span>
                </Td>
                <Td numeric>
                  {c.total_amount ? formatEuro(c.total_amount, locale) : "—"}
                  {c.price_per_m2 && (
                    <span className="block text-[11px] text-muted-foreground">
                      {formatEuro(c.price_per_m2, locale)}/m²
                    </span>
                  )}
                </Td>
                <Td>
                  <Badge status={c.status}>{t(`status.${c.status}`)}</Badge>
                </Td>
                <Td>
                  <ContractActions c={c} me={me} all={rows} saleStatus={c.sale_status} />
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
