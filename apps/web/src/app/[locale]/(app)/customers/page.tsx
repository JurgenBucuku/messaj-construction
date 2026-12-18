import { Search, UserPlus, Users } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CustomerFields } from "@/components/customer-fields";
import { ActionForm } from "@/components/ui/action-form";
import { Button } from "@/components/ui/button";
import { FilterForm } from "@/components/ui/filter-form";
import { Input } from "@/components/ui/form";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { ExportLink } from "@/components/export-link";
import { Link } from "@/i18n/navigation";
import { createCustomer } from "@/lib/actions";
import { api, type CustomerRow } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDate, formatEuro } from "@/lib/utils";

export default async function CustomersPage({ params, searchParams }: PageProps<"/[locale]/customers">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("customers");
  if (denied) return denied;
  const sp = await searchParams;
  const q = typeof sp.q === "string" ? sp.q : "";
  const [t, me, rows] = await Promise.all([
    getTranslations(),
    getMe(),
    api<CustomerRow[]>(`/customers${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  ]);

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("customers.eyebrow")}
        title={t("customers.title")}
        description={t("customers.subtitle")}
        actions={
          <>
            <ExportLink kind="customers" variant="outline" label={t("common.exportCsv")} />
            {can(me, "customers:write") && (
              <Modal
                wide
                title={t("customers.new")}
                trigger={
                  <Button size="sm">
                    <UserPlus aria-hidden /> {t("customers.new")}
                  </Button>
                }
              >
                <ActionForm action={createCustomer} submitLabel={t("common.save")}>
                  <input type="hidden" name="open" value="1" />
                  <CustomerFields />
                </ActionForm>
              </Modal>
            )}
          </>
        }
      />
      <FilterForm action={`/${locale}/customers`}>
        <span className="relative w-full max-w-md">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden
          />
          <Input
            name="q"
            type="search"
            defaultValue={q}
            placeholder={t("customers.searchPlaceholder")}
            aria-label={t("common.search")}
            className="pl-9"
          />
        </span>
      </FilterForm>

      {rows.length === 0 ? (
        <EmptyState icon={Users} title={t("customers.empty")} description={t("customers.emptyHint")} />
      ) : (
        <Table label={t("customers.title")}>
          <THead>
            <tr>
              <Th>{t("customers.name")}</Th>
              <Th>{t("customers.contact")}</Th>
              <Th className="text-right">{t("customers.reservations")}</Th>
              <Th className="text-right">{t("customers.purchases")}</Th>
              <Th className="text-right">{t("customers.value")}</Th>
              <Th>{t("customers.since")}</Th>
            </tr>
          </THead>
          <tbody>
            {rows.map((c) => (
              <Tr key={c.id}>
                <Td>
                  <Link
                    href={`/customers/${c.id}`}
                    className="flex items-center gap-3 font-semibold hover:text-primary"
                  >
                    <span className="grid size-8 shrink-0 place-items-center rounded-full bg-secondary text-[11px] font-bold text-secondary-foreground">
                      {c.display_name
                        .split(" ")
                        .map((p) => p[0])
                        .slice(0, 2)
                        .join("")
                        .toUpperCase()}
                    </span>
                    {c.display_name}
                  </Link>
                </Td>
                <Td className="text-muted-foreground">
                  <span className="block">{c.phone ?? "—"}</span>
                  <span className="block text-[11px]">{c.email}</span>
                </Td>
                <Td numeric>{c.reservations}</Td>
                <Td numeric>{c.sales}</Td>
                <Td numeric className="font-semibold">
                  {Number(c.sales_value) ? formatEuro(c.sales_value, locale) : "—"}
                </Td>
                <Td className="whitespace-nowrap text-muted-foreground">
                  {formatDate(c.created_at, locale)}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
