import { describe, expect, it } from "vitest";
import {
  agreementCents,
  discount,
  fromCents,
  generate,
  methodTotals,
  rowCents,
  summarize,
  toLines,
  toRows,
} from "@/lib/terms";

const labels = { down: "Down", installment: (k: number) => `#${k}` };

describe("negotiated terms preview (FR-014/FR-015, mirrors the API)", () => {
  it("multiplies contract area by negotiated price per m2, rounding half up", () => {
    expect(fromCents(agreementCents("85.50", "1250.00"))).toBe("106875.00");
    // 33.33 x 1000.05 = 33331.6665 -> 33331.67
    expect(fromCents(agreementCents("33,33", "1000.05"))).toBe("33331.67");
    expect(agreementCents("0", "1000")).toBe(0);
  });

  it("computes the discount against the list price", () => {
    expect(discount("110000", 10450000)).toEqual({ amount: 5500, pct: 5 });
    expect(discount(null, 10450000)).toEqual({ amount: 0, pct: 0 });
  });

  it("generates a schedule whose last installment absorbs the cents", () => {
    const lines = generate(10000000, "2026-01-31", 30, 3, 1, "BANK", labels);
    expect(lines.map((l) => l.amount)).toEqual(["30000.00", "23333.33", "23333.33", "23333.34"]);
    expect(lines.map((l) => l.due_date)).toEqual(["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]);
    expect(summarize(lines, 10000000).valid).toBe(true);
  });

  it("derives the settlement method and flags mismatches", () => {
    const lines = [
      { due_date: "2026-01-10", amount: "600.00", method: "BANK" as const, description: "" },
      { due_date: "2026-02-10", amount: "300.00", method: "CLEARING" as const, description: "" },
    ];
    const s = summarize(lines, 100000);
    expect(s.settlement).toBe("MIXED");
    expect(s.difference).toBe(10000);
    expect(s.valid).toBe(false);
    expect(s.by.CLEARING).toBe(30000);
  });

  it("splits every due date into bank and cash when mixed", () => {
    const lines = generate(1000000, "2026-01-31", 20, 2, 1, "MIXED", labels, 60);
    expect(lines.map((l) => [l.due_date, l.method, l.amount])).toEqual([
      ["2026-01-31", "BANK", "1200.00"],
      ["2026-01-31", "CASH", "800.00"],
      ["2026-02-28", "BANK", "2400.00"],
      ["2026-02-28", "CASH", "1600.00"],
      ["2026-03-31", "BANK", "2400.00"],
      ["2026-03-31", "CASH", "1600.00"],
    ]);
    const s = summarize(lines, 1000000);
    expect(s.valid).toBe(true);
    expect(s.settlement).toBe("MIXED");
    expect([s.by.BANK, s.by.CASH]).toEqual([600000, 400000]);
  });

  it("shows one row per due date and sends one line per method", () => {
    const lines = generate(1000000, "2026-01-31", 20, 2, 1, "MIXED", labels, 60);
    const rows = toRows(lines);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toMatchObject({ due_date: "2026-01-31", bank: "1200.00", cash: "800.00", clearing: "" });
    expect(rowCents(rows[0])).toBe(200000);
    expect(toLines(rows)).toEqual(lines);
    // An edited amount changes only its own method; an empty row is invalid.
    rows[1].cash = "1500.00";
    expect(summarize(toLines(rows), 1000000).by.CASH).toBe(390000);
    const empty = toLines([{ due_date: "2026-05-01", bank: "", cash: "", clearing: "", description: "" }]);
    expect(summarize(empty, 100).valid).toBe(false);
  });

  it("totals saved installments by method, without cancelled ones", () => {
    expect(
      methodTotals([
        { amount: "100.00", planned_method: "BANK" },
        { amount: "50.50", planned_method: "CASH" },
        { amount: "70.00", planned_method: "CASH", status: "CANCELLED" },
        { amount: "20.00", planned_method: "CLEARING" },
      ]),
    ).toEqual({ BANK: 10000, CASH: 5050, CLEARING: 2000, total: 17050 });
  });
});
