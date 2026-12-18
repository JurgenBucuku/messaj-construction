"use client";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { useRouter } from "@/i18n/navigation";
import { apiMessage, DropZone, Progress, xhrUpload } from "./uploaders";

export type OnbBuilding = {
  id: string;
  code: string;
  entrances: string[];
  floors: { id: string; level: number }[];
};
export type OnbUnit = {
  id: string;
  code: string;
  building_id: string;
  floor_id: string;
  entrance_code: string | null;
};
type Suggestion = {
  filename: string;
  kind: string | null;
  building_id: string | null;
  entrance: string | null;
  floor_id: string | null;
  unit_id: string | null;
  status: "matched" | "ambiguous" | "unmatched" | "invalid";
  reasons: string[];
};
type Row = Suggestion & {
  file: File;
  reviewed: boolean;
  state: "idle" | "uploading" | "done" | "error";
  pct: number;
  message?: string;
};

const KINDS = ["RENDER", "GALLERY", "FLOOR_PLAN_SVG", "UNIT_PLAN", "ATTACHMENT", "CAD", "VIDEO"];
const ACCEPT = ".svg,.png,.jpg,.jpeg,.webp,.pdf,.dwg,.dxf,.mp4";

/** A single-purpose upload ("photos for the gallery", "floor plans", …) instead of the mixed one. */
export type UploadTask = "GALLERY" | "RENDER" | "FLOOR_PLAN_SVG" | "UNIT_PLAN" | "DOCS";
const TASK_ACCEPT: Record<UploadTask, string> = {
  GALLERY: ".png,.jpg,.jpeg,.webp",
  RENDER: ".png,.jpg,.jpeg,.webp,.svg",
  FLOOR_PLAN_SVG: ".svg,.png,.jpg,.jpeg,.webp,.pdf",
  UNIT_PLAN: ".svg,.png,.jpg,.jpeg,.webp,.pdf",
  DOCS: ".pdf,.dwg,.dxf",
};
const TASK_KINDS: Record<UploadTask, string[]> = {
  GALLERY: ["GALLERY"],
  RENDER: ["RENDER"],
  FLOOR_PLAN_SVG: ["FLOOR_PLAN_SVG"],
  UNIT_PLAN: ["UNIT_PLAN"],
  DOCS: ["ATTACHMENT", "CAD"],
};
const taskKind = (task: UploadTask, filename: string) =>
  task === "DOCS" ? (/\.(dwg|dxf)$/i.test(filename) ? "CAD" : "ATTACHMENT") : task;

/**
 * Bulk architectural upload: files → mapping suggestions (file-name conventions or a
 * manifest) → explicit review → upload as DRAFTS (never published by file name).
 * Ambiguous / unmatched rows must be reviewed manually before they can be uploaded.
 *
 * With `task` the page is single-purpose: the type is already chosen, the object is picked
 * for you when the project has only one, and only the columns that type needs are shown, so
 * dropping the files and pressing "Upload" is all that is left.
 */
export function BulkAssets({
  projectId,
  buildings,
  units,
  task,
}: {
  projectId: string;
  buildings: OnbBuilding[];
  units: OnbUnit[];
  task?: UploadTask;
}) {
  const t = useTranslations("onboarding.assets");
  const tc = useTranslations("onboarding");
  const tk = useTranslations("onboarding.task");
  const router = useRouter();
  const [rows, setRows] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const abort = useRef<AbortController | null>(null);

  const patchRow = (i: number, p: Partial<Row>) =>
    setRows((rs) => rs.map((r, k) => (k === i ? { ...r, ...p } : r)));

  const suggest = async (files: File[], manifest?: File) => {
    let list: Suggestion[] = [];
    if (manifest) {
      const data = new FormData();
      data.set("file", manifest);
      const r = await xhrUpload(`projects/${projectId}/assets/manifest`, data, () => {});
      if (!r.ok) return setNote(apiMessage(r.body, tc("uploadFailed")));
      list = r.body as Suggestion[];
    } else {
      const res = await fetch(`/api/onboarding/projects/${projectId}/assets/suggest`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ filenames: files.map((f) => f.name) }),
      });
      if (!res.ok) return setNote(tc("uploadFailed"));
      list = (await res.json()) as Suggestion[];
    }
    return list;
  };

  const soleBuilding = buildings.length === 1 ? buildings[0].id : null;
  const needsFloor = (kind: string | null) => kind === "FLOOR_PLAN_SVG" || kind === "UNIT_PLAN";

  const addFiles = async (files: File[]) => {
    setNote("");
    // Gallery photos need no mapping from file names, so no round trip is made for them.
    const list = (task === "GALLERY" ? [] : await suggest(files)) ?? [];
    setRows((prev) => [
      ...prev,
      ...files.map((file, i) => {
        const s = list[i] ?? emptySuggestion(file.name);
        if (!task) return { ...s, file, reviewed: s.status === "matched", state: "idle" as const, pct: 0 };
        const kind = taskKind(task, file.name);
        return {
          ...s,
          kind,
          building_id: s.building_id ?? soleBuilding,
          floor_id: needsFloor(kind) ? s.floor_id : null,
          unit_id: kind === "UNIT_PLAN" ? s.unit_id : null,
          file,
          reviewed: true,
          state: "idle" as const,
          pct: 0,
        };
      }),
    ]);
  };

  const applyBuildingToAll = (id: string) =>
    setRows((rs) =>
      rs.map((r) =>
        r.state === "done"
          ? r
          : { ...r, building_id: id || null, floor_id: null, unit_id: null, entrance: null },
      ),
    );

  const applyManifest = async (files: File[]) => {
    if (!files[0]) return;
    const list = (await suggest([], files[0])) ?? [];
    const byName = new Map(list.map((s) => [s.filename, s]));
    setRows((prev) =>
      prev.map((r) =>
        byName.has(r.filename)
          ? { ...r, ...byName.get(r.filename)!, reviewed: byName.get(r.filename)!.status === "matched" }
          : r,
      ),
    );
  };

  const valid = (r: Row) =>
    !!r.kind &&
    !!r.building_id &&
    (!["FLOOR_PLAN_SVG", "UNIT_PLAN"].includes(r.kind) || !!r.floor_id) &&
    (r.kind !== "UNIT_PLAN" || !!r.unit_id) &&
    (!!task || r.reviewed);

  const cols = task
    ? [
        "file",
        ...(task === "DOCS" ? ["kind"] : []),
        "building",
        ...(["RENDER", "FLOOR_PLAN_SVG", "UNIT_PLAN"].includes(task) && buildings.some((b) => b.entrances.length)
          ? ["entrance"]
          : []),
        ...(task === "FLOOR_PLAN_SVG" || task === "UNIT_PLAN" ? ["floor"] : []),
        ...(task === "UNIT_PLAN" ? ["unit"] : []),
        "upload",
      ]
    : ["file", "status", "kind", "building", "entrance", "floor", "unit", "reviewed", "upload"];
  const show = (c: string) => cols.includes(c);
  const pending = rows.filter((r) => r.state !== "done" && valid(r)).length;
  const allDone = rows.length > 0 && rows.every((r) => r.state === "done");
  const missing = rows.filter((r) => r.state === "idle" && !valid(r)).length;

  const uploadAll = async () => {
    setBusy(true);
    abort.current = new AbortController();
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i];
      if (r.state === "done" || !valid(r)) continue;
      if (abort.current.signal.aborted) break;
      patchRow(i, { state: "uploading", pct: 0 });
      const data = new FormData();
      data.set("file", r.file);
      data.set("building_id", r.building_id!);
      data.set("kind", r.kind!);
      if (r.entrance) data.set("entrance", r.entrance);
      if (r.floor_id) data.set("floor_id", r.floor_id);
      if (r.unit_id) data.set("unit_id", r.unit_id);
      const res = await xhrUpload("architecture", data, (pct) => patchRow(i, { pct }), abort.current.signal);
      patchRow(
        i,
        res.ok
          ? { state: "done", pct: 100 }
          : {
              state: "error",
              message: res.status === -1 ? t("cancelled") : apiMessage(res.body, tc("uploadFailed")),
            },
      );
    }
    setBusy(false);
    router.refresh();
  };

  return (
    <div className="grid gap-4" data-testid="bulk-assets">
      <DropZone
        accept={task ? TASK_ACCEPT[task] : ACCEPT}
        multiple
        onFiles={addFiles}
        label={task ? tk(`${task}.drop`) : t("drop")}
        hint={task ? tk(`${task}.formats`) : t("dropHint")}
        disabled={busy}
      />
      {rows.length > 0 && (
        <>
          {!task && (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-primary dark:text-secondary-foreground">
                <input
                  type="file"
                  accept=".csv,.xlsx"
                  className="sr-only"
                  onChange={(e) => applyManifest(Array.from(e.target.files ?? []))}
                />
                {t("manifest")}
              </label>
              <span className="text-xs text-muted-foreground">{t("reviewHint")}</span>
            </div>
          )}
          {task && buildings.length > 1 && (
            <label className="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {tk("applyBuilding")}
              <Select
                className="w-auto min-w-40"
                value=""
                disabled={busy}
                onChange={(e) => applyBuildingToAll(e.target.value)}
              >
                <option value="">—</option>
                {buildings.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.code}
                  </option>
                ))}
              </Select>
            </label>
          )}
          <div className="overflow-x-auto rounded-xl border border-border">
            <table className={task ? "w-full min-w-[560px] text-sm" : "w-full min-w-[1180px] text-sm"}>
              <thead className="bg-muted/60 text-left text-xs">
                <tr>
                  {cols.map((h) => (
                    <th key={h} className="px-3 py-2 font-semibold">
                      {t(`col.${h}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const b = buildings.find((x) => x.id === r.building_id);
                  const floorUnits = units.filter(
                    (u) => u.floor_id === r.floor_id && (!r.entrance || u.entrance_code === r.entrance),
                  );
                  const lock = busy || r.state === "done";
                  return (
                    <tr
                      key={`${r.filename}-${i}`}
                      className="border-t border-border align-top"
                      data-file={r.filename}
                    >
                      <td className="px-3 py-2 font-medium break-all">{r.filename}</td>
                      {show("status") && (
                        <td className="px-3 py-2">
                          <Badge
                            tone={
                              r.status === "matched"
                                ? "success"
                                : r.status === "ambiguous"
                                  ? "warning"
                                  : "neutral"
                            }
                          >
                            {t(`status.${r.status}`)}
                          </Badge>
                          {r.reasons.length > 0 && (
                            <p className="mt-1 text-[11px] text-muted-foreground">
                              {r.reasons.map((x) => t(`reason.${x}`)).join(" · ")}
                            </p>
                          )}
                        </td>
                      )}
                      {show("kind") && (
                        <td className="px-3 py-2">
                          <Select
                            aria-label={t("col.kind")}
                            className="min-w-40"
                            value={r.kind ?? ""}
                            disabled={lock}
                            onChange={(e) => patchRow(i, { kind: e.target.value || null, reviewed: false })}
                          >
                            <option value="">—</option>
                            {(task ? TASK_KINDS[task] : KINDS).map((k) => (
                              <option key={k} value={k}>
                                {t(`kind.${k}`)}
                              </option>
                            ))}
                          </Select>
                        </td>
                      )}
                      <td className="px-3 py-2">
                        <Lookup
                          aria-label={t("col.building")}
                          className="min-w-28"
                          value={r.building_id ?? ""}
                          disabled={lock}
                          emptyOption="—"
                          onChange={(v) =>
                            patchRow(i, {
                              building_id: v || null,
                              floor_id: null,
                              unit_id: null,
                              entrance: null,
                              reviewed: false,
                            })
                          }
                          options={buildings.map((x) => ({ value: x.id, label: x.code }))}
                        />
                      </td>
                      {show("entrance") && (
                        <td className="px-3 py-2">
                          <Lookup
                            aria-label={t("col.entrance")}
                            className="min-w-24"
                            value={r.entrance ?? ""}
                            disabled={lock || !b}
                            emptyOption="—"
                            onChange={(v) =>
                              patchRow(i, { entrance: v || null, unit_id: null, reviewed: false })
                            }
                            options={(b?.entrances ?? []).map((x) => ({ value: x, label: x }))}
                          />
                        </td>
                      )}
                      {show("floor") && (
                        <td className="px-3 py-2">
                          <Lookup
                            aria-label={t("col.floor")}
                            className="min-w-24"
                            value={r.floor_id ?? ""}
                            disabled={lock || !b}
                            emptyOption="—"
                            onChange={(v) =>
                              patchRow(i, { floor_id: v || null, unit_id: null, reviewed: false })
                            }
                            options={(b?.floors ?? []).map((f) => ({ value: f.id, label: String(f.level) }))}
                          />
                        </td>
                      )}
                      {show("unit") && (
                        <td className="px-3 py-2">
                          <Lookup
                            aria-label={t("col.unit")}
                            className="min-w-32"
                            value={r.unit_id ?? ""}
                            disabled={lock || !r.floor_id}
                            emptyOption="—"
                            onChange={(v) => patchRow(i, { unit_id: v || null, reviewed: false })}
                            options={floorUnits.map((u) => ({ value: u.id, label: u.code }))}
                          />
                        </td>
                      )}
                      {show("reviewed") && (
                        <td className="px-3 py-2">
                          <input
                            type="checkbox"
                            aria-label={t("col.reviewed")}
                            checked={r.reviewed}
                            disabled={lock}
                            onChange={(e) => patchRow(i, { reviewed: e.target.checked })}
                            className="size-4 accent-[var(--primary)]"
                          />
                        </td>
                      )}
                      <td className="px-3 py-2 text-xs">
                        {r.state === "uploading" && <Progress value={r.pct} label={tc("uploading")} />}
                        {r.state === "done" && (
                          <span className="font-semibold text-success">{t("uploaded")}</span>
                        )}
                        {r.state === "error" && <span className="text-destructive">{r.message}</span>}
                        {r.state === "idle" && !valid(r) && (
                          <span className="text-muted-foreground">
                            {task ? tk("needsFields") : t("needsReview")}
                          </span>
                        )}
                        {r.state === "idle" && valid(r) && task && (
                          <span className="text-muted-foreground">{tk("ready")}</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              onClick={uploadAll}
              disabled={busy || pending === 0}
            >
              {task ? tk(`${task}.upload`, { count: pending }) : t("uploadDrafts", { count: pending })}
            </Button>
            {busy && (
              <Button type="button" variant="outline" onClick={() => abort.current?.abort()}>
                {t("cancel")}
              </Button>
            )}
            {!busy && (
              <Button type="button" variant="ghost" onClick={() => setRows([])}>
                {tc("clear")}
              </Button>
            )}
          </div>
          {task && allDone && (
            <div
              role="status"
              data-testid="upload-next"
              className="rounded-xl border border-success/40 bg-success-soft p-4 text-sm"
            >
              <p className="font-semibold">{tk("doneTitle")}</p>
              <p className="mt-1">{tk(`${task}.next`)}</p>
              <a href="#uploaded" className="mt-2 inline-block font-semibold text-primary underline">
                {tk("goToUploaded")}
              </a>
            </div>
          )}
          <p className="text-[11px] text-muted-foreground">{task ? tk("draftNote") : t("draftNote")}</p>
          {task && missing > 0 && !busy && (
            <p className="text-xs text-warning">{tk("missing", { count: missing })}</p>
          )}
        </>
      )}
      {note && (
        <p role="alert" className="text-sm text-destructive">
          {note}
        </p>
      )}
    </div>
  );
}

function emptySuggestion(filename: string): Suggestion {
  return {
    filename,
    kind: null,
    building_id: null,
    entrance: null,
    floor_id: null,
    unit_id: null,
    status: "unmatched",
    reasons: [],
  };
}
