import { Building2, CalendarCheck2, Grid3x3, Layers, MapPin, Ruler } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArchitectureEditor, type Draft } from "@/components/architecture-editor";
import { DocumentsPanel } from "@/components/documents-panel";
import { AUTHORING_PERMISSIONS } from "@/lib/rbac";
import { can, getMe } from "@/lib/session";
import { assetPerms } from "@/lib/studio";
import { StatusBar } from "@/components/charts";
import { ProjectPublicForm } from "@/components/project-public-form";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { assetImage, CoverImage, StatCard } from "@/components/ui/layout";
import { ActionForm } from "@/components/ui/action-form";
import { setProjectCover } from "@/lib/actions";
import { Link } from "@/i18n/navigation";
import {
  api,
  ApiError,
  type Building,
  type GalleryImage,
  type InventorySummary,
  type Project,
} from "@/lib/api";
import { MapPanel } from "@/components/map-panel";
import { formatArea, localized, pct } from "@/lib/utils";

export default async function ProjectDetail({ params, searchParams }: PageProps<"/[locale]/projects/[id]">) {
  const { locale, id } = await params;
  const sp = await searchParams;
  // Deep link from the structure page: open the editor on one building/floor.
  const initial = {
    building: typeof sp.building === "string" ? sp.building : undefined,
    floor: typeof sp.floor === "string" ? sp.floor : undefined,
    kind: typeof sp.kind === "string" ? sp.kind : typeof sp.floor === "string" ? "FLOOR_PLAN_SVG" : undefined,
  };
  setRequestLocale(locale);
  const t = await getTranslations("projects");
  let project: Project;
  try {
    project = await api<Project>(`/projects/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const [inv, buildings, gallery] = await Promise.all([
    api<InventorySummary>(`/projects/${id}/inventory`),
    api<Building[]>(`/projects/${id}/buildings`),
    api<GalleryImage[]>(`/projects/${id}/gallery`),
  ]);
  const me = await getMe();
  const editable = can(me, "architectural_assets:view");
  const [assets, units] = editable
    ? await Promise.all([
        api<Draft[]>("/architecture/" + id),
        api<
          {
            id: string;
            code: string;
            status: string;
            floor_id: string;
            building_id: string;
            entrance_code: string | null;
          }[]
        >("/units?project_id=" + id),
      ])
    : ([[], []] as const);
  const perms = assetPerms(me);
  const counts = Object.fromEntries(inv.by_status.map((b) => [b.status, b.units]));
  const lat = Number(project.latitude);
  const lng = Number(project.longitude);
  const hasMap = Number.isFinite(lat) && Number.isFinite(lng) && lat !== 0;
  const name = localized(project.name, locale);

  return (
    <div className="bn-enter grid gap-6">
      <section className="relative h-[340px] overflow-hidden rounded-[22px] bg-nav text-white shadow-card sm:h-[420px]">
        <CoverImage
          src={assetImage(gallery[0]?.id, true)}
          alt={name}
          className="animate-drift absolute inset-0 size-full object-cover"
        />
        <div className="absolute inset-0 bg-[linear-gradient(0deg,#06161d_5%,rgb(6_22_29/0.15)_60%)]" />
        <Link
          href="/projects"
          className="glass absolute top-5 left-5 rounded-full px-3.5 py-1.5 text-xs font-semibold"
        >
          ← {t("all")}
        </Link>
        <div className="absolute right-6 bottom-6 left-6 flex flex-wrap items-end justify-between gap-4 sm:right-9 sm:bottom-8 sm:left-9">
          <div>
            <p className="flex items-center gap-1.5 text-xs font-semibold text-white/75">
              <MapPin className="size-3.5" aria-hidden /> {project.address}
            </p>
            <h1 className="font-display mt-1 text-[40px] leading-none font-medium sm:text-[56px]">{name}</h1>
          </div>
          <div className="flex gap-2">
            <Link href={`/inventory?project=${project.id}`} className={buttonVariants()}>
              <Grid3x3 aria-hidden /> {t("explore")}
            </Link>
            {can(me, AUTHORING_PERMISSIONS.structure) && (
              <Link
                href={`/projects/${project.id}/structure`}
                className={buttonVariants({ variant: "outline" })}
              >
                <Layers aria-hidden /> {t("structure")}
              </Link>
            )}
            <Link
              href={`/projects/import?project=${project.id}`}
              className={buttonVariants({ variant: "outline" })}
            >
              {t("importCenter")}
            </Link>
          </div>
        </div>
      </section>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={Building2}
          label={t("units")}
          value={inv.total_units}
          note={t("buildingsCount", { count: buildings.length })}
        />
        <StatCard
          icon={Grid3x3}
          tone="info"
          label={t("available")}
          value={counts.AVAILABLE ?? 0}
          note={`${pct(counts.AVAILABLE ?? 0, inv.total_units)}%`}
        />
        <StatCard
          icon={Ruler}
          tone="warning"
          label={t("unsoldArea")}
          value={formatArea(inv.unsold_area, locale)}
        />
        <StatCard
          icon={CalendarCheck2}
          label={t("delivery")}
          value={project.completion_label ?? "—"}
          note={t(`status.${project.status}`)}
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("floors")}</CardTitle>
              <CardDescription>{t("floorsHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-6">
            <StatusBar counts={counts} />
            {buildings.map((b) => (
              <div key={b.id} className="grid gap-2">
                <p className="text-xs font-bold text-muted-foreground">
                  {localized(b.name, locale)} · {t("entrances")}: {b.entrances.join(", ")}
                </p>
                <ul className="grid gap-1.5">
                  {b.floors.map((f) => (
                    <li key={f.id}>
                      <Link
                        href={`/inventory?project=${project.id}&floor=${f.level}`}
                        className="group grid grid-cols-[72px_minmax(0,1fr)_auto] items-center gap-3 rounded-md px-2 py-1.5 hover:bg-muted"
                      >
                        <span className="text-sm font-semibold">{localized(f.label, locale) || f.level}</span>
                        <span className="h-2.5 overflow-hidden rounded-full bg-muted group-hover:bg-card">
                          <span
                            className="block h-full rounded-full bg-status-available"
                            style={{ width: `${pct(f.available, f.units)}%` }}
                          />
                        </span>
                        <span className="tabular text-xs text-muted-foreground">
                          {t("freeOf", { free: f.available, total: f.units })}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </CardContent>
        </Card>

        <div className="grid gap-4">
          <Card className="overflow-hidden">
            {hasMap ? (
              <MapPanel latitude={lat} longitude={lng} name={name} heightClass="h-64" />
            ) : (
              <div className="grid h-64 place-items-center text-sm text-muted-foreground">{t("noMap")}</div>
            )}
            <CardContent className="pt-4 text-sm">
              <p className="font-semibold">{project.address}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{t("gallery")}</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {gallery.length ? (
                <ul className="grid grid-cols-3 gap-2">
                  {gallery.map((g, k) => (
                    <li key={g.id} className="grid gap-1.5">
                      <a
                        href={assetImage(g.id, true)!}
                        target="_blank"
                        rel="noreferrer"
                        className="group relative overflow-hidden rounded-md"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={assetImage(g.id, true)!}
                          alt={t("galleryImage", { n: k + 1 })}
                          loading="lazy"
                          className="aspect-[4/3] w-full object-cover transition-transform duration-500 group-hover:scale-105"
                        />
                        {g.cover && (
                          <span className="absolute top-1.5 left-1.5 rounded-full bg-primary px-2 py-0.5 text-[10px] font-semibold text-primary-foreground">
                            {t("cover")}
                          </span>
                        )}
                      </a>
                      {!g.cover && perms.publish && (
                        <ActionForm
                          action={setProjectCover}
                          submitLabel={t("makeCover")}
                          submitVariant="outline"
                          inline
                        >
                          <input type="hidden" name="id" value={g.id} />
                        </ActionForm>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">{t("galleryEmpty")}</p>
              )}
              {perms.upload && (
                <Link
                  href={`/projects/${project.id}?kind=GALLERY#architecture`}
                  className={buttonVariants({
                    variant: "outline",
                    size: "sm",
                    className: "justify-self-start",
                  })}
                >
                  {t("galleryUpload")}
                </Link>
              )}
              <p className="text-xs text-muted-foreground">{t("galleryHint")}</p>
            </CardContent>
          </Card>
        </div>
      </div>
      {editable && (
        <div id="architecture" className="scroll-mt-20">
          <ArchitectureEditor
            key={JSON.stringify(initial)}
            assets={[...assets]}
            units={[...units]}
            buildings={buildings}
            perms={perms}
            initial={initial}
            structureHref={`/projects/${project.id}/structure`}
          />
        </div>
      )}
      <DocumentsPanel owner={{ project_id: project.id }} />
      <ProjectPublicForm project={project} locale={locale} />
    </div>
  );
}
