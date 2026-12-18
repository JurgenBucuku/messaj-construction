import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { readFileSync, readdirSync, mkdirSync } from "node:fs";
import path from "node:path";
import { pickLookup } from "./lookup";

/**
 * Browser-level coverage of the V8 commercial/financial workflow, the clearing workflow,
 * onboarding a brand-new project with the fictional package, FR-019 (ERP floor plans) and
 * negative cases. Runs only against the isolated fictional e2e stack.
 *
 * Where a step has a dedicated form in the ERP it is performed in the browser (document
 * upload, sharing, payment, import, bulk upload, polygon drawing, confirmations); the
 * remaining steps are driven through the same API the ERP uses and then verified on screen.
 */
const web = process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102";
const api = (process.env.E2E_API_URL ?? "http://127.0.0.1:18102") + "/api/v1";
const evidence = path.resolve(process.env.E2E_SCREENSHOT_DIR ?? "../../docs/screenshots");
const kit = path.resolve("../../docs/onboarding-sample");
mkdirSync(evidence, { recursive: true });
const shot = (page: Page, name: string) =>
  page.screenshot({ path: path.join(evidence, `${name}.png`), fullPage: true });
const iso = (days: number) => new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<< /Type /Catalog >>endobj\ntrailer<< /Root 1 0 R >>\n%%EOF\n");

const tokens = new Map<string, string>(); // one login per role (login is rate limited per account)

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

async function portalCustomerId(request: APIRequestContext, page: Page, mgr: Record<string, string>) {
  const cust = await signIn(request, page, "customer");
  const ov = await json<{ email: string; reference_code: string }>(
    await request.get(api + "/portal/overview", { headers: cust }),
  );
  const rows = await json<{ id: string; reference_code?: string }[]>(
    await request.get(api + "/customers?q=" + encodeURIComponent(ov.email), { headers: mgr }),
  );
  const found = rows.find((r) => r.reference_code === ov.reference_code) ?? rows[0];
  expect(found).toBeTruthy();
  return found.id;
}

test.describe.configure({ mode: "serial" });

test("V8: reservation → negotiated price → schedule → promise → scan → share → collection → statement → final → reports → Alpha", async ({
  page,
  request,
}) => {
  page.on("dialog", (d) => d.accept());
  const mgr = await signIn(request, page, "manager");
  const agent = await signIn(request, page, "agent");
  const fin = await signIn(request, page, "finance");
  const customer = { id: await portalCustomerId(request, page, mgr) };
  type U = {
    id: string;
    code: string;
    gross_area: string;
    contract_area: string | null;
    list_price: string;
    unit_type: string;
  };
  const units = await json<U[]>(await request.get(api + "/units?status=AVAILABLE", { headers: mgr }));
  const unit = units.find((u) => u.unit_type === "APARTMENT" && u.list_price)!;
  const area = Number(unit.contract_area ?? unit.gross_area);
  const ppm2 = Math.round((Number(unit.list_price) / area) * 100) / 100; // no discount → no extra approval
  const total = Math.round(area * ppm2 * 100) / 100;
  const bank = Math.round(total * 0.6 * 100) / 100;
  const cash = Math.round((total - bank) * 100) / 100;

  // 1–3. Reservation with negotiated €/m² and a mixed bank/cash schedule (agent).
  const res = await json<{ id: string; agreement_total: string }>(
    await request.post(api + "/reservations", {
      headers: agent,
      data: {
        unit_id: unit.id,
        customer_id: customer.id,
        days: 14,
        negotiated_price_per_m2: ppm2.toFixed(2),
        expected_total: total.toFixed(2),
        settlement_method: "MIXED",
        planned_split: { bank: bank.toFixed(2), cash: cash.toFixed(2), clearing: "0" },
        schedule: [
          {
            due_date: iso(30),
            amount: bank.toFixed(2),
            method: "BANK",
            description: "Fictional bank installment",
          },
          {
            due_date: iso(60),
            amount: cash.toFixed(2),
            method: "CASH",
            description: "Fictional cash installment",
          },
        ],
        note: "Fictional negotiation (e2e)",
      },
    }),
  );
  expect(Number(res.agreement_total)).toBeCloseTo(total, 2); // backend recomputes area × €/m²
  await signIn(request, page, "agent");
  await page.goto("/en/reservations");
  await expect(page.getByText(unit.code).first()).toBeVisible();
  await shot(page, "v8-01-reservation");

  // 4. Reservation → sale with the same terms, then the promise of sale.
  const { sale_id } = await json<{ sale_id: string }>(
    await request.post(`${api}/reservations/${res.id}/convert`, { headers: mgr }),
  );
  const sale = await json<{
    final_price: string;
    negotiated_price_per_m2: string;
    installments: { id: string; amount: string }[];
  }>(await request.get(`${api}/sales/${sale_id}`, { headers: mgr }));
  expect(Number(sale.final_price)).toBeCloseTo(total, 2);
  expect(Number(sale.negotiated_price_per_m2)).toBeCloseTo(ppm2, 2);
  const promise = await json<{ id: string }>(
    await request.post(`${api}/sales/${sale_id}/contracts`, { headers: mgr, data: { locale: "sq" } }),
  );

  // 5–6. Scanned contract uploaded and shared with the customer — in the browser.
  await signIn(request, page, "manager");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto(`/sq/sales/${sale_id}`);
  await page.getByRole("button", { name: "Ngarko dokument" }).first().click();
  const upload = page.locator("dialog[open] form").filter({ has: page.locator('input[name="file"]') });
  await upload
    .locator('input[name="file"]')
    .setInputFiles({ name: "kontrate-premtimi-skanuar.pdf", mimeType: "application/pdf", buffer: PDF });
  await upload.locator('select[name="doc_type"]').selectOption("PROMISE_CONTRACT");
  await upload.getByRole("button", { name: "Ngarko dokument" }).click();
  await expect(page.getByText("kontrate-premtimi-skanuar.pdf").first()).toBeVisible({ timeout: 15000 });
  await page
    .getByRole("button", { name: /Ndaje me klientin|Share with customer/ })
    .first()
    .click();
  await expect
    .poll(
      async () =>
        (
          await json<{ customer_visible: boolean }[]>(
            await request.get(`${api}/documents?sale_id=${sale_id}`, { headers: mgr }),
          )
        )[0]?.customer_visible,
    )
    .toBe(true);
  await shot(page, "v8-02-scan-shared-sq-dark");

  // 6b. Rep./Kol. and signature of the promise (collections start after signing).
  const rep = `R-${Date.now() % 100000}`;
  await json(
    await request.patch(`${api}/contracts/${promise.id}/register`, {
      headers: mgr,
      data: { rep_number: rep, kol_number: "K-77", notary_name: "Noter Fiktiv", notarized_on: iso(0) },
    }),
  );
  await json(await request.post(`${api}/contracts/${promise.id}/sign`, { headers: mgr, data: {} }));
  // 7. Partial collection recorded in the browser (finance).
  await signIn(request, page, "finance");
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto(`/en/sales/${sale_id}`);
  await page.getByRole("button", { name: "Record payment" }).first().click();
  const part = Math.round(bank * 0.5 * 100) / 100;
  const dialog = page.locator("dialog[open]");
  await dialog.locator('input[name="amount"]').fill(part.toFixed(2));
  await dialog.locator('select[name="method"]').selectOption("BANK");
  await dialog.locator('input[name="bank_reference"]').fill("BKT-E2E-0001");
  await dialog.getByRole("button", { name: "Record payment" }).click();
  await expect
    .poll(async () => {
      const st = await json<{ totals?: Record<string, string> }>(
        await request.get(`${api}/customers/${customer.id}/statement`, { headers: fin }),
      );
      return JSON.stringify(st);
    })
    .toContain(part.toFixed(2));

  // 8. Customer statement (ERP) and Customer Portal see the collection and the shared scan.
  await page.goto(`/en/customers/${customer.id}?tab=payments`);
  await expect(page.getByText(unit.code).first()).toBeVisible();
  await shot(page, "v8-03-customer-statement");
  await signIn(request, page, "customer");
  await page.goto("/en/portal?tab=documents");
  await expect(page.getByText("kontrate-premtimi-skanuar.pdf").first()).toBeVisible();

  // 9. Final contract from the signed promise, without a duplicate sale.
  const final = await json<{ contract_type: string }>(
    await request.post(`${api}/contracts/${promise.id}/final`, { headers: mgr, data: { locale: "sq" } }),
  );
  expect(final.contract_type).toBe("FINAL");
  const salesForUnit = (
    await json<{ unit_id: string; status: string }[]>(await request.get(`${api}/sales`, { headers: mgr }))
  ).filter((s) => s.unit_id === unit.id && s.status !== "CANCELLED");
  expect(salesForUnit).toHaveLength(1);
  await signIn(request, page, "manager");
  await page.goto(`/en/contracts?q=${rep}`);
  await expect(page.getByText(rep).first()).toBeVisible();
  await shot(page, "v8-04-contracts-rep-kol");

  // 10. Reports: on-screen totals come from the same backend report as the export.
  const report = await json<{ count: number }>(
    await request.get(`${api}/reports/center/actual_collections`, { headers: fin }),
  );
  expect(report.count).toBeGreaterThan(0);
  await signIn(request, page, "finance");
  await page.goto("/en/reports?report=actual_collections");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const xlsx = await request.get(`${api}/reports/center/actual_collections/export.xlsx`, { headers: fin });
  expect(xlsx.status()).toBe(200);
  await shot(page, "v8-05-reports");

  // 11. Alpha mock reconciliation (READ only; WRITE stays disabled).
  await json(await request.post(`${api}/integrations/alpha/reconcile`, { headers: fin }));
  const status = await json<{ write_enabled: boolean }>(
    await request.get(`${api}/integrations/alpha/status`, { headers: fin }),
  );
  expect(status.write_enabled).toBe(false);
  await page.goto("/en/alpha?tab=reconciliation");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await shot(page, "v8-06-alpha-reconciliation");
});

test("Clearing: allocation protection, compensation separate from collections, settlement", async ({
  page,
  request,
}) => {
  const mgr = await signIn(request, page, "manager");
  const admin = await signIn(request, page, "admin");
  const fin = await signIn(request, page, "finance");
  type U = { id: string; code: string; project_id: string; building_id: string; unit_type: string };
  const unit = (await json<U[]>(await request.get(api + "/units?status=AVAILABLE", { headers: mgr }))).find(
    (u) => u.unit_type === "APARTMENT",
  )!;
  const before = await json<{ count: number; totals?: Record<string, unknown> }>(
    await request.get(`${api}/reports/center/actual_collections`, { headers: admin }),
  );
  const ag = await json<{ id: string }>(
    await request.post(`${api}/clearing-agreements`, {
      headers: mgr,
      data: {
        partner_name: "Ndërtuesi Fiktiv sh.p.k.",
        project_id: unit.project_id,
        building_id: unit.building_id,
        agreement_date: iso(0),
        difference_settlement_method: "BANK",
        units: [{ unit_id: unit.id, agreed_value: "120000.00" }],
        items: [
          {
            category: "CONSTRUCTION_WORKS",
            description: "Fictional facade works",
            agreed_value: "100000.00",
          },
        ],
      },
    }),
  );
  // The same unit cannot be reserved while allocated to clearing.
  const customers = await json<{ id: string }[]>(
    await request.get(api + "/customers?limit=1", { headers: mgr }),
  );
  await json(await request.post(`${api}/clearing-agreements/${ag.id}/submit`, { headers: mgr }));
  await json(
    await request.post(`${api}/clearing-agreements/${ag.id}/decision`, {
      headers: admin,
      data: { approve: true },
    }),
  );
  const blocked = await request.post(api + "/reservations", {
    headers: mgr,
    data: { unit_id: unit.id, customer_id: customers[0].id, days: 7 },
  });
  expect(blocked.status()).toBe(409);
  await json(
    await request.post(`${api}/clearing-agreements/${ag.id}/settlements`, {
      headers: fin,
      data: {
        kind: "COMPENSATION",
        amount: "100000.00",
        settled_on: iso(0),
        idempotency_key: `comp-${ag.id.slice(0, 18)}`,
      },
    }),
  );
  const done = await json<{ status: string }>(
    await request.post(`${api}/clearing-agreements/${ag.id}/settlements`, {
      headers: fin,
      data: {
        kind: "DIFFERENCE_PAYMENT",
        amount: "20000.00",
        method: "BANK",
        settled_on: iso(0),
        idempotency_key: `diff-${ag.id.slice(0, 18)}`,
      },
    }),
  );
  expect(done.status).toBe("FULLY_SETTLED");
  const after = await json<{ count: number }>(
    await request.get(`${api}/reports/center/actual_collections`, { headers: admin }),
  );
  expect(after.count).toBe(before.count); // compensation is never an actual cash/bank collection
  await signIn(request, page, "manager");
  await page.goto(`/en/clearing/${ag.id}`);
  await expect(page.getByText("Ndërtuesi Fiktiv sh.p.k.").first()).toBeVisible();
  await shot(page, "v8-07-clearing");
});

test("Onboarding a new project with the fictional package, then public site, ERP and PDF", async ({
  page,
  request,
}) => {
  page.on("dialog", (d) => d.accept());
  const independentReviewer = await signIn(request, page, "admin");
  const mgr = await signIn(request, page, "manager");
  // Template download.
  const tpl = await request.get(`${web}/api/onboarding/imports/template.xlsx`, {
    headers: { cookie: `messaj_token=${mgr.Authorization.slice(7)}` },
  });
  expect(tpl.status()).toBe(200);
  expect(tpl.headers()["content-type"]).toContain("spreadsheetml");

  // Import the workbook in the browser: upload → dry-run preview → confirm.
  await page.goto("/en/projects/import?tab=inventory");
  await page.waitForLoadState("networkidle");
  await page
    .locator('input[type="file"][accept=".xlsx,.csv"]')
    .setInputFiles(path.join(kit, "inventory-lak.xlsx"));
  await expect(page.locator('[data-testid="import-preview"]')).toBeVisible({ timeout: 20000 });
  await expect(page.locator('[data-summary="units"]')).toContainText("+12");
  await shot(page, "onb-01-dry-run");
  await page.getByRole("button", { name: "Confirm import" }).click();
  await expect(page.getByText("Applied").first()).toBeVisible({ timeout: 15000 });
  const projects = await json<{ id: string; code: string; is_published: boolean }[]>(
    await request.get(api + "/projects", { headers: mgr }),
  );
  const lak = projects.find((p) => p.code === "LAK")!;
  expect(lak.is_published).toBe(false); // draft until published from the CMS

  // Re-import is idempotent (negative test: duplicate import).
  await page.goto(`/en/projects/import?project=${lak.id}&tab=inventory`);
  await page.waitForLoadState("networkidle");
  await page
    .locator('input[type="file"][accept=".xlsx,.csv"]')
    .setInputFiles(path.join(kit, "inventory-lak.xlsx"));
  await expect(page.locator('[data-summary="units"]')).toContainText("+0", { timeout: 20000 });
  await expect(page.getByText(/already applied before/)).toBeVisible();

  // Bulk architectural upload with mapping review (facade, floor 1 plan, its 4 unit plans).
  await page.goto(`/en/projects/import?project=${lak.id}&tab=assets`);
  await page.waitForLoadState("networkidle"); // hydrated: the drop zone handles the change event
  const files = [
    "Building_A_Facade_South.svg",
    "Building_A_Entrance_01_Floor_01.svg",
    "A-101.svg",
    "A-102.svg",
    "A-103.svg",
    "A-104.svg",
  ].map((f) => path.join(kit, "architecture", f));
  await page
    .locator('[data-testid="bulk-assets"] input[type="file"][multiple]')
    .setInputFiles([...files, path.join(kit, "technical-specification-demo.pdf")]);
  for (const f of files)
    await expect(page.locator(`tr[data-file="${path.basename(f)}"]`)).toContainText("Matched");
  // The unconventional file needs explicit review: it is not counted until reviewed.
  await expect(page.locator('tr[data-file="technical-specification-demo.pdf"]')).toContainText(
    "Needs review",
  );
  await shot(page, "onb-02-bulk-mapping");
  await page.getByRole("button", { name: /Upload 6 reviewed files as drafts/ }).click();
  for (const f of files)
    await expect(page.locator(`tr[data-file="${path.basename(f)}"]`)).toContainText("Uploaded (draft)", {
      timeout: 30000,
    });
  const assets = await json<
    {
      id: string;
      kind: string;
      published: boolean;
      floor_id: string | null;
      unit_id: string | null;
      revision: number;
    }[]
  >(await request.get(`${api}/architecture/${lak.id}`, { headers: mgr }));
  expect(assets.every((a) => !a.published)).toBeTruthy(); // never published by file name
  expect(await request.get(`${web}/en/residences/lak`).then((r) => r.status())).toBe(404);

  // Draw a floor polygon on the facade and an apartment polygon on the plan, publish both.
  const buildings = await json<{ id: string; floors: { id: string; level: number }[] }[]>(
    await request.get(`${api}/projects/${lak.id}/buildings`, { headers: mgr }),
  );
  const floor1 = buildings[0].floors.find((f) => f.level === 1)!;
  const lakUnits = await json<{ id: string; code: string; floor_id: string }[]>(
    await request.get(`${api}/units?project_id=${lak.id}`, { headers: mgr }),
  );
  const a101 = lakUnits.find((u) => u.code === "A-101")!;
  // The Architect draws and submits; the Sales Manager approves (no polygon editing rights).
  const archH = await signIn(request, page, "architect");
  await page.goto(`/en/projects/${lak.id}#architecture`);
  const editor = page.locator("#architecture section");
  for (const [kind, target] of [
    ["RENDER", floor1.id],
    ["FLOOR_PLAN_SVG", a101.id],
  ] as const) {
    const asset = assets.find((a) => a.kind === kind)!;
    await pickLookup(editor.getByLabel("Asset version"), asset.id);
    await pickLookup(
      editor.getByRole("combobox", { name: kind === "RENDER" ? "Floor" : "Unit", exact: true }).last(),
      target,
    );
    const drawing = editor.locator("svg").filter({ has: page.locator("image") });
    await drawing.scrollIntoViewIfNeeded();
    const b = (await drawing.boundingBox())!;
    const pts =
      kind === "RENDER"
        ? [
            [0.15, 0.62],
            [0.7, 0.62],
            [0.7, 0.74],
            [0.15, 0.74],
          ]
        : [
            [0.06, 0.12],
            [0.24, 0.12],
            [0.24, 0.46],
            [0.06, 0.46],
          ];
    for (const [x, y] of pts) await drawing.click({ position: { x: b.width * x, y: b.height * y } });
    await editor.getByRole("button", { name: "Close polygon" }).click();
    await editor.getByRole("button", { name: "Save draft" }).click();
    await expect
      .poll(
        async () =>
          Object.keys(
            (
              await json<{ id: string; polygons: Record<string, unknown> }[]>(
                await request.get(`${api}/architecture/${lak.id}`, { headers: archH }),
              )
            ).find((a) => a.id === asset.id)?.polygons ?? {},
          ).length,
      )
      .toBe(1);
    await json(await request.post(`${api}/architecture/${asset.id}/submit`, { headers: archH, data: {} }));
    const { missing } = await json<{ missing: string[] }>(
      await request.get(`${api}/architecture/${asset.id}/coverage`, { headers: mgr }),
    );
    const exclusions = Object.fromEntries(missing.map((key) => [key, "Outside this fictional drawing"]));
    await json(
      await request.post(`${api}/architecture/${asset.id}/approve`, {
        headers: independentReviewer,
        data: { exclusions },
      }),
    );
    await expect
      .poll(
        async () =>
          (
            await json<{ id: string; published: boolean }[]>(
              await request.get(`${api}/architecture/${lak.id}`, { headers: mgr }),
            )
          ).find((a) => a.id === asset.id)?.published,
      )
      .toBe(true);
  }
  await shot(page, "onb-03-editor-published");

  // Publish the project from the CMS → public website.
  await json(
    await request.patch(`${api}/projects/${lak.id}/public`, {
      headers: mgr,
      data: {
        is_published: true,
        slug: "lak",
        description_sq: "Projekt fiktiv i importuar",
        description_en: "Fictional imported project",
      },
    }),
  );
  await page.context().clearCookies();
  await page.goto("/en/residences/lak?building=A#explorer");
  const floorPoly = page.locator(`#explorer polygon[data-target="1"]`);
  await floorPoly.hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await floorPoly.click();
  await expect(page.locator(`#plan polygon[data-target="${a101.id}"]`)).toBeVisible();
  await shot(page, "onb-04-public-plan");

  // ERP inventory uses the same assets; PDF download of the floor plan.
  await signIn(request, page, "agent");
  await page.goto(`/en/inventory?project=${lak.id}&view=plan&floor=1`);
  await expect(page.locator('[data-testid="erp-plan"] polygon[data-target]').first()).toBeVisible();
  await page.locator(`[data-testid="erp-plan"] polygon[data-target="${a101.id}"]`).click();
  await expect(page.locator(`[data-unit-detail="${a101.id}"]`)).toBeVisible();
  await shot(page, "onb-05-erp-plan");
  const href = await page.getByRole("link", { name: "Floor plan PDF" }).getAttribute("href");
  const pdfRes = await page.request.get(web + href!);
  expect(pdfRes.status()).toBe(200);
  expect(pdfRes.headers()["content-type"]).toBe("application/pdf");
  expect((await pdfRes.body()).subarray(0, 5).toString()).toBe("%PDF-");
  // Readiness reflects the new project.
  await signIn(request, page, "manager");
  await page.goto(`/en/projects/import?project=${lak.id}&tab=readiness`);
  await expect(page.getByText("Project readiness")).toBeVisible();
  await shot(page, "onb-06-readiness");
});

test("Negative: formats, mappings, malicious SVG, permissions, polygons, replacements, private documents", async ({
  page,
  request,
}) => {
  const mgr = await signIn(request, page, "manager");
  const arch = await signIn(request, page, "architect");
  const agent = await signIn(request, page, "agent");
  const viewer = await signIn(request, page, "viewer");
  const lak = (
    await json<{ id: string; code: string }[]>(await request.get(api + "/projects", { headers: mgr }))
  ).find((p) => p.code === "LAK")!;
  const building = (
    await json<{ id: string; floors: { id: string; level: number }[] }[]>(
      await request.get(`${api}/projects/${lak.id}/buildings`, { headers: mgr }),
    )
  )[0];
  const up = (
    headers: Record<string, string>,
    kind: string,
    name: string,
    buffer: Buffer,
    extra: Record<string, string> = {},
  ) =>
    request.post(`${api}/architecture`, {
      headers,
      multipart: {
        building_id: building.id,
        kind,
        ...extra,
        file: { name, mimeType: "application/octet-stream", buffer },
      },
    });

  // Invalid format / disguised executable / malicious SVG.
  expect((await up(arch, "RENDER", "facade.exe", Buffer.from("MZ\x90\x00"))).status()).toBe(415);
  expect((await up(arch, "CAD", "plan.dwg", Buffer.from("MZ\x90\x00not-cad"))).status()).toBe(415);
  const evil = Buffer.from(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script><rect width="5" height="5"/></svg>',
  );
  expect((await up(arch, "RENDER", "evil.svg", evil)).status()).toBe(415);
  const extRef = Buffer.from(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect fill="url(https://evil.example/x)" width="5" height="5"/></svg>',
  );
  expect((await up(arch, "RENDER", "ext.svg", extRef)).status()).toBe(415);
  // Incorrect mapping: a floor plan for a floor of another building / unit plan without unit.
  expect(
    (
      await up(arch, "UNIT_PLAN", "A-101.svg", readFileSync(path.join(kit, "architecture", "A-101.svg")))
    ).status(),
  ).toBe(422);
  // Unauthorized upload.
  expect(
    (
      await up(
        agent,
        "RENDER",
        "f.svg",
        readFileSync(path.join(kit, "architecture", "Building_A_Facade_South.svg")),
      )
    ).status(),
  ).toBe(403);
  // Unauthorized import (architect) and invalid workbook.
  const inv = (headers: Record<string, string>, name: string, buffer: Buffer) =>
    request.post(`${api}/imports/inventory`, {
      headers,
      multipart: { file: { name, mimeType: "application/octet-stream", buffer } },
    });
  expect((await inv(arch, "x.xlsx", readFileSync(path.join(kit, "inventory-lak.xlsx")))).status()).toBe(403);
  expect((await inv(mgr, "x.xlsx", Buffer.from("not a workbook"))).status()).toBe(415);

  // Replacement of a source asset: new version starts without polygons; the published
  // version stays live until the replacement is mapped and approved.
  const facadeSvg = readFileSync(path.join(kit, "architecture", "Building_A_Facade_South.svg"));
  const v2 = await json<{ id: string }>(
    await up(arch, "RENDER", "Building_A_Facade_South_v2.svg", facadeSvg),
  );
  const list = await json<
    { id: string; kind: string; published: boolean; polygons: Record<string, unknown>; revision: number }[]
  >(await request.get(`${api}/architecture/${lak.id}`, { headers: mgr }));
  expect(Object.keys(list.find((a) => a.id === v2.id)!.polygons)).toHaveLength(0);
  expect(list.some((a) => a.kind === "RENDER" && a.published)).toBeTruthy();
  // Invalid polygon geometry is rejected; publishing without polygons is rejected.
  const floor = building.floors.find((f) => f.level === 2)!;
  const bad = await request.put(`${api}/architecture/${v2.id}`, {
    headers: arch,
    data: {
      revision: 1,
      polygons: {
        [floor.id]: [
          [0.1, 0.1],
          [0.2, 0.2],
        ],
      },
    },
  });
  expect(bad.status()).toBe(422);
  // Publishing never bypasses review, and a facade without polygons cannot be submitted.
  const direct = await request.put(`${api}/architecture/${v2.id}`, {
    headers: arch,
    data: { revision: 1, polygons: {}, publish: true },
  });
  expect(direct.status()).toBe(403);
  const noPoly = await request.post(`${api}/architecture/${v2.id}/submit`, { headers: arch, data: {} });
  expect(noPoly.status()).toBe(422);
  // Drafts are not downloadable by non-editors; internal PDFs need a session.
  expect((await request.get(`${api}/architecture/${v2.id}/file`, { headers: viewer })).status()).toBe(404);
  expect((await request.get(`${api}/architecture/${v2.id}/pdf`)).status()).toBe(401);
  expect((await request.get(`${api}/public/architecture/${v2.id}/file`)).status()).toBe(404);

  // Private documents are never published accidentally: an unshared scan is invisible in
  // the portal and has no public URL.
  const docs = readdirSync(kit).filter((f) => f.endsWith(".pdf"));
  expect(docs.length).toBeGreaterThan(0);
  const customer = { id: await portalCustomerId(request, page, mgr) };
  const priv = await json<{ id: string; customer_visible: boolean }>(
    await request.post(`${api}/documents`, {
      headers: mgr,
      multipart: {
        customer_id: customer.id,
        doc_type: "OTHER",
        file: { name: "private-internal.pdf", mimeType: "application/pdf", buffer: PDF },
      },
    }),
  );
  expect(priv.customer_visible).toBe(false);
  const cust = await signIn(request, page, "customer");
  const portal = await json<{ documents: { title: string }[] }>(
    await request.get(`${api}/portal/overview`, { headers: cust }),
  );
  expect(portal.documents.map((d) => d.title)).not.toContain("private-internal.pdf");
  expect((await request.get(`${api}/portal/documents/${priv.id}/download`, { headers: cust })).status()).toBe(
    404,
  );
});
