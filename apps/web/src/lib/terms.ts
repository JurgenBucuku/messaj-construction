/**
 * Client-side preview of the negotiated terms (FR-014/FR-015). Mirrors
 * apps/api/app/modules/sales/terms.py; the API recomputes and validates everything and
 * rejects a total that does not match (pricing.total_mismatch), so this is display only.
 * Integer cents arithmetic avoids floating point drift; rounding is ROUND_HALF_UP.
 */
import { addMonths } from "./schedule";

export type PayMethod = "BANK" | "CASH" | "CLEARING";
export type Line = { due_date: string; amount: string; method: PayMethod; description: string };

const toCents = (v: string | number) => Math.round(Number(String(v).replace(",", ".")) * 100);

/** area (m², 2 dp) x price per m² (2 dp) -> total in cents, half up. */
export function agreementCents(area: string | number, ppm2: string | number): number {
  const a = toCents(area);
  const p = toCents(ppm2);
  if (!Number.isFinite(a) || !Number.isFinite(p) || a <= 0 || p <= 0) return 0;
  return Math.floor((a * p + 50) / 100);
}

export const fromCents = (c: number) => (c / 100).toFixed(2);

export function discount(listPrice: string | number | null | undefined, totalCents: number) {
  const list = listPrice ? toCents(listPrice) : 0;
  if (list <= 0 || totalCents <= 0) return { amount: 0, pct: 0 };
  const amount = list - totalCents;
  return { amount: amount / 100, pct: Math.round((amount / list) * 10000) / 100 };
}

export function summarize(lines: Line[], totalCents: number) {
  const by: Record<PayMethod, number> = { BANK: 0, CASH: 0, CLEARING: 0 };
  let sum = 0;
  let invalid = false;
  for (const l of lines) {
    const c = toCents(l.amount);
    if (!l.due_date || !Number.isFinite(c) || c <= 0) invalid = true;
    else {
      by[l.method] += c;
      sum += c;
    }
  }
  const methods = (Object.keys(by) as PayMethod[]).filter((m) => by[m] > 0);
  const settlement = methods.length === 1 ? methods[0] : methods.length > 1 ? "MIXED" : null;
  return {
    sum,
    by,
    settlement,
    difference: totalCents - sum,
    valid: !invalid && lines.length > 0 && sum === totalCents && totalCents > 0,
  };
}

/** What the generator plans for each due date: one method, or bank + cash ("MIXED"). */
export type GenMethod = PayMethod | "MIXED";

/**
 * Down payment + N equal installments; the last one absorbs the cents. "MIXED" splits every
 * due date (down payment included) into a bank and a cash line by `bankPct`; otherwise the
 * down payment is bank, as before.
 */
export function generate(
  totalCents: number,
  firstDue: string,
  downPct: number,
  n: number,
  everyMonths: number,
  method: GenMethod,
  labels: { down: string; installment: (k: number) => string },
  bankPct = 100,
): Line[] {
  if (totalCents <= 0 || !firstDue) return [];
  const out: Line[] = [];
  const push = (due_date: string, cents: number, m: PayMethod, description: string) => {
    if (method !== "MIXED") {
      out.push({ due_date, amount: fromCents(cents), method: m, description });
      return;
    }
    const pctBank = Math.min(100, Math.max(0, bankPct));
    const bank = Math.round((cents * pctBank) / 100);
    if (bank > 0) out.push({ due_date, amount: fromCents(bank), method: "BANK", description });
    if (cents - bank > 0) out.push({ due_date, amount: fromCents(cents - bank), method: "CASH", description });
  };
  const down = Math.round((totalCents * downPct) / 100);
  if (down > 0) push(firstDue, down, "BANK", labels.down);
  const rest = totalCents - down;
  const own: PayMethod = method === "MIXED" ? "BANK" : method;
  const count = Math.max(0, Math.trunc(n));
  if (count > 0 && rest > 0) {
    const each = Math.floor(rest / count);
    for (let k = 0; k < count; k++) {
      const amount = k < count - 1 ? each : rest - each * (count - 1);
      push(
        addMonths(firstDue, (k + (down > 0 ? 1 : 0)) * everyMonths),
        amount,
        own,
        labels.installment(k + 1),
      );
    }
  } else if (rest > 0) {
    push(firstDue, rest, own, labels.installment(1));
  }
  return out;
}

/**
 * One due date of the schedule as people agree it: how much in bank, in cash and (rarely) by
 * clearing. The API keeps one installment per method, so a row becomes up to three lines.
 */
export type Row = {
  due_date: string;
  bank: string;
  cash: string;
  clearing: string;
  description: string;
};

const ROW_KEY: Record<PayMethod, "bank" | "cash" | "clearing"> = {
  BANK: "bank",
  CASH: "cash",
  CLEARING: "clearing",
};

/** Lines -> rows: consecutive lines of the same date (one per method) share a row. */
export function toRows(lines: Line[]): Row[] {
  const rows: Row[] = [];
  for (const l of lines) {
    const last = rows.at(-1);
    const key = ROW_KEY[l.method];
    if (last && last.due_date === l.due_date && !last[key]) {
      last[key] = l.amount;
      if (!last.description) last.description = l.description;
    } else {
      rows.push({ due_date: l.due_date, bank: "", cash: "", clearing: "", description: l.description, [key]: l.amount });
    }
  }
  return rows;
}

/**
 * Rows -> lines for the API (bank, then cash, then clearing). A filled-in amount is always
 * sent, so a zero or negative one is caught; a row with no amount at all becomes an empty bank
 * line, which `summarize` marks invalid.
 */
export function toLines(rows: Row[]): Line[] {
  const out: Line[] = [];
  for (const r of rows) {
    const filled = (Object.keys(ROW_KEY) as PayMethod[]).filter((m) => r[ROW_KEY[m]].trim() !== "");
    if (filled.length === 0) out.push({ due_date: r.due_date, amount: "", method: "BANK", description: r.description });
    for (const m of filled)
      out.push({ due_date: r.due_date, amount: r[ROW_KEY[m]], method: m, description: r.description });
  }
  return out;
}

/** Row total in cents (unfilled or invalid amounts count as zero). */
export function rowCents(r: Row): number {
  return [r.bank, r.cash, r.clearing].reduce((a, v) => {
    const c = v.trim() ? toCents(v) : 0;
    return a + (Number.isFinite(c) && c > 0 ? c : 0);
  }, 0);
}

/**
 * Bank / cash / clearing totals (cents) of saved installments; cancelled ones do not count.
 * Shown under every payment-schedule table.
 */
export function methodTotals(items: { amount: string | number; planned_method: string; status?: string }[]) {
  const by: Record<PayMethod, number> = { BANK: 0, CASH: 0, CLEARING: 0 };
  for (const i of items) {
    if (i.status === "CANCELLED" || !(i.planned_method in by)) continue;
    by[i.planned_method as PayMethod] += toCents(i.amount);
  }
  return { ...by, total: by.BANK + by.CASH + by.CLEARING };
}
