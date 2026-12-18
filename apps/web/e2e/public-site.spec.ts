import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

/**
 * Public website end to end, against the isolated fictional e2e stack (never production).
 * Screenshots are written to docs/screenshots as acceptance evidence.
 */
const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
mkdirSync(evidence, { recursive: true });
const shot = (page: Page, name: string, fullPage = false) =>
  page.screenshot({ path: path.join(evidence, `${name}.png`), fullPage });

type Asset = {
  id: string;
  kind: string;
  building: string;
  floor: number | null;
  unit_id: string | null;
  polygons: Record<string, [number, number][]>;
  illustrative: boolean;
};

async function token(request: APIRequestContext, role: string) {
  const r = await request.post(api + "/auth/login", {
    form: { username: `${role}@messaj.demo`, password: "demo123" },
  });
  expect(r.status()).toBe(200);
  return { Authorization: "Bearer " + (await r.json()).access_token };
}

test.describe("public website", () => {
  test("landing loads anonymously in both languages, themes and viewports", async ({ page }) => {
    for (const [lang, theme, nav] of [
      ["sq", "light", "Projektet"],
      ["en", "dark", "Projects"],
    ] as const) {
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.goto(`/${lang}`);
      await expect(page).not.toHaveURL(/login/);
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(
        page.getByRole("navigation").getByRole("link", { name: nav, exact: true }).first(),
      ).toBeVisible();
      await expect(page.locator("#projects article").first()).toBeVisible();
      await shot(page, `public-landing-${lang}-${theme}`);
    }
  });

  test("theme choice persists and images are never inverted", async ({ page }) => {
    await page.goto("/en");
    await page.getByRole("button", { name: /dark/i }).first().click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    const filter = await page
      .locator("#projects article img")
      .first()
      .evaluate((el) => getComputedStyle(el).filter);
    expect(filter).toBe("none");
    await page.getByRole("button", { name: /light/i }).first().click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });

  test("published projects, project-specific galleries and unpublished isolation", async ({
    page,
    request,
  }) => {
    const projects = await (await request.get(api + "/public/projects")).json();
    expect(projects.length).toBeGreaterThanOrEqual(3);
    await page.goto("/en/residences");
    for (const p of projects) await expect(page.getByRole("heading", { name: p.name.en })).toBeVisible();
    await shot(page, "public-projects-en");

    // Each project's gallery shows its own published assets only.
    const galleries: Record<string, string[]> = {};
    for (const p of projects.slice(0, 2)) {
      const assets: Asset[] = await (
        await request.get(`${api}/public/projects/${p.slug}/architecture`)
      ).json();
      const own = assets.filter((a) => a.kind === "GALLERY").map((a) => `/api/architecture/${a.id}`);
      await page.goto(`/en/residences/${p.slug}`);
      const srcs = await page
        .locator("main button img")
        .evaluateAll((els) => els.map((e) => e.getAttribute("src")));
      expect(srcs.length).toBeGreaterThan(0);
      expect(srcs.every((s) => own.includes(s ?? ""))).toBeTruthy();
      galleries[p.slug] = srcs as string[];
    }
    const [a, b] = Object.values(galleries);
    expect(a.some((s) => b.includes(s))).toBeFalsy();

    // Fullscreen gallery dialog opens and closes.
    await page.locator("main button img").first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();

    // Unpublishing removes the project page immediately.
    const admin = await token(request, "admin");
    const staff = await (await request.get(api + "/projects", { headers: admin })).json();
    const target = staff.find((x: { code: string }) => x.code === projects[projects.length - 1].code);
    await request.patch(`${api}/projects/${target.id}/public`, {
      headers: admin,
      data: { is_published: false },
    });
    try {
      const res = await page.goto(`/en/residences/${projects[projects.length - 1].slug}`);
      expect(res?.status()).toBe(404);
      await page.goto("/en/residences");
      await expect(page.getByRole("heading", { name: projects[projects.length - 1].name.en })).toHaveCount(0);
    } finally {
      await request.patch(`${api}/projects/${target.id}/public`, {
        headers: admin,
        data: { is_published: true },
      });
    }
  });

  test("facade polygons stay aligned, tooltip only on hover, floor opens its plan, unit opens its page", async ({
    page,
    request,
  }) => {
    const assets: Asset[] = await (await request.get(`${api}/public/projects/obr/architecture`)).json();
    const facade = assets.find((a) => a.kind === "RENDER" && a.building === "B1")!;
    expect(facade.illustrative).toBeTruthy();

    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/en/residences/obr?building=B1#explorer");
      const svg = page.locator('#explorer svg[role="group"]').first();
      await svg.scrollIntoViewIfNeeded();
      const box = (await svg.boundingBox())!;
      // The image fills the svg exactly; each polygon matches its stored normalised points.
      for (const [level, pts] of Object.entries(facade.polygons).slice(0, 3)) {
        const poly = page.locator(`#explorer polygon[data-target="${level}"]`);
        const pb = (await poly.boundingBox())!;
        const xs = pts.map((p) => p[0]);
        const ys = pts.map((p) => p[1]);
        expect(Math.abs(pb.x - (box.x + Math.min(...xs) * box.width))).toBeLessThan(3);
        expect(Math.abs(pb.y - (box.y + Math.min(...ys) * box.height))).toBeLessThan(3);
        expect(Math.abs(pb.width - (Math.max(...xs) - Math.min(...xs)) * box.width)).toBeLessThan(4);
      }
    }

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/en/residences/obr?building=B1#explorer");
    await expect(page.getByRole("tooltip")).toHaveCount(0);
    const floor3 = page.locator('#explorer polygon[data-target="3"]');
    await floor3.hover();
    await expect(page.getByRole("tooltip")).toBeVisible();
    await expect(page.getByRole("tooltip")).toContainText("3");
    await shot(page, "public-facade-hover");
    await page.mouse.move(5, 5);
    await expect(page.getByRole("tooltip")).toHaveCount(0);
    // Keyboard focus shows it, blur removes it.
    await floor3.focus();
    await expect(page.getByRole("tooltip")).toBeVisible();
    await page.locator("body").focus();
    await page.keyboard.press("Tab");
    await floor3.click();
    await expect(page).toHaveURL(/floor=3/);

    const plan = assets.find((a) => a.kind === "FLOOR_PLAN_SVG" && a.building === "B1" && a.floor === 3)!;
    const units = await (await request.get(`${api}/public/projects/obr/floors/3?building=B1`)).json();
    const drawn = await page
      .locator("#plan polygon[data-target]")
      .evaluateAll((els) => els.map((e) => e.getAttribute("data-target")));
    expect(new Set(drawn)).toEqual(new Set(units.map((u: { id: string }) => u.id)));
    expect(Object.keys(plan.polygons).length).toBe(units.length);
    await page.locator("#plan").scrollIntoViewIfNeeded();
    await shot(page, "public-floor-plan");

    const unit = units[0];
    await page.locator(`#plan polygon[data-target="${unit.id}"]`).click();
    await page
      .locator("#plan")
      .getByRole("link", { name: new RegExp(unit.code) })
      .first()
      .click();
    await expect(page).toHaveURL(new RegExp(`/apartments/${unit.id}`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(unit.code);
  });

  test("apartment page: specific plan download, calculator, no private data", async ({ page, request }) => {
    const stock = await (
      await request.get(api + "/public/units?project=OBR&unit_type=APARTMENT&limit=48")
    ).json();
    const unit = stock.items.find(
      (u: { project_code: string; unit_type: string }) =>
        u.project_code === "OBR" && u.unit_type === "APARTMENT",
    );
    expect(unit).toBeTruthy();
    expect(unit.status).toBe("INQUIRY");
    await page.goto(`/en/apartments/${unit.id}`);
    await shot(page, "public-apartment-en", true);
    // PDF (default download) with the unit in its metadata, plus the SVG drawing.
    const href = await page.getByRole("link", { name: "Download plan (PDF)" }).getAttribute("href");
    const file = await request.get(web + href!);
    expect(file.status()).toBe(200);
    expect(file.headers()["content-type"]).toBe("application/pdf");
    expect((await file.body()).toString("latin1")).toContain(unit.code);
    const svgHref = await page.getByRole("link", { name: "SVG", exact: true }).getAttribute("href");
    const svg = await request.get(web + svgHref!);
    expect(svg.headers()["content-type"]).toContain("image/svg+xml");
    expect(await svg.text()).toContain(unit.code);
    // A different unit gets a different plan (never one generic plan).
    const other = stock.items.find(
      (u: { id: string; unit_type: string }) => u.id !== unit.id && u.unit_type === "APARTMENT",
    );
    await page.goto(`/en/apartments/${other.id}`);
    const href2 = await page.getByRole("link", { name: "Download plan (PDF)" }).getAttribute("href");
    expect(href2).not.toBe(href);

    // Calculator: 100 000, 30 %, 12 instalments → 30 000 down, 70 000 rest, 5 833.33 each.
    await page.goto(`/en/apartments/${unit.id}`);
    const calc = page.locator('section[aria-labelledby="calc-title"]');
    const inputs = calc.locator('input[type="number"]');
    await inputs.nth(0).fill("100000");
    await inputs.nth(1).fill("30");
    await inputs.nth(2).fill("12");
    await expect(calc).toContainText("30,000");
    await expect(calc).toContainText("70,000");
    await expect(calc).toContainText("5,833.33");

    // Public JSON never carries negotiated or customer data; staff APIs need a login.
    const pub = await (await request.get(`${api}/public/units/${unit.id}`)).text();
    for (const k of ["negotiated", "customer", "discount", "contract", "note"]) expect(pub).not.toContain(k);
    expect((await request.get(`${api}/units/${unit.id}`)).status()).toBe(401);
    expect((await request.get(`${api}/requests`)).status()).toBe(401);
  });

  test("finder filters, shareable URL and comparison of up to three", async ({ page, request }) => {
    await page.goto("/en/apartments?typology=2%2B1&min_area=80&max_area=120&availability=available");
    await expect(page).toHaveURL(/typology=2%2B1/);
    const result = await (
      await request.get(
        api + "/public/units?typology=2%2B1&min_area=80&max_area=120&availability=available&limit=48",
      )
    ).json();
    expect(result.items.every((u: { typology: string }) => u.typology === "2+1")).toBeTruthy();
    for (const u of result.items.slice(0, 3))
      await expect(page.getByText(u.code, { exact: false }).first()).toBeVisible();

    const ids = result.items.slice(0, 4).map((u: { id: string }) => u.id);
    await page.goto(`/en/compare?ids=${ids.join(",")}`);
    const headers = page.locator("table thead th");
    await expect(headers).toHaveCount(4); // label column + at most three apartments
    await shot(page, "public-compare-en");
  });

  test("visit booking without an account creates a NEW request for the sales team", async ({
    page,
    request,
  }) => {
    const email = `visit-${Date.now()}@example.com`;
    await page.goto("/en/contact?project=OBR&kind=VISIT");
    await page.locator('input[name="name"]').fill("Fictional Visitor");
    await page.locator('input[name="email"]').fill(email);
    await page.locator('input[name="preferred_date"]').fill("2099-06-01");
    await page.locator('select[name="preferred_slot"]').selectOption("morning");
    await page.locator('textarea[name="message"]').fill("Fictional visit request (automated test).");
    await page.locator('input[name="consent"]').check();
    await page.locator('form button[type="submit"]').last().click();
    const manager = await token(request, "manager");
    await expect
      .poll(async () => {
        const rows = await (await request.get(api + "/requests?scope=all", { headers: manager })).json();
        return rows.find(
          (r: { contact_email?: string; email?: string }) => (r.contact_email ?? r.email) === email,
        );
      })
      .toMatchObject({ kind: "VISIT", status: "NEW" });
  });

  test("registration cannot assign staff roles", async ({ request }) => {
    const r = await request.post(api + "/auth/register", {
      data: {
        email: `self-${Date.now()}@example.com`,
        password: "a-long-password-1",
        full_name: "Self Promoted",
        role: "ADMIN",
        consent: true,
        locale: "en",
      },
    });
    expect(r.status()).toBe(201); // the extra "role" field is ignored
    const users = await (
      await request.get(api + "/users", { headers: await token(request, "admin") })
    ).json();
    const created = users.filter((u: { full_name: string }) => u.full_name === "Self Promoted");
    expect(created.length).toBeGreaterThan(0);
    for (const u of created) expect(u.role).toBe("CUSTOMER");
  });

  test("CMS changes appear on the public site", async ({ page, request }) => {
    const manager = await token(request, "manager");
    const before = await (await request.get(api + "/website/draft", { headers: manager })).json();
    const title = `Fictional headline ${Date.now()}`;
    const copy = { sq: { ...(before?.sq ?? {}), title }, en: { ...(before?.en ?? {}), title } };
    try {
      expect(
        (await request.post(api + "/website/draft", { headers: manager, data: copy })).ok(),
      ).toBeTruthy();
      await page.goto("/en");
      await expect(page.getByRole("heading", { level: 1 })).not.toHaveText(title); // draft only
      expect(
        (await request.post(api + "/website/draft?publish=true", { headers: manager, data: copy })).ok(),
      ).toBeTruthy();
      await page.goto("/en");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    } finally {
      if (before) await request.post(api + "/website/draft?publish=true", { headers: manager, data: before });
    }
  });

  test("desktop and mobile navigation, private routes not indexed", async ({ page, request }) => {
    await page.goto("/en");
    await page.getByRole("navigation").getByRole("link", { name: "About us" }).first().click();
    await expect(page).toHaveURL(/\/en\/about/);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/sq");
    await page.getByLabel("Menyja", { exact: true }).click();
    await shot(page, "public-mobile-menu-sq");
    await page.locator("details[open]").getByRole("link", { name: "Gjej apartament" }).click();
    await expect(page).toHaveURL(/\/sq\/apartments/);

    const robots = await (await request.get(web + "/robots.txt")).text();
    for (const p of ["/sq/portal", "/en/overview", "/sq/website", "/en/login"]) expect(robots).toContain(p);
    const sitemap = await (await request.get(web + "/sitemap.xml")).text();
    expect(sitemap).toContain("/sq/residences/");
    for (const p of ["/portal", "/overview", "/login", "/website"]) expect(sitemap).not.toContain(p);
    await page.goto("/en/login");
    const robotsMeta = await page.locator('meta[name="robots"]').getAttribute("content");
    expect(robotsMeta ?? "").toContain("noindex");
  });
});
