import { expect, test } from "@playwright/test";
import path from "node:path";
import { mkdirSync } from "node:fs";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = `${process.env.E2E_API_URL ?? "http://127.0.0.1:18102"}/api/v1`;
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
mkdirSync(evidence, { recursive: true });

test("drawing workspace previews SVG, preserves unsaved work and saves normalized regions", async ({
  page,
  request,
}) => {
  const signIn = await request.post(`${api}/auth/login`, {
    form: { username: "architect@messaj.demo", password: "demo123" },
  });
  expect(signIn.status()).toBe(200);
  const { access_token } = await signIn.json();
  const headers = { Authorization: `Bearer ${access_token}` };
  await page.context().addCookies([{ name: "messaj_token", value: access_token, url: web }]);
  const projects = await (await request.get(`${api}/projects`, { headers })).json();
  const project = projects.find((p: { code: string }) => p.code === "OBR");
  const units = await (await request.get(`${api}/units?project_id=${project.id}`, { headers })).json();
  const { id, code, building_id, floor_id, entrance_code } = units[0];
  const context = new URLSearchParams({
    project: project.id,
    building: building_id,
    floor: floor_id,
    entrance: entrance_code ?? "",
    kind: "FLOOR_PLAN_SVG",
  });
  await page.goto(`/en/studio/workspace?${context}`);
  await expect(page.getByRole("complementary", { name: "Project tree" })).toContainText("OBR");
  await page.getByLabel("Drawing view code").fill("editor-validation");
  await page.locator('input[name="file"]').setInputFiles({
    name: "p04-editor.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from(
      `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="#e0e9ea"/><polygon id="unit-${code}" fill="#9cafae" points="10,10 50,10 50,50 10,50"/></svg>`,
    ),
  });
  await page.getByRole("button", { name: "Upload draft" }).click();
  const option = page.getByRole("option", { name: /p04-editor.svg/ });
  await expect(option).toHaveCount(1);
  await page.getByLabel("Asset version").selectOption((await option.getAttribute("value"))!);
  await page.getByRole("button", { name: "Preview SVG regions" }).click();
  await expect(page.getByRole("list", { name: "SVG import preview" })).toContainText(`unit-${code}`);
  await page.screenshot({ path: path.join(evidence, "p04-svg-preview.png"), fullPage: true });
  await page.getByRole("button", { name: "Add regions to draft" }).click();
  const geometry = page.locator("[data-asset-editor]");
  await expect(geometry.locator(`[data-target="${id}"]`)).toHaveCount(1);
  await page.getByRole("button", { name: "Duplicate as unmapped" }).click();
  await expect(geometry.locator("polygon[data-region]")).toHaveCount(2);
  await page.keyboard.press("Control+z");
  await expect(geometry.locator("polygon[data-region]")).toHaveCount(1);
  await page.keyboard.press("Control+Shift+z");
  await expect(geometry.locator("polygon[data-region]")).toHaveCount(2);
  await geometry.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(geometry.locator("polygon[data-region]")).toHaveCount(1);
  await geometry.getByRole("button", { name: "Draw points" }).click();
  const polygon = geometry.locator(`polygon[data-target="${id}"]`);
  const original = (await polygon.getAttribute("points"))!;
  const vertex = geometry.locator("circle[role=button]").first();
  await vertex.focus();
  await page.keyboard.press("ArrowRight");
  await expect(polygon).not.toHaveAttribute("points", original);
  const changed = (await polygon.getAttribute("points"))!;
  await page.keyboard.press("Control+z");
  await expect(polygon).toHaveAttribute("points", original);
  await page.keyboard.press("Control+Shift+z");
  await expect(polygon).toHaveAttribute("points", changed);
  await page.keyboard.press("Control+z");
  await expect(polygon).toHaveAttribute("points", original);
  await page.getByRole("button", { name: "Validate mapping" }).click();
  await expect(geometry.getByRole("status").filter({ hasText: "Mapped 1 of" })).toBeVisible();
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByRole("link", { name: "Import a project" }).click();
  await expect(page).toHaveURL(/studio\/workspace/);
  await expect(geometry.locator(`[data-target="${id}"]`)).toHaveCount(1);
  await page.screenshot({ path: path.join(evidence, "p04-studio-workspace.png"), fullPage: true });
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect
    .poll(async () => {
      const drafts = await (await request.get(`${api}/architecture/${project.id}`, { headers })).json();
      return Object.keys(
        drafts.find((row: { filename: string }) => row.filename === "p04-editor.svg").regions ?? {},
      ).length;
    })
    .toBe(1);
});
