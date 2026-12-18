import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = `${process.env.E2E_API_URL ?? "http://127.0.0.1:18102"}/api/v1`;
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
mkdirSync(evidence, { recursive: true });

test("touch previews a mapped floor before opening it", async ({ browser }) => {
  const context = await browser.newContext({
    hasTouch: true,
    isMobile: true,
    viewport: { width: 390, height: 840 },
  });
  try {
    const page = await context.newPage();
    await page.goto(`${web}/en/residences/obr?building=B1#explorer`);
    const floor = page.locator('#explorer polygon[data-target="3"]');
    await floor.tap();
    await expect(page.getByRole("tooltip")).toBeVisible();
    await expect(page.locator("#plan")).toHaveCount(0);
    await floor.tap();
    await expect(page).toHaveURL(/floor=3/);
    await expect(page.locator("#plan polygon[data-target]").first()).toBeVisible();
  } finally {
    await context.close();
  }
});

test("public drawing sidebar synchronizes keyboard selection and opens a localized sales sheet", async ({
  page,
  request,
}) => {
  const r = await request.get(`${api}/public/projects/obr/floors/3?building=B1`);
  expect(r.ok()).toBeTruthy();
  const [unit] = await r.json();
  const query = new URLSearchParams({ building: unit.building, entrance: unit.entrance ?? "" });
  await page.goto(`/en/residences/obr?${query}#explorer`);
  const list = page.getByRole("complementary", { name: "Mapped objects" });
  const floor = list.getByRole("button", { name: /^Open Floor 3/ });
  await floor.focus();
  await expect(page.locator('polygon[data-target="3"]')).toHaveAttribute("data-highlighted", "true");
  await floor.press("Enter");
  const section = page.locator("#plan");
  const option = section.getByRole("button", { name: new RegExp(`Select ${unit.code}`) });
  await option.focus();
  await expect(section.locator(`polygon[data-target="${unit.id}"]`)).toHaveAttribute(
    "data-highlighted",
    "true",
  );
  await option.press("Enter");
  await expect(option).toHaveAttribute("aria-pressed", "true");
  await section.screenshot({ path: path.join(evidence, "p04-explorer-sidebar.png") });
  await section.getByRole("link", { name: new RegExp(unit.code) }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(unit.code);
  await expect(page.getByRole("heading", { name: "Apartment position in the floor plan" })).toBeVisible();
  const href = await page.getByRole("link", { name: "Download apartment presentation" }).getAttribute("href");
  const pdf = await request.get(web + href!);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-language"]).toBe("en");
  expect(pdf.headers()["cache-control"]).toBe("no-store");
  const body = await pdf.body();
  expect(body.toString("latin1")).toContain("Apartment presentation");
  writeFileSync(path.join(evidence, "p04-sample-presentation.pdf"), body);
});

test("configuration export and preview create a draft from matched inventory, leaving the public drawing active", async ({
  page,
  request,
}) => {
  const signIn = await request.post(`${api}/auth/login`, {
    form: { username: "architect@messaj.demo", password: "demo123" },
  });
  expect(signIn.ok()).toBeTruthy();
  const { access_token } = await signIn.json();
  const headers = { Authorization: `Bearer ${access_token}` };
  await page.context().addCookies([{ name: "messaj_token", value: access_token, url: web }]);
  const projects = await (await request.get(`${api}/projects`, { headers })).json();
  const project = projects.find((p: { code: string }) => p.code === "OBR");
  await page.goto(`/en/studio/workspace?project=${project.id}`);
  await page.getByText("Architectural configuration", { exact: true }).click();
  const href = await page.getByRole("link", { name: "Export configuration JSON" }).getAttribute("href");
  const download = await page.request.get(web + href!);
  expect(download.ok()).toBeTruthy();
  const config = await download.json();
  const view = config.views.find(
    (item: { kind: string; building: string }) => item.kind === "RENDER" && item.building === "B1",
  );
  await page.getByLabel("Configuration JSON").setInputFiles({
    name: "messaj-architecture.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify({ ...config, views: [view] })),
  });
  await page.getByRole("button", { name: "Preview configuration" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 view reconciled" })).toBeVisible();
  await page.getByRole("button", { name: "Create configuration drafts" }).click();
  await expect(page.getByRole("link", { name: "Open draft 1" })).toBeVisible();
  const assets = await (await request.get(`${api}/public/projects/obr/architecture`)).json();
  expect(assets.some((item: { id: string }) => item.id === view.asset_id)).toBeTruthy();
});
