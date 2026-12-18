import { describe, expect, it } from "vitest";
import en from "../messages/en.json";
import sq from "../messages/sq.json";
import { NAV_SECTIONS, ROLES } from "@/lib/rbac";

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" && v !== null ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("i18n messages", () => {
  it("sq and en have exactly the same keys", () => {
    expect(keys(sq).sort()).toEqual(keys(en).sort());
  });

  it("every nav section and role is translated", () => {
    for (const s of NAV_SECTIONS) expect(sq.nav).toHaveProperty(s.key);
    for (const r of ROLES) expect(en.roles).toHaveProperty(r);
  });
});
