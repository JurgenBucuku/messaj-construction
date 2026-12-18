"use client";
import { Download, ExternalLink } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Drawing, ERP_COLORS } from "@/components/public/explorer";
import { buttonVariants } from "@/components/ui/button";
import { Link, useRouter } from "@/i18n/navigation";
import type { PublishedAsset } from "@/lib/public-types";
import { formatArea, formatDate, formatEuro } from "@/lib/utils";

export type PlanUnit = {
  id: string;
  code: string;
  unit_type: string;
  typology: string | null;
  net_area: string;
  gross_area: string;
  contract_area: string | null;
  orientation: string | null;
  status: string;
  list_price: string | null;
  list_price_per_m2: string | null;
  release_date?: string | null;
  agent_name?: string | null;
  negotiated_price_per_m2?: string | null;
  agreement_total?: string | null;
  contract_status?: string | null;
  contract_type?: string | null;
  customer_name?: string | null;
  latest_note?: string | null;
};
type Target = { label: string; href: string; status?: string };

/**
 * ERP inventory explorer (FR-019): the same facade/floor-plan assets and polygons as the
 * public website, keyed by floor and unit ids, with the internal detail panel. Sensitive
 * fields arrive already filtered by the API for the current role.
 */
export function InventoryExplorer({
  facade,
  plan,
  floorTargets,
  unitTargets,
  details,
  unitPlans,
  floorTitle,
  missingPlan,
  snapshotAt,
  perspectives,
}: {
  facade: PublishedAsset | null;
  plan: PublishedAsset | null;
  floorTargets: Record<string, Target>;
  unitTargets: Record<string, Target>;
  details: PlanUnit[];
  unitPlans: Record<string, string>;
  floorTitle: string;
  missingPlan?: string;
  snapshotAt: number | null;
  perspectives: { href: string; label: string; active: boolean }[];
}) {
  const t = useTranslations("inventory.explorer");
  const ts = useTranslations("status");
  const locale = useLocale();
  const p04 = useTranslations("p04");
  const router = useRouter();
  const [now, setNow] = useState(snapshotAt ?? 0);
  useEffect(() => {
    let lastRequested = 0;
    const refresh = () => {
      if (document.visibilityState !== "visible") return;
      const timestamp = Date.now();
      setNow(timestamp);
      if (timestamp - lastRequested < 2500) return;
      lastRequested = timestamp;
      router.refresh();
    };
    const timer = window.setInterval(refresh, 30_000);
    window.addEventListener("focus", refresh);
    window.addEventListener("pageshow", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("pageshow", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [router]);
  const byId = Object.fromEntries(details.map((d) => [d.id, d]));
  const draft = (a: PublishedAsset) =>
    a.published === false && (
      <span className="rounded bg-warning-soft px-2 py-0.5 text-[11px] font-semibold text-warning">
        {t("draft")}
      </span>
    );

  const detail = (id: string) => {
    const u = byId[id];
    if (!u) return null;
    const rows: [string, string | null | undefined][] = [
      [t("type"), u.typology ?? u.unit_type],
      [t("netArea"), formatArea(u.net_area, locale)],
      [t("grossArea"), formatArea(u.gross_area, locale)],
      [t("contractArea"), u.contract_area ? formatArea(u.contract_area, locale) : null],
      [t("orientation"), u.orientation],
      [t("listPrice"), u.list_price ? formatEuro(u.list_price, locale) : null],
      [t("listPerM2"), u.list_price_per_m2 ? formatEuro(u.list_price_per_m2, locale) : null],
      [
        t("negotiatedPerM2"),
        u.negotiated_price_per_m2 ? formatEuro(u.negotiated_price_per_m2, locale) : null,
      ],
      [t("agreementTotal"), u.agreement_total ? formatEuro(u.agreement_total, locale) : null],
      [t("releaseDate"), u.release_date ? formatDate(u.release_date, locale) : null],
      [t("agent"), u.agent_name],
      [t("contract"), u.contract_type ? `${u.contract_type} · ${u.contract_status ?? ""}` : null],
      [t("customer"), u.customer_name],
    ];
    return (
      <aside
        aria-label={t("detailTitle", { code: u.code })}
        className="grid gap-3 rounded-xl border border-border bg-card p-4 shadow-card"
        data-unit-detail={u.id}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="font-display text-xl font-medium">{u.code}</h4>
          <span
            className="rounded-full px-2.5 py-0.5 text-xs font-semibold text-white"
            style={{ background: ERP_COLORS[u.status] ?? "#6b7280" }}
          >
            {ts(u.status)}
          </span>
        </div>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3">
          {rows
            .filter(([, v]) => v)
            .map(([k, v]) => (
              <div key={k}>
                <dt className="text-[11px] text-muted-foreground">{k}</dt>
                <dd className="font-semibold">{v}</dd>
              </div>
            ))}
        </dl>
        {u.latest_note && (
          <p className="rounded-md bg-muted p-2 text-xs">
            <b>{t("latestNote")}:</b> {u.latest_note}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Link href={`/inventory/${u.id}`} className={buttonVariants({ size: "sm" })}>
            {t("openUnit")} <ExternalLink aria-hidden />
          </Link>
          {unitPlans[u.id] && (
            <a
              href={`/api/architecture/${unitPlans[u.id]}/pdf?internal`}
              className={buttonVariants({ size: "sm", variant: "outline" })}
            >
              <Download aria-hidden /> {t("unitPdf")}
            </a>
          )}
        </div>
      </aside>
    );
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.3fr)]">
      {(!snapshotAt || now - snapshotAt > 65_000) && (
        <p role="status" className="rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning xl:col-span-2">
          {p04("staleInventory")}
        </p>
      )}
      <section aria-label={t("facade")} className="grid content-start gap-2" data-testid="erp-facade">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-display text-lg font-medium">{t("facade")}</h3>
          {facade && draft(facade)}
        </div>
        {perspectives.length > 1 && (
          <nav className="flex flex-wrap gap-2" aria-label={p04("perspectives")}>
            {perspectives.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                scroll={false}
                aria-current={item.active ? "page" : undefined}
                className="rounded border border-border px-3 py-1 text-xs aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground"
              >
                {item.label}
              </Link>
            ))}
          </nav>
        )}
        {facade ? (
          <Drawing
            key={facade.id}
            asset={facade}
            targets={floorTargets}
            title={facade.kind === "SECTION" ? p04("sectionPosition") : t("facade")}
            internal
            colors={ERP_COLORS}
          />
        ) : (
          <p className="rounded-xl border border-dashed border-border p-6 text-sm text-muted-foreground">
            {t("noFacade")}
          </p>
        )}
      </section>
      <section aria-label={floorTitle} className="grid content-start gap-2" data-testid="erp-plan">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-display text-lg font-medium">{floorTitle}</h3>
          <div className="flex items-center gap-2">
            {plan && draft(plan)}
            {plan && (
              <a
                href={`/api/architecture/${plan.id}/pdf?internal`}
                className={buttonVariants({ size: "sm", variant: "outline" })}
              >
                <Download aria-hidden /> {t("floorPdf")}
              </a>
            )}
          </div>
        </div>
        {plan ? (
          <Drawing
            key={plan.id}
            asset={plan}
            targets={unitTargets}
            title={floorTitle}
            internal
            colors={ERP_COLORS}
            renderDetail={detail}
          />
        ) : (
          <div className="grid gap-3 rounded-xl border border-dashed border-border p-5">
            <p className="text-sm font-semibold">{missingPlan ?? t("placeholder")}</p>
            <p className="text-xs text-muted-foreground">{t("placeholderHint")}</p>
            <ul className="flex flex-wrap gap-2">
              {details.map((u) => (
                <li key={u.id}>
                  <Link
                    href={`/inventory/${u.id}`}
                    className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs font-semibold"
                  >
                    <span
                      className="size-2.5 rounded-full"
                      style={{ background: ERP_COLORS[u.status] }}
                      aria-hidden
                    />
                    {u.code}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </div>
  );
}
