/**
 * Split levels of one storey ("Kati përdhe'" and "Kati përdhe''", each with its own flats) are one
 * floor for a visitor: grouped under the name without the primes, highest storey first.
 */
export type FloorGroup = {
  /** The lowest level of the group: the one its floor plan opens with. */
  level: number;
  levels: number[];
  name: string;
  /** Rail label: "K5", "K0", "P-1" (parking). */
  short: string;
};

const stripPrimes = (name: string) => name.replace(/['"’`]+$/u, "").trim();

export function floorGroups(
  levels: readonly number[],
  nameOf: (level: number) => string,
  duplexName: (base: string) => string,
): FloorGroup[] {
  const seen = new Set<number>();
  const groups: FloorGroup[] = [];
  for (const level of [...levels].sort((a, b) => b - a)) {
    if (seen.has(level)) continue;
    const name = nameOf(level);
    const base = stripPrimes(name);
    const members =
      base === name
        ? [level]
        : levels.filter((other) => {
            const n = nameOf(other);
            return n !== stripPrimes(n) && stripPrimes(n) === base;
          });
    members.forEach((m) => seen.add(m));
    const sorted = [...members].sort((a, b) => a - b);
    const title = sorted.length > 1 ? duplexName(base) : name;
    groups.push({ level: sorted[0], levels: sorted, name: title, short: shortName(title, sorted[0]) });
  }
  return groups;
}

/** "Kati 5" -> "K5", "Kati përdhe (dupleks)" -> "K0", "Parkimi Kati -1" -> "P-1". */
export function shortName(name: string, level: number): string {
  const number = /-?\d+/.exec(name.replace(/\([^)]*\)/g, ""))?.[0];
  if (/park/i.test(name)) return `P${number ?? level}`;
  return `K${number ?? (level === 0 ? 0 : level)}`;
}
