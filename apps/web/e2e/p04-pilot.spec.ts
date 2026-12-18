import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = `${process.env.E2E_API_URL ?? "http://127.0.0.1:18102"}/api/v1`;
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
const workbook = path.resolve("../../docs/onboarding-sample/p04-fictional-project.xlsx");
const pilot = "P04PILOT";
const demoPassword = "p04-demo-only";
const photo = (page: Page, name: string) =>
  page.screenshot({ path: path.join(evidence, `p04-pilot-${name}.png`), fullPage: true, timeout: 12000 });
mkdirSync(evidence, { recursive: true });

async function login(page: Page, email: string, password = "demo123") {
  page.setDefaultTimeout(12000);
  await page.goto(`${web}/en/login`);
  const form = page.locator("form").filter({ has: page.locator('input[autocomplete="username"]') });
  await form.getByRole("textbox", { name: "Email" }).fill(email);
  await form.locator('input[name="password"]').fill(password);
  await form.getByRole("button", { name: "Enter the platform" }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

async function read<T = unknown>(response: Awaited<ReturnType<APIRequestContext["get"]>>): Promise<T> {
  expect(
    response.ok(),
    `${response.url()} returned ${response.status()} ${await response.text()}`,
  ).toBeTruthy();
  return (await response.json()) as T;
}

async function actorSetup(request: APIRequestContext, project: string, role: string, name: string) {
  const admin = await read<{ access_token: string }>(
    await request.post(`${api}/auth/login`, {
      form: { username: "admin@messaj.demo", password: "demo123" },
    }),
  );
  const headers = { Authorization: `Bearer ${admin.access_token}` };
  const email = `p04.${role.toLowerCase()}@messaj.demo`;
  const user = await read<{ id: string }>(
    await request.post(`${api}/users`, {
      headers,
      data: { email, full_name: name, role, locale: "en", password: demoPassword },
    }),
  );
  await read(
    await request.put(`${api}/users/${user.id}/projects`, {
      headers,
      data: { restricted: true, project_ids: [project] },
    }),
  );
  return { email, id: user.id };
}

function svg(stroke: string, graphics: string) {
  return Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 260"><rect width="420" height="260" fill="#edf3f3"/><rect x="22" y="18" width="376" height="222" fill="#fbf8f0" stroke="${stroke}" stroke-width="4"/>${graphics}</svg>`,
  );
}

function facade(color: string) {
  return svg(
    color,
    `
    <path id="floor-1" d="M 30 30 H 390 V 126 H 30 Z" fill="${color}" fill-opacity=".22"/>
    <path id="floor-0" d="M 30 136 H 390 V 232 H 30 Z" fill="${color}" fill-opacity=".12"/>
    <rect x="65" y="49" width="80" height="60" fill="#fafafa" stroke="${color}"/>
    <rect x="170" y="49" width="155" height="60" fill="#fafafa" stroke="${color}"/>
    <rect x="62" y="151" width="255" height="60" fill="#fafafa" stroke="${color}"/>
    <rect x="326" y="151" width="48" height="60" fill="#fafafa" stroke="${color}"/>
    <text x="32" y="254" font-size="10" fill="${color}">MESSAJ CONSTRUCTION P04 PILOT - FACADE STUDY</text>`,
  );
}

function floorSvg(code: string, color: string, revision = false) {
  const y = revision ? 70 : 110;
  return svg(
    color,
    `
    <path id="unit-${code}" d="M 36 30 H 377 V 225 H 36 Z" fill="${color}" fill-opacity=".18"/>
    <path d="M 36 ${y} H 250 V 225 M 250 ${y} H 378 M 160 ${y} V 225" fill="none" stroke="${color}" stroke-width="3"/>
    <text x="54" y="63" font-size="16" fill="${color}">${code}</text>`,
  );
}

function pdf(label: string) {
  const content = `BT /F1 22 Tf 42 730 Td (${label}) Tj ET\n`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${content.length} >>\nstream\n${content}endstream`,
  ];
  let file = "%PDF-1.4\n";
  const offsets = [0];
  for (const [i, body] of objects.entries()) {
    offsets.push(file.length);
    file += `${i + 1} 0 obj\n${body}\nendobj\n`;
  }
  const xref = file.length;
  file += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  file += offsets
    .slice(1)
    .map((n) => `${String(n).padStart(10, "0")} 00000 n \n`)
    .join("");
  file += `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(file, "ascii");
}

type Upload = {
  name: string;
  buffer: Buffer;
  kind: string;
  floor?: string;
  entrance?: string;
  unit?: string;
  view?: string;
  common?: boolean;
  purpose?: string;
  forAsset?: string;
};

async function upload(page: Page, project: string, building: string, input: Upload) {
  const context = new URLSearchParams({
    project,
    building,
    kind: input.kind,
    entrance: input.entrance ?? "",
    floor: input.floor ?? "",
    unit: input.unit ?? "",
  });
  await page.goto(`${web}/en/studio/workspace?${context}`);
  if (input.view) await page.getByLabel("Drawing view code").fill(input.view);
  if (input.common) await page.locator('input[name="common_entrances"]').check();
  if (input.purpose) await page.locator('select[name="document_purpose"]').selectOption(input.purpose);
  if (input.forAsset) await page.locator('select[name="document_for_id"]').selectOption(input.forAsset);
  const button = page.getByRole("button", { name: "Upload draft" });
  const form = page.locator("form").filter({ has: button });
  await form.locator('input[name="file"]').setInputFiles({
    name: input.name,
    buffer: input.buffer,
    mimeType: input.name.endsWith(".pdf") ? "application/pdf" : "image/svg+xml",
  });
  await button.click();
  const selector = page.getByLabel("Asset version");
  const option = selector.locator("option").filter({ hasText: input.name });
  await expect(option.or(form.getByRole("alert"))).toHaveCount(1);
  if (await form.getByRole("alert").count()) {
    throw new Error(`Upload failed for ${input.name}: ${await form.getByRole("alert").textContent()}`);
  }
  const id = (await option.getAttribute("value"))!;
  await selector.selectOption(id);
  return id;
}

async function draw(editor: Locator, floor: string, points: number[][]) {
  await editor.getByRole("combobox", { name: "Floor", exact: true }).last().selectOption(floor);
  await editor.getByRole("button", { name: "Draw points" }).click();
  const canvas = editor.locator("svg[data-mode]");
  await canvas.scrollIntoViewIfNeeded();
  const size = (await canvas.boundingBox())!;
  for (const [x, y] of points) await canvas.click({ position: { x: x * size.width, y: y * size.height } });
  await editor.getByRole("button", { name: "Close polygon" }).click();
}

async function importRegions(page: Page, coverage: string) {
  await page.getByRole("button", { name: "Preview SVG regions" }).click();
  await expect(page.getByRole("list", { name: "SVG import preview" })).toBeVisible();
  await page.getByRole("button", { name: "Add regions to draft" }).click();
  await page.getByRole("button", { name: "Validate mapping" }).click();
  await expect(page.getByRole("status").filter({ hasText: coverage })).toBeVisible();
}

async function submit(
  page: Page,
  {
    save = false,
    engineer,
    replace = false,
  }: {
    save?: boolean;
    engineer?: string;
    replace?: boolean;
  } = {},
) {
  if (save) await page.getByRole("button", { name: "Save draft" }).click();
  const button = page.getByRole("button", { name: "Submit for publication approval" });
  await expect(button).toBeVisible();
  if (replace) await page.locator('input[name="confirm_alignment"]').check();
  if (engineer) await page.getByLabel("Technical reviewer").selectOption(engineer);
  await button.click();
  await expect(
    page
      .locator("select")
      .getByRole("option", { name: /Pending review/ })
      .first(),
  ).toBeAttached();
}

async function approve(page: Page, id: string, internal = false) {
  await page.goto(`${web}/en/studio/reviews/${id}`);
  await expect(page.getByTestId("visitor-preview")).toBeVisible();
  await page
    .getByRole("button", { name: internal ? "Approve for internal use" : "Approve and publish" })
    .click();
  await expect(page.getByTestId("review-actions")).toHaveCount(0);
}

test("a fictional property is onboarded, mapped, approved and published through the UI", async ({
  browser,
  page: manager,
  request,
}) => {
  test.setTimeout(180_000);
  await login(manager, "manager@messaj.demo");
  await manager.goto(`${web}/en/projects/import?tab=inventory`);
  await manager.locator('input[type="file"]').setInputFiles(workbook);
  await expect(manager.getByRole("button", { name: "Confirm import" })).toBeVisible();
  await photo(manager, "import-preview");
  manager.once("dialog", (dialog) => dialog.accept());
  await manager.getByRole("button", { name: "Confirm import" }).click();
  await expect(manager.getByText("Applied", { exact: true }).last()).toBeVisible();
  const project = (await manager
    .locator('select[name="project"] option')
    .filter({ hasText: pilot })
    .getAttribute("value"))!;
  const token = (await manager.context().cookies(web)).find(
    (cookie) => cookie.name === "messaj_token",
  )!.value;
  const headers = { Authorization: `Bearer ${token}` };
  // Read-only fixture identifiers. Project creation and every business write use the platform UI.
  const [building] = await read<{ id: string; floors: { id: string; level: number }[] }[]>(
    await request.get(`${api}/projects/${project}/buildings`, { headers }),
  );
  const units = await read<{ id: string; code: string }[]>(
    await request.get(`${api}/units?project_id=${project}`, { headers }),
  );
  const unit = units.find((row) => row.code === "E-101")!;
  const west = units.find((row) => row.code === "W-101")!;
  const ground = building.floors.find((row) => row.level === 0)!;
  const first = building.floors.find((row) => row.level === 1)!;
  const engineer = await actorSetup(request, project, "ENGINEER", "Pilot Engineer");
  const site = await actorSetup(request, project, "SITE_ARCHITECT", "Pilot Site Architect");

  const architect = await (await browser.newContext()).newPage();
  const publicPage = await (await browser.newContext()).newPage();
  publicPage.setDefaultTimeout(12000);
  await login(architect, "architect@messaj.demo");
  const north = await upload(architect, project, building.id, {
    name: "pilot-north.svg",
    kind: "RENDER",
    view: "north",
    common: true,
    buffer: facade("#16685c"),
  });
  await importRegions(architect, "Mapped 2 of 2");
  await photo(architect, "studio");
  await submit(architect, { save: true });
  await approve(manager, north);

  const south = await upload(architect, project, building.id, {
    name: "pilot-south.svg",
    kind: "RENDER",
    view: "south",
    common: true,
    buffer: facade("#49568b"),
  });
  const editor = architect.locator("[data-asset-editor]");
  await draw(editor, first.id, [
    [0.07, 0.11],
    [0.92, 0.11],
    [0.92, 0.48],
    [0.07, 0.48],
  ]);
  await architect.getByRole("button", { name: "Validate mapping" }).click();
  await expect(editor.getByRole("status").filter({ hasText: "Mapped 1 of 2" })).toBeVisible();
  await draw(editor, ground.id, [
    [0.07, 0.53],
    [0.92, 0.53],
    [0.92, 0.88],
    [0.07, 0.88],
  ]);
  await editor.getByRole("button", { name: "Duplicate as unmapped" }).click();
  await editor.getByRole("button", { name: "Undo", exact: true }).click();
  await architect.getByRole("button", { name: "Validate mapping" }).click();
  await expect(editor.getByRole("status").filter({ hasText: "Mapped 2 of 2" })).toBeVisible();
  await submit(architect, { save: true });
  await approve(manager, south);

  const eastPlan = await upload(architect, project, building.id, {
    name: "pilot-east-first.svg",
    kind: "FLOOR_PLAN_SVG",
    entrance: "E",
    floor: first.id,
    buffer: floorSvg("E-101", "#16685c"),
  });
  await importRegions(architect, "Mapped 1 of 1");
  await submit(architect, { save: true });
  await approve(manager, eastPlan);
  const westPlan = await upload(architect, project, building.id, {
    name: "pilot-west-first.svg",
    kind: "FLOOR_PLAN_SVG",
    entrance: "W",
    floor: first.id,
    buffer: floorSvg("W-101", "#49568b"),
  });
  await importRegions(architect, "Mapped 1 of 1");
  await submit(architect, { save: true });
  await approve(manager, westPlan);

  const layout = await upload(architect, project, building.id, {
    name: "pilot-east-apartment.svg",
    kind: "UNIT_PLAN",
    entrance: "E",
    floor: first.id,
    unit: unit.id,
    buffer: floorSvg("E-101", "#16685c"),
  });
  await submit(architect);
  await approve(manager, layout);
  const publishedBytes = pdf("P04 PILOT - PUBLIC APPROVED FLOOR PLAN - E");
  const document = await upload(architect, project, building.id, {
    name: "pilot-public-east.pdf",
    kind: "ATTACHMENT",
    purpose: "PUBLIC",
    entrance: "E",
    floor: first.id,
    forAsset: eastPlan,
    buffer: publishedBytes,
  });
  await submit(architect);
  await approve(manager, document);
  const privateBytes = pdf("P04 PILOT - CONSTRUCTION ISSUE - RESTRICTED");
  const technical = await upload(architect, project, building.id, {
    name: "pilot-site-east.pdf",
    kind: "ATTACHMENT",
    purpose: "CONSTRUCTION",
    entrance: "E",
    floor: first.id,
    forAsset: eastPlan,
    view: "east-site",
    buffer: privateBytes,
  });
  await submit(architect, { engineer: engineer.id });
  await manager.goto(`${web}/en/studio/reviews/${technical}`);
  await expect(manager.getByText("Awaiting approval from the assigned engineer.")).toBeVisible();
  const engineering = await (await browser.newContext()).newPage();
  await login(engineering, engineer.email, demoPassword);
  await engineering.goto(`${web}/en/studio/reviews/${technical}`);
  await engineering.locator('select[name="decision"]').selectOption("approve");
  await engineering.getByLabel("Engineering comment").fill("Verified the fictional construction issue.");
  await engineering.getByRole("button", { name: "Record technical decision" }).click();
  await expect(engineering.getByText(/^Technical approval/)).toBeVisible();
  await approve(manager, technical, true);
  await manager.getByLabel("Site architect").selectOption(site.id);
  await manager.getByLabel("Issue note").fill("Fictional delivery to site.");
  await manager.getByRole("button", { name: "Issue for construction" }).click();
  const issued = await (await browser.newContext()).newPage();
  await login(issued, site.email, demoPassword);
  await issued.goto(`${web}/en/studio/technical?project=${project}#releases`);
  await issued.getByRole("button", { name: "Acknowledge receipt" }).click();
  await expect(issued.getByText(/^Receipt acknowledged on/)).toBeVisible();
  const releasedFile = await readBinary(issued, "Download exact version");
  expect(releasedFile.equals(privateBytes)).toBeTruthy();
  await photo(issued, "construction");

  await manager.goto(`${web}/en/projects/${project}#public`);
  const settings = manager.locator("#public");
  await settings.locator('[name="is_published"]').check();
  await settings.locator('[name="public_show_availability"]').uncheck();
  await settings.locator('[name="public_price_total"]').uncheck();
  await settings.locator('[name="public_price_per_m2"]').uncheck();
  await settings.locator('[name="slug"]').fill("p04pilot");
  await settings.locator('button[type="submit"]').click();
  await expect(settings.locator('a[href$="/residences/p04pilot"]')).toBeVisible();
  await publicPage.goto(`${web}/en/residences/p04pilot?building=A&entrance=E#explorer`);
  const perspectives = publicPage.getByRole("navigation", { name: "Drawing views" });
  await expect(perspectives.getByRole("link")).toHaveCount(2);
  await perspectives.getByRole("link", { name: /south/ }).click();
  await expect(publicPage.locator(`image[href="/api/architecture/${south}"]`)).toBeVisible();
  await publicPage.getByRole("button", { name: /^Open Floor 1/ }).click();
  const publicFloor = publicPage.locator("#plan");
  await expect(publicFloor.locator(`image[href="/api/architecture/${eastPlan}"]`)).toBeVisible();
  expect((await readBinary(publicPage, "Download floor plan (PDF)")).equals(publishedBytes)).toBeTruthy();
  expect((await publicPage.request.get(`${web}/api/architecture/${technical}`)).status()).toBe(404);
  await publicFloor.getByRole("button", { name: /Select E-101/ }).click();
  await publicFloor.getByRole("link", { name: /E-101/ }).click();
  await expect(publicPage.getByRole("heading", { level: 1 })).toHaveText("E-101");
  await expect(publicPage.getByText("Inquire for availability", { exact: true }).first()).toBeVisible();
  await photo(publicPage, "unit-detail");
  writeFileSync(
    path.join(evidence, "p04-pilot-apartment-presentation.pdf"),
    await readBinary(publicPage, "Download apartment presentation"),
  );
  await publicPage.goto(`${web}/en/residences/p04pilot?building=A&entrance=W&floor=1#plan`);
  await expect(publicPage.locator(`#plan image[href="/api/architecture/${westPlan}"]`)).toBeVisible();
  await expect(publicPage.locator(`#plan polygon[data-target="${west.id}"]`)).toBeVisible();
  await expect(publicPage.locator(`#plan polygon[data-target="${unit.id}"]`)).toHaveCount(0);
  await photo(publicPage, "west-explorer");

  const inventory = await manager.context().newPage();
  const planUrl = (entrance: string) =>
    `${web}/en/inventory?${new URLSearchParams({
      project,
      building: building.id,
      view: "plan",
      floor: "1",
      entrance,
    })}`;
  await inventory.goto(planUrl("W"));
  await expect(inventory.locator(`image[href="/api/architecture/${westPlan}?draft"]`)).toBeVisible();
  await inventory.goto(planUrl("E"));
  await expect(inventory.locator(`image[href="/api/architecture/${eastPlan}?draft"]`)).toBeVisible();
  await inventory.getByRole("button", { name: /Select E-101/ }).click();
  await expect(inventory.locator("[data-unit-detail]")).toContainText("Available");
  await manager.goto(`${web}/en/inventory/${unit.id}`);
  await manager.getByRole("button", { name: "Reserve", exact: true }).click();
  const reservation = manager.getByRole("dialog", { name: "New reservation" });
  await reservation.locator('select[name="customer_id"]').selectOption({ index: 1 });
  await reservation.getByRole("button", { name: "Reserve", exact: true }).click();
  await expect(reservation).toBeHidden();
  await inventory.bringToFront();
  await inventory.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(inventory.locator("[data-unit-detail]")).toContainText("Reserved", { timeout: 35_000 });
  await photo(inventory, "inventory-refresh");
  await publicPage.goto(`${web}/en/apartments/${unit.id}`);
  await expect(publicPage.getByRole("main")).not.toContainText("Reserved");

  const replacement = await upload(architect, project, building.id, {
    name: "pilot-east-first-v2.svg",
    kind: "FLOOR_PLAN_SVG",
    entrance: "E",
    floor: first.id,
    buffer: floorSvg("E-101", "#176645", true),
  });
  await importRegions(architect, "Mapped 1 of 1");
  await submit(architect, { save: true, replace: true });
  const publicPlan = `${web}/en/residences/p04pilot?building=A&entrance=E&floor=1#plan`;
  await publicPage.goto(publicPlan);
  await expect(publicPage.locator(`#plan image[href="/api/architecture/${eastPlan}"]`)).toBeVisible();
  expect((await publicPage.request.get(`${web}/api/architecture/${replacement}`)).status()).toBe(404);
  await approve(manager, replacement);
  await publicPage.reload();
  await expect(publicPage.locator(`#plan image[href="/api/architecture/${replacement}"]`)).toBeVisible();
  expect((await publicPage.request.get(`${web}/api/architecture/${eastPlan}`)).status()).toBe(404);
  expect((await readBinary(publicPage, "Download floor plan (PDF)")).equals(publishedBytes)).toBeFalsy();
  await photo(publicPage, "replacement");

  const viewer = await (await browser.newContext()).newPage();
  await login(viewer, "viewer@messaj.demo");
  expect((await viewer.request.get(`${web}/api/architecture/${technical}?draft`)).status()).toBe(404);
});

async function readBinary(page: Page, label: string) {
  const href = await page.getByRole("link", { name: label, exact: true }).getAttribute("href");
  const response = await page.request.get(new URL(href!, web).href, { timeout: 12000 });
  expect(response.status()).toBe(200);
  return response.body();
}
