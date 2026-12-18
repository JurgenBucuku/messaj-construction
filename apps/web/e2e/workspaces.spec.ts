import { test, expect, type Page, type APIRequestContext } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";
import { pickLookup } from "./lookup";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
const roles = ["admin", "manager", "agent", "finance", "architect", "viewer", "customer"];
mkdirSync(evidence, { recursive: true });

async function signIn(request: APIRequestContext, page: Page, role: string) {
  const res = await request.post(api + "/auth/login", {
    form: { username: role + "@messaj.demo", password: "demo123" },
  });
  expect(res.status()).toBe(200);
  const token = (await res.json()).access_token;
  await page.context().addCookies([{ name: "messaj_token", value: token, url: web }]);
  return { Authorization: "Bearer " + token };
}

for (const [i, role] of roles.entries())
  test(role + " workspace", async ({ page, request }) => {
    const lang = i % 2 ? "en" : "sq";
    const headers = await signIn(request, page, role);
    await page.emulateMedia({ colorScheme: i % 2 ? "dark" : "light", reducedMotion: "reduce" });
    await page.goto("/" + lang + (role === "customer" ? "/portal" : "/overview"));
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 20000 });
    await expect(page).not.toHaveURL(/login/);
    const result = await request.get(api + "/reports/workspace", { headers });
    expect(result.status()).toBe(role === "customer" ? 403 : 200);
    if (role !== "customer") expect((await result.json()).length).toBeGreaterThan(0);
    if (["agent", "architect", "customer"].includes(role))
      expect((await request.get(api + "/reports/dashboard", { headers })).status()).toBe(403);
    await page.screenshot({ path: path.join(evidence, role + "-" + lang + ".png"), fullPage: true });
  });

test("mobile landing in both languages", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [lang, theme] of [
    ["sq", "light"],
    ["en", "dark"],
  ] as const) {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    await page.goto("/" + lang);
    await expect(page.locator("#projects article").first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
    await page.screenshot({
      path: path.join(evidence, "landing-" + lang + "-" + theme + ".png"),
      fullPage: true,
    });
  }
});

test("draw and publish facade and floor, then explore the mapped unit", async ({ page, request }) => {
  const reviewer = await signIn(request, page, "manager");
  const headers = await signIn(request, page, "admin");
  const projects = await (await request.get(api + "/projects", { headers })).json();
  const project = projects.find((p: { is_published: boolean }) => p.is_published);
  const units = await (
    await request.get(api + "/units?project_id=" + project.id + "&status=AVAILABLE", { headers })
  ).json();
  const unit = units[0];
  for (const kind of ["RENDER", "FLOOR_PLAN_SVG"]) {
    const form: Record<string, string | { name: string; mimeType: string; buffer: Buffer }> = {
      building_id: unit.building_id,
      kind,
      file: {
        name: "Fictional-" + kind + ".svg",
        mimeType: "image/svg+xml",
        buffer: Buffer.from(
          '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500"><rect width="800" height="500" fill="#e0e9ea"/><path d="M80 100 L700 80 L720 400 L80 420 Z" fill="#9cafae"/><title>Fictional staging drawing</title></svg>',
        ),
      },
    };
    if (kind === "FLOOR_PLAN_SVG") form.floor_id = unit.floor_id;
    const create = await request.post(api + "/architecture", { headers, multipart: form });
    expect(create.status(), await create.text()).toBe(201);
    const id = (await create.json()).id;
    expect((await request.get(api + "/public/architecture/" + id + "/file")).status()).toBe(404);
    await page.goto("/en/projects/" + project.id);
    const editor = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: "Architectural assets", exact: true }) })
      .last();
    await pickLookup(editor.getByLabel("Asset version"), id);
    await pickLookup(
      editor.getByRole("combobox", { name: kind === "RENDER" ? "Floor" : "Unit", exact: true }).last(),
      kind === "RENDER" ? unit.floor_id : unit.id,
    );
    const drawing = editor.locator("svg").filter({ has: page.locator("image") });
    await drawing.scrollIntoViewIfNeeded();
    const bounds = await drawing.boundingBox();
    if (!bounds) throw Error("drawing is missing");
    for (const [x, y] of [
      [0.1, 0.2],
      [0.8, 0.16],
      [0.85, 0.8],
      [0.1, 0.84],
    ])
      await drawing.click({ position: { x: bounds.width * x, y: bounds.height * y } });
    await editor.getByRole("button", { name: "Close polygon" }).click();
    await editor.screenshot({ path: path.join(evidence, "editor-" + kind + ".png") });
    // This fixture deliberately exercises one mapped entity and explicit reviewer exclusions.
    await editor.getByRole("button", { name: "Save draft" }).click();
    await expect
      .poll(async () => {
        const rows = await (await request.get(api + "/architecture/" + project.id, { headers })).json();
        return Object.keys(rows.find((r: { id: string }) => r.id === id)?.polygons ?? {}).length;
      })
      .toBe(1);
    expect(
      // Replaces a published seed drawing of other dimensions: the polygon was redrawn above,
      // so the alignment is confirmed explicitly (without it the API answers 422).
      (
        await request.post(api + "/architecture/" + id + "/submit", {
          headers,
          data: { confirm_alignment: true },
        })
      ).status(),
    ).toBe(200);
    const reviewPath = api + "/architecture/" + id;
    expect((await request.post(reviewPath + "/approve", { headers })).status()).toBe(403);
    const coverage = await (await request.get(reviewPath + "/coverage", { headers: reviewer })).json();
    const exclusions = Object.fromEntries(
      coverage.missing.map((key: string) => [key, "Outside this fictional drawing"]),
    );
    expect(
      (await request.post(reviewPath + "/approve", { headers: reviewer, data: { exclusions } })).status(),
    ).toBe(200);
    await expect
      .poll(async () => (await request.get(api + "/public/architecture/" + id + "/file")).status())
      .toBe(200);
  }
  await page.goto(
    "/en/residences/" +
      (project.slug ?? project.code.toLowerCase()) +
      "?building=" +
      encodeURIComponent(
        (await (await request.get(api + "/projects/" + project.id + "/buildings", { headers })).json()).find(
          (b: { id: string }) => b.id === unit.building_id,
        ).code,
      ),
  );
  const polygon = page.locator("polygon[role=link]").first();
  await polygon.hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.mouse.move(0, 0);
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await polygon.click();
  await page.locator("polygon[role=button]").first().click();
  await expect(page.locator('#plan a[href*="/apartments/"]').first()).toHaveAttribute(
    "href",
    new RegExp(unit.id),
  );
});

test("reservation login, assignment, commercial review and portal", async ({ page, request }) => {
  const manager = await signIn(request, page, "manager");
  await page.context().clearCookies();
  const published = await (await request.get(api + "/public/projects")).json();
  const stock = await (await request.get(api + "/units?status=AVAILABLE", { headers: manager })).json();
  const unit = stock.find(
    (u: { project_code: string; list_price: string | null }) =>
      u.list_price && published.some((p: { code: string }) => p.code === u.project_code),
  );
  expect(unit).toBeTruthy();
  await page.goto("/en/apartments/" + unit.id);
  const login = page.locator('a[href*="/login?next="]').first();
  await login.click();
  await page.locator("input[name=email]").first().fill("customer@messaj.demo");
  await page.locator("input[name=password]").first().fill("demo123");
  await page
    .locator("form")
    .filter({ has: page.locator("input[name=email]") })
    .first()
    .locator("button[type=submit]")
    .click();
  await expect(page).toHaveURL(new RegExp("/apartments/" + unit.id));
  const customer = await signIn(request, page, "customer");
  await page.goto("/en/apartments/" + unit.id + "?intent=reserve");
  await page
    .locator("form")
    .filter({ has: page.locator("input[value=RESERVATION]") })
    .locator("button[type=submit]")
    .click();
  const mine = async () => await (await request.get(api + "/portal/requests", { headers: customer })).json();
  await expect
    .poll(async () =>
      (await mine()).some(
        (r: { unit_id: string; status: string }) => r.unit_id === unit.id && r.status === "NEW",
      ),
    )
    .toBeTruthy();
  const req = (await mine()).find(
    (r: { unit_id: string; status: string }) => r.unit_id === unit.id && r.status === "NEW",
  );
  expect((await (await request.get(api + "/public/units/" + unit.id)).json()).status).toBe("INQUIRY");
  const internalAvailable = await request.get(api + "/units/" + unit.id, { headers: manager });
  expect((await internalAvailable.json()).status).toBe("AVAILABLE");
  expect(
    (
      await request.post(api + "/portal/requests", {
        headers: customer,
        data: { kind: "RESERVATION", unit_id: unit.id },
      })
    ).status(),
  ).toBe(409);
  await signIn(request, page, "manager");
  expect(
    (await request.post(api + "/requests/" + req.id + "/approve", { headers: manager, data: {} })).status(),
  ).toBe(409);
  const assignees = await (await request.get(api + "/requests/assignees", { headers: manager })).json();
  const agent = assignees.find((u: { role: string }) => u.role === "SALES_AGENT");
  expect(
    (
      await request.post(api + "/requests/" + req.id + "/assign", {
        headers: manager,
        data: { user_id: agent.id },
      })
    ).ok(),
  ).toBeTruthy();
  await page.goto("/en/requests?id=" + req.id);
  await page.screenshot({ path: path.join(evidence, "request-manager.png"), fullPage: true });
  const agentAuth = await signIn(request, page, "agent");
  expect(
    (
      await request.post(api + "/requests/" + req.id + "/status", {
        headers: agentAuth,
        data: { status: "IN_PROGRESS" },
      })
    ).ok(),
  ).toBeTruthy();
  expect(
    (
      await request.post(api + "/requests/" + req.id + "/status", {
        headers: agentAuth,
        data: {
          status: "PENDING_APPROVAL",
          note: "Fictional agreement",
          proposed_price_per_m2: (
            Number(unit.list_price) / Number(unit.contract_area ?? unit.gross_area)
          ).toFixed(2),
          proposed_due_date: "2099-01-01",
        },
      })
    ).ok(),
  ).toBeTruthy();
  expect(
    (await request.post(api + "/requests/" + req.id + "/approve", { headers: agentAuth, data: {} })).status(),
  ).toBe(403);
  expect(
    (await request.post(api + "/requests/" + req.id + "/approve", { headers: manager, data: {} })).ok(),
  ).toBeTruthy();
  expect((await (await request.get(api + "/public/units/" + unit.id)).json()).status).toBe("INQUIRY");
  const internalReserved = await request.get(api + "/units/" + unit.id, { headers: manager });
  expect((await internalReserved.json()).status).toBe("RESERVED");
  await signIn(request, page, "customer");
  await page.goto("/en/portal?tab=reservations");
  await expect(page.getByText(unit.code, { exact: false }).first()).toBeVisible();
});

test("public metadata, filters and unpublished isolation", async ({ page, request }) => {
  const admin = await signIn(request, page, "admin");
  const list = await (await request.get(api + "/projects", { headers: admin })).json();
  const project = list.find((p: { is_published: boolean }) => p.is_published);
  const slug = project.slug ?? project.code.toLowerCase();
  const response = await request.patch(api + "/projects/" + project.id + "/public", {
    headers: admin,
    data: { is_published: false },
  });
  expect(response.ok()).toBeTruthy();
  try {
    expect((await request.get(api + "/public/projects/" + slug)).status()).toBe(404);
    const sitemap = await (await request.get(web + "/sitemap.xml")).text();
    expect(sitemap).not.toContain("/residences/" + slug);
    expect(sitemap).not.toContain("/portal");
    expect(sitemap).not.toContain("/overview");
  } finally {
    await request.patch(api + "/projects/" + project.id + "/public", {
      headers: admin,
      data: { is_published: true },
    });
  }
  const result = await (
    await request.get(api + "/public/units?min_area=80&max_area=110&sort=area_asc")
  ).json();
  const areas = result.items.map((u: { gross_area: string }) => Number(u.gross_area));
  expect(areas.every((a: number) => a >= 80 && a <= 110)).toBeTruthy();
  expect(areas).toEqual([...areas].sort((a, b) => a - b));
  await page.context().clearCookies();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/en");
  await page.getByLabel("Menu", { exact: true }).click();
  await page.screenshot({ path: path.join(evidence, "mobile-navigation.png"), fullPage: true });
});

test("switching project refreshes dashboard and inventory context", async ({ page, request }) => {
  const auth = await signIn(request, page, "finance");
  const projects = await (await request.get(api + "/projects", { headers: auth })).json();
  const p1 = projects.find((p: { code: string }) => p.code === "OBR");
  const p2 = projects.find((p: { code: string }) => p.code === "GPK");
  await page.goto("/en/overview");
  const selector = page.getByRole("combobox", { name: "Project", exact: true }).first();
  await selector.selectOption(p1.id);
  await expect(page).toHaveURL(new RegExp(`project_id=${p1.id}$`));
  await expect(page.locator(`main a[href="/en/projects/${p1.id}"]`).first()).toBeVisible();
  await expect(page.locator(`main a[href="/en/projects/${p2.id}"]`)).toHaveCount(0);
  await selector.selectOption(p2.id);
  await expect(page).toHaveURL(new RegExp(`project_id=${p2.id}$`));
  await expect(page.locator(`main a[href="/en/projects/${p2.id}"]`).first()).toBeVisible();
  await expect(page.locator(`main a[href="/en/projects/${p1.id}"]`)).toHaveCount(0);
  await page.screenshot({ path: path.join(evidence, "p012-project-dashboard.png"), fullPage: true });
});
