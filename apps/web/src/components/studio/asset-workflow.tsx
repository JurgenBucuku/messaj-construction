import { getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Link } from "@/i18n/navigation";
import { decideTechnical, issueConstruction, restoreArchitecture } from "@/lib/actions";
import type { AssetWorkflow, Me, StudioAsset } from "@/lib/api";
import { can } from "@/lib/session";
import { formatDateTime } from "@/lib/utils";

export async function WorkflowCard({
  asset,
  workflow,
  me,
  locale,
}: {
  asset: StudioAsset;
  workflow: AssetWorkflow;
  me: Me;
  locale: string;
}) {
  const t = await getTranslations("p04.lifecycle");
  const status = await getTranslations("architecture.status");
  const canDecide =
    me.role === "ENGINEER" &&
    me.id === asset.technical_reviewer_id &&
    asset.review_status === "PENDING_REVIEW" &&
    !workflow.approved;
  const publisher = can(me, "architectural_assets:publish");
  const comparison = workflow.comparison;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        {(workflow.required || workflow.reviewer) && (
          <p>
            {t("technicalReview")} · {workflow.reviewer || t("noEngineer")}
          </p>
        )}
        {canDecide && (
          <ActionForm action={decideTechnical} submitLabel={t("recordDecision")}>
            <input type="hidden" name="id" value={asset.id} />
            <input type="hidden" name="revision" value={asset.revision} />
            <Field label={t("decision")} required>
              <Select name="decision" required defaultValue="">
                <option value="" disabled>
                  {t("decision")}
                </option>
                <option value="approve">{t("approveTechnical")}</option>
                <option value="reject">{t("rejectTechnical")}</option>
              </Select>
            </Field>
            <Field label={t("decisionComment")} required>
              <Input name="comment" minLength={3} maxLength={500} required />
            </Field>
          </ActionForm>
        )}
        {workflow.decisions.length > 0 && (
          <ul className="grid gap-2">
            {workflow.decisions.map((d) => (
              <li key={d.revision} className="rounded border border-border p-2">
                <p className="font-medium">
                  {t(d.approved ? "technicalApproved" : "technicalRejected", { revision: d.revision })}
                </p>
                <p>{d.comment}</p>
                <p className="text-xs text-muted-foreground">
                  {d.reviewer} · {formatDateTime(d.at, locale)}
                </p>
              </li>
            ))}
          </ul>
        )}
        {comparison && (
          <div className="grid gap-1">
            <Link href={`/studio/reviews/${comparison.asset_id}`} className="text-primary underline">
              {t("comparison", { version: comparison.version })}
            </Link>
            <p>
              {t("mappingDelta", {
                added: comparison.added,
                removed: comparison.removed,
                changed: comparison.changed,
              })}
            </p>
            {comparison.file_changed && <p>{t("sourceChanged")}</p>}
            {comparison.size_changed && <p>{t("sizeChanged")}</p>}
          </div>
        )}
        {workflow.versions.length > 1 && (
          <ul className="flex flex-wrap gap-2">
            {workflow.versions.map((other) => (
              <li key={other.id}>
                <Link
                  href={`/studio/reviews/${other.id}`}
                  aria-current={other.id === asset.id ? "page" : undefined}
                  className="rounded border border-border px-2 py-1 text-xs underline aria-[current=page]:bg-muted"
                >
                  v{other.version} · {status(other.status)}
                </Link>
              </li>
            ))}
          </ul>
        )}
        {publisher && ["ARCHIVED", "SUPERSEDED"].includes(asset.review_status) && asset.kind !== "CAD" && (
          <ActionForm action={restoreArchitecture} submitLabel={t("restore")}>
            <input type="hidden" name="id" value={asset.id} />
            <Field label={t("restoreReason")} required>
              <Input name="reason" minLength={3} maxLength={500} required />
            </Field>
          </ActionForm>
        )}
        {publisher && asset.document_purpose === "CONSTRUCTION" && asset.published && workflow.approved && (
          <div className="grid gap-2">
            <Link
              href={`/studio/technical?project=${asset.project_id}#releases`}
              className="text-primary underline"
            >
              {t("releases")}
            </Link>
            {workflow.recipients.length ? (
              <ActionForm action={issueConstruction} submitLabel={t("issue")}>
                <input type="hidden" name="id" value={asset.id} />
                <Field label={t("recipient")} required>
                  <Select name="recipient_id" required defaultValue="">
                    <option value="" disabled>
                      {t("recipient")}
                    </option>
                    {workflow.recipients.map((person) => (
                      <option key={person.id} value={person.id}>
                        {person.name}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("releaseNote")} required>
                  <Input name="note" minLength={3} maxLength={500} required />
                </Field>
              </ActionForm>
            ) : (
              <p className="text-muted-foreground">{t("noRecipient")}</p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
