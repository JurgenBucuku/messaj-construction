import { AlertTriangle, Download, Eye } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { REVIEW_TONE } from "@/components/architecture-editor";
import { Drawing, PUBLIC_COLORS } from "@/components/public/explorer";
import { WorkflowCard } from "@/components/studio/asset-workflow";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { DefinitionList, PageHeader } from "@/components/ui/layout";
import { approveAsset, rejectAsset } from "@/lib/actions";
import {
  api,
  apiOptional,
  type AssetHistory,
  type AssetWorkflow,
  type Building,
  type StudioAsset,
} from "@/lib/api";
import type { PublishedAsset } from "@/lib/public-types";
import { resolveDrawing } from "@/lib/architecture-resolution";
import { can, getMe } from "@/lib/session";
import { isPrivateDocument } from "@/lib/studio";
import { param, type StudioUnit } from "@/lib/studio-data";
import { formatDateTime } from "@/lib/utils";

type Live = PublishedAsset & { review_status: string; published: boolean; floor_id: string | null };
type Coverage = {
  expected: Record<string, string>;
  mapped: string[];
  missing: string[];
  issues: { region?: string; problem: string }[];
};
const asDrawing = (a: StudioAsset | Live) => a as unknown as PublishedAsset;

export default async function ReviewDetail({
  params,
  searchParams,
}: PageProps<"/[locale]/studio/reviews/[id]">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const asset = await apiOptional<StudioAsset>(`/studio/assets/${id}`);
  if (!asset) notFound();
  const [t, me, buildings, units, explorer, history, coverage, workflow] = await Promise.all([
    getTranslations(),
    getMe(),
    api<Building[]>(`/projects/${asset.project_id}/buildings`),
    api<StudioUnit[]>(`/units?project_id=${asset.project_id}`),
    api<Live[]>(`/architecture/${asset.project_id}/explorer?drafts=true`),
    apiOptional<AssetHistory>(`/architecture/${id}/history`),
    apiOptional<Coverage>(`/architecture/${id}/coverage`),
    apiOptional<AssetWorkflow>(`/architecture/${id}/workflow`),
  ]);
  const building = buildings.find((b) => b.id === asset.building_id);
  const internalDocument = isPrivateDocument(asset);
  const sameScope = (a: Live) =>
    a.kind === asset.kind &&
    a.building_id === asset.building_id &&
    (a.entrance_id ?? null) === asset.entrance_id &&
    (a.floor_id ?? null) === asset.floor_id &&
    (a.unit_id ?? null) === asset.unit_id;
  const sameView = (a: Live) => sameScope(a) && (a.view_key ?? "default") === (asset.view_key ?? "default");
  const live = explorer.find((a) => a.published && a.id !== asset.id && sameView(a)) ?? null;
  const reviewer =
    can(me, "architectural_assets:publish") &&
    asset.review_status === "PENDING_REVIEW" &&
    me.id !== asset.submitted_by &&
    me.id !== asset.uploaded_by;

  // Visitor experience: facade (under review, or the live one) -> floor -> floor plan.
  const ofBuilding = explorer.filter((a) => a.building_id === asset.building_id);
  const entrance = building?.entrances.find((code) => code === param(sp, "entrance")) ?? asset.entrance;
  const pick = (kind: string, floorId?: string | null, entranceCode = entrance) =>
    resolveDrawing(
      ofBuilding.filter((a) => a.published || a.review_status === "PENDING_REVIEW"),
      {
        kind,
        floorId,
        entrance: entranceCode,
        drafts: true,
      },
    ).asset;
  const facade = ["RENDER", "SECTION"].includes(asset.kind) ? asDrawing(asset) : pick("RENDER", null, null);
  const floorId = param(sp, "floor") || (asset.kind === "FLOOR_PLAN_SVG" ? asset.floor_id : null);
  const plan =
    asset.kind === "FLOOR_PLAN_SVG" && floorId === asset.floor_id
      ? asDrawing(asset)
      : floorId
        ? (pick("FLOOR_PLAN_SVG", floorId) ?? null)
        : null;
  const floor = building?.floors.find((f) => f.id === floorId);
  const floorTargets = Object.fromEntries(
    (building?.floors ?? []).map((f) => [
      f.id,
      {
        label: `${t("studio.scope.floor")} ${f.level}`,
        href: `/studio/reviews/${asset.id}?floor=${f.id}&entrance=${encodeURIComponent(entrance ?? "")}#visitor`,
      },
    ]),
  );
  const unitTargets = Object.fromEntries(
    units
      .filter(
        (u) =>
          u.building_id === asset.building_id &&
          u.floor_id === floorId &&
          u.status !== "BLOCKED" &&
          (!entrance || u.entrance_code === entrance),
      )
      .map((u) => [
        u.id,
        {
          label: `${u.code} · ${t("public.status.INQUIRY")}`,
          href: `/inventory/${u.id}`,
          status: "INQUIRY",
        },
      ]),
  );
  const mapped = ["RENDER", "SECTION", "FLOOR_PLAN_SVG"].includes(asset.kind);
  const newKeys = new Set(Object.keys(asset.polygons));
  const liveKeys = new Set(Object.keys(live?.polygons ?? {}));
  const dropped = [...liveKeys].filter((k) => !newKeys.has(k)).length;
  const resized = live && (live.width !== asset.width || live.height !== asset.height);
  const name = (k: string) =>
    ["RENDER", "SECTION"].includes(asset.kind)
      ? `${t("studio.scope.floor")} ${building?.floors.find((f) => f.id === k)?.level ?? "?"}`
      : (units.find((u) => u.id === k)?.code ?? k);

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("studio.reviews.title")}
        title={asset.filename}
        description={`${asset.project_code} · ${asset.building}${asset.floor !== null ? ` · ${t("studio.scope.floor")} ${asset.floor}` : ""}${asset.unit ? ` · ${asset.unit}` : ""} · ${t(`architecture.${asset.kind}` as never)} · v${asset.version}`}
        back={{ href: "/studio/reviews", label: t("studio.reviews.title") }}
        actions={
          <Badge tone={REVIEW_TONE[asset.review_status]}>
            {internalDocument && asset.published
              ? t("p04.lifecycle.internalApproved")
              : t(`architecture.status.${asset.review_status}`)}
          </Badge>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Card id="visitor" className="scroll-mt-20">
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Eye className="size-4" aria-hidden /> {t("studio.review.visitor")}
              </CardTitle>
              <CardDescription>{t("studio.review.visitorHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-5" data-testid="visitor-preview">
            {asset.content_type === "application/pdf" ? (
              <a
                className={buttonVariants({ variant: "outline", size: "sm", className: "w-fit" })}
                href={`/api/architecture/${asset.id}?draft`}
              >
                <Download aria-hidden /> {t("p04.lifecycle.exactFile")}
              </a>
            ) : mapped || asset.kind === "UNIT_PLAN" ? null : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={`/api/architecture/${asset.id}?draft`}
                alt={asset.filename}
                className="max-h-[60vh] rounded-lg border object-contain"
              />
            )}
            {(mapped || asset.kind === "UNIT_PLAN") && facade && (
              <section className="grid gap-2" aria-label={t("studio.review.facade")}>
                <h3 className="font-display text-lg">
                  {t("studio.review.facade")}{" "}
                  {facade.id === asset.id && <Badge tone="info">{t("studio.review.underReview")}</Badge>}
                </h3>
                <Drawing
                  asset={facade}
                  targets={floorTargets}
                  title={t("studio.review.facade")}
                  internal
                  colors={PUBLIC_COLORS}
                />
              </section>
            )}
            {floorId && (
              <section className="grid gap-2" aria-label={t("studio.review.plan")} data-testid="visitor-plan">
                <h3 className="font-display text-lg">
                  {t("studio.review.plan")} · {t("studio.scope.floor")} {floor?.level}{" "}
                  {plan?.id === asset.id && <Badge tone="info">{t("studio.review.underReview")}</Badge>}
                </h3>
                {plan ? (
                  <Drawing
                    asset={plan}
                    targets={unitTargets}
                    title={t("studio.review.plan")}
                    internal
                    colors={PUBLIC_COLORS}
                  />
                ) : (
                  <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
                    {t("studio.review.noPlan")}
                  </p>
                )}
              </section>
            )}
            {asset.kind === "UNIT_PLAN" && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={`/api/architecture/${asset.id}?draft`}
                alt={asset.filename}
                className="max-h-[60vh] rounded-lg border object-contain"
              />
            )}
            {["FLOOR_PLAN_SVG", "UNIT_PLAN", "RENDER", "SECTION"].includes(asset.kind) && (
              <a
                href={`/api/architecture/${asset.id}/pdf?internal`}
                className={buttonVariants({ variant: "outline", size: "sm", className: "w-fit" })}
              >
                <Download aria-hidden /> {t("studio.review.pdf")}
              </a>
            )}
          </CardContent>
        </Card>
        <div className="grid content-start gap-6">
          {workflow && <WorkflowCard asset={asset} workflow={workflow} me={me} locale={locale} />}
          <Card>
            <CardHeader>
              <CardTitle>{t("studio.review.details")}</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              <DefinitionList
                items={[
                  [t("studio.review.submittedBy"), asset.submitted_by_name ?? "—"],
                  [
                    t("studio.review.submittedAt"),
                    asset.submitted_at ? formatDateTime(asset.submitted_at, locale) : "—",
                  ],
                  [t("studio.review.dimensions"), asset.width ? `${asset.width} × ${asset.height}` : "—"],
                  ...(mapped
                    ? ([[t("studio.review.polygons"), `${newKeys.size}`]] as [string, string][])
                    : []),
                  [t("studio.review.live"), live ? `v${live.version}` : t("studio.review.firstVersion")],
                ]}
              />
              {asset.review_note && (
                <p className="rounded-md bg-muted p-2 text-sm">
                  <b>{t("architecture.reviewNote")}:</b> {asset.review_note}
                </p>
              )}
              {live && mapped && (
                <div
                  className="grid gap-1 rounded-md border border-border p-3 text-xs"
                  data-testid="alignment"
                >
                  <p className="font-semibold">{t("studio.review.replacement")}</p>
                  {resized && (
                    <p className="flex items-start gap-1.5 text-warning">
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      {t("studio.review.resized", {
                        from: `${live.width}×${live.height}`,
                        to: `${asset.width}×${asset.height}`,
                      })}
                    </p>
                  )}
                  {asset.alignment && <p>{t(`architecture.alignment.${asset.alignment}` as never)}</p>}
                  {dropped > 0 && (
                    <p className="text-warning">{t("studio.review.dropped", { n: dropped })}</p>
                  )}
                  <p className="text-muted-foreground">{t("studio.review.liveStays")}</p>
                </div>
              )}
              {mapped && newKeys.size > 0 && (
                <p className="text-xs text-muted-foreground">
                  {t("studio.review.linked")}: {[...newKeys].map(name).join(", ")}
                </p>
              )}
              {coverage && mapped && (
                <div className="text-sm" aria-label={t("p04.coverage")}>
                  <p>
                    {t("p04.coverageCount", {
                      mapped: coverage.mapped.length,
                      total: Object.keys(coverage.expected).length,
                    })}
                  </p>
                  {coverage.missing.length > 0 && (
                    <p className="text-warning">
                      {t("p04.missing")} {coverage.missing.map((key) => coverage.expected[key]).join(", ")}
                    </p>
                  )}
                  {coverage.issues.map((issue, i) => (
                    <p key={i} className="text-destructive">
                      {coverage.expected[issue.region ?? ""] ?? issue.region} · {issue.problem}
                    </p>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
          {reviewer && (
            <Card data-testid="review-actions">
              <CardHeader>
                <div>
                  <CardTitle>{t("studio.review.decision")}</CardTitle>
                  <CardDescription>{t("studio.review.decisionHint")}</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="grid gap-4">
                {(workflow?.required || asset.technical_reviewer_id) && !workflow?.approved ? (
                  <p role="status" className="text-warning">
                    {t("p04.lifecycle.waiting")}
                  </p>
                ) : (
                  <ActionForm
                    action={approveAsset}
                    submitLabel={t(
                      internalDocument ? "p04.lifecycle.approveInternal" : "studio.review.approve",
                    )}
                  >
                    <input type="hidden" name="id" value={asset.id} />
                    <input type="hidden" name="revision" value={asset.revision} />
                    <Field label={t("studio.review.approveNote")}>
                      <Input name="note" maxLength={500} />
                    </Field>
                    {coverage?.missing.map((key) => (
                      <Field key={key} label={t("p04.exclusionReason", { entity: coverage.expected[key] })}>
                        <Input name={`exclude:${key}`} minLength={3} maxLength={200} />
                      </Field>
                    ))}
                  </ActionForm>
                )}
                <ActionForm
                  action={rejectAsset}
                  submitLabel={t("studio.review.reject")}
                  submitVariant="outline"
                >
                  <input type="hidden" name="id" value={asset.id} />
                  <Field label={t("studio.review.rejectNote")} required>
                    <Input name="note" maxLength={500} required />
                  </Field>
                </ActionForm>
              </CardContent>
            </Card>
          )}
          {history && history.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>{t("studio.assets.history")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ol className="grid gap-2 text-xs">
                  {history.slice(0, 12).map((h, i) => (
                    <li key={i} className="flex justify-between gap-3">
                      <span>
                        <b>{t(`studio.versions.actions.${h.action}` as never)}</b> · {h.actor ?? "—"}
                        {h.reason && <span className="block text-muted-foreground">{h.reason}</span>}
                      </span>
                      <span className="whitespace-nowrap text-muted-foreground">
                        {formatDateTime(h.at, locale)}
                      </span>
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
