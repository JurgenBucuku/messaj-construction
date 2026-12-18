import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import path from "node:path";

/**
 * Manual project authoring end to end, on the isolated fictional e2e stack only:
 *
 * New project → building → floor → floor plan on an empty floor (hint) → units with blank
 * optional fields (no HTTP 500) → polygons picked through the searchable Lookup → review and
 * approval from the project page → gallery photos and "Set as cover" (ERP and website) →
 * public floor: hover and click a unit → public unit page.
 */
const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const kit = path.resolve("../../docs/onboarding-sample/architecture");
const media = path.resolve("public/media");

async function signIn(request: APIRequestContext, page: Page, role: string) {
  const r = await request.post(api + "/auth/login", {
    form: { username: `${role}@messaj.demo`, password: "demo123" },
  });
  expect(r.status()).toBe(200);
  const token = (await r.json()).access_token as string;
  await page.context().clearCookies();
  await page.context().addCookies([{ name: "messaj_token", value: token, url: web }]);
  return { Authorization: "Bearer " + token };
}

async function json<T>(res: Awaited<ReturnType<APIRequestContext["get"]>>): Promise<T> {
  expect(res.ok(), `${res.url()} → ${res.status()} ${await res.text()}`).toBeTruthy();
  return (await res.json()) as T;
}

/** Types into a Lookup, checks the list was filtered to `expected` options, picks with Enter. */
async function searchAndPick(combobox: Locator, text: string, expected: string[]) {
  await combobox.click();
  await combobox.fill(text);
  const list = combobox.page().locator(`[id="${await combobox.getAttribute("aria-controls")}"]`);
  const options = list.getByRole("option");
  await expect(options).toHaveCount(expected.length);
  for (const [i, label] of expected.entries()) await expect(options.nth(i)).toContainText(label);
  await combobox.press("Enter");
  await expect(combobox).toHaveAttribute("aria-expanded", "false");
}

async function drawSquare(page: Page, editor: Locator, box: [number, number, number, number]) {
  await editor.getByRole("button", { name: "Draw points" }).click();
  const drawing = editor.locator("svg[data-mode]");
  await drawing.scrollIntoViewIfNeeded();
  const b = (await drawing.boundingBox())!;
  const [x1, y1, x2, y2] = box;
  for (const [x, y] of [
    [x1, y1],
    [x2, y1],
    [x2, y2],
    [x1, y2],
  ])
    await drawing.click({ position: { x: b.width * x, y: b.height * y } });
  await editor.getByRole("button", { name: "Close polygon" }).click();
}

type Asset = { id: string; kind: string; filename: string; review_status: string; published: boolean };

test("Manual project: structure, lookup pickers, polygons, approval, cover and public site", async ({
  page,
  request,
}) => {
  test.setTimeout(240_000);
  const admin = await signIn(request, page, "admin");
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && /MISSING_MESSAGE|Hydration/i.test(m.text())) errors.push(m.text());
  });
  const code = "E2E" + String(Date.now()).slice(-6);

  // 1. New project from the UI → redirected to its structure page.
  await page.goto("/en/projects");
  await page.getByRole("button", { name: "New project" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.locator('input[name="project_code"]').fill(code);
  await dialog.locator('input[name="name_sq"]').fill("Projekt manual " + code);
  await dialog.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/structure/, { timeout: 20000 });
  const projectId = page.url().match(/projects\/([0-9a-f-]{36})/)![1];

  // 2. Building and floor.
  await page.locator('input[name="building_code"]').fill("A");
  await page.getByRole("button", { name: "Add building" }).first().click();
  await expect(page.locator('input[name="floor_level"]')).toBeVisible({ timeout: 20000 });
  await page.locator('input[name="floor_level"]').fill("1");
  await page.getByRole("button", { name: "Add floor" }).last().click();
  const floor = page.locator('section[data-floor="1"]');
  await expect(floor).toBeVisible({ timeout: 20000 });

  // 3. Floor plan on a floor without units: the editor explains why nothing can be drawn.
  await floor.getByRole("link", { name: "Floor plan" }).click();
  await page.waitForURL(/#architecture/);
  const editor = page.locator("#architecture section").first();
  await editor
    .locator('input[name="file"]')
    .first()
    .setInputFiles(path.join(kit, "Building_A_Entrance_01_Floor_01.svg"));
  await editor.getByRole("button", { name: "Upload draft" }).click();
  await expect(editor.getByTestId("no-targets")).toContainText("This floor has no units yet", {
    timeout: 20000,
  });
  await expect(editor.getByRole("link", { name: "Open the project structure" })).toBeVisible();

  // 4. Units with every optional field left blank (sent as null): must not be a 500.
  await page.goto(`/en/projects/${projectId}/structure`);
  // A-101 priced per m²; P-01 with "No list price" and every optional field blank.
  for (const [unitCode, type, method, ppm2] of [
    ["A-101", "APARTMENT", "PER_M2", "1500"],
    ["P-01", "PARKING", "", ""],
  ]) {
    await page.locator('section[data-floor="1"]').getByRole("button", { name: "Add unit" }).click();
    const form = page.getByRole("dialog").filter({ has: page.locator('input[name="unit_code"]') });
    await form.locator('input[name="unit_code"]').fill(unitCode);
    await form.locator('select[name="property_type"]').selectOption(type);
    await form.locator('input[name="net_area"]').fill("40.5");
    await form.locator('input[name="gross_area"]').fill("45");
    await form.locator('select[name="pricing_method"]').selectOption(method);
    if (ppm2) await form.locator('input[name="price_per_m2"]').fill(ppm2);
    await form.getByRole("button", { name: "Add unit" }).click();
    await expect(page.locator('section[data-floor="1"]').getByRole("link", { name: unitCode })).toBeVisible({
      timeout: 20000,
    });
  }
  const units = await json<{ id: string; code: string }[]>(
    await request.get(`${api}/units?project_id=${projectId}`, { headers: admin }),
  );
  const a101 = units.find((u) => u.code === "A-101")!;
  const p01 = units.find((u) => u.code === "P-01")!;

  // 5. Polygons: the unit picker is a searchable Lookup (accent/case-insensitive).
  await page.locator('section[data-floor="1"]').getByRole("link", { name: "Floor plan" }).click();
  await page.waitForURL(/#architecture/);
  await expect(editor.getByTestId("no-targets")).toHaveCount(0);
  const unitPicker = editor.getByRole("combobox", { name: "Unit", exact: true }).last();
  await searchAndPick(unitPicker, "a-1", ["A-101"]);
  await drawSquare(page, editor, [0.08, 0.15, 0.35, 0.45]);
  await searchAndPick(unitPicker, "p-0", ["P-01"]);
  await drawSquare(page, editor, [0.45, 0.15, 0.7, 0.45]);
  await editor.getByRole("button", { name: "Save draft" }).click();
  await expect(editor.locator(`svg[data-mode] polygon[data-target="${p01.id}"]`)).toBeVisible({
    timeout: 20000,
  });
  await editor.getByRole("button", { name: "Submit for publication approval" }).click();
  // Approval is offered on the project page itself (not only in Studio → Reviews).
  await editor.getByRole("button", { name: "Approve and publish" }).click({ timeout: 20000 });
  const plan = async () =>
    (await json<Asset[]>(await request.get(`${api}/architecture/${projectId}`, { headers: admin }))).find(
      (a) => a.kind === "FLOOR_PLAN_SVG",
    )!;
  await expect.poll(async () => (await plan()).published, { timeout: 20000 }).toBe(true);

  // 6. Gallery photos: upload, submit, approve; then "Set as cover" switches the cover.
  for (const photo of ["interior.webp", "plan.webp"]) {
    await page.goto(`/en/projects/${projectId}?kind=GALLERY#architecture`);
    await editor.locator('input[name="file"]').first().setInputFiles(path.join(media, photo));
    await editor.getByRole("button", { name: "Upload draft" }).click();
    await editor.getByRole("button", { name: "Submit for publication approval" }).click({ timeout: 20000 });
    await editor.getByRole("button", { name: "Approve and publish" }).click({ timeout: 20000 });
    await expect
      .poll(
        async () =>
          (
            await json<Asset[]>(await request.get(`${api}/architecture/${projectId}`, { headers: admin }))
          ).some((a) => a.filename === photo && a.published),
        { timeout: 20000 },
      )
      .toBe(true);
  }
  const covers = async () =>
    (
      await json<{ project_id: string; cover_id: string | null }[]>(
        await request.get(`${api}/projects/covers`, { headers: admin }),
      )
    ).find((c) => c.project_id === projectId)!.cover_id;
  const firstCover = await covers();
  expect(firstCover).toBeTruthy();
  await page.goto(`/en/projects/${projectId}`);
  await expect(page.getByText("Cover", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Set as cover" }).click();
  await expect.poll(covers, { timeout: 20000 }).not.toBe(firstCover);
  const newCover = await covers();
  await page.reload();
  await expect(page.locator(`img[src*="${newCover}"]`).first()).toBeVisible();

  // 7. Public website: publish the project, hover and click a unit on the floor plan.
  const slug = (
    await json<{ slug: string }>(
      await request.patch(`${api}/projects/${projectId}/public`, {
        headers: admin,
        data: { is_published: true },
      }),
    )
  ).slug;
  const pub = (
    await json<{ code: string; cover_id: string | null }[]>(await request.get(`${api}/public/projects`))
  ).find((p) => p.code === code)!;
  expect(pub.cover_id).toBe(newCover);
  await page.context().clearCookies();
  await page.goto(`/en/residences/${slug}?building=A&entrance=&floor=1#plan`);
  const unitShape = page.locator(`polygon[data-target="${a101.id}"]`);
  await unitShape.scrollIntoViewIfNeeded();
  await unitShape.hover();
  await expect(page.getByRole("tooltip")).toContainText("A-101");
  await unitShape.click();
  await page.getByRole("link", { name: /A-101/ }).last().click();
  await expect(page).toHaveURL(new RegExp(`/apartments/${a101.id}`));
  await expect(page.getByText("Net area")).toBeVisible();

  expect(errors, errors.join("\n")).toEqual([]);
});
