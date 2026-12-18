/**
 * Client-side preview of the installment plan. Mirrors build_schedule() in
 * apps/api/app/modules/sales/service.py (the server remains the source of truth):
 * optional down payment on the first due date, then N equal installments every
 * `interval` months; cents rounding is absorbed by the last installment.
 */
export type PlanInput = {
  total: number;
  downPayment: number;
  installments: number;
  firstDue: string; // YYYY-MM-DD
  intervalMonths: number;
};

export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const idx = m - 1 + months;
  const year = y + Math.floor(idx / 12);
  const month = ((idx % 12) + 12) % 12;
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return `${year}-${String(month + 1).padStart(2, "0")}-${String(Math.min(d, last)).padStart(2, "0")}`;
}

const cents = (v: number) => Math.round(v * 100);

export function buildSchedule(p: PlanInput): { seq: number; due: string; amount: number }[] | null {
  const total = cents(p.total);
  const down = cents(p.downPayment);
  const n = Math.trunc(p.installments);
  if (!p.firstDue || total <= 0 || down < 0 || down > total || n < 0 || p.intervalMonths < 1) return null;
  if (n === 0 && down !== total) return null;
  const out: { due: string; amount: number }[] = [];
  if (down > 0) out.push({ due: p.firstDue, amount: down });
  const rest = total - down;
  if (n > 0 && rest > 0) {
    const each = Math.round(rest / n);
    const offset = down > 0 ? 1 : 0;
    for (let k = 0; k < n; k++) {
      const amount = k < n - 1 ? each : rest - each * (n - 1);
      out.push({ due: addMonths(p.firstDue, (k + offset) * p.intervalMonths), amount });
    }
  }
  if (out.length === 0 || out.some((x) => x.amount <= 0)) return null;
  return out.map((x, i) => ({ seq: i + 1, due: x.due, amount: x.amount / 100 }));
}
