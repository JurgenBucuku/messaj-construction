import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { PageHeader } from "@/components/ui/layout";
import { api, type CustomerRow, type Unit } from "@/lib/api";
import { addMonths } from "@/lib/schedule";
import { todayIso } from "@/lib/utils";
import { SaleForm } from "./sale-form";

export default async function NewSalePage({ params, searchParams }: PageProps<"/[locale]/sales/new">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("sales");
  if (denied) return denied;
  const sp = await searchParams;
  const t = await getTranslations("sales");
  const [units, customers] = await Promise.all([
    api<Unit[]>("/units?status=AVAILABLE&status=RESERVED"),
    api<CustomerRow[]>("/customers"),
  ]);
  const today = todayIso();
  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("new")}
        description={t("newHint")}
        back={{ href: "/sales", label: t("title") }}
      />
      <SaleForm
        units={units}
        customers={customers}
        defaultUnit={typeof sp.unit === "string" ? sp.unit : undefined}
        defaultCustomer={typeof sp.customer === "string" ? sp.customer : undefined}
        firstDue={addMonths(today, 0)}
      />
    </div>
  );
}
