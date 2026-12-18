import { notFound } from "next/navigation";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { DefinitionList } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { changeDesignStatus, commentDesign, linkDesignArchitecture } from "@/lib/actions";
import { api, apiOptional, ApiError, type DesignDetail } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDate, formatDateTime } from "@/lib/utils";

const STEPS = ["OPEN", "IN_REVIEW", "APPROVED", "DONE"] as const;
type PlanLink = { id: string; filename: string; version: number };
type ArchitectureLinks = {
  can_link: boolean;
  original_asset_id?: string | null;
  proposed_asset_id?: string | null;
  approved_asset_id?: string | null;
  related_sale_id?: string | null;
  originals?: PlanLink[];
  proposals?: PlanLink[];
  decision?: { revision: number; approved: boolean };
  releases: { id: string; asset_id: string; issued_at: string }[];
};

export default async function DesignDetailPage({ params }: PageProps<"/[locale]/design/[id]">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("design");
  if (denied) return denied;
  const t = await getTranslations();
  let r: DesignDetail;
  try {
    r = await api<DesignDetail>(`/design-requests/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const [me, architecture] = await Promise.all([
    getMe(),
    apiOptional<ArchitectureLinks>(`/design-requests/${id}/architecture`),
  ]);
  const stepIndex = STEPS.indexOf(r.status as (typeof STEPS)[number]);

  return (
    <div className="bn-enter grid gap-6">
      <Link href="/design" className="text-xs font-semibold text-muted-foreground hover:text-foreground">
        ← {t("design.title")}
      </Link>
      <section className="bg-blueprint bg-glow rounded-[22px] border border-border bg-card p-6 shadow-card sm:p-8">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold tracking-[0.12em] text-muted-foreground uppercase">
            {r.project_code} · {r.unit_code} · {t("design.planVersion", { v: r.plan_version })}
          </span>
          <Badge status={r.status}>{t(`status.${r.status}`)}</Badge>
        </div>
        <h1 className="font-display mt-2 text-[34px] leading-tight font-medium">{r.title}</h1>
        {/* progress stepper */}
        <ol className="mt-6 grid grid-cols-4 gap-2" aria-label={t("design.progress")}>
          {STEPS.map((s, i) => {
            const done = r.status !== "REJECTED" && i <= stepIndex;
            return (
              <li key={s} aria-current={i === stepIndex ? "step" : undefined} className="grid gap-1.5">
                <span className={`h-1.5 rounded-full ${done ? "bg-primary" : "bg-muted"}`} />
                <span
                  className={`text-[11px] font-semibold ${done ? "text-foreground" : "text-muted-foreground"}`}
                >
                  {t(`status.${s}`)}
                </span>
              </li>
            );
          })}
        </ol>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>{t("design.discussion")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-5">
            <div className="rounded-md bg-muted/60 p-4 text-sm whitespace-pre-wrap">{r.description}</div>
            <ol className="grid gap-4">
              {r.comments.map((c) => (
                <li key={c.id} className="flex gap-3">
                  <span className="grid size-8 shrink-0 place-items-center rounded-full bg-secondary text-[11px] font-bold text-secondary-foreground">
                    {(c.author_name ?? "?").slice(0, 1)}
                  </span>
                  <div className="min-w-0 flex-1 rounded-lg rounded-tl-none border border-border p-3">
                    <p className="text-xs">
                      <b>{c.author_name}</b>{" "}
                      <span className="text-muted-foreground">· {formatDateTime(c.created_at, locale)}</span>
                    </p>
                    <p className="mt-1 text-sm whitespace-pre-wrap">{c.body}</p>
                  </div>
                </li>
              ))}
            </ol>
            {me.role !== "SITE_ARCHITECT" && (
              <ActionForm action={commentDesign} submitLabel={t("design.comment")}>
                <input type="hidden" name="id" value={r.id} />
                <Field label={t("design.addComment")}>
                  <Textarea name="body" required className="min-h-20" />
                </Field>
              </ActionForm>
            )}
          </CardContent>
        </Card>

        <div className="grid content-start gap-5">
          {architecture &&
            (architecture.can_link ||
              architecture.approved_asset_id ||
              architecture.proposed_asset_id ||
              architecture.releases.length > 0) && (
              <Card>
                <CardHeader>
                  <CardTitle>{t("p04.lifecycle.designLinks")}</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-3 text-sm">
                  {(
                    [
                      ["original", architecture.original_asset_id],
                      ["proposed", architecture.proposed_asset_id],
                      ["approved", architecture.approved_asset_id],
                    ] as const
                  ).map(
                    ([label, asset]) =>
                      asset && (
                        <Link
                          key={label}
                          href={`/studio/reviews/${asset}`}
                          className="text-primary underline"
                        >
                          {t(`p04.lifecycle.${label}`)}
                        </Link>
                      ),
                  )}
                  {architecture.decision && (
                    <p>
                      {t(
                        architecture.decision.approved
                          ? "p04.lifecycle.technicalApproved"
                          : "p04.lifecycle.technicalRejected",
                        { revision: architecture.decision.revision },
                      )}
                    </p>
                  )}
                  {architecture.related_sale_id && (
                    <Link href={`/sales/${architecture.related_sale_id}`} className="text-primary underline">
                      {t("p04.lifecycle.saleReference")}
                    </Link>
                  )}
                  {architecture.releases.map((release) => (
                    <p key={release.id}>
                      {t("p04.lifecycle.releases")} · {formatDateTime(release.issued_at, locale)}
                      <span className="block break-all text-xs">{release.id}</span>
                    </p>
                  ))}
                  {architecture.can_link && Boolean(architecture.proposals?.length) && (
                    <ActionForm action={linkDesignArchitecture} submitLabel={t("p04.lifecycle.linkPlans")}>
                      <input type="hidden" name="id" value={r.id} />
                      {!architecture.original_asset_id && (
                        <Field label={t("p04.lifecycle.original")}>
                          <Select name="original_asset_id" defaultValue="">
                            <option value="">—</option>
                            {architecture.originals?.map((plan) => (
                              <option key={plan.id} value={plan.id}>
                                {plan.filename} · v{plan.version}
                              </option>
                            ))}
                          </Select>
                        </Field>
                      )}
                      <Field label={t("p04.lifecycle.proposed")} required>
                        <Select
                          name="proposed_asset_id"
                          defaultValue={architecture.proposed_asset_id ?? ""}
                          required
                        >
                          <option value="">—</option>
                          {architecture.proposals?.map((plan) => (
                            <option key={plan.id} value={plan.id}>
                              {plan.filename} · v{plan.version}
                            </option>
                          ))}
                        </Select>
                      </Field>
                      {can(me, "sales:read") && (
                        <Field label={t("p04.lifecycle.saleReference")}>
                          <Input
                            name="related_sale_id"
                            defaultValue={architecture.related_sale_id ?? ""}
                            pattern="[0-9a-fA-F-]{36}"
                          />
                        </Field>
                      )}
                    </ActionForm>
                  )}
                </CardContent>
              </Card>
            )}
          <Card>
            <CardHeader>
              <CardTitle>{t("design.details")}</CardTitle>
            </CardHeader>
            <CardContent>
              <DefinitionList
                items={[
                  [
                    t("inventory.unit"),
                    <Link key="u" href={`/inventory/${r.unit_id}`} className="hover:text-primary">
                      {r.unit_code}
                    </Link>,
                  ],
                  [t("common.customer"), r.customer_name ?? "—"],
                  [t("design.requestedBy"), r.requested_by_name ?? "—"],
                  [t("design.architect"), r.architect_name ?? "—"],
                  [t("design.created"), formatDate(r.created_at, locale)],
                ]}
              />
            </CardContent>
          </Card>
          {can(me, "design:review") && r.allowed_transitions.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>{t("design.decision")}</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-3">
                {r.allowed_transitions.map((s) => (
                  <ActionForm
                    key={s}
                    action={changeDesignStatus}
                    submitLabel={t(`design.to.${s}`)}
                    submitVariant={
                      s === "REJECTED" ? "destructive-soft" : s === "OPEN" ? "outline" : "default"
                    }
                    className="gap-2 rounded-md border border-border p-3"
                  >
                    <input type="hidden" name="id" value={r.id} />
                    <input type="hidden" name="status" value={s} />
                    <Textarea
                      name="comment"
                      placeholder={t("design.optionalComment")}
                      className="min-h-14"
                      aria-label={t("design.optionalComment")}
                    />
                  </ActionForm>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
