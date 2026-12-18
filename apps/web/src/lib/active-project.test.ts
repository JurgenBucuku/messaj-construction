import { describe, expect, it } from "vitest";
import { currentProject, hrefForProject, projectParam, withActiveProject } from "./active-project";

const A = "f8ee4a98-1e56-4838-807a-7050d78080fb";
const B = "632bd37e-fa3a-4207-894b-bfa5c30a2905";

describe("active project", () => {
  it("knows which pages hold a project and under which key", () => {
    expect(projectParam("/studio/facade")).toBe("project");
    expect(projectParam("/inventory")).toBe("project");
    expect(projectParam("/projects/import")).toBe("project");
    expect(projectParam("/overview")).toBe("project_id");
    expect(projectParam("/inventory/abc")).toBeNull();
    expect(projectParam("/customers")).toBeNull();
  });

  it("adds the saved project only when the page does not name one", () => {
    expect(withActiveProject("/studio/facade", new URLSearchParams(), A)?.get("project")).toBe(A);
    expect(withActiveProject("/studio/facade", new URLSearchParams({ project: B }), A)).toBeNull();
    // An explicit "all projects" filter stays.
    expect(withActiveProject("/sales", new URLSearchParams({ project: "" }), A)).toBeNull();
    expect(withActiveProject("/customers", new URLSearchParams(), A)).toBeNull();
    expect(withActiveProject("/studio/facade", new URLSearchParams(), "junk")).toBeNull();
  });

  it("shows the page's project first, then the one in the path, then the saved one", () => {
    expect(currentProject("/studio/facade", new URLSearchParams({ project: B }), A)).toBe(B);
    expect(currentProject(`/projects/${B}/structure`, new URLSearchParams(), A)).toBe(B);
    expect(currentProject("/customers", new URLSearchParams(), A)).toBe(A);
    expect(currentProject("/customers", new URLSearchParams(), null)).toBe("");
  });

  it("stays on the same kind of page after choosing a project", () => {
    expect(hrefForProject("/studio/facade", A)).toBe(`/studio/facade?project=${A}`);
    expect(hrefForProject("/overview", "")).toBe("/overview?project_id=");
    expect(hrefForProject(`/projects/${B}/structure`, A)).toBe(`/projects/${A}/structure`);
    expect(hrefForProject("/customers", A)).toBe("/customers");
  });
});
