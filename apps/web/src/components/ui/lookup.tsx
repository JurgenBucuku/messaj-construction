"use client";

import { Check, ChevronDown } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";
import { createPortal } from "react-dom";
import { filterLookupOptions, type LookupOption } from "@/lib/lookup";
import { cn } from "@/lib/utils";
import { control } from "./form";

export type { LookupOption } from "@/lib/lookup";

/** Set by FilterForm: a Lookup inside submits its form on change, like a native select. */
export const LookupAutoSubmit = React.createContext(false);

type LookupProps = {
  options: LookupOption[];
  /** Submitted under this name through a hidden input (server-action and GET forms). */
  name?: string;
  /** Controlled value; use with onChange. */
  value?: string;
  /** Uncontrolled initial value; restored when the form resets. */
  defaultValue?: string;
  onChange?: (value: string) => void;
  required?: boolean;
  disabled?: boolean;
  placeholder?: string;
  /** Label of an extra "" choice (e.g. "—"), shown first; makes the field clearable. */
  emptyOption?: string;
  id?: string;
  /** Classes of the wrapper (width); inputClassName styles the text input (height). */
  className?: string;
  inputClassName?: string;
  "aria-label"?: string;
};

/**
 * Searchable select (WAI-ARIA combobox with a listbox popup). Typing filters the options
 * (case- and accent-insensitive); arrows, Home/End and Enter pick; Escape restores. Use it
 * inside <Field> like <Select>, for long lists of dynamic data (floors, units, customers).
 */
export function Lookup({
  options,
  name,
  value,
  defaultValue,
  onChange,
  required,
  disabled,
  placeholder,
  emptyOption,
  id,
  className,
  inputClassName,
  "aria-label": ariaLabel,
}: LookupProps) {
  const t = useTranslations("lookup");
  const autoSubmit = React.useContext(LookupAutoSubmit);
  const baseId = React.useId();
  const inputId = id ?? `${baseId}-input`;
  const listId = `${baseId}-list`;
  const optionId = (i: number) => `${baseId}-opt-${i}`;

  const controlled = value !== undefined;
  const [inner, setInner] = React.useState(defaultValue ?? "");
  // Like a native select, a changed defaultValue (e.g. after navigation) is applied.
  const [seenDefault, setSeenDefault] = React.useState(defaultValue);
  if (!controlled && defaultValue !== seenDefault) {
    setSeenDefault(defaultValue);
    setInner(defaultValue ?? "");
  }
  const current = controlled ? value : inner;

  const [open, setOpen] = React.useState(false);
  /** Text typed by the user; null shows the selected label and lists every option. */
  const [query, setQuery] = React.useState<string | null>(null);
  // Like a native <select>: no focus ring and no highlighted text after a mouse click; the
  // ring stays for keyboard focus (Tab), where it is needed to see where you are.
  const [byPointer, setByPointer] = React.useState(false);
  const [active, setActive] = React.useState(-1);

  const inputRef = React.useRef<HTMLInputElement>(null);
  const hiddenRef = React.useRef<HTMLInputElement>(null);
  const listRef = React.useRef<HTMLUListElement>(null);
  const submitPending = React.useRef(false);
  const defaultRef = React.useRef(defaultValue);
  React.useEffect(() => {
    defaultRef.current = defaultValue;
  });

  const all = React.useMemo(
    () => (emptyOption !== undefined ? [{ value: "", label: emptyOption }, ...options] : options),
    [emptyOption, options],
  );
  const searching = !!query?.trim();
  const visible = React.useMemo(
    () => (searching ? filterLookupOptions(options, query ?? "") : all),
    [searching, options, query, all],
  );
  const selected = all.find((o) => o.value === current);
  const text = query ?? (selected && selected.value !== "" ? selected.label : "");

  const firstEnabled = (list: LookupOption[], from = 0, step = 1) => {
    for (let i = from; i >= 0 && i < list.length; i += step) if (!list[i].disabled) return i;
    return -1;
  };

  /**
   * The popup is portalled out of the surrounding <label> (else its text would become part
   * of the field's accessible name) into the nearest <dialog>, so it stays in a modal's
   * top layer, or into <body>.
   */
  const [popup, setPopup] = React.useState<{ host: HTMLElement; label?: string } | null>(null);
  const show = () => {
    const input = inputRef.current;
    if (input && !popup)
      setPopup({
        host: input.closest("dialog") ?? document.body,
        label: input.labels?.[0]?.firstElementChild?.textContent?.replace(/\s*\*$/, "") || undefined,
      });
    setOpen(true);
  };
  const openList = () => {
    if (open) return;
    const i = all.findIndex((o) => o.value === current && !o.disabled);
    setActive(i >= 0 ? i : firstEnabled(all));
    show();
  };
  const close = () => {
    setOpen(false);
    setQuery(null);
    setActive(-1);
  };
  const commit = (next: string) => {
    if (!controlled) setInner(next);
    if (next !== current) {
      onChange?.(next);
      if (autoSubmit && name) submitPending.current = true;
    }
    close();
  };
  const move = (from: number, step: number) => {
    const i = firstEnabled(visible, from, step);
    if (i >= 0) setActive(i);
  };

  // GET filter forms submit once the hidden input carries the new value.
  React.useEffect(() => {
    if (!submitPending.current) return;
    submitPending.current = false;
    hiddenRef.current?.form?.requestSubmit();
  });

  // The popup is position:fixed under (or above) the input, so table cells, scrolling
  // modals and cards never clip it. Placed by direct style writes: no re-render on scroll.
  React.useLayoutEffect(() => {
    const list = listRef.current;
    const input = inputRef.current;
    if (!open || !list || !input) return;
    const place = () => {
      const r = input.getBoundingClientRect();
      const below = window.innerHeight - r.bottom - 8;
      const above = r.top - 8;
      const up = below < 200 && above > below;
      list.style.minWidth = `${r.width}px`;
      list.style.maxHeight = `${Math.max(120, Math.min(256, (up ? above : below) - 4))}px`;
      list.style.top = up ? "" : `${r.bottom + 4}px`;
      list.style.bottom = up ? `${window.innerHeight - r.top + 4}px` : "";
      list.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - list.offsetWidth - 8))}px`;
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open]);

  // The highlighted option stays visible while moving through a long list.
  React.useEffect(() => {
    if (!open || active < 0) return;
    document.getElementById(optionId(active))?.scrollIntoView?.({ block: "nearest" });
  });

  // Required: the browser's validation bubble appears on the visible input.
  const requiredMessage = t("required");
  React.useEffect(() => {
    inputRef.current?.setCustomValidity(required && !current ? requiredMessage : "");
  }, [required, current, requiredMessage]);

  // A form reset (ActionForm after success, React form actions) restores the default.
  React.useEffect(() => {
    const form = inputRef.current?.form;
    if (!form || controlled) return;
    const onReset = () => {
      setInner(defaultRef.current ?? "");
      setQuery(null);
      setOpen(false);
      setActive(-1);
    };
    form.addEventListener("reset", onReset);
    return () => form.removeEventListener("reset", onReset);
  }, [controlled]);

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    switch (e.key) {
      case "ArrowDown":
        e.preventDefault();
        if (!open) openList();
        else move(active + 1, 1);
        break;
      case "ArrowUp":
        e.preventDefault();
        if (!open) openList();
        else move(active < 0 ? visible.length - 1 : active - 1, -1);
        break;
      case "Home":
      case "End":
        if (!open) return;
        e.preventDefault();
        if (e.key === "Home") move(0, 1);
        else move(visible.length - 1, -1);
        break;
      case "Enter":
        if (!open) return;
        e.preventDefault();
        if (active >= 0 && visible[active] && !visible[active].disabled) commit(visible[active].value);
        break;
      case "Escape":
        if (!open) return;
        // Keep a surrounding <dialog> open: Escape only closes the list.
        e.preventDefault();
        e.stopPropagation();
        close();
        break;
      case "Tab":
        if (open) close();
        break;
    }
  };

  return (
    <div className={cn("relative w-full min-w-0", className)}>
      <input
        ref={inputRef}
        id={inputId}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-activedescendant={open && active >= 0 ? optionId(active) : undefined}
        aria-required={required || undefined}
        aria-label={ariaLabel}
        autoComplete="off"
        spellCheck={false}
        required={required}
        disabled={disabled}
        placeholder={placeholder ?? emptyOption ?? t("placeholder")}
        value={text}
        data-pointer={byPointer || undefined}
        className={cn(
          control,
          "h-10 truncate pr-8",
          "data-pointer:focus-visible:border-input data-pointer:focus-visible:outline-none! data-pointer:focus-visible:ring-0 data-pointer:selection:bg-transparent",
          inputClassName,
        )}
        onPointerDown={() => setByPointer(true)}
        onClick={openList}
        // Typing replaces the shown label instead of appending to it.
        onFocus={(e) => e.currentTarget.select()}
        onKeyDown={onKeyDown}
        onChange={(e) => {
          const q = e.target.value;
          setQuery(q);
          show();
          const list = q.trim() ? filterLookupOptions(options, q) : all;
          setActive(firstEnabled(list));
        }}
        onBlur={() => {
          setByPointer(false);
          // Clearing the text of a clearable field clears its value.
          if (query !== null && !query.trim() && emptyOption !== undefined) commit("");
          else close();
        }}
      />
      <ChevronDown
        aria-hidden
        className={cn(
          "pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 text-muted-foreground transition-transform",
          open && "rotate-180",
        )}
      />
      {name && <input ref={hiddenRef} type="hidden" name={name} value={current} />}
      {open &&
        popup &&
        createPortal(
          <ul
            ref={listRef}
            id={listId}
            role="listbox"
            aria-label={ariaLabel ?? popup.label}
            // Keep focus in the input so blur does not close the list before a click lands.
            onMouseDown={(e) => e.preventDefault()}
            className="fixed z-50 max-h-64 max-w-[min(28rem,calc(100vw-16px))] overflow-y-auto rounded-md border border-border bg-card p-1 text-sm font-normal text-foreground shadow-lg"
          >
            {!visible.length && (
              <li role="presentation" className="px-2.5 py-2 text-muted-foreground">
                {t("noResults")}
              </li>
            )}
            {visible.map((o, i) => {
              const isSelected = o.value === current;
              return (
                <li
                  key={o.value === "" ? "\u0000empty" : o.value}
                  id={optionId(i)}
                  role="option"
                  aria-selected={isSelected}
                  aria-disabled={o.disabled || undefined}
                  data-value={o.value}
                  onMouseMove={() => !o.disabled && active !== i && setActive(i)}
                  onClick={() => !o.disabled && commit(o.value)}
                  className={cn(
                    "flex cursor-pointer items-start gap-2 rounded px-2.5 py-1.5",
                    i === active && "bg-primary/10",
                    o.disabled && "cursor-not-allowed opacity-50",
                  )}
                >
                  <Check
                    aria-hidden
                    className={cn("mt-0.5 size-4 shrink-0 text-primary", !isSelected && "invisible")}
                  />
                  <span className="grid min-w-0">
                    <span className={cn("truncate", o.value === "" && "text-muted-foreground")}>
                      {o.label}
                    </span>
                    {o.description && (
                      <span className="truncate text-xs text-muted-foreground">{o.description}</span>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>,
          popup.host,
        )}
    </div>
  );
}
