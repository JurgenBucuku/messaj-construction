import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
mkdirSync(evidence, { recursive: true });

async function login(request: APIRequestContext, page: Page, name: string, password = "demo123") {
  const response = await request.post(api + "/auth/login", {
    form: { username: name + "@messaj.demo", password },
  });
  expect(response.status()).toBe(200);
  const { access_token } = await response.json();
  await page.context().clearCookies();
  await page.context().addCookies([{ name: "messaj_token", value: access_token, url: web }]);
  return { Authorization: "Bearer " + access_token };
}

test("project and property grants apply through admin, inventory and technical workspaces", async ({
  page,
  request,
}) => {
  const admin = await login(request, page, "admin");
  const [inventory, projects] = await Promise.all([
    (await request.get(api + "/units", { headers: admin })).json(),
    (await request.get(api + "/projects", { headers: admin })).json(),
  ]);
  const project = projects.find((p: { code: string }) => p.code === "OBR");
  const [unit, sibling] = inventory.filter((u: { project_id: string }) => u.project_id === project.id);
  const password = "p013-fictional-only";
  async function account(name: string, role: string) {
    const response = await request.post(api + "/users", {
      headers: admin,
      data: { role, email: name + "@messaj.demo", password, full_name: name, locale: "en" },
    });
    expect(response.status()).toBe(201);
    return response.json();
  }
  const agent = await account("demo-collaborator-p013", "SALES_AGENT");
  const engineer = await account("demo-engineer-p013", "ENGINEER");

  await page.goto("/en/admin?access=" + agent.id);
  await page.locator('select[name="scope"]').selectOption("restricted");
  await page.locator('select[name="unit_ids"]').selectOption(unit.id);
  const saved = page.waitForResponse((r) => r.request().method() === "POST" && r.url().includes("/admin"));
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await saved;
  await expect
    .poll(async () => {
      const res = await request.get(api + "/users/" + agent.id + "/projects", { headers: admin });
      return (await res.json()).unit_ids;
    })
    .toEqual([unit.id]);
  await page.screenshot({ path: path.join(evidence, "p013-assignments.png"), fullPage: true });

  const agentAuth = await login(request, page, "demo-collaborator-p013", password);
  expect((await request.get(api + "/units/" + sibling.id, { headers: agentAuth })).status()).toBe(404);
  await page.goto("/en/inventory?project=" + project.id + "&view=table");
  await expect(page.getByRole("link", { name: unit.code, exact: true }).first()).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-external-agent.png"), fullPage: true });
  await page.goto("/en/inventory/" + unit.id);
  await expect(page.getByRole("heading", { name: unit.code, exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Property record" })).toBeVisible();

  expect(
    (
      await request.put(api + "/users/" + engineer.id + "/projects", {
        headers: admin,
        data: { restricted: true, project_ids: [project.id] },
      })
    ).status(),
  ).toBe(200);
  const eng = await login(request, page, "demo-engineer-p013", password);
  const technical = await (await request.get(api + "/studio/summary", { headers: eng })).json();
  expect(technical.projects.map((p: { id: string }) => p.id)).toEqual([project.id]);
  expect((await request.get(api + "/reports/dashboard", { headers: eng })).status()).toBe(403);
  await page.goto("/en/studio");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-engineer.png"), fullPage: true });
  await login(request, page, "architect");
  await page.goto("/en/studio");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-architect.png"), fullPage: true });

  const finance = await login(request, page, "finance");
  const sales = await (await request.get(api + "/sales", { headers: finance })).json();
  const projectSale = sales.find((sale: { project_id: string }) => sale.project_id === project.id);
  await page.goto("/en/inventory/" + projectSale.unit_id + "?tab=documents");
  await expect(page.getByRole("navigation", { name: "Property record" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Documents", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /upload/i }).first()).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-property-card.png"), fullPage: true });
  await page.goto("/en/customers/" + projectSale.customer_id);
  await expect(page.locator("#statement-title")).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-customer-statement.png"), fullPage: true });
  await page.goto("/en/overview?project_id=" + project.id);
  await expect(page.getByText("Current month (UTC)", { exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "p013-project-dashboard.png"), fullPage: true });
});
