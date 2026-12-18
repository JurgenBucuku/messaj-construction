import { getTranslations } from "next-intl/server";
import { REVIEW_TONE } from "@/components/architecture-editor";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import type { StudioAsset } from "@/lib/api";
import { isPrivateDocument } from "@/lib/studio";
import { formatDateTime } from "@/lib/utils";

/** Editor that handles an asset kind, with its scope preselected. */
export function editorHref(a: StudioAsset) {
  const q = `project=${a.project_id}&building=${a.building_id}&asset=${a.id}`;
  if (a.kind === "RENDER") return `/studio/facade?${q}`;
  if (a.kind === "FLOOR_PLAN_SVG") return `/studio/floor-plans?${q}&floor=${a.floor_id}`;
  if (a.kind === "UNIT_PLAN") return `/studio/apartments?${q}`;
  if (a.kind === "CAD" || a.kind === "ATTACHMENT") return `/studio/technical?${q}`;
  return `/projects/${a.project_id}#architecture`;
}

/** Asset register rows (no commercial data: the API returns geometry and workflow only). */
export async function AssetTable({
  rows,
  locale,
  label,
  history = true,
}: {
  rows: StudioAsset[];
  locale: string;
  label: string;
  history?: boolean;
}) {
  const t = await getTranslations();
  if (rows.length === 0) return <EmptyState title={t("studio.assets.empty")} />;
  return (
    <Table label={label}>
      <THead>
        <tr>
          <Th>{t("studio.assets.file")}</Th>
          <Th>{t("studio.assets.kind")}</Th>
          <Th>{t("studio.assets.scope")}</Th>
          <Th>{t("studio.assets.version")}</Th>
          <Th>{t("studio.assets.status")}</Th>
          <Th>{t("studio.assets.updated")}</Th>
          <Th className="text-right">{t("studio.assets.actions")}</Th>
        </tr>
      </THead>
      <tbody>
        {rows.map((a) => (
          <Tr key={a.id} data-asset={a.filename}>
            <Td className="max-w-64 break-all">
              <a href={`/api/architecture/${a.id}?draft`} className="font-semibold hover:underline">
                {a.filename}
              </a>
              {a.processing_status !== "READY" && (
                <span className="block text-[11px] text-warning">
                  {t(`architecture.processing.${a.processing_status}` as never)}
                </span>
              )}
            </Td>
            <Td>{t(`architecture.${a.kind}` as never)}</Td>
            <Td className="text-xs">
              {a.project_code} · {a.building}
              {a.entrance ? ` · ${t("studio.scope.entrance")} ${a.entrance}` : ""}
              {a.floor !== null ? ` · ${t("studio.scope.floor")} ${a.floor}` : ""}
              {a.unit ? ` · ${a.unit}` : ""}
            </Td>
            <Td className="tabular">
              v{a.version}
              {a.kind === "RENDER" || a.kind === "FLOOR_PLAN_SVG" ? (
                <span className="block text-[11px] text-muted-foreground">
                  {t("studio.assets.polygons", { n: Object.keys(a.polygons).length })}
                </span>
              ) : null}
            </Td>
            <Td>
              <Badge tone={REVIEW_TONE[a.review_status]}>
                {a.published && isPrivateDocument(a)
                  ? t("p04.lifecycle.internalApproved")
                  : t(`architecture.status.${a.review_status}`)}
              </Badge>
              {a.review_note && (
                <span className="mt-1 block max-w-48 text-[11px] text-muted-foreground">{a.review_note}</span>
              )}
            </Td>
            <Td className="text-xs">
              {formatDateTime(a.reviewed_at ?? a.submitted_at ?? a.created_at, locale)}
              {(a.reviewed_by_name ?? a.submitted_by_name) && (
                <span className="block text-muted-foreground">
                  {a.reviewed_by_name ?? a.submitted_by_name}
                </span>
              )}
            </Td>
            <Td className="text-right text-xs whitespace-nowrap">
              <Link href={editorHref(a)} className="font-semibold text-primary hover:underline">
                {t("studio.assets.open")}
              </Link>
              {a.review_status === "PENDING_REVIEW" && (
                <Link
                  href={`/studio/reviews/${a.id}`}
                  className="ml-3 font-semibold text-primary hover:underline"
                >
                  {t("studio.review.open")}
                </Link>
              )}
              {history && (
                <Link
                  href={`/studio/versions?project=${a.project_id}&asset=${a.id}`}
                  className="ml-3 font-semibold text-primary hover:underline"
                >
                  {t("studio.assets.history")}
                </Link>
              )}
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
