import { describe, expect, it } from "vitest";
import { addMonths, buildSchedule } from "@/lib/schedule";

describe("installment schedule preview (mirrors the API)", () => {
  it("absorbs rounding in the last installment and clamps month ends", () => {
    const s = buildSchedule({
      total: 100000,
      downPayment: 30000,
      installments: 3,
      firstDue: "2026-01-31",
      intervalMonths: 1,
    });
    expect(s?.map((x) => x.amount)).toEqual([30000, 23333.33, 23333.33, 23333.34]);
    expect(s?.[1].due).toBe("2026-02-28");
    expect(s?.reduce((a, x) => a + x.amount, 0)).toBeCloseTo(100000, 2);
  });

  it("rejects a plan with no installments that does not cover the total", () => {
    expect(
      buildSchedule({
        total: 100,
        downPayment: 10,
        installments: 0,
        firstDue: "2026-01-01",
        intervalMonths: 1,
      }),
    ).toBeNull();
  });

  it("adds months across years", () => {
    expect(addMonths("2026-11-30", 3)).toBe("2027-02-28");
  });
});
