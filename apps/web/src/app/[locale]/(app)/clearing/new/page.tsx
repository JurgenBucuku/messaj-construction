import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { PageHeader } from "@/components/ui/layout";
import { api, type CustomerRow, type Project, type Unit } from "@/lib/api";
import { ClearingForm } from "./clearing-form";

export default async function NewClearingPage({ params }: PageProps<"/[locale]/clearing/new">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("clearing");
  if (denied) return denied;
  const [t, projects, units, customers] = await Promise.all([
    getTranslations("clearing"),
    api<Project[]>("/projects"),
    api<Unit[]>("/units?status=AVAILABLE"),
    api<CustomerRow[]>("/customers"),
  ]);
  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("eyebrow")}
        title={t("new")}
        description={t("newHint")}
        back={{ href: "/clearing", label: t("title") }}
      />
      <ClearingForm projects={projects} units={units} customers={customers} />
    </div>
  );
}
