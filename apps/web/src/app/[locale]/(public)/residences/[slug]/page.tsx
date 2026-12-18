import { Gallery, LocationMap } from "@/components/public/gallery";
import { CalendarDays, Check, ExternalLink, MapPin } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { BuildingTabs, FacadeStage, PlanStage } from "@/components/public/building-switch";
import { Drawing } from "@/components/public/explorer";
import { perspectivesFor, resolveDrawing, viewKeyLabel, viewsFor } from "@/lib/architecture-resolution";
import { floorName as floorNameOf } from "@/lib/floor-name";
import { CompareBar } from "@/components/public/unit-tools";
import { buttonVariants } from "@/components/ui/button";
import { assetImage } from "@/components/ui/layout";
import { Link, redirect } from "@/i18n/navigation";
import { publicApi, type PublishedAsset, type PublicProjectDetail, type PublicUnit } from "@/lib/public";
import { mapLinkUrl } from "@/lib/maps";
import { cn, formatArea, formatEuro, formatNumber, localized } from "@/lib/utils";
import type { UnitSheetData } from "@/components/public/unit-sheet";
import { unitDisplayName } from "@/lib/unit-name";

type Props = PageProps<"/[locale]/residences/[slug]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug } = await params;
  const p = await publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(slug)}`);
  if (!p) return { robots: { index: false } };
  const title = p.public_meta?.[`seo_title_${locale}`] || localized(p.name, locale);
  const description =
    p.public_meta?.[`seo_description_${locale}`] || localized(p.description, locale) || undefined;
  const image = assetImage(p.cover_id);
  const images = image ? [image] : undefined;
  return {
    title,
    description,
    alternates: {
      canonical: `/${locale}/residences/${p.slug}`,
      languages: { sq: `/sq/residences/${p.slug}`, en: `/en/residences/${p.slug}` },
    },
    openGraph: { type: "website", title, description, images },
    twitter: { card: image ? "summary_large_image" : "summary", title, description, images },
  };
}

/** Public project page: overview, gallery, location, amenities, building explorer. */
export default async function ResidencePage({ params, searchParams }: Props) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const one = (k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");
  // The full-screen explorer is the project page; this view only remains for floor-plan deep links.
  if (!one("floor")) {
    const building = one("building");
    redirect({
      href: `/residences/${encodeURIComponent(slug)}/explore${building ? `?building=${encodeURIComponent(building)}` : ""}`,
      locale,
    });
  }
  const [t, tu, p, assetList, arch, p04] = await Promise.all([
    getTranslations("public"),
    getTranslations("unitType"),
    publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(slug)}`),
    publicApi<PublishedAsset[]>("/projects/" + encodeURIComponent(slug) + "/architecture"),
    getTranslations("architecture"),
    getTranslations("p04"),
  ]);
  if (!p) notFound();

  const building = p.buildings.find((b) => b.code === one("building")) ?? p.buildings[0] ?? null;
  const floors = building ? building.floors : p.floors;
  const floor = floors.find((f) => String(f) === one("floor")) ?? null;
  const entrance = building?.entrances.find((e) => e === one("entrance")) ?? "";
  const assets = assetList ?? [];
  const scope = { buildingCode: building?.code, entrance };
  const perspectives = perspectivesFor(assets, scope);
  const perspective = perspectives.find(({ id }) => id === one("perspective")) ?? perspectives[0];
  const facade = perspective?.asset;
  const commonOrExact = resolveDrawing(assets, { ...scope, floorLevel: floor, kind: "FLOOR_PLAN_SVG" });
  const planQuery = {
    ...scope,
    ...(!entrance && commonOrExact.status === "unavailable" && building?.entrances.length === 1
      ? { entrance: building.entrances[0] }
      : {}),
    floorLevel: floor,
    kind: "FLOOR_PLAN_SVG",
  };
  // A floor may have several plans (e.g. the two levels of a duplex): one per view key.
  const planViews = floor === null ? [] : viewsFor(assets, planQuery);
  const planView = planViews.find((v) => v.key === one("view")) ?? planViews[0];
  const planResolution = planView
    ? { status: "ready" as const, asset: planView.asset }
    : resolveDrawing(assets, planQuery);
  const plan = floor === null ? null : planResolution.asset;
  const qs = (b: string) => `/residences/${p.slug}?building=${encodeURIComponent(b)}`;
  const units =
    floor !== null
      ? await publicApi<PublicUnit[]>(
          `/projects/${p.slug}/floors/${floor}${building ? `?building=${encodeURIComponent(building.code)}` : ""}`,
        )
      : null;
  const amenities = ((p.amenities?.[locale] ?? p.amenities?.sq ?? []) as unknown[]).filter(
    (a): a is string => typeof a === "string",
  );
  const floorWords = { ground: t("ground"), basement: t("basement"), floor: t("floor") };
  const floorName = (f: number) => floorNameOf(f, building?.floor_labels?.[String(f)], locale, floorWords);
  // Split levels of one storey ("Kati përdhe'" and "Kati përdhe''", each with its own flats) are
  // listed once on the site, as "Kati përdhe"; the plan section offers one button per level.
  const baseName = (f: number) =>
    floorName(f)
      .replace(/['"’`]+$/u, "")
      .trim();
  const levelGroup = (f: number) =>
    baseName(f) === floorName(f)
      ? [f]
      : floors
          .filter((g) => baseName(g) === baseName(f) && baseName(g) !== floorName(g))
          .sort((a, b) => a - b);
  const groupName = (f: number) =>
    levelGroup(f).length > 1 ? t("detail.duplexGroup", { name: baseName(f) }) : floorName(f);
  // A duplex floor with one plan per level ("default" + "niveli-…" views): the buttons are named
  // like the drawings and like building B's split levels, "Kati përdhe'" and "Kati përdhe''".
  const floorStem = (f: number) =>
    baseName(f)
      .replace(/\s*\([^)]*\)\s*$/u, "")
      .trim();
  const levelViews =
    planViews.length > 1 && planViews.every((v) => v.key === "default" || v.key.startsWith("niveli-"));
  const countsOf = (f: number) =>
    (building?.floor_counts ?? p.floor_counts).find((x) => x.level === f)?.counts;
  const groupCounts = (f: number) => {
    const all = levelGroup(f)
      .map(countsOf)
      .filter((c) => !!c);
    if (!all.length) return null;
    return {
      units: all.reduce((s, c) => s + c.units, 0),
      available: all.reduce((s, c) => s + c.available, 0),
      reserved: all.reduce((s, c) => s + c.reserved, 0),
      sold: all.reduce((s, c) => s + c.sold, 0),
    };
  };
  // Day pictures only: dusk/night pictures of a street-view camera belong to the explorer.
  const galleryAssets = assets.filter((a) => a.kind === "GALLERY" && (a.lighting ?? "DAY") === "DAY");
  // The full-screen explorer needs a facade render of at least one building.
  const hasFacade = assets.some((a) => a.kind === "RENDER" && (a.lighting ?? "DAY") === "DAY");
  const gallery = galleryAssets.map((a) => "/api/architecture/" + a.id);
  const galleryIllustrative = galleryAssets.some((a) => a.illustrative);
  const contact = p.public_meta?.public_contact;
  const contextLink = (section: string, options: Record<string, string> = {}) =>
    `/residences/${p.slug}?${new URLSearchParams({
      building: building?.code ?? "",
      entrance,
      perspective: perspective?.id ?? one("perspective"),
      ...(floor !== null ? { floor: String(floor) } : {}),
      ...options,
    })}#${section}`;
  const floorLink = (f: number) => contextLink("plan", { floor: String(f) });
  const floorUnits = (units ?? []).filter((u) => !entrance || u.entrance === entrance);
  // Names as in the sales album: "Apartamenti 11 (1+1)"; the status only when it says something
  // (the public site shows "ask for availability" for every unit unless it is sold/reserved).
  const unitName = (u: PublicUnit, withStatus = false) =>
    unitDisplayName(
      (n) => t(`unitName.${u.unit_type}` as never, { n } as never),
      u.code,
      u.typology,
      withStatus && (u.status as string) !== "INQUIRY" ? t(`status.${u.status}`) : null,
    );
  // Sales sheet of each unit on the floor plan (opened by clicking it, like an album page).
  const sheets: Record<string, UnitSheetData> = Object.fromEntries(
    floorUnits.map((u) => {
      const unitPlan = resolveDrawing(assets, {
        buildingCode: u.building,
        entrance: u.entrance,
        kind: "UNIT_PLAN",
        unitId: u.id,
        floorLevel: u.floor,
      }).asset;
      const where = floorName(u.floor);
      const facts: [string, string][] = [
        [t("unit.typology"), u.typology ?? tu(u.unit_type)],
        [t("unit.floor"), where],
        [t("unit.netArea"), formatArea(u.net_area, locale)],
        [t("unit.area"), formatArea(u.gross_area, locale)],
        [t("unit.building"), localized(building?.name ?? {}, locale) || u.building],
      ];
      if (u.orientation) facts.push([t("unit.orientation"), u.orientation]);
      facts.push([t("unit.listPrice"), u.price ? formatEuro(u.price, locale) : t("unit.priceOnRequest")]);
      return [
        u.id,
        {
          code: u.code,
          name: unitName(u),
          variant:
            u.unit_type === "APARTMENT"
              ? ("apartment" as const)
              : ["PARKING", "GARAGE", "STORAGE"].includes(u.unit_type)
                ? ("space" as const)
                : ("unit" as const),
          subtitle: [u.code, where].join(" · "),
          status: u.status,
          statusLabel: t(`status.${u.status}`),
          facts,
          plan: unitPlan ? { id: unitPlan.id, width: unitPlan.width, height: unitPlan.height } : null,
          href: `/apartments/${u.id}`,
          presentationHref: `/api/architecture/presentation/${u.id}?locale=${locale}`,
        },
      ];
    }),
  );

  return (
    <>
      <section className="relative isolate overflow-hidden border-b border-border bg-nav text-white">
        {gallery[0] && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={gallery[0]}
            alt=""
            fetchPriority="high"
            className="absolute inset-0 -z-10 size-full object-cover opacity-60"
          />
        )}
        <div className="absolute inset-0 -z-10 bg-[linear-gradient(0deg,#06161d_10%,rgb(6_22_29/0.35)_60%,rgb(6_22_29/0.55))]" />
        <div className="mx-auto max-w-7xl px-5 pt-24 pb-12 sm:px-8">
          <Link href="/residences" className="text-xs font-semibold text-white/70 hover:text-white">
            ← {t("detail.back")}
          </Link>
          <p className="mt-4 text-[11px] font-extrabold tracking-[0.2em] text-[#8fd8c6] uppercase">
            {t(`phase.${p.status}`)}
          </p>
          <h1 className="font-display mt-2 text-5xl font-medium sm:text-6xl">{localized(p.name, locale)}</h1>
          {(p.city || p.address) && (
            <p className="mt-3 inline-flex items-center gap-1.5 text-white/80">
              <MapPin className="size-4" aria-hidden /> {[p.address, p.city].filter(Boolean).join(", ")}
            </p>
          )}
          <div className="mt-7 flex flex-wrap gap-3">
            {hasFacade ? (
              <Link href={`/residences/${p.slug}/explore`} className={buttonVariants({ size: "lg" })}>
                {t("detail.explore")}
              </Link>
            ) : (
              <a href="#explorer" className={buttonVariants({ size: "lg" })}>
                {t("detail.explore")}
              </a>
            )}
            <Link
              href={`/contact?project=${p.code}&kind=VISIT`}
              className={buttonVariants({
                size: "lg",
                variant: "outline",
                className: "border-white/40 bg-white/10 text-white hover:bg-white/20",
              })}
            >
              <CalendarDays aria-hidden /> {t("detail.bookVisit")}
            </Link>
            <Link
              href={`/contact?project=${p.code}&kind=CONTACT`}
              className="inline-flex h-11 items-center gap-2 rounded-md px-4 font-semibold text-white/90 hover:text-white hover:underline"
            >
              {t("detail.requestInfo")}
            </Link>
          </div>
        </div>
      </section>

      <section id="explorer" className="scroll-mt-20 border-y border-border bg-muted/40">
        <div className="mx-auto max-w-7xl px-5 py-14 sm:px-8">
          <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
            {t("detail.eyebrow")}
          </p>
          <h2 className="font-display mt-2 text-3xl font-medium">{t("detail.explorerTitle")}</h2>
          {p.buildings.length > 1 && (
            <BuildingTabs
              label={t("detail.buildings")}
              items={p.buildings.map((b) => ({
                code: b.code,
                href: `${qs(b.code)}#explorer`,
                current: b.code === building?.code,
                children: (
                  <>
                    {localized(b.name, locale) || b.code}
                    {b.entrances.length > 0 && (
                      <span className="ml-1 text-xs opacity-75">
                        · {t("detail.entrances", { count: b.entrances.length })}
                      </span>
                    )}
                  </>
                ),
              }))}
            />
          )}
          <div className="mt-6 grid gap-6">
            <div>
              {building && building.entrances.length > 0 && (
                <nav className="mb-3 flex flex-wrap gap-2" aria-label={arch("entrance")}>
                  {building.entrances.map((e) => (
                    <Link
                      className="rounded border px-3 py-1"
                      aria-current={e === entrance ? "true" : undefined}
                      key={e}
                      href={contextLink("explorer", { entrance: e })}
                    >
                      {arch("entrance")} {e}
                    </Link>
                  ))}
                </nav>
              )}
              {perspectives.length > 1 && (
                <nav className="mb-3 flex flex-wrap gap-2" aria-label={p04("perspectives")}>
                  {perspectives.map(({ id, key, kind }) => (
                    <Link
                      key={id}
                      href={contextLink("explorer", { perspective: id })}
                      aria-current={id === perspective?.id ? "page" : undefined}
                      className="rounded border border-border px-3 py-1 text-sm aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground"
                    >
                      {arch(kind)} · {key}
                    </Link>
                  ))}
                </nav>
              )}
              {facade && (
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm text-muted-foreground">{t("detail.chooseFloor")}</p>
                  <Link
                    href={`/residences/${p.slug}/explore?building=${encodeURIComponent(building?.code ?? "")}`}
                    className="text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
                  >
                    {t("immersive.fullScreen")} ↗
                  </Link>
                </div>
              )}
              {facade ? (
                <FacadeStage key={facade.id}>
                  <Drawing
                    asset={facade}
                    title={`${arch(perspective.kind)} · ${building ? localized(building.name, locale) || building.code : ""}`}
                    targets={Object.fromEntries(
                      floors.map((f) => {
                        const group = levelGroup(f);
                        const c = groupCounts(f);
                        // The list shows a split storey once: through the level that has a zone
                        // on the picture (hovering it lights that zone), else the lowest level.
                        const zoned = new Set(
                          Object.values(facade.regions ?? {}).map((r) => String(r.target_id)),
                        );
                        const listed = group.find((g) => zoned.has(String(g))) ?? group[0];
                        return [
                          f,
                          {
                            href: floorLink(group[0]),
                            label: groupName(f) + (c ? " · " + t("explorer.tip", c) : ""),
                            inList: f === listed,
                          },
                        ];
                      }),
                    )}
                  />
                </FacadeStage>
              ) : (
                <p className="rounded-xl bg-card p-5">{arch("missing")}</p>
              )}
            </div>
            {!facade && (
              <div className="grid content-start gap-3">
                <p className="text-sm text-muted-foreground">{t("detail.chooseFloor")}</p>
                <nav aria-label={t("detail.floors")} className="flex flex-wrap gap-1.5">
                  {floors
                    .filter((f) => levelGroup(f)[0] === f)
                    .map((f) => {
                      const current = floor !== null && levelGroup(f).includes(floor);
                      return (
                        <Link
                          key={f}
                          href={floorLink(f)}
                          aria-current={current ? "true" : undefined}
                          className={cn(
                            "rounded-md border px-2.5 py-1 text-xs font-semibold",
                            current
                              ? "border-primary bg-primary text-primary-foreground"
                              : "border-border bg-card hover:border-primary",
                          )}
                        >
                          {groupName(f)}
                        </Link>
                      );
                    })}
                </nav>
              </div>
            )}
          </div>
          {floor !== null && (
            <div
              id="plan"
              className="mt-8 scroll-mt-20 rounded-[20px] border border-border bg-card p-4 shadow-card sm:p-6"
            >
              <h3 className="font-display mb-3 text-2xl font-medium">
                {groupName(floor)} ·{" "}
                {building ? localized(building.name, locale) || building.code : localized(p.name, locale)}
              </h3>
              <a href="#explorer" className="mb-3 inline-block text-sm text-primary underline">
                {p04("backToViews")}
              </a>
              {levelGroup(floor).length > 1 && (
                <nav aria-label={t("detail.floors")} className="mb-4 flex flex-wrap gap-2">
                  {levelGroup(floor).map((g) => (
                    <Link
                      key={g}
                      href={contextLink("plan", { floor: String(g), view: "" })}
                      scroll={false}
                      aria-current={g === floor ? "page" : undefined}
                      className="rounded-full border border-border bg-card px-4 py-1.5 text-sm font-semibold hover:border-primary aria-[current=page]:border-primary aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground"
                    >
                      {floorName(g)}
                    </Link>
                  ))}
                </nav>
              )}
              {!floorUnits.length ? (
                <p className="text-sm text-muted-foreground">{t("detail.noUnits")}</p>
              ) : (
                <div className="grid gap-4">
                  {planViews.length > 1 && (
                    <nav aria-label={t("detail.planViews")} className="flex flex-wrap gap-2">
                      {planViews.map((v, i) => (
                        <Link
                          key={v.key}
                          href={contextLink("plan", { view: v.key })}
                          aria-current={v.key === planView?.key ? "page" : undefined}
                          className="rounded-full border border-border bg-card px-4 py-1.5 text-sm font-semibold aria-[current=page]:border-primary aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground"
                        >
                          {levelViews
                            ? `${floorStem(floor)}${"'".repeat(i + 1)}`
                            : v.key === "default"
                              ? t("detail.planView", { n: i + 1 })
                              : viewKeyLabel(v.key)}
                        </Link>
                      ))}
                    </nav>
                  )}
                  {plan && (
                    <a
                      href={`/api/architecture/${plan.id}/pdf`}
                      className={buttonVariants({
                        variant: "outline",
                        size: "sm",
                        className: "justify-self-start",
                      })}
                    >
                      {t("detail.floorPdf")}
                    </a>
                  )}
                  {plan ? (
                    <PlanStage key={plan.id}>
                      <Drawing
                        asset={plan}
                        title={floorName(floor)}
                        sheets={sheets}
                        targets={Object.fromEntries(
                          floorUnits.map((u) => [
                            u.id,
                            {
                              href: "/apartments/" + u.id,
                              status: u.status,
                              label: unitName(u, true),
                            },
                          ]),
                        )}
                      />
                    </PlanStage>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      {planResolution.status === "ambiguous" ? p04("drawingAmbiguous") : t("detail.planSoon")}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      <section className="mx-auto grid max-w-7xl gap-10 px-5 py-14 sm:px-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <div className="grid content-start gap-6">
          <div>
            <p className="text-[11px] font-extrabold tracking-[0.2em] text-primary uppercase dark:text-secondary-foreground">
              {t("detail.overview")}
            </p>
            <p className="mt-3 text-lg leading-relaxed text-foreground/85">
              {localized(p.description, locale) || t("detail.noDescription")}
            </p>
          </div>
          <Gallery images={gallery} name={localized(p.name, locale)} />
          {p.latitude && p.longitude && (
            <LocationMap latitude={p.latitude} longitude={p.longitude} name={localized(p.name, locale)} />
          )}
          {(!gallery.length || galleryIllustrative) && (
            <p className="text-[11px] text-muted-foreground">{t("detail.illustrative")}</p>
          )}
          {p.video_url && (
            <video
              src={p.video_url}
              controls
              preload="metadata"
              className="w-full rounded-xl border border-border"
              aria-label={t("detail.video")}
            />
          )}
        </div>
        <aside className="grid content-start gap-4">
          {p.counts && (
            <dl className="grid grid-cols-3 gap-3">
              {[
                [formatNumber(p.counts.units, locale), t("projects.units")],
                [formatNumber(p.counts.available, locale), t("projects.available")],
                [formatArea(p.counts.unsold_area, locale), t("detail.unsoldArea")],
              ].map(([v, l]) => (
                <div key={l} className="rounded-xl border border-border bg-card px-3 py-3 shadow-card">
                  <dd className="font-display tabular text-lg font-semibold">{v}</dd>
                  <dt className="text-[11px] text-muted-foreground">{l}</dt>
                </div>
              ))}
            </dl>
          )}
          <div className="rounded-xl border border-border bg-card p-5 shadow-card">
            <dl className="grid gap-3 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">{t("detail.status")}</dt>
                <dd className="font-semibold">{t(`phase.${p.status}`)}</dd>
              </div>
              {p.completion_label && (
                <div className="flex justify-between gap-3">
                  <dt className="text-muted-foreground">{t("detail.completion")}</dt>
                  <dd className="font-semibold">{p.completion_label}</dd>
                </div>
              )}
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground">{t("detail.types")}</dt>
                <dd className="text-right font-semibold">
                  {p.unit_types.map((u) => tu(u)).join(", ") || "—"}
                </dd>
              </div>
            </dl>
            {p.latitude && p.longitude && (
              <a
                href={mapLinkUrl(p.latitude, p.longitude)}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-4 inline-flex items-center gap-1.5 text-sm font-bold text-primary hover:underline dark:text-secondary-foreground"
              >
                <MapPin className="size-4" aria-hidden /> {t("detail.map")}{" "}
                <ExternalLink className="size-3.5" aria-hidden />
              </a>
            )}
          </div>
          {contact && (
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="font-display text-lg font-medium">{t("detail.projectContact")}</h2>
              <p className="mt-2 text-sm whitespace-pre-line">{contact}</p>
            </div>
          )}
          {amenities.length > 0 && (
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <h2 className="font-display text-lg font-medium">{t("detail.amenities")}</h2>
              <ul className="mt-3 grid gap-2 text-sm">
                {amenities.map((a) => (
                  <li key={a} className="flex items-center gap-2">
                    <Check className="size-4 text-primary" aria-hidden /> {a}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Link href={`/apartments?project=${p.slug}`} className={buttonVariants({ variant: "outline" })}>
            {t("detail.seeApartments")}
          </Link>
        </aside>
      </section>

      <CompareBar />
    </>
  );
}
