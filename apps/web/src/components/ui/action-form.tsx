"use client";

import { Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";
import { Button } from "@/components/ui/button";
import type { ActionState } from "@/lib/action-state";
import { cn } from "@/lib/utils";
import { toast } from "./toaster";

type Variant = React.ComponentProps<typeof Button>["variant"];

/**
 * Form bound to a Server Action via useActionState. Shows pending state, inline errors
 * (role="alert"), a success toast, and closes the surrounding <dialog> on success.
 * With `idempotent`, a fresh idempotency key is sent per logical submission, so a
 * double click or network retry can never post the same payment twice.
 */
export function ActionForm({
  action,
  children,
  submitLabel,
  submitVariant,
  className,
  successMessage,
  idempotent,
  confirm,
  inline,
}: {
  action: (prev: ActionState, form: FormData) => Promise<ActionState>;
  children?: React.ReactNode;
  submitLabel: React.ReactNode;
  submitVariant?: Variant;
  className?: string;
  successMessage?: string;
  idempotent?: boolean;
  confirm?: string;
  inline?: boolean;
}) {
  const t = useTranslations("common");
  const ref = React.useRef<HTMLFormElement>(null);
  // Feedback runs as soon as the action resolves - before the refreshed page commits,
  // because the refresh may unmount this very form (e.g. a paid row leaves the list).
  const [state, formAction, pending] = React.useActionState(async (prev: ActionState, form: FormData) => {
    const result = await action(prev, form);
    if (result.ok) {
      toast(result.message ?? successMessage ?? t("saved"), "success");
      ref.current?.closest("dialog")?.close();
    }
    return result;
  }, {});
  const [key, setKey] = React.useState(() => newKey());
  const handled = React.useRef<number | undefined>(undefined);

  React.useEffect(() => {
    if (!state.at || handled.current === state.at) return;
    handled.current = state.at;
    if (state.ok) {
      ref.current?.reset();
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (idempotent) setKey(newKey());
    }
  }, [state, idempotent]);

  return (
    <form
      ref={ref}
      action={formAction}
      onSubmit={(e) => {
        if (confirm && !window.confirm(confirm)) e.preventDefault();
      }}
      className={cn(inline ? "inline-flex items-center gap-2" : "grid gap-4", className)}
      aria-busy={pending}
    >
      {idempotent && <input type="hidden" name="idempotency_key" value={key} />}
      {children}
      {state.error && !state.ok && (
        <p
          role="alert"
          className={cn(
            "rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm font-medium text-destructive",
            inline && "max-w-[min(26rem,50vw)] py-1 text-xs",
          )}
        >
          {state.error}
        </p>
      )}
      <div className={cn(inline ? "shrink-0" : "flex justify-end gap-2 pt-1")}>
        <Button type="submit" disabled={pending} variant={submitVariant} size={inline ? "sm" : "default"}>
          {pending && <Loader2 className="animate-spin" aria-hidden />}
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}

function newKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID().replaceAll("-", "")
    : `${Date.now()}${Math.random().toString(16).slice(2)}`;
}
