import { MessageSquare, PencilRuler, Plus } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CustomerSelect } from "@/components/customer-select";
import { ActionForm } from "@/components/ui/action-form";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { PageHeader } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Link } from "@/i18n/navigation";
import { createDesign } from "@/lib/actions";
import { api, apiOptional, type CustomerRow, type DesignRequest, type Unit } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { cn, formatDate } from "@/lib/utils";

const COLUMNS: DesignRequest["status"][] = ["OPEN", "IN_REVIEW", "APPROVED", "DONE", "REJECTED"];
const ACCENT: Record<string, string> = {
  OPEN: "bg-info",
  IN_REVIEW: "bg-warning",
  APPROVED: "bg-success",
  DONE: "bg-primary",
  REJECTED: "bg-destructive",
};

export default async function DesignPage({ params, searchParams }: PageProps<"/[locale]/design">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("design");
  if (denied) return denied;
  const status = String((await searchParams).status ?? "");
  const [t, me, items] = await Promise.all([
    getTranslations(),
    getMe(),
    api<DesignRequest[]>(
      COLUMNS.some((s) => s === status) ? `/design-requests?status_filter=${status}` : "/design-requests",
    ),
  ]);
  const canCreate = can(me, "design:create");
  const [units, customers] = canCreate
    ? await Promise.all([api<Unit[]>("/units"), apiOptional<CustomerRow[]>("/customers")])
    : [[], null];

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("design.eyebrow")}
        title={t("design.title")}
        description={t("design.subtitle")}
        actions={
          canCreate && (
            <Modal
              title={t("design.new")}
              trigger={
                <Button size="sm">
                  <Plus aria-hidden /> {t("design.new")}
                </Button>
              }
            >
              <ActionForm action={createDesign} submitLabel={t("design.submit")}>
                <input type="hidden" name="open" value="1" />
                <Field label={t("inventory.unit")} required>
                  <Lookup
                    name="unit_id"
                    required
                    defaultValue=""
                    placeholder={t("sales.chooseUnit")}
                    options={units.map((u) => ({
                      value: u.id,
                      label: `${u.project_code} · ${u.code}`,
                      description: t(`status.${u.status}`),
                    }))}
                  />
                </Field>
                {customers && (
                  <Field label={t("common.customer")}>
                    <CustomerSelect
                      customers={customers}
                      required={false}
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
          )
        }
      />
      <div className="grid gap-3 pb-2 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
        {COLUMNS.map((col) => {
          const list = items.filter((i) => i.status === col);
          return (
            <section
              key={col}
              aria-label={t(`status.${col}`)}
              className="flex min-w-0 flex-col gap-3 rounded-lg bg-muted/60 p-3"
            >
              <header className="flex items-center justify-between px-1">
                <h2 className="flex items-center gap-2 text-xs font-bold tracking-[0.08em] uppercase">
                  <span className={cn("size-2 rounded-full", ACCENT[col])} aria-hidden />
                  {t(`status.${col}`)}
                </h2>
                <span className="tabular rounded-full bg-card px-2 text-[11px] font-bold text-muted-foreground">
                  {list.length}
                </span>
              </header>
              {list.length === 0 && (
                <p className="px-1 py-6 text-center text-xs text-muted-foreground">
                  {t("design.emptyColumn")}
                </p>
              )}
              {list.map((r) => (
                <Link
                  key={r.id}
                  href={`/design/${r.id}`}
                  className="group grid gap-2 rounded-md border border-border bg-card p-3.5 shadow-sm transition-all hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
                >
                  <span className="text-[11px] font-bold text-muted-foreground">
                    {r.project_code} · {r.unit_code}
                  </span>
                  <b className="text-sm leading-snug group-hover:text-primary">{r.title}</b>
                  <p className="line-clamp-2 text-xs text-muted-foreground">{r.description}</p>
                  <span className="flex items-center justify-between text-[11px] text-muted-foreground">
                    <span>{r.customer_name ?? r.requested_by_name}</span>
                    <span className="inline-flex items-center gap-2">
                      <span className="inline-flex items-center gap-1">
                        <MessageSquare className="size-3" aria-hidden /> {r.comments_count}
                      </span>
                      {formatDate(r.updated_at, locale)}
                    </span>
                  </span>
                </Link>
              ))}
            </section>
          );
        })}
      </div>
      {items.length === 0 && (
        <p className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <PencilRuler className="size-4" aria-hidden /> {t("design.empty")}
        </p>
      )}
    </div>
  );
}
