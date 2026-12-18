import {
  CalendarClock,
  FileSignature,
  Mail,
  MapPin,
  MessageSquarePlus,
  Pencil,
  Phone,
  Users2,
} from "lucide-react";
import { guardSection } from "@/components/no-access";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CustomerFields } from "@/components/customer-fields";
import { DocumentsPanel } from "@/components/documents-panel";
import { NotesPanel } from "@/components/notes-panel";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Select, Textarea } from "@/components/ui/form";
import { EmptyState } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Link } from "@/i18n/navigation";
import { addActivity, updateCustomer } from "@/lib/actions";
import { api, ApiError, type CustomerDetail } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDate, formatDateTime, formatEuro } from "@/lib/utils";
import { CustomerStatementView } from "./statement";

const KINDS = ["NOTE", "CALL", "EMAIL", "MEETING", "VISIT"] as const;

export default async function CustomerPage({ params, searchParams }: PageProps<"/[locale]/customers/[id]">) {
  const { locale, id } = await params;
  const sp = await searchParams;
  const tab = typeof sp.st === "string" ? sp.st : typeof sp.tab === "string" ? sp.tab : "";
  const project = typeof sp.project_id === "string" ? sp.project_id : "";
  setRequestLocale(locale);
  const denied = await guardSection("customers");
  if (denied) return denied;
  const t = await getTranslations();
  let c: CustomerDetail;
  try {
    c = await api<CustomerDetail>(`/customers/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const me = await getMe();
  const canWrite = can(me, "customers:write");
  const totalValue = c.deals
    .filter((d) => d.kind === "sale" && d.status !== "CANCELLED")
    .reduce((a, d) => a + Number(d.amount ?? 0), 0);

  return (
    <div className="bn-enter grid gap-6">
      <Link href="/customers" className="text-xs font-semibold text-muted-foreground hover:text-foreground">
        ← {t("customers.title")}
      </Link>
      <section className="bg-blueprint bg-glow flex flex-wrap items-center gap-5 rounded-[22px] border border-border bg-card p-6 shadow-card sm:p-8">
        <span className="font-display grid size-20 place-items-center rounded-2xl bg-[linear-gradient(145deg,#38d3b2,#087d74)] text-3xl font-semibold text-white shadow-lg">
          {c.display_name
            .split(" ")
            .map((p) => p[0])
            .slice(0, 2)
            .join("")
            .toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-bold tracking-[0.14em] text-muted-foreground uppercase">
            {t(`customers.${c.kind}`)}
            {c.reference_code && <span className="tabular ml-2 normal-case">· {c.reference_code}</span>}
          </p>
          <h1 className="font-display text-[34px] leading-tight font-medium">{c.display_name}</h1>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
            {c.phone && (
              <a href={`tel:${c.phone}`} className="inline-flex items-center gap-1.5 hover:text-foreground">
                <Phone className="size-3.5" aria-hidden /> {c.phone}
              </a>
            )}
            {c.email && (
              <a
                href={`mailto:${c.email}`}
                className="inline-flex items-center gap-1.5 hover:text-foreground"
              >
                <Mail className="size-3.5" aria-hidden /> {c.email}
              </a>
            )}
            {c.address && (
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="size-3.5" aria-hidden /> {c.address}
              </span>
            )}
          </div>
        </div>
        <div className="grid gap-1 text-right">
          <p className="text-xs text-muted-foreground">{t("customers.value")}</p>
          <p className="font-display tabular text-3xl font-semibold">{formatEuro(totalValue, locale)}</p>
        </div>
        {canWrite && (
          <Modal
            wide
            title={t("customers.edit")}
            trigger={
              <Button variant="outline" size="sm">
                <Pencil aria-hidden /> {t("common.edit")}
              </Button>
            }
          >
            <ActionForm action={updateCustomer} submitLabel={t("common.save")}>
              <input type="hidden" name="id" value={c.id} />
              <CustomerFields c={c} />
            </ActionForm>
          </Modal>
        )}
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <Card>
          <CardHeader>
            <CardTitle>{t("customers.deals")}</CardTitle>
          </CardHeader>
          <CardContent>
            {c.deals.length === 0 ? (
              <EmptyState icon={FileSignature} title={t("customers.noDeals")} />
            ) : (
              <ul className="grid gap-2">
                {c.deals.map((d) => (
                  <li key={`${d.kind}-${d.id}`}>
                    <Link
                      href={d.kind === "sale" ? `/sales/${d.id}` : `/inventory/${d.unit_id}`}
                      className="flex items-center justify-between gap-3 rounded-md border border-border p-3 transition-colors hover:border-primary/40 hover:bg-muted/40"
                    >
                      <span className="flex items-center gap-3">
                        <span className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                          {d.kind === "sale" ? (
                            <FileSignature className="size-4" aria-hidden />
                          ) : (
                            <CalendarClock className="size-4" aria-hidden />
                          )}
                        </span>
                        <span>
                          <b className="block text-sm">
                            {d.project_code} · {d.unit_code}
                          </b>
                          <small className="text-muted-foreground">
                            {t(`customers.deal.${d.kind}`)} · {formatDate(d.date, locale)}
                          </small>
                        </span>
                      </span>
                      <span className="grid justify-items-end gap-1">
                        {d.amount && <b className="tabular text-sm">{formatEuro(d.amount, locale)}</b>}
                        <Badge status={d.status}>{t(`status.${d.status}`)}</Badge>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {c.notes && (
              <div className="mt-4 rounded-md bg-muted/60 p-3 text-sm">
                <p className="mb-1 text-[11px] font-bold tracking-[0.1em] text-muted-foreground uppercase">
                  {t("customers.notes")}
                </p>
                <p className="whitespace-pre-wrap">{c.notes}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("customers.timeline")}</CardTitle>
            {canWrite && (
              <Modal
                title={t("customers.addActivity")}
                trigger={
                  <Button size="sm" variant="soft">
                    <MessageSquarePlus aria-hidden /> {t("customers.addActivity")}
                  </Button>
                }
              >
                <ActionForm action={addActivity} submitLabel={t("common.save")}>
                  <input type="hidden" name="customer_id" value={c.id} />
                  <Field label={t("customers.activityKind")}>
                    <Select name="kind" defaultValue="CALL">
                      {KINDS.map((k) => (
                        <option key={k} value={k}>
                          {t(`customers.activity.${k}`)}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label={t("customers.activityNote")} required>
                    <Textarea name="note" required />
                  </Field>
                </ActionForm>
              </Modal>
            )}
          </CardHeader>
          <CardContent>
            {c.activities.length === 0 ? (
              <EmptyState icon={Users2} title={t("customers.noActivity")} />
            ) : (
              <ol className="relative grid gap-5 border-l border-border pl-6">
                {c.activities.map((a) => (
                  <li key={a.id} className="relative">
                    <span
                      className="absolute top-1 -left-[29px] size-3 rounded-full border-2 border-card bg-primary"
                      aria-hidden
                    />
                    <p className="text-sm">
                      <b>{t(`customers.activity.${a.kind}`)}</b>
                      <span className="text-muted-foreground">
                        {" "}
                        · {a.user_name ?? "—"} · {formatDateTime(a.occurred_at, locale)}
                      </span>
                    </p>
                    <p className="mt-1 text-sm whitespace-pre-wrap text-foreground/85">{a.note}</p>
                  </li>
                ))}
              </ol>
            )}
          </CardContent>
        </Card>
      </div>

      <CustomerStatementView customerId={c.id} locale={locale} tab={tab} projectId={project} />

      <div className="grid gap-5 xl:grid-cols-2">
        <DocumentsPanel owner={{ customer_id: c.id }} defaultType="ID_DOCUMENT" />
        <NotesPanel entityType="customer" entityId={c.id} />
      </div>
    </div>
  );
}
