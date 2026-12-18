"use client";

import Form from "next/form";
import * as React from "react";
import { cn } from "@/lib/utils";
import { LookupAutoSubmit } from "./lookup";

/**
 * GET filter form backed by the URL (shareable, back-button friendly). Selects and Lookups
 * submit on change; text inputs submit on Enter. Uses next/form for client-side navigation.
 */
export function FilterForm({
  action,
  className,
  children,
}: {
  action: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Form
      action={action}
      data-query-form
      scroll={false}
      replace
      className={cn("flex flex-wrap items-end gap-3", className)}
      onChange={(e) => {
        if ((e.target as HTMLElement).tagName === "SELECT") e.currentTarget.requestSubmit();
      }}
    >
      <LookupAutoSubmit value>{children}</LookupAutoSubmit>
    </Form>
  );
}
