"use client";

import { Calculator, GitCompareArrows, Heart } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Link, useRouter } from "@/i18n/navigation";
import { mergeFavorites, syncFavorite } from "@/lib/actions";
import { cn, formatEuro } from "@/lib/utils";

/* Local lists (favorites / compare) live in localStorage so anonymous visitors keep them.
   A tiny external store keeps every button on the page in sync. */
const KEYS = { favorites: "messaj.favorites", compare: "messaj.compare" } as const;
type ListKey = keyof typeof KEYS;
export const COMPARE_MAX = 3;
const listeners = new Set<() => void>();
const cache: Partial<Record<ListKey, { raw: string | null; value: string[] }>> = {};

function read(key: ListKey): string[] {
  if (typeof window === "undefined") return [];
  const raw = window.localStorage.getItem(KEYS[key]);
  const hit = cache[key];
  if (hit && hit.raw === raw) return hit.value;
  let value: string[] = [];
  try {
    const parsed = JSON.parse(raw ?? "[]");
    value = Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string").slice(0, 50) : [];
  } catch {
    value = [];
  }
  cache[key] = { raw, value };
  return value;
}
function write(key: ListKey, value: string[]) {
  window.localStorage.setItem(KEYS[key], JSON.stringify(value));
  listeners.forEach((l) => l());
}
function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}
const EMPTY: string[] = [];
export function useList(key: ListKey) {
  return useSyncExternalStore(
    subscribe,
    () => read(key),
    () => EMPTY,
  );
}

export function FavoritesSync({ userId }: { userId?: string }) {
  useEffect(() => {
    let cancelled = false;
    const owner = window.localStorage.getItem("messaj.favorites.owner");
    const guest = owner === null ? read("favorites") : [];
    if (!userId) {
      if (owner) {
        write("favorites", []);
        window.localStorage.removeItem("messaj.favorites.owner");
      }
      return;
    }
    if (owner !== userId) write("favorites", []);
    window.localStorage.setItem("messaj.favorites.owner", userId);
    void mergeFavorites(guest).then((ids) => {
      if (!cancelled && ids) write("favorites", ids);
    });
    return () => {
      cancelled = true;
    };
  }, [userId]);
  return null;
}

export function RemoveSelection({
  unitId,
  ids,
  favorites,
}: {
  unitId: string;
  ids: string[];
  favorites: boolean;
}) {
  const t = useTranslations("public.unit");
  const router = useRouter();
  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={() => {
        const remaining = ids.filter((id) => id !== unitId);
        if (!favorites) write("compare", remaining);
        router.replace("/compare?ids=" + remaining.join(",") + (favorites ? "&favorites=1" : ""));
      }}
    >
      {t("compareRemove")}
    </Button>
  );
}

export function FavoriteButton({
  unitId,
  signedIn,
  compact,
}: {
  unitId: string;
  signedIn?: boolean;
  compact?: boolean;
}) {
  const t = useTranslations("public.unit");
  const favs = useList("favorites");
  const on = favs.includes(unitId);
  return (
    <Button
      type="button"
      variant="outline"
      size={compact ? "icon" : "sm"}
      aria-pressed={on}
      aria-label={on ? t("unfavorite") : t("favorite")}
      onClick={() => {
        const next = on ? favs.filter((x) => x !== unitId) : [...favs, unitId];
        write("favorites", next);
        if (signedIn) void syncFavorite(unitId, !on);
      }}
    >
      <Heart className={cn(on && "fill-current text-destructive")} aria-hidden />
      {!compact && (on ? t("favorited") : t("favorite"))}
    </Button>
  );
}

export function CompareButton({ unitId, compact }: { unitId: string; compact?: boolean }) {
  const t = useTranslations("public.unit");
  const list = useList("compare");
  const on = list.includes(unitId);
  const full = !on && list.length >= COMPARE_MAX;
  return (
    <Button
      type="button"
      variant="outline"
      size={compact ? "icon" : "sm"}
      aria-pressed={on}
      disabled={full}
      title={full ? t("compareFull", { n: COMPARE_MAX }) : undefined}
      aria-label={on ? t("compareRemove") : t("compareAdd")}
      onClick={() => write("compare", on ? list.filter((x) => x !== unitId) : [...list, unitId])}
    >
      <GitCompareArrows aria-hidden />
      {!compact && (on ? t("compareAdded") : t("compareAdd"))}
    </Button>
  );
}

/** Floating link to the comparison page while something is selected. */
export function CompareBar() {
  const t = useTranslations("public.unit");
  const list = useList("compare");
  if (list.length === 0) return null;
  return (
    <div className="fixed right-4 bottom-4 z-40 flex items-center gap-2 rounded-full border border-border bg-card px-3 py-2 shadow-card print:hidden">
      <span className="text-xs font-semibold">
        {t("compareCount", { count: list.length, max: COMPARE_MAX })}
      </span>
      <Link href={`/compare?ids=${list.join(",")}`} className={buttonVariants({ size: "sm" })}>
        {t("compareOpen")}
      </Link>
      <Button type="button" size="sm" variant="ghost" onClick={() => write("compare", [])}>
        {t("compareClear")}
      </Button>
    </div>
  );
}

/** Lists the visitor's local favorites on the finder page. */
export function FavoritesLink() {
  const t = useTranslations("public.unit");
  const favs = useList("favorites");
  if (favs.length === 0) return null;
  return (
    <Link
      href={`/compare?ids=${favs.slice(0, 12).join(",")}&favorites=1`}
      className={buttonVariants({ variant: "outline", size: "sm" })}
    >
      <Heart className="fill-current text-destructive" aria-hidden />{" "}
      {t("favoritesCount", { count: favs.length })}
    </Link>
  );
}

/** Indicative payment scenario; integer cents, last installment absorbs rounding.
 * The initial price comes from the page; each apartment page mounts its own instance. */
export function PaymentCalculator({ price }: { price: number | null }) {
  const t = useTranslations("public.calc");
  const locale = useLocale();
  const [total, setTotal] = useState<number | null>(price);
  const [down, setDown] = useState(30);
  const [months, setMonths] = useState(12);
  const r = useMemo(() => {
    const cents = Math.max(0, Math.round((total ?? 0) * 100));
    const d = Math.round((cents * Math.min(100, Math.max(0, down))) / 100);
    const n = Math.min(120, Math.max(1, Math.trunc(months) || 1));
    const rest = cents - d;
    const each = Math.floor(rest / n);
    return { down: d / 100, rest: rest / 100, each: each / 100, last: (rest - each * (n - 1)) / 100, n };
  }, [total, down, months]);
  return (
    <section
      aria-labelledby="calc-title"
      className="grid gap-4 rounded-2xl border border-border bg-card p-5 shadow-card"
    >
      <h3 id="calc-title" className="inline-flex items-center gap-2 font-display text-xl font-medium">
        <Calculator className="size-5 text-primary" aria-hidden /> {t("title")}
      </h3>
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          [t(price === null ? "hypotheticalPrice" : "price"), total, setTotal, 1000, 1, undefined],
          [t("downPct"), down, setDown, 5, 0, 100],
          [t("months"), months, setMonths, 1, 1, 120],
        ].map(([label, value, set, step, min, max]) => (
          <label key={label as string} className="grid gap-1.5 text-xs font-semibold">
            {label as string}
            <input
              type="number"
              inputMode="decimal"
              value={(value as number | null) ?? ""}
              step={step as number}
              min={min as number}
              max={max as number | undefined}
              onChange={(e) =>
                (set as (v: number | null) => void)(e.target.value === "" ? null : Number(e.target.value))
              }
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            />
          </label>
        ))}
      </div>
      {total !== null && total > 0 && (
        <>
          <label className="grid gap-1.5 text-xs font-semibold">
            {t("down")}
            <input
              type="number"
              min={0}
              max={total}
              step="0.01"
              value={r.down}
              onChange={(e) =>
                setDown(total > 0 ? Math.min(100, Math.max(0, (Number(e.target.value) / total) * 100)) : 0)
              }
              className="h-10 rounded-md border border-input bg-background px-3"
            />
          </label>
          <dl className="grid gap-2 sm:grid-cols-3" aria-live="polite">
            {[
              [t("down"), r.down],
              [t("rest"), r.rest],
              [t("installment", { n: r.n }), r.each],
            ].map(([k, v]) => (
              <div key={k as string} className="rounded-xl bg-muted/60 px-3 py-2.5">
                <dt className="text-[11px] text-muted-foreground">{k as string}</dt>
                <dd className="font-display tabular text-lg font-semibold">
                  {formatEuro(v as number, locale, true)}
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
      {r.last !== r.each && (
        <p className="text-[11px] text-muted-foreground">
          {t("lastAdjusted", { amount: formatEuro(r.last, locale, true) })}
        </p>
      )}
      <p className="text-[11px] font-medium text-warning">{t("disclaimer")}</p>
    </section>
  );
}
