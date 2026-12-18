import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const intlLocale = (locale: string) => (locale === "sq" ? "sq-AL" : "en-IE");

export function formatEuro(
  value: number | string | null | undefined,
  locale = "sq",
  cents = false,
  currency = "EUR",
) {
  return new Intl.NumberFormat(intlLocale(locale), {
    style: "currency",
    currency,
    minimumFractionDigits: cents ? 2 : 0,
    maximumFractionDigits: cents ? 2 : 0,
  }).format(Number(value ?? 0));
}

/** Compact money for KPI tiles: €1.2M, €480K. */
export function formatEuroCompact(
  value: number | string | null | undefined,
  locale = "sq",
  currency = "EUR",
) {
  return new Intl.NumberFormat(intlLocale(locale), {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(Number(value ?? 0));
}

export function formatNumber(value: number | string | null | undefined, locale = "sq", digits = 0) {
  return new Intl.NumberFormat(intlLocale(locale), { maximumFractionDigits: digits }).format(
    Number(value ?? 0),
  );
}

export function formatArea(value: number | string | null | undefined, locale = "sq") {
  return `${formatNumber(value, locale, 1)} m²`;
}

export function formatDate(value: string | Date | null | undefined, locale = "sq") {
  if (!value) return "—";
  const d =
    typeof value === "string" && value.length === 10 ? new Date(`${value}T12:00:00`) : new Date(value);
  return new Intl.DateTimeFormat(intlLocale(locale), {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(d);
}

export function formatDateTime(value: string | null | undefined, locale = "sq") {
  if (!value) return "—";
  return new Intl.DateTimeFormat(intlLocale(locale), {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function formatMonth(ym: string, locale = "sq") {
  return new Intl.DateTimeFormat(intlLocale(locale), { month: "short" }).format(
    new Date(`${ym}-15T12:00:00`),
  );
}

/** Whole days from today to `value` (negative = in the past). */
export function daysFrom(value: string, now = new Date()) {
  const d = new Date(value);
  return Math.round((d.getTime() - now.getTime()) / 86_400_000);
}

export function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

/** Pick the right language from a translatable API field {"sq": "...", "en": "..."}. */
export function localized(text: Record<string, string> | null | undefined, locale: string) {
  if (!text) return "";
  return text[locale] ?? text.sq ?? Object.values(text)[0] ?? "";
}

export function pct(part: number, total: number) {
  return total > 0 ? Math.round((part / total) * 100) : 0;
}

/** Round an axis maximum up to 1/2/2.5/5/10 x 10^n. */
export function niceMax(v: number) {
  if (v <= 0) return 1;
  const exp = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / exp;
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return step * exp;
}
