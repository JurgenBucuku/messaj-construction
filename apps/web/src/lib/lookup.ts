/** One choice of a Lookup (searchable select). */
export type LookupOption = {
  value: string;
  label: string;
  /** Secondary text shown under the label; also searched. */
  description?: string;
  /** Extra search terms that are not shown. */
  keywords?: string[];
  disabled?: boolean;
};

/**
 * Search-friendly form of a text: lower case, without diacritics (Albanian ë/ç match e/c),
 * whitespace collapsed.
 */
export function normalizeSearch(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Options whose label, description or keywords contain every word of the query, anywhere,
 * ignoring case and accents. Keeps the original order; an empty query returns all options.
 */
export function filterLookupOptions<T extends LookupOption>(options: readonly T[], query: string): T[] {
  const words = normalizeSearch(query).split(" ").filter(Boolean);
  if (!words.length) return [...options];
  return options.filter((o) => {
    const haystack = normalizeSearch([o.label, o.description ?? "", ...(o.keywords ?? [])].join(" "));
    return words.every((w) => haystack.includes(w));
  });
}
