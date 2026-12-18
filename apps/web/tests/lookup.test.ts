import { describe, expect, it } from "vitest";
import { filterLookupOptions, normalizeSearch, type LookupOption } from "@/lib/lookup";

const options: LookupOption[] = [
  { value: "f0", label: "0 · Përdhese" },
  { value: "f1", label: "1 · Kati i parë" },
  { value: "u1", label: "A-101", description: "2+1 · Çarçaf" },
  { value: "c1", label: "Arbër Çela", description: "+355 69 000 0001", keywords: ["arber@example.test"] },
  { value: "x", label: "Garazh", disabled: true },
];
const values = (q: string) => filterLookupOptions(options, q).map((o) => o.value);

describe("normalizeSearch", () => {
  it("drops case and Albanian diacritics", () => {
    expect(normalizeSearch("ËSHTË Çelësi")).toBe("eshte celesi");
  });
  it("collapses and trims whitespace", () => {
    expect(normalizeSearch("  Kati \t i   parë ")).toBe("kati i pare");
  });
});

describe("filterLookupOptions", () => {
  it("returns every option, in order, for an empty query", () => {
    expect(values("")).toEqual(["f0", "f1", "u1", "c1", "x"]);
    expect(values("   ")).toHaveLength(options.length);
  });
  it("matches anywhere in the label, ignoring case", () => {
    expect(values("PARË")).toEqual(["f1"]);
    expect(values("101")).toEqual(["u1"]);
  });
  it("matches without accents both ways", () => {
    expect(values("perdhese")).toEqual(["f0"]);
    expect(values("arber cela")).toEqual(["c1"]);
    expect(values("çela")).toEqual(["c1"]);
  });
  it("requires every word, in any order", () => {
    expect(values("cela arber")).toEqual(["c1"]);
    expect(values("kati dyte")).toEqual([]);
  });
  it("searches descriptions and hidden keywords", () => {
    expect(values("carcaf")).toEqual(["u1"]);
    expect(values("355 69")).toEqual(["c1"]);
    expect(values("example.test")).toEqual(["c1"]);
  });
  it("keeps disabled options visible (they are only not selectable)", () => {
    expect(values("garazh")).toEqual(["x"]);
  });
});
