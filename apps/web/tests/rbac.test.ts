import { describe, expect, it } from "vitest";
import { homeFor, homePath, isStaff, mayUploadDocument, navFor, ROLE_NAV, ROLES } from "@/lib/rbac";

describe("role navigation", () => {
  it("admin sees every section", () => {
    expect(navFor("ADMIN")).toHaveLength(16);
  });

  it("architect lands in the Architectural Studio and sees no commercial sections", () => {
    expect(homePath("ARCHITECT")).toBe("/studio");
    expect(navFor("ARCHITECT").map((s) => s.key)).toEqual([
      "overview",
      "projects",
      "inventory",
      "requests",
      "studio",
      "design",
    ]);
  });

  it("only admin sees administration", () => {
    for (const role of ROLES) {
      expect(ROLE_NAV[role].includes("admin")).toBe(role === "ADMIN");
    }
  });

  it("only roles with public:manage (admin, sales manager) see the website CMS", () => {
    for (const role of ROLES) {
      expect(ROLE_NAV[role].includes("website")).toBe(role === "ADMIN" || role === "SALES_MANAGER");
    }
  });

  it("sales agent lands on overview", () => {
    expect(homeFor("SALES_AGENT")).toBe("overview");
  });

  it("only admin and finance see the Alpha integration", () => {
    for (const role of ROLES) {
      expect(ROLE_NAV[role].includes("alpha")).toBe(role === "ADMIN" || role === "FINANCE");
    }
  });

  it("sales agents and architects cannot open the reports center", () => {
    expect(ROLE_NAV.SALES_AGENT).not.toContain("reports");
    expect(ROLE_NAV.ARCHITECT).not.toContain("reports");
  });

  it("customer requests are visible to every handling role but not to viewers", () => {
    for (const role of ROLES) {
      expect(ROLE_NAV[role].includes("requests")).toBe(
        !["VIEWER", "ENGINEER", "SITE_ARCHITECT"].includes(role),
      );
    }
  });

  it("customers are not staff and land on the portal", () => {
    expect(isStaff("CUSTOMER")).toBe(false);
    expect(homePath("CUSTOMER")).toBe("/portal");
    expect(homePath("SALES_AGENT")).toBe("/overview");
    expect(homePath("SOMETHING_ELSE")).toBe("/");
  });

  it("document upload follows document ownership by role", () => {
    expect(mayUploadDocument("SALES_AGENT", "PROMISE_CONTRACT")).toBe(true);
    expect(mayUploadDocument("SALES_AGENT", "PAYMENT_PROOF")).toBe(false);
    expect(mayUploadDocument("FINANCE", "PAYMENT_PROOF")).toBe(true);
    expect(mayUploadDocument("FINANCE", "FINAL_CONTRACT")).toBe(false);
    expect(mayUploadDocument("ARCHITECT", "OTHER")).toBe(false);
  });
});
