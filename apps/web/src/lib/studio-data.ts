import "server-only";
import type { Draft, LinkedPlan } from "@/components/architecture-editor";
import { api, apiOptional, type Building, type Project } from "@/lib/api";
import { resolveDrawing } from "@/lib/architecture-resolution";

export type StudioUnit = {
  id: string;
  code: string;
  status: string;
  floor_id: string;
  building_id: string;
  entrance_code: string | null;
  typology?: string | null;
  unit_type?: string;
};
export type Params = Record<string, string | string[] | undefined>;
export const param = (sp: Params, k: string) => (typeof sp[k] === "string" ? (sp[k] as string) : "");

/** Selected project with its buildings, units (status from inventory) and assets. */
export async function loadProject(sp: Params) {
  const projects = await api<Project[]>("/projects");
  const project = projects.find((p) => p.id === param(sp, "project")) ?? projects[0] ?? null;
  if (!project) return { projects, project: null, buildings: [], units: [], assets: [] };
  const [buildings, units, assets] = await Promise.all([
    api<Building[]>(`/projects/${project.id}/buildings`),
    api<StudioUnit[]>(`/units?project_id=${project.id}`),
    apiOptional<(Draft & { review_status: string })[]>(`/architecture/${project.id}`),
  ]);
  const resolvedAssets =
    assets ??
    (
      await apiOptional<(Draft & { review_status: string; entrance?: string })[]>(
        `/architecture/${project.id}/explorer?drafts=true`,
      )
    )?.map((asset) => ({ ...asset, entrance_code: asset.entrance ?? null })) ??
    [];
  return { projects, project, buildings, units, assets: resolvedAssets };
}

/** Floor id -> its newest live or in-progress detailed floor plan (facade click preview). */
export function floorPlanLinks(
  assets: Draft[],
  projectId: string,
  label: (a: Draft) => string,
  entrance?: string,
) {
  const out: Record<string, LinkedPlan> = {};
  for (const floorId of new Set(
    assets.map((asset) => asset.floor_id).filter((id): id is string => Boolean(id)),
  )) {
    const { asset: a } = resolveDrawing(assets, { kind: "FLOOR_PLAN_SVG", floorId, entrance, drafts: true });
    if (!a) continue;
    out[floorId] = {
      id: a.id,
      label: label(a),
      published: a.published,
      href: `/studio/floor-plans?project=${projectId}&building=${a.building_id}&floor=${floorId}&entrance=${encodeURIComponent(entrance ?? "")}&asset=${a.id}`,
    };
  }
  return out;
}
