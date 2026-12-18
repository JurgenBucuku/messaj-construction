import { expect, test } from "@playwright/test";

const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = `${process.env.E2E_API_URL ?? "http://127.0.0.1:18102"}/api/v1`;

test("browser activity renews an active session and a failed deadline check returns to login", async ({
  page,
  request,
}) => {
  const shortIdle = process.env.E2E_SHORT_SESSION_IDLE === "1";
  test.setTimeout(90_000);
  if (!shortIdle) await page.clock.install();
  await page.goto("/en/login");
  const form = page.locator("form").filter({ has: page.locator('input[autocomplete="username"]') });
  await form.getByRole("textbox", { name: "Email" }).fill("admin@messaj.demo");
  await form.locator('input[name="password"]').fill("demo123");
  await form.getByRole("button", { name: "Enter the platform" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto("/en/inventory?view=plan");

  async function remaining() {
    const response = await page.request.get("/api/session");
    expect(response.status()).toBe(200);
    return (await response.json()).remainingMs as number;
  }

  const before = await remaining();
  expect((await page.request.get("/en/inventory?view=plan")).status()).toBe(200);
  expect(await remaining()).toBeLessThanOrEqual(before);

  const activity = page.waitForResponse(
    (res) => res.url().endsWith("/api/session") && res.request().method() === "POST",
  );
  await page.keyboard.press("Shift");
  const report = await activity;
  expect(report.status()).toBe(200);
  const refreshed: { remainingMs: number } = await report.json();
  expect(refreshed.remainingMs).toBeGreaterThan(shortIdle ? 55_000 : 295_000);

  if (!shortIdle) {
    // Revoke the test login server-side and accelerate the browser's scheduled check.
    const auth = (await page.context().cookies(web)).find((cookie) => cookie.name === "messaj_token");
    expect(auth).toBeDefined();
    const logout = await request.post(api + "/auth/logout", {
      headers: { Authorization: `Bearer ${auth!.value}` },
    });
    expect(logout.status()).toBe(204);
    await page.clock.fastForward(refreshed.remainingMs + 2_000);
  }
  await expect(page).toHaveURL(/\/en\/login\?expired=1/, { timeout: 70_000 });
  await expect(page.getByRole("status").filter({ hasText: "Your session expired" })).toBeVisible();
});
