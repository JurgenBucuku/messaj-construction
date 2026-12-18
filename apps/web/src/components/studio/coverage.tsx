import type { StudioCoverage } from "@/lib/api";

function Meter({ value, total, label }: { value: number; total: number; label: string }) {
  const pct = total ? Math.round((value / total) * 100) : 0;
  return (
    <div className="grid gap-1" title={`${label}: ${value}/${total}`}>
      <div className="flex justify-between text-[11px] text-muted-foreground">
        <span>{label}</span>
        <span className="tabular">
          {value}/{total}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function CoverageMeters({ c, t }: { c: StudioCoverage; t: (k: string) => string }) {
  return (
    <div className="grid min-w-52 gap-2">
      <Meter value={c.floors_on_facade} total={c.floors} label={t("floorsOnFacade")} />
      <Meter value={c.floors_with_plan} total={c.floors} label={t("floorsWithPlan")} />
      <Meter value={c.units_mapped} total={c.units} label={t("unitsMapped")} />
      <Meter value={c.units_with_plan} total={c.units} label={t("unitsWithPlan")} />
    </div>
  );
}
