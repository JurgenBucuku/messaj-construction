/**
 * The number people use for a unit, taken from its code: "Q2/K4A11" -> "11", "Q2/KPD3" -> "3",
 * "Q2/B1P007" -> "7". Falls back to the whole code when it has no number.
 */
export function unitNumber(code: string): string {
  const digits = /(\d+)\D*$/.exec(code)?.[1];
  return digits ? String(Number(digits)) : code;
}

/** "Apartamenti 11 (1+1)" (+ " · E shitur" when the status is worth telling), like a sales album. */
export function unitDisplayName(
  name: (n: string) => string,
  code: string,
  typology: string | null,
  status?: string | null,
): string {
  const base = `${name(unitNumber(code))}${typology ? ` (${typology})` : ""}`;
  return status ? `${base} · ${status}` : base;
}
