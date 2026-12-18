import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ExploreScene, type Lighting, type SceneBuilding } from "@/components/public/explore-scene";
import { perspectivesFor, resolveDrawing, viewsFor } from "@/lib/architecture-resolution";
import { floorGroups } from "@/lib/floor-groups";
import { floorName as floorNameOf } from "@/lib/floor-name";
import { publicApi, type PublishedAsset, type PublicProjectDetail, type PublicUnit } from "@/lib/public";
import { unitDisplayName } from "@/lib/unit-name";
import { localized } from "@/lib/utils";

type Props = PageProps<"/[locale]/residences/[slug]/explore">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug } = await params;
  const [p, t] = await Promise.all([
    publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(slug)}`),
    getTranslations({ locale, namespace: "public.immersive" }),
  ]);
  if (!p) return { robots: { index: false } };
  return {
    title: t("title", { name: localized(p.name, locale) }),
    alternates: {
      canonical: `/${locale}/residences/${p.slug}/explore`,
      languages: { sq: `/sq/residences/${p.slug}/explore`, en: `/en/residences/${p.slug}/explore` },
    },
  };
}

/**
 * Full-screen building explorer: the facade render fills the screen (day, dusk or night), the
 * floors light up on the picture, and a floor opens the list of its units. Availability stays
 * private (FR-041): units are shown with "ask for availability", like the rest of the site.
 */
export default async function ExplorePage({ params, searchParams }: Props) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const [t, tu, p, assetList] = await Promise.all([
    getTranslations("public"),
    getTranslations("unitType"),
    publicApi<PublicProjectDetail>(`/projects/${encodeURIComponent(slug)}`),
    publicApi<PublishedAsset[]>(`/projects/${encodeURIComponent(slug)}/architecture`),
  ]);
  if (!p) notFound();
  const assets = assetList ?? [];
  const floorWords = { ground: t("ground"), basement: t("basement"), floor: t("floor") };
  const image = (asset: PublishedAsset) => `/api/architecture/${asset.id}`;
  // Brochure figures: "4.564 m²", "90,6 m²", "€ 152.000" (en: "4,564 m²", "€ 152,000").
  const number = (value: number | string, digits = 0) =>
    new Intl.NumberFormat(locale === "sq" ? "de-DE" : "en-GB", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(Number(value));
  const area = (value: number | string, digits = 1) => `${number(value, digits)} m²`;

  const scenes = await Promise.all(
    p.buildings.map(async (b): Promise<SceneBuilding | null> => {
      const facade = perspectivesFor(assets, { buildingCode: b.code }).find(
        (v) => v.kind === "RENDER",
      )?.asset;
      if (!facade) return null;
      const variant = (lighting: Lighting) =>
        resolveDrawing(assets, {
          kind: "RENDER",
          buildingCode: b.code,
          viewKey: facade.view_key ?? "default",
          lighting,
        }).asset;
      const levels = (b.floor_counts ?? []).map((c) => c.level);
      const perFloor = await Promise.all(
        levels.map((level) =>
          publicApi<PublicUnit[]>(
            `/projects/${encodeURIComponent(p.slug)}/floors/${level}?building=${encodeURIComponent(b.code)}`,
          ),
        ),
      );
      const units = perFloor.flatMap((list) => list ?? []);
      const nameOf = (level: number) =>
        floorNameOf(level, b.floor_labels?.[String(level)], locale, floorWords);
      const groups = floorGroups(levels, nameOf, (base) => t("detail.duplexGroup", { name: base }));
      const apartments = units.filter((u) => u.unit_type === "APARTMENT");
      const parking = units.filter((u) => ["PARKING", "GARAGE"].includes(u.unit_type)).length;
      const typologies = [...new Set(apartments.map((u) => u.typology).filter((x): x is string => !!x))].sort(
        (x, y) => x.localeCompare(y, undefined, { numeric: true }),
      );
      const areas = apartments.map((u) => Number(u.net_area)).filter((a) => a > 0);
      const residentialFloors = groups.filter((g) =>
        units.some((u) => g.levels.includes(u.floor) && u.unit_type === "APARTMENT"),
      );
      const kind = (u: PublicUnit) => u.typology ?? tu(u.unit_type);
      return {
        code: b.code,
        name: localized(b.name, locale) || b.code,
        width: facade.width,
        height: facade.height,
        images: {
          DAY: image(facade),
          DUSK: variant("DUSK") ? image(variant("DUSK")!) : null,
          NIGHT: variant("NIGHT") ? image(variant("NIGHT")!) : null,
        },
        style: facade.style?.color ?? null,
        zones: Object.values(facade.regions ?? {}).flatMap((r) => {
          const group = groups.find((g) => g.levels.includes(Number(r.target_id)));
          return group ? [{ floor: group.level, points: r.points }] : [];
        }),
        summary: t("immersive.summary", { apartments: apartments.length, floors: residentialFloors.length }),
        typologies: typologies.join(" · "),
        areaRange: areas.length
          ? `${number(Math.min(...areas), 1)}–${area(Math.max(...areas))} ${t("immersive.net")}`
          : "",
        tiles: [
          { value: number(apartments.length), label: t("immersive.apartments") },
          parking
            ? { value: number(parking), label: t("immersive.parking") }
            : { value: number(typologies.length), label: t("immersive.typologies") },
          { value: number(residentialFloors.length), label: t("immersive.floors") },
        ],
        apartmentsHref: `/apartments?project=${encodeURIComponent(p.slug)}&building=${encodeURIComponent(b.code)}`,
        floors: groups.map((g) => {
          const here = units
            .filter((u) => g.levels.includes(u.floor))
            .sort((x, y) => x.code.localeCompare(y.code, undefined, { numeric: true }));
          const total = here.reduce((sum, u) => sum + Number(u.net_area), 0);
          const ids = new Set(here.map((u) => u.id));
          // The floor's plans: one per level of a split storey, or one per view of a duplex floor
          // ("Kati përdhe'" and "Kati përdhe''", named like the drawings).
          const stem = g.name.replace(/\s*\([^)]*\)\s*$/u, "").trim();
          const plans = g.levels.flatMap((level) => {
            const views = viewsFor(assets, {
              kind: "FLOOR_PLAN_SVG",
              buildingCode: b.code,
              floorLevel: level,
            });
            return views.map((v, i) => ({
              key: `${level}.${v.key}`,
              label:
                g.levels.length > 1
                  ? nameOf(level)
                  : views.length > 1
                    ? `${stem}${"'".repeat(i + 1)}`
                    : g.name,
              src: image(v.asset),
              width: v.asset.width,
              height: v.asset.height,
              zones: (v.asset.regions
                ? Object.values(v.asset.regions).map((r) => ({ unit: r.target_id ?? "", points: r.points }))
                : Object.entries(v.asset.polygons).map(([unit, points]) => ({ unit, points }))
              ).filter((z) => ids.has(z.unit)),
            }));
          });
          return {
            level: g.level,
            short: g.short,
            name: g.name,
            facts: t("immersive.floorFacts", { units: here.length, area: area(total, 0) }),
            planHref: `/residences/${p.slug}?building=${encodeURIComponent(b.code)}&floor=${g.level}#plan`,
            filters: [...new Set(here.map(kind))],
            plans,
            units: here.map((u) => ({
              id: u.id,
              name: unitDisplayName(
                (n) => t(`unitName.${u.unit_type}` as never, { n } as never),
                u.code,
                null,
              ),
              code: u.code,
              kind: kind(u),
              detail: `${kind(u)} · ${area(u.net_area)}`,
              price: u.price ? `€ ${number(u.price)}` : t("unit.priceOnRequest"),
              href: `/apartments/${u.id}`,
            })),
          };
        }),
      };
    }),
  );
  const buildings = scenes.filter((s): s is SceneBuilding => s !== null);
  if (!buildings.length) notFound();
  const wanted = typeof sp.building === "string" ? sp.building : "";
  const illustrative = assets.some((a) => a.kind === "RENDER" && a.illustrative);
  // Street view: gallery pictures with view key "street-<n>", in that order, named in the
  // studio (title and caption on the day picture). A camera with no title is left out; its
  // dusk/night pictures (same view key) are shown with the lighting switch.
  const cameras = assets.filter((a) => a.kind === "GALLERY" && /^street-\d+$/.test(a.view_key ?? ""));
  const street = cameras
    .filter((a) => (a.lighting ?? "DAY") === "DAY" && a.title)
    .sort((x, y) => (x.view_key ?? "").localeCompare(y.view_key ?? "", undefined, { numeric: true }))
    .map((a) => {
      const at = (lighting: "DUSK" | "NIGHT") => {
        const variant = cameras.find((v) => v.view_key === a.view_key && v.lighting === lighting);
        return variant ? image(variant) : undefined;
      };
      return {
        key: a.view_key ?? a.id,
        images: { DAY: image(a), DUSK: at("DUSK"), NIGHT: at("NIGHT") },
        title: localized(a.title, locale),
        caption: localized(a.caption, locale),
      };
    });

  return (
    <ExploreScene
      projectName={localized(p.name, locale)}
      projectHref={`/residences/${p.slug}`}
      bookHref={`/contact?project=${encodeURIComponent(p.code)}&kind=VISIT`}
      phase={t(`phase.${p.status}`)}
      illustrative={illustrative}
      buildings={buildings}
      initial={Math.max(
        0,
        buildings.findIndex((b) => b.code === wanted),
      )}
      street={street}
      startStreet={sp.view === "street"}
    />
  );
}
