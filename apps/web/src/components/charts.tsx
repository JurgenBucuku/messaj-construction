"use client";

/**
 * Lightweight SVG charts (no chart library). Colours come from validated CSS tokens
 * (--series-*, --status-*) that switch per theme; identity is never colour-alone
 * (legend + labels), every mark has a hover/focus tooltip, and a table view exists.
 */
import { useTranslations } from "next-intl";
import { useState } from "react";
import { cn, pct } from "@/lib/utils";

/** Labels are formatted on the server (ICU data differs between Node and browsers). */
export type ChartMonth = {
  month: string;
  label: string;
  collected: number;
  due: number;
  collectedLabel: string;
  dueLabel: string;
};

export function CollectionsChart({
  data,
  max,
  ticks,
  labels,
}: {
  data: ChartMonth[];
  max: number;
  ticks: { value: number; label: string }[];
  labels: { collected: string; due: string; aria: string; showTable: string; month: string };
}) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 720;
  const H = 240;
  const pad = { l: 76, r: 8, t: 12, b: 28 };
  const band = (W - pad.l - pad.r) / data.length;
  const barW = Math.max(4, Math.min(16, band / 3.2));
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const series = [
    { key: "collected", label: labels.collected, color: "var(--series-1)" },
    { key: "due", label: labels.due, color: "var(--series-2)" },
  ] as const;
  const h = hover !== null ? data[hover] : null;

  return (
    <figure className="grid gap-3">
      <div className="flex flex-wrap items-center gap-4 text-xs">
        {series.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-2 font-medium text-muted-foreground">
            <span className="size-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />
            {s.label}
          </span>
        ))}
      </div>
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={labels.aria}>
          {ticks.map(({ value: v, label }) => (
            <g key={v}>
              <line
                x1={pad.l}
                x2={W - pad.r}
                y1={y(v)}
                y2={y(v)}
                stroke="var(--border)"
                strokeDasharray={v ? "3 4" : undefined}
              />
              <text x={pad.l - 8} y={y(v) + 4} textAnchor="end" className="fill-muted-foreground text-[10px]">
                {label}
              </text>
            </g>
          ))}
          {data.map((d, i) => {
            const cx = pad.l + band * i + band / 2;
            const vals = [d.collected, d.due];
            return (
              <g key={d.month}>
                {hover === i && (
                  <rect
                    x={pad.l + band * i + 2}
                    y={pad.t}
                    width={band - 4}
                    height={H - pad.t - pad.b}
                    rx={6}
                    fill="var(--muted)"
                  />
                )}
                {vals.map((v, k) => {
                  const x = cx + (k === 0 ? -barW - 1 : 1);
                  const top = y(v);
                  const hgt = Math.max(0, H - pad.b - top);
                  return (
                    <path
                      key={k}
                      d={roundedTop(x, top, barW, hgt, Math.min(4, hgt))}
                      fill={series[k].color}
                    />
                  );
                })}
                <text
                  x={cx}
                  y={H - 9}
                  textAnchor="middle"
                  className="fill-muted-foreground text-[10px] capitalize"
                >
                  {d.label}
                </text>
                {/* Hit target larger than the marks */}
                <rect
                  x={pad.l + band * i}
                  y={pad.t}
                  width={band}
                  height={H - pad.t}
                  fill="transparent"
                  tabIndex={0}
                  aria-label={`${d.month}: ${labels.collected} ${d.collectedLabel}, ${labels.due} ${d.dueLabel}`}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(i)}
                  onBlur={() => setHover(null)}
                  className="cursor-crosshair outline-none"
                />
              </g>
            );
          })}
        </svg>
        {h && hover !== null && (
          <div
            className="pointer-events-none absolute top-2 z-10 min-w-44 rounded-lg border border-border bg-elevated px-3 py-2 text-xs shadow-xl"
            style={{
              left: `clamp(0px, calc(${((pad.l + band * hover + band / 2) / W) * 100}% - 88px), calc(100% - 176px))`,
            }}
          >
            <p className="mb-1 font-bold capitalize">
              {h.label} {h.month.slice(0, 4)}
            </p>
            {series.map((s) => (
              <p key={s.key} className="flex items-center justify-between gap-4">
                <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                  <span className="size-2 rounded-sm" style={{ background: s.color }} />
                  {s.label}
                </span>
                <b className="tabular">{s.key === "collected" ? h.collectedLabel : h.dueLabel}</b>
              </p>
            ))}
          </div>
        )}
      </div>
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer font-semibold">{labels.showTable}</summary>
        <table className="mt-2 w-full text-left">
          <thead>
            <tr>
              <th className="py-1">{labels.month}</th>
              <th className="py-1 text-right">{labels.collected}</th>
              <th className="py-1 text-right">{labels.due}</th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.month} className="border-t border-border">
                <td className="py-1">{d.month}</td>
                <td className="tabular py-1 text-right">{d.collectedLabel}</td>
                <td className="tabular py-1 text-right">{d.dueLabel}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

const STATUS_COLORS: Record<string, string> = {
  AVAILABLE: "var(--status-available)",
  RESERVED: "var(--status-reserved)",
  CONTRACTED: "var(--status-contracted)",
  SOLD: "var(--status-sold)",
  BLOCKED: "var(--status-blocked)",
};

/** Single stacked bar of unit statuses with a counted legend (labels carry identity). */
export function StatusBar({ counts, compact }: { counts: Record<string, number>; compact?: boolean }) {
  const t = useTranslations("status");
  const [hover, setHover] = useState<string | null>(null);
  const order = ["AVAILABLE", "RESERVED", "CONTRACTED", "SOLD", "BLOCKED"].filter(
    (s) => (counts[s] ?? 0) > 0,
  );
  const total = order.reduce((s, k) => s + counts[k], 0);
  return (
    <div className="grid gap-3">
      <div
        className={cn(
          "flex w-full gap-[2px] overflow-hidden rounded-full bg-muted",
          compact ? "h-2" : "h-3.5",
        )}
      >
        {order.map((k) => (
          <div
            key={k}
            title={`${t(k)}: ${counts[k]} (${pct(counts[k], total)}%)`}
            onMouseEnter={() => setHover(k)}
            onMouseLeave={() => setHover(null)}
            className={cn(
              "h-full transition-opacity first:rounded-l-full last:rounded-r-full",
              hover && hover !== k && "opacity-40",
            )}
            style={{ width: `${(counts[k] / total) * 100}%`, background: STATUS_COLORS[k] }}
          />
        ))}
      </div>
      {!compact && (
        <ul className="flex flex-wrap gap-x-5 gap-y-2 text-xs">
          {order.map((k) => (
            <li
              key={k}
              onMouseEnter={() => setHover(k)}
              onMouseLeave={() => setHover(null)}
              className="inline-flex items-center gap-2"
            >
              <span className="size-2.5 rounded-full" style={{ background: STATUS_COLORS[k] }} aria-hidden />
              <span className="text-muted-foreground">{t(k)}</span>
              <b className="tabular">{counts[k]}</b>
              <span className="tabular text-muted-foreground">{pct(counts[k], total)}%</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Radial gauge for a single headline ratio (e.g. collected vs contracted). */
export function Ring({ value, label, size = 112 }: { value: number; label: string; size?: number }) {
  const r = 44;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, value));
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} role="img" aria-label={`${label}: ${v}%`}>
      <circle cx="50" cy="50" r={r} fill="none" stroke="currentColor" strokeOpacity="0.18" strokeWidth="8" />
      <circle
        cx="50"
        cy="50"
        r={r}
        fill="none"
        stroke="#5fe0cb"
        strokeWidth="8"
        strokeLinecap="round"
        strokeDasharray={`${(v / 100) * c} ${c}`}
        transform="rotate(-90 50 50)"
      />
      <text
        x="50"
        y="50"
        textAnchor="middle"
        dominantBaseline="central"
        className="fill-current font-display text-[22px] font-semibold"
      >
        {v}%
      </text>
    </svg>
  );
}

function roundedTop(x: number, y: number, w: number, h: number, r: number) {
  if (h <= 0) return "";
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}
