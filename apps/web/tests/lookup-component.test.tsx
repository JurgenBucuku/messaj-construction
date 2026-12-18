// @vitest-environment jsdom
import { NextIntlClientProvider } from "next-intl";
import * as React from "react";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import en from "../messages/en.json";
import { Lookup, type LookupOption } from "@/components/ui/lookup";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const floors: LookupOption[] = [
  { value: "f0", label: "0 · Përdhese" },
  { value: "f1", label: "1 · Kati i parë" },
  { value: "f2", label: "2 · Kati i dytë", disabled: true },
  { value: "f3", label: "3 · Kati i tretë" },
];

let root: Root | null = null;
let host: HTMLDivElement | null = null;

function render(ui: React.ReactNode) {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  act(() =>
    root!.render(
      <NextIntlClientProvider locale="en" messages={en}>
        {ui}
      </NextIntlClientProvider>,
    ),
  );
  return {
    input: host.querySelector<HTMLInputElement>('[role="combobox"]')!,
    listbox: () => document.querySelector<HTMLUListElement>('[role="listbox"]'),
    options: () => [...document.querySelectorAll<HTMLLIElement>('[role="option"]')],
    hidden: () => host!.querySelector<HTMLInputElement>('input[type="hidden"]'),
    form: host.querySelector("form"),
  };
}

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  root = null;
  host = null;
});

const key = (el: Element, k: string) =>
  act(() => {
    el.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
  });
const type = (input: HTMLInputElement, text: string) =>
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, text);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
const click = (el: Element) =>
  act(() => {
    el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
  });

describe("Lookup", () => {
  it("renders a closed ARIA combobox showing the default label", () => {
    const { input, listbox, hidden } = render(<Lookup name="floor_id" defaultValue="f1" options={floors} />);
    expect(input.getAttribute("aria-expanded")).toBe("false");
    expect(listbox()).toBeNull();
    expect(input.value).toBe("1 · Kati i parë");
    expect(hidden()?.name).toBe("floor_id");
    expect(hidden()?.value).toBe("f1");
  });

  it("filters as you type, ignoring accents, and picks with the keyboard", () => {
    const onChange = vi.fn();
    const { input, listbox, options, hidden } = render(
      <form>
        <Lookup name="floor_id" options={floors} onChange={onChange} />
      </form>,
    );
    type(input, "kati");
    expect(input.getAttribute("aria-expanded")).toBe("true");
    expect(input.getAttribute("aria-controls")).toBe(listbox()!.id);
    expect(options().map((o) => o.dataset.value)).toEqual(["f1", "f2", "f3"]);
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[0].id);
    key(input, "ArrowDown"); // skips the disabled f2
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[2].id);
    expect(options()[2].getAttribute("aria-selected")).toBe("false");
    key(input, "Enter");
    expect(onChange).toHaveBeenCalledWith("f3");
    expect(hidden()?.value).toBe("f3");
    expect(input.value).toBe("3 · Kati i tretë");
    expect(input.getAttribute("aria-expanded")).toBe("false");
    expect(new FormData(input.form!).get("floor_id")).toBe("f3");

    type(input, "perdhese");
    expect(options().map((o) => o.dataset.value)).toEqual(["f0"]);
  });

  it("supports Home/End, ArrowUp and mouse selection", () => {
    const { input, options, hidden } = render(<Lookup name="f" defaultValue="f1" options={floors} />);
    key(input, "ArrowDown"); // opens on the selected option
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[1].id);
    expect(options()[1].getAttribute("aria-selected")).toBe("true");
    key(input, "End");
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[3].id);
    key(input, "ArrowUp");
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[1].id);
    key(input, "Home");
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[0].id);
    click(options()[2]); // disabled: ignored
    expect(hidden()?.value).toBe("f1");
    click(options()[3]);
    expect(hidden()?.value).toBe("f3");
  });

  it("Escape closes the list and restores the selected label", () => {
    const { input, hidden } = render(<Lookup name="f" defaultValue="f1" options={floors} />);
    type(input, "tre");
    key(input, "Escape");
    expect(input.getAttribute("aria-expanded")).toBe("false");
    expect(input.value).toBe("1 · Kati i parë");
    expect(hidden()?.value).toBe("f1");
  });

  it("keeps the popup out of the field label and names it after the label", () => {
    const { input, listbox } = render(
      <label>
        <span>
          Floor<span aria-hidden>*</span>
        </span>
        <Lookup options={floors} />
      </label>,
    );
    key(input, "ArrowDown");
    expect(input.labels![0].contains(listbox())).toBe(false);
    expect(listbox()!.getAttribute("aria-label")).toBe("Floor");
  });

  it("shows the no-results message", () => {
    const { input, listbox, options } = render(<Lookup options={floors} />);
    type(input, "zzz");
    expect(options()).toHaveLength(0);
    expect(listbox()!.textContent).toBe("No results");
  });

  it("is invalid while required and empty, valid once picked", () => {
    const { input, options } = render(<Lookup name="u" required options={floors} />);
    expect(input.validity.valid).toBe(false);
    expect(input.validationMessage).toBe("Please select an item in the list.");
    key(input, "ArrowDown");
    click(options()[0]);
    expect(input.validity.valid).toBe(true);
  });

  it("offers a clearable empty option", () => {
    const { input, options, hidden } = render(
      <Lookup name="e" defaultValue="f1" emptyOption="—" options={floors} />,
    );
    key(input, "ArrowDown");
    expect(options()[0].dataset.value).toBe("");
    click(options()[0]);
    expect(hidden()?.value).toBe("");
    expect(input.value).toBe("");
  });

  it("restores the default value when its form resets", () => {
    const { input, options, hidden, form } = render(
      <form>
        <Lookup name="f" defaultValue="f1" options={floors} />
      </form>,
    );
    key(input, "ArrowDown");
    click(options()[3]);
    expect(hidden()?.value).toBe("f3");
    act(() => form!.reset());
    expect(hidden()?.value).toBe("f1");
    expect(input.value).toBe("1 · Kati i parë");
  });

  it("works controlled: the parent owns the value", () => {
    function Parent() {
      const [v, setV] = React.useState("f0");
      return (
        <>
          <Lookup value={v} onChange={setV} options={floors} />
          <output>{v}</output>
        </>
      );
    }
    const { input, options } = render(<Parent />);
    expect(input.value).toBe("0 · Përdhese");
    key(input, "ArrowDown");
    click(options()[1]);
    expect(host!.querySelector("output")!.textContent).toBe("f1");
    expect(input.value).toBe("1 · Kati i parë");
  });
});
