import type { Locator } from "@playwright/test";

/** Picks `value` in a Lookup (searchable select): open it and click the matching option. */
export async function pickLookup(combobox: Locator, value: string) {
  await combobox.click();
  const list = await combobox.getAttribute("aria-controls");
  await combobox.page().locator(`[id="${list}"] [role="option"][data-value="${value}"]`).click();
}
