import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { pickLookup } from "./lookup";

/**
 * Architectural Studio acceptance flow, on fictional staging data only (sample project DEMO1
 * imported from the downloadable sample template):
 *
 * Architect login → select project → upload facade → draw floor polygons → upload floor plan
 * → draw apartment polygons mapped to inventory units → submit for review → manager approval
 * (visitor preview) → public website → ERP inventory, plus permissions, draft privacy,
 * availability from inventory, replacement alignment, PDF downloads and private CAD sources.
 */
const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
const kit = path.resolve("../../docs/onboarding-sample/architecture");
mkdirSync(evidence, { recursive: true });
const shot = (page: Page, name: string) =>
  page.screenshot({ path: path.join(evidence, `${name}.png`), fullPage: true });

const tokens = new Map<string, string>();
async function signIn(request: APIRequestContext, page: Page, role: string) {
  let token = tokens.get(role);
  if (!token) {
    const r = await request.post(api + "/auth/login", {
      form: { username: `${role}@messaj.demo`, password: "demo123" },
    });
    expect(r.status()).toBe(200);
    token = (await r.json()).access_token as string;
    tokens.set(role, token);
  }
  await page.context().clearCookies();
  await page.context().addCookies([{ name: "messaj_token", value: token, url: web }]);
  return { Authorization: "Bearer " + token };
}
async function json<T = Record<string, unknown>>(
  res: Awaited<ReturnType<APIRequestContext["get"]>>,
): Promise<T> {
  expect(res.ok(), `${res.url()} → ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()) as T;
}

type Asset = {
  id: string;
  kind: string;
  filename: string;
  review_status: string;
  published: boolean;
  polygons: Record<string, unknown>;
  revision: number;
  alignment: string | null;
};
const POLY: Record<string, [number, number][]> = {
  f1: [
    [0.15, 0.62],
    [0.7, 0.62],
    [0.7, 0.74],
    [0.15, 0.74],
  ],
  f2: [
    [0.15, 0.48],
    [0.7, 0.48],
    [0.7, 0.6],
    [0.15, 0.6],
  ],
  u1: [
    [0.06, 0.12],
    [0.24, 0.12],
    [0.24, 0.46],
    [0.06, 0.46],
  ],
  u2: [
    [0.28, 0.12],
    [0.46, 0.12],
    [0.46, 0.46],
    [0.28, 0.46],
  ],
};

async function draw(page: Page, editor: Locator, label: string, target: string, pts: [number, number][]) {
  await pickLookup(editor.getByRole("combobox", { name: label, exact: true }).last(), target);
  await editor.getByRole("button", { name: "Draw points" }).click();
  const drawing = editor.locator("svg[data-mode]");
  await drawing.scrollIntoViewIfNeeded();
  const b = (await drawing.boundingBox())!;
  for (const [x, y] of pts) await drawing.click({ position: { x: b.width * x, y: b.height * y } });
  await editor.getByRole("button", { name: "Close polygon" }).click();
}

test.describe.configure({ mode: "serial" });

test("Architectural Studio: architect prepares, manager approves, public site and ERP show it", async ({
  page,
  request,
}) => {
  const mgr = await signIn(request, page, "manager");
  const agent = await signIn(request, page, "agent");
  const arch = await signIn(request, page, "architect");

  // Fictional staging project from the sample template (never production data).
  const tpl = await request.get(`${api}/imports/template.xlsx?sample=true`, { headers: mgr });
  expect(tpl.status()).toBe(200);
  const batch = await json<{ id: string; status: string }>(
    await request.post(`${api}/imports/inventory`, {
      headers: mgr,
      multipart: {
        file: { name: "demo1.xlsx", mimeType: "application/octet-stream", buffer: await tpl.body() },
      },
    }),
  );
  await json(await request.post(`${api}/imports/${batch.id}/apply`, { headers: mgr }));
  const demo = (
    await json<{ id: string; code: string }[]>(await request.get(`${api}/projects`, { headers: mgr }))
  ).find((p) => p.code === "DEMO1")!;
  const building = (
    await json<{ id: string; code: string; floors: { id: string; level: number }[] }[]>(
      await request.get(`${api}/projects/${demo.id}/buildings`, { headers: mgr }),
    )
  )[0];
  const f1 = building.floors.find((f) => f.level === 1)!;
  const f2 = building.floors.find((f) => f.level === 2)!;
  const units = await json<{ id: string; code: string }[]>(
    await request.get(`${api}/units?project_id=${demo.id}`, { headers: mgr }),
  );
  const a101 = units.find((u) => u.code === "A-101")!;
  const a102 = units.find((u) => u.code === "A-102")!;
  const list = async () =>
    json<Asset[]>(await request.get(`${api}/architecture/${demo.id}`, { headers: arch }));
  const find = async (name: string) => (await list()).find((a) => a.filename === name)!;

  // 1. Architect login → the Architectural Studio is the landing workspace.
  await signIn(request, page, "architect");
  await page.goto("/en/studio");
  await expect(page.getByRole("heading", { name: "Architect Dashboard" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Architectural Studio" })).toContainText(
    "Publication Requests",
  );
  // No commercial data for architects.
  for (const p of ["/reports/dashboard", "/sales", "/documents", "/integrations/outbox"])
    expect([403, 404]).toContain((await request.get(api + p, { headers: arch })).status());
  await shot(page, "studio-01-architect-dashboard");

  // 2–4. Select project/building, upload the facade and draw floor polygons.
  await page.goto(`/en/studio/facade?project=${demo.id}&building=${building.id}`);
  await page.waitForLoadState("networkidle");
  const editor = page.locator("section").filter({ has: page.getByRole("button", { name: "Upload draft" }) });
  await editor.locator('input[name="file"]').setInputFiles(path.join(kit, "Building_A_Facade_South.svg"));
  await editor.getByRole("button", { name: "Upload draft" }).click();
  await expect(editor.getByLabel("Asset version")).toHaveValue(/Building_A_Facade_South\.svg/, {
    timeout: 20000,
  });
  await draw(page, editor, "Floor", f1.id, POLY.f1);
  await draw(page, editor, "Floor", f2.id, POLY.f2);
  await editor.getByRole("button", { name: "Save draft" }).click();
  await expect
    .poll(async () => Object.keys((await find("Building_A_Facade_South.svg")).polygons).length)
    .toBe(2);
  // Preview: hover highlight + click shows the linked floor plan (none yet).
  await page.reload();
  await editor.getByRole("button", { name: "Preview", exact: true }).click();
  await editor.locator(`svg[data-mode] polygon[data-target="${f1.id}"]`).click();
  await expect(editor.getByTestId("preview-panel")).toContainText("no floor plan attached yet");
  await shot(page, "studio-02-facade-editor");

  // 5–7. Floor plan editor: upload the floor plan, draw and map the apartments.
  await page.goto(`/en/studio/floor-plans?project=${demo.id}&building=${building.id}&floor=${f1.id}`);
  await page.waitForLoadState("networkidle");
  await editor
    .locator('input[name="file"]')
    .setInputFiles(path.join(kit, "Building_A_Entrance_01_Floor_01.svg"));
  await editor.getByRole("button", { name: "Upload draft" }).click();
  await expect(editor.getByLabel("Asset version")).toHaveValue(/Building_A_Entrance_01_Floor_01\.svg/, {
    timeout: 20000,
  });
  await draw(page, editor, "Unit", a101.id, POLY.u1);
  await draw(page, editor, "Unit", a102.id, POLY.u2);
  await editor.getByRole("button", { name: "Save draft" }).click();
  await expect
    .poll(async () => Object.keys((await find("Building_A_Entrance_01_Floor_01.svg")).polygons).sort())
    .toEqual([a101.id, a102.id].sort());
  await page.reload();
  await editor.getByRole("button", { name: "Preview", exact: true }).click();
  // Availability overlay comes from inventory (AVAILABLE = green).
  await expect(editor.locator(`svg[data-mode] polygon[data-target="${a101.id}"]`)).toHaveAttribute(
    "fill",
    "#16a34a88",
  );
  await expect(page.locator(`[data-unit="A-101"]`)).toContainText("Mapped");
  await shot(page, "studio-03-floor-plan-editor");
  // Photos and plans are published by the architect in one step ("Publish now"); this flow
  // still exercises the separate review path, which the API keeps, through /submit.
  await expect(editor.getByRole("button", { name: "Publish now" })).toBeVisible();
  const floorPlan = await find("Building_A_Entrance_01_Floor_01.svg");
  expect(
    (
      await request.post(`${api}/architecture/${floorPlan.id}/submit`, {
        headers: arch,
        data: { note: "Floor 1 mapped (fictional)", confirm_alignment: true },
      })
    ).status(),
  ).toBe(200);
  await expect
    .poll(async () => (await find("Building_A_Entrance_01_Floor_01.svg")).review_status)
    .toBe("PENDING_REVIEW");

  // Facade: submit from the facade editor.
  await page.goto(`/en/studio/facade?project=${demo.id}&building=${building.id}`);
  const facadeDraft = await find("Building_A_Facade_South.svg");
  expect(
    (
      await request.post(`${api}/architecture/${facadeDraft.id}/submit`, {
        headers: arch,
        data: { confirm_alignment: true },
      })
    ).status(),
  ).toBe(200);
  await expect
    .poll(async () => (await find("Building_A_Facade_South.svg")).review_status)
    .toBe("PENDING_REVIEW");

  // Apartment plan for A-101.
  await page.goto(`/en/studio/apartments?project=${demo.id}&building=${building.id}&floor=${f1.id}`);
  await page.waitForLoadState("networkidle");
  await pickLookup(editor.getByRole("combobox", { name: "Unit", exact: true }).first(), a101.id);
  await editor.locator('input[name="file"]').setInputFiles(path.join(kit, "A-101.svg"));
  await editor.getByRole("button", { name: "Upload draft" }).click();
  await expect(editor.getByLabel("Asset version")).toHaveValue(/A-101\.svg/, { timeout: 20000 });
  const unitPlanDraft = await find("A-101.svg");
  expect(
    (
      await request.post(`${api}/architecture/${unitPlanDraft.id}/submit`, {
        headers: arch,
        data: { confirm_alignment: true },
      })
    ).status(),
  ).toBe(200);
  await expect.poll(async () => (await find("A-101.svg")).review_status).toBe("PENDING_REVIEW");

  // Permissions and privacy before approval.
  const facade = await find("Building_A_Facade_South.svg");
  const plan = await find("Building_A_Entrance_01_Floor_01.svg");
  const unitPlan = await find("A-101.svg");
  expect((await request.post(`${api}/architecture/${facade.id}/approve`, { headers: arch })).status()).toBe(
    403,
  );
  const geom = { revision: plan.revision, polygons: { [a101.id]: POLY.u1 } };
  expect((await request.put(`${api}/architecture/${plan.id}`, { headers: agent, data: geom })).status()).toBe(
    403,
  );
  expect((await request.put(`${api}/architecture/${plan.id}`, { headers: mgr, data: geom })).status()).toBe(
    403,
  );
  expect((await request.get(`${api}/public/architecture/${plan.id}/file`)).status()).toBe(404);
  expect((await request.get(`${api}/architecture/${plan.id}/file`, { headers: agent })).status()).toBe(404);
  expect((await request.get(`${api}/public/architecture/${plan.id}/pdf`)).status()).toBe(404);

  // 8–9. Manager: publication requests → visitor preview → approve.
  await signIn(request, page, "manager");
  await page.goto("/en/studio/reviews");
  for (const a of [facade, plan, unitPlan])
    await expect(page.locator(`tr[data-asset="${a.filename}"]`).filter({ hasText: "DEMO1" })).toBeVisible();
  await page.goto(`/en/studio/reviews/${facade.id}?floor=${f1.id}`);
  const preview = page.getByTestId("visitor-preview");
  await preview.locator(`polygon[data-target="${f2.id}"]`).hover();
  await expect(page.getByRole("tooltip")).toContainText("Floor 2");
  await expect(page.getByTestId("visitor-plan").locator(`polygon[data-target="${a101.id}"]`)).toBeVisible();
  await shot(page, "studio-04-manager-review");
  await page.getByRole("button", { name: "Approve and publish" }).click();
  await expect.poll(async () => (await find(facade.filename)).published).toBe(true);
  for (const a of [plan, unitPlan]) {
    await page.goto(`/en/studio/reviews/${a.id}`);
    await page.getByRole("button", { name: "Approve and publish" }).click();
    await expect.poll(async () => (await find(a.filename)).published).toBe(true);
  }
  // The architect is notified.
  await signIn(request, page, "architect");
  await page.goto("/en/studio/notifications");
  await expect(page.locator('[data-notification="asset_published"]').first()).toBeVisible();

  // 10. Public website: floor polygon opens the right floor plan; apartment polygons
  // reference the right units.
  await json(
    await request.patch(`${api}/projects/${demo.id}/public`, {
      headers: mgr,
      data: {
        is_published: true,
        slug: "demo1",
        description_sq: "Projekt demo fiktiv",
        description_en: "Fictional demo",
      },
    }),
  );
  await page.context().clearCookies();
  await page.goto("/en/residences/demo1?building=A#explorer");
  const floorPoly = page.locator('#explorer polygon[data-target="1"]');
  await floorPoly.hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await floorPoly.click();
  await expect(page).toHaveURL(/floor=1/);
  const pubUnit = page.locator(`#plan polygon[data-target="${a101.id}"]`);
  await expect(pubUnit).toBeVisible();
  await expect(pubUnit).toHaveAttribute("fill", "#64748b");
  await expect(page.locator(`#plan polygon[data-target="${a102.id}"]`)).toBeVisible();
  // Polygons stay aligned at other screen sizes (normalised coordinates over the image).
  const ratio = async () => {
    const svg = (await page.locator("#plan svg[role=group]").boundingBox())!;
    const poly = (await pubUnit.boundingBox())!;
    return [(poly.x - svg.x) / svg.width, poly.width / svg.width];
  };
  const wide = await ratio();
  await page.setViewportSize({ width: 600, height: 900 });
  const narrow = await ratio();
  // Same relative position and size (within a stroke pixel) at both widths.
  for (const i of [0, 1]) expect(Math.abs(narrow[i] - wide[i])).toBeLessThan(0.012);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.waitForLoadState("networkidle");
  await expect(pubUnit).toBeVisible();
  await shot(page, "studio-05-public-site");
  // PDF downloads of the published plans.
  for (const id of [plan.id, unitPlan.id]) {
    const pdf = await request.get(`${web}/api/architecture/${id}/pdf`);
    expect(pdf.status()).toBe(200);
    expect(pdf.headers()["content-type"]).toBe("application/pdf");
  }

  // 11. ERP inventory uses the same asset and polygons.
  await signIn(request, page, "agent");
  await page.goto(`/en/inventory?project=${demo.id}&view=plan&floor=1`);
  const erpUnit = page.locator(`[data-testid="erp-plan"] polygon[data-target="${a101.id}"]`);
  await expect(erpUnit).toHaveAttribute("fill", "#16a34a");
  await page.waitForLoadState("networkidle");
  await expect(page.getByTestId("erp-plan")).toBeVisible();
  await shot(page, "studio-06-erp-inventory");

  // A reservation recolours the ERP while the public geometry stays status-neutral.
  const customers = await json<{ id: string }[] | { items: { id: string }[] }>(
    await request.get(`${api}/customers`, { headers: agent }),
  );
  const customer = Array.isArray(customers) ? customers[0] : customers.items[0];
  await json(
    await request.post(`${api}/reservations`, {
      headers: agent,
      data: { unit_id: a101.id, customer_id: customer.id, days: 7 },
    }),
  );
  await page.reload();
  await expect(erpUnit).toHaveAttribute("fill", "#d97706");
  await page.context().clearCookies();
  await page.goto("/en/residences/demo1?building=A&floor=1#plan");
  await expect(page.locator(`#plan polygon[data-target="${a101.id}"]`)).toHaveAttribute("fill", "#64748b");
  expect(JSON.stringify((await find(plan.filename)).polygons)).not.toContain("RESERVED");

  // Replacement: same-size facade needs explicit inheritance + alignment confirmation, and the
  // published version stays live meanwhile.
  const v2 = await json<{ id: string; alignment: string }>(
    await request.post(`${api}/architecture`, {
      headers: arch,
      multipart: {
        building_id: building.id,
        kind: "RENDER",
        file: {
          name: "Building_A_Facade_South_v2.svg",
          mimeType: "image/svg+xml",
          buffer: readFileSync(path.join(kit, "Building_A_Facade_South.svg")),
        },
      },
    }),
  );
  expect(v2.alignment).toBe("SAME_DIMENSIONS");
  await json(await request.post(`${api}/architecture/${v2.id}/inherit-geometry`, { headers: arch }));
  expect(
    (await request.post(`${api}/architecture/${v2.id}/submit`, { headers: arch, data: {} })).status(),
  ).toBe(422);
  await json(
    await request.post(`${api}/architecture/${v2.id}/submit`, {
      headers: arch,
      data: { confirm_alignment: true },
    }),
  );
  const pub = await json<{ id: string; kind: string }[]>(
    await request.get(`${api}/public/projects/demo1/architecture`),
  );
  expect(pub.filter((a) => a.kind === "RENDER").map((a) => a.id)).toEqual([facade.id]);
  await signIn(request, page, "manager");
  await page.goto(`/en/studio/reviews/${v2.id}`);
  await expect(page.getByTestId("alignment")).toContainText("Alignment confirmed by the architect");

  // Private technical documents stay private.
  const cad = await json<{ id: string }>(
    await request.post(`${api}/architecture`, {
      headers: arch,
      multipart: {
        building_id: building.id,
        kind: "CAD",
        floor_id: f1.id,
        file: {
          name: "Floor_01.dwg",
          mimeType: "application/octet-stream",
          buffer: Buffer.concat([Buffer.from("AC1032"), Buffer.alloc(64)]),
        },
      },
    }),
  );
  expect((await request.get(`${api}/public/architecture/${cad.id}/file`)).status()).toBe(404);
  expect((await request.get(`${api}/architecture/${cad.id}/file`, { headers: agent })).status()).toBe(404);
  expect(
    (await request.post(`${api}/architecture/${cad.id}/submit`, { headers: arch, data: {} })).status(),
  ).toBe(422);
  await signIn(request, page, "architect");
  await page.goto(`/sq/studio/technical?project=${demo.id}`);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator('tr[data-asset="Floor_01.dwg"]')).toBeVisible();
  await shot(page, "studio-07-technical-sq-dark");
});
