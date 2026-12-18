"use client";

import { CheckCircle2, Sparkles, Upload } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { floorName } from "@/lib/floor-name";

type PlanRow = {
  asset_id: string;
  filename: string;
  building: string | null;
  floor_level: number | null;
  floor_label: Record<string, string> | null;
  building_id: string;
  floor_id: string | null;
  status: "mapped" | "has_regions" | "no_album" | "invalid" | "published" | "not_ready" | "refused";
  mapped?: number;
  expected?: number;
  missing?: number;
  ready?: boolean;
  unmatched?: string[];
  source?: string;
};

const TONE: Record<PlanRow["status"], "success" | "warning" | "neutral" | "info"> = {
  mapped: "info",
  published: "success",
  has_regions: "neutral",
  not_ready: "warning",
  no_album: "warning",
  invalid: "warning",
  refused: "warning",
};

/**
 * Sales album -> floor plans: draw every draft floor plan's unit polygons from the key plan of
 * the album pages ("Pozicionimi i AP. në planimetri"), then publish the complete floors. Saved
 * on drafts only; each floor stays open for review in the floor-plan editor.
 */
export function AlbumAutoMap({
  projectId,
  canMap,
  canPublish,
}: {
  projectId: string;
  canMap: boolean;
  canPublish: boolean;
}) {
  const t = useTranslations("onboarding.album");
  const locale = useLocale();
  const router = useRouter();
  const [rows, setRows] = useState<PlanRow[] | null>(null);
  const [busy, setBusy] = useState<"" | "auto-map" | "publish-ready">("");
  const [error, setError] = useState("");
  const [overwrite, setOverwrite] = useState(false);
  const words = { ground: t("ground"), basement: t("basement"), floor: t("floor") };

  const run = async (op: "auto-map" | "publish-ready") => {
    setBusy(op);
    setError("");
    try {
      const response = await fetch(
        `/api/projects/${projectId}/architecture/${op}${op === "auto-map" && overwrite ? "?overwrite=1" : ""}`,
        { method: "POST" },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.message ?? t("failed"));
      setRows(result.plans);
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("failed"));
    } finally {
      setBusy("");
    }
  };

  const mapped = rows?.filter((r) => r.status === "mapped").length ?? 0;
  const published = rows?.filter((r) => r.status === "published").length ?? 0;

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="size-4" aria-hidden /> {t("title")}
          </CardTitle>
          <CardDescription>{t("hint")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-4">
        <ol className="grid gap-2 text-sm sm:grid-cols-3">
          {(["step1", "step2", "step3"] as const).map((s, i) => (
            <li key={s} className="flex gap-2 rounded-lg border border-border bg-muted/40 p-3">
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                {i + 1}
              </span>
              <span>{t(s)}</span>
            </li>
          ))}
        </ol>
        <div className="flex flex-wrap items-center gap-2">
          {canMap && (
            <>
              <Button type="button" disabled={!!busy} onClick={() => void run("auto-map")}>
                <Sparkles aria-hidden /> {busy === "auto-map" ? t("working") : t("generate")}
              </Button>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                <input type="checkbox" checked={overwrite} onChange={(e) => setOverwrite(e.target.checked)} />
                {t("overwrite")}
              </label>
            </>
          )}
          {canPublish && (
            <Button
              type="button"
              variant="outline"
              disabled={!!busy}
              onClick={() => void run("publish-ready")}
              className="sm:ml-auto"
            >
              <Upload aria-hidden /> {busy === "publish-ready" ? t("working") : t("publish")}
            </Button>
          )}
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {rows && (
          <div className="grid gap-2" aria-live="polite">
            <p className="flex items-center gap-2 text-sm font-semibold">
              <CheckCircle2 className="size-4 text-success" aria-hidden />
              {t("summary", { total: rows.length, mapped, published })}
            </p>
            {rows.length > 0 && (
              <Table label={t("title")}>
                <THead>
                  <tr>
                    <Th>{t("col.floor")}</Th>
                    <Th>{t("col.status")}</Th>
                    <Th className="text-right">{t("col.units")}</Th>
                    <Th>{t("col.notes")}</Th>
                    <Th />
                  </tr>
                </THead>
                <tbody>
                  {rows.map((r) => (
                    <Tr key={r.asset_id}>
                      <Td>
                        <b>{r.building}</b> ·{" "}
                        {r.floor_level === null
                          ? "—"
                          : floorName(r.floor_level, r.floor_label, locale, words)}
                        <span className="block text-xs text-muted-foreground">{r.filename}</span>
                      </Td>
                      <Td>
                        <Badge tone={TONE[r.status]}>{t(`status.${r.status}`)}</Badge>
                      </Td>
                      <Td numeric>{r.expected !== undefined ? `${r.mapped ?? 0} / ${r.expected}` : "—"}</Td>
                      <Td className="text-xs">
                        {r.unmatched?.length ? t("unmatched", { labels: r.unmatched.join(", ") }) : null}
                        {r.missing ? ` ${t("missing", { count: r.missing })}` : null}
                        {r.source ? <span className="block text-muted-foreground">{r.source}</span> : null}
                      </Td>
                      <Td>
                        <Link
                          href={`/studio/floor-plans?project=${projectId}&building=${r.building_id}&floor=${r.floor_id ?? ""}&asset=${r.asset_id}`}
                          className="text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
                        >
                          {t("open")}
                        </Link>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
