import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { RequestPanel } from "@/components/public/request-panel";
import { Drawing } from "@/components/public/explorer";
import { CompareBar, CompareButton, FavoriteButton, PaymentCalculator } from "@/components/public/unit-tools";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { publicApi, type PublishedAsset, type PublicUnit } from "@/lib/public";
import { perspectivesFor, resolveDrawing } from "@/lib/architecture-resolution";
import { isStaff } from "@/lib/rbac";
import { getMeOptional } from "@/lib/session";
import { formatArea, formatEuro, localized } from "@/lib/utils";
import { floorLabelText } from "@/lib/floor-name";

type Props = PageProps<"/[locale]/apartments/[id]">;
const UUID = /^[0-9a-f-]{36}$/i;

async function load(id: string) {
  return UUID.test(id) ? publicApi<PublicUnit>(`/units/${id}`) : null;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, id } = await params;
  const u = await load(id);
  if (!u) return { robots: { index: false } };
  const t = await getTranslations({ locale, namespace: "public.unit" });
  return {
    title: `${u.code} · ${localized(u.project_name, locale)}`,
    description: t("metaDescription", { code: u.code, area: formatArea(u.gross_area, locale) }),
    alternates: { canonical: `/${locale}/apartments/${u.id}` },
  };
}

/** Public apartment page. Shows approved standard prices when publication is enabled. */
export default async function ApartmentPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, tu, ts, u, me] = await Promise.all([
    getTranslations("public"),
    getTranslations("unitType"),
    getTranslations("public.status"),
    load(id),
    getMeOptional(),
  ]);
  if (!u) notFound();
  const assets = await publicApi<PublishedAsset[]>(
    "/projects/" + encodeURIComponent(u.project_slug) + "/architecture",
  );
  const scope = {
    buildingCode: u.building,
    entrance: u.entrance,
  };
  const { asset: plan } = resolveDrawing(assets ?? [], {
    ...scope,
    kind: "UNIT_PLAN",
    unitId: u.id,
    floorLevel: u.floor,
  });
  const { asset: floorPlan } = resolveDrawing(assets ?? [], {
    ...scope,
    kind: "FLOOR_PLAN_SVG",
    floorLevel: u.floor,
  });
  const views = perspectivesFor(assets ?? [], scope);
  const hasTarget = (asset: PublishedAsset, target: string) =>
    asset.regions
      ? Object.values(asset.regions).some((region) => region.target_id === target)
      : Object.hasOwn(asset.polygons, target);
  const floorPosition = floorPlan && hasTarget(floorPlan, u.id) ? floorPlan : null;
  const section = views.find(({ kind, asset }) => kind === "SECTION" && hasTarget(asset, String(u.floor)));
  const facade = views.find(({ kind }) => kind === "RENDER");
  const residence = `/residences/${u.project_slug}?${new URLSearchParams({
    building: u.building,
    entrance: u.entrance ?? "",
    floor: String(u.floor),
  })}#plan`;
  const p04 = await getTranslations("p04");
  const images = (assets ?? [])
    .filter((a) => a.kind === "GALLERY" && (a.lighting ?? "DAY") === "DAY")
    .slice(0, 3);
  const viewer = !me
    ? "anonymous"
    : me.role === "CUSTOMER"
      ? "customer"
      : isStaff(me.role)
        ? "staff"
        : "anonymous";
  const intent =
    sp.intent === "reserve" || sp.intent === "visit" || sp.intent === "info" ? sp.intent : undefined;
  // The floor's own name when it has one; the bare number stays the generic fallback here.
  const floorLabel =
    floorLabelText(u.floor_label, locale) ||
    (u.floor === 0 ? t("ground") : u.floor < 0 ? `${t("basement")} ${-u.floor}` : String(u.floor));
  const rows: [string, string][] = [
    [t("unit.type"), tu(u.unit_type)],
    [t("unit.typology"), u.typology ?? "—"],
    [t("unit.building"), u.building],
    [t("unit.entrance"), u.entrance ?? "—"],
    [t("unit.floor"), floorLabel],
    [t("unit.netArea"), formatArea(u.net_area, locale)],
    [t("unit.area"), formatArea(u.gross_area, locale)],
    [t("unit.orientation"), u.orientation ?? "—"],
  ];

  return (
    <div className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
      <nav aria-label={t("breadcrumb")} className="text-xs text-muted-foreground">
        <Link href="/apartments" className="hover:underline">
          {t("finder.title")}
        </Link>
        {" / "}
        <Link href={residence} className="hover:underline">
          {localized(u.project_name, locale)}
        </Link>
        {" / "}
        <Link href={residence} className="hover:underline">
          {[u.building, u.entrance, `${t("unit.floor")} ${floorLabel}`].filter(Boolean).join(" · ")}
        </Link>
        {" / "}
        <span aria-current="page">{u.code}</span>
      </nav>
      <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-5xl font-medium">{u.code}</h1>
          <p className="mt-2 text-muted-foreground">
            {localized(u.project_name, locale)} · {u.typology ?? tu(u.unit_type)} ·{" "}
            {formatArea(u.gross_area, locale)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`/api/architecture/presentation/${u.id}?locale=${locale}`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            {p04("presentationPdf")}
          </a>
          <Badge status={u.status}>{ts(u.status)}</Badge>
          <FavoriteButton unitId={u.id} signedIn={viewer === "customer"} />
          <CompareButton unitId={u.id} />
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="grid content-start gap-6">
          {plan ? (
            <figure className="grid gap-3 rounded-2xl border border-border bg-card p-3 shadow-card">
              {plan.width > 0 && (
                // Plans are never colour-inverted in dark mode (white sheet on any theme).
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`/api/architecture/${plan.id}`}
                  alt={t("unit.planAlt", { code: u.code })}
                  className="w-full rounded-lg bg-white object-contain"
                  style={{ aspectRatio: `${plan.width}/${plan.height}` }}
                />
              )}
              <figcaption className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
                <span>{plan.illustrative ? t("unit.planIllustrative") : t("unit.planVerified")}</span>
                <span className="flex flex-wrap gap-2">
                  <a
                    href={`/api/architecture/${plan.id}/pdf`}
                    className={buttonVariants({ variant: "outline", size: "sm" })}
                  >
                    {t("unit.downloadPlan")}
                  </a>
                  {(!plan.content_type || plan.content_type === "image/svg+xml") && (
                    <a
                      href={`/api/architecture/${plan.id}`}
                      download={`${u.code}-plan.svg`}
                      className={buttonVariants({ variant: "ghost", size: "sm" })}
                    >
                      {t("unit.downloadSvg")}
                    </a>
                  )}
                </span>
              </figcaption>
            </figure>
          ) : (
            <p className="rounded-xl border border-border bg-muted p-6">{t("unit.planMissing")}</p>
          )}
          {floorPosition && (
            <section className="grid gap-2" aria-label={p04("floorPosition")}>
              <h2 className="font-semibold">{p04("floorPosition")}</h2>
              <Drawing
                asset={floorPosition}
                title={p04("floorPosition")}
                targets={{ [u.id]: { label: u.code, href: residence } }}
                highlighted={u.id}
                contextOnly
              />
            </section>
          )}
          {section && (
            <section className="grid gap-2" aria-label={p04("sectionPosition")}>
              <h2 className="font-semibold">{p04("sectionPosition")}</h2>
              <Drawing
                asset={section.asset}
                title={p04("sectionPosition")}
                targets={{ [String(u.floor)]: { label: floorLabel, href: residence } }}
                highlighted={String(u.floor)}
                contextOnly
              />
            </section>
          )}
          {facade && (
            <figure className="grid gap-2">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`/api/architecture/${facade.asset.id}`}
                alt={p04("facadeImage")}
                loading="lazy"
                className="w-full rounded-lg object-contain"
              />
              {facade.asset.illustrative && <figcaption>{t("detail.illustrative")}</figcaption>}
            </figure>
          )}
          {images.length > 0 && (
            <div className="grid grid-cols-3 gap-2" aria-label={t("unit.images")}>
              {images.map((a, i) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  key={a.id}
                  src={`/api/architecture/${a.id}`}
                  alt={`${localized(u.project_name, locale)} · ${i + 1}`}
                  loading="lazy"
                  className="aspect-[4/3] w-full rounded-lg object-cover"
                />
              ))}
              {images.some((a) => a.illustrative) && (
                <p className="col-span-3 text-[11px] text-muted-foreground">{t("detail.illustrative")}</p>
              )}
            </div>
          )}
          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-border bg-border sm:grid-cols-4">
            {rows.map(([k, v]) => (
              <div key={k} className="bg-card px-4 py-3">
                <dt className="text-[11px] text-muted-foreground">{k}</dt>
                <dd className="font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
          <PaymentCalculator price={u.price ? Number(u.price) : null} />
        </div>

        <aside className="grid content-start gap-4">
          <div className="rounded-2xl border border-border bg-card p-5 shadow-card">
            <p className="text-[11px] font-bold tracking-wide text-muted-foreground uppercase">
              {t("unit.listPrice")}
            </p>
            {u.price ? (
              <>
                <p className="font-display tabular mt-1 text-3xl font-semibold">
                  {formatEuro(u.price, locale)}
                </p>
                {u.price_per_m2 && (
                  <p className="text-sm text-muted-foreground">
                    {t("unit.perM2", { price: formatEuro(u.price_per_m2, locale) })}
                  </p>
                )}
              </>
            ) : (
              <p className="mt-1 text-lg font-semibold">{t("unit.priceOnRequest")}</p>
            )}
            <p className="mt-3 text-[11px] text-muted-foreground">{t("unit.priceNote")}</p>
          </div>
          <RequestPanel
            unitId={u.id}
            projectCode={u.project_code}
            available
            viewer={viewer}
            initial={intent}
          />
          <Link
            href={`/residences/${u.project_slug}?building=${encodeURIComponent(u.building)}&floor=${u.floor}#plan`}
            className={buttonVariants({ variant: "outline" })}
          >
            {t("unit.seeOnFloor")}
          </Link>
        </aside>
      </div>
      <CompareBar />
    </div>
  );
}
