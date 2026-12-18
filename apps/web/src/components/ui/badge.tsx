import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Status pill. Colour is never the only signal: every badge carries its text label,
 * and the dot uses the validated status hue. Tones are theme-aware tokens.
 */
const TONES = {
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  info: "bg-info-soft text-info",
  danger: "bg-destructive-soft text-destructive",
  neutral: "bg-muted text-muted-foreground",
  brand: "bg-secondary text-secondary-foreground",
} as const;
export type Tone = keyof typeof TONES;

const STATUS_TONE: Record<string, Tone> = {
  // units
  AVAILABLE: "success",
  RESERVED: "warning",
  CONTRACTED: "info",
  SOLD: "brand",
  BLOCKED: "neutral",
  CLEARING: "info",
  // reservations
  ACTIVE: "warning",
  CONVERTED: "success",
  EXPIRED: "danger",
  RELEASED: "neutral",
  CANCELLED: "neutral",
  // sales / contracts
  DRAFT: "neutral",
  COMPLETED: "success",
  ISSUED: "info",
  SIGNED: "success",
  VOID: "neutral",
  PENDING_APPROVAL: "warning",
  SUPERSEDED: "neutral",
  FINALIZED: "brand",
  REVOKED: "danger",
  NOT_REQUIRED: "neutral",
  // clearing
  PARTIALLY_SETTLED: "warning",
  FULLY_SETTLED: "success",
  COMPENSATION: "brand",
  DIFFERENCE_PAYMENT: "success",
  // documents
  QUARANTINE: "warning",
  ARCHIVED: "neutral",
  // alpha
  NOT_SYNCED: "neutral",
  SENT_UNCONFIRMED: "warning",
  CONFIRMED: "success",
  NEEDS_REVIEW: "danger",
  REMOTE_STATUS_UNKNOWN: "warning",
  VERIFIED_NOT_FOUND: "info",
  MATCH: "success",
  DIFFERENCE: "danger",
  UNMAPPED: "neutral",
  NOT_FOUND: "warning",
  OK: "success",
  ERROR: "danger",
  // contract types
  PROMISE: "info",
  FINAL: "brand",
  REVOCATION: "danger",
  AMENDMENT: "warning",
  // installments
  PENDING: "neutral",
  PARTIAL: "warning",
  PAID: "success",
  OVERDUE: "danger",
  // design
  OPEN: "info",
  IN_REVIEW: "warning",
  APPROVED: "success",
  REJECTED: "danger",
  DONE: "brand",
  // outbox
  PROCESSING: "info",
  SENT: "success",
  FAILED: "warning",
  DEAD: "danger",
  SKIPPED: "neutral",
  PAYMENT: "success",
  REVERSAL: "danger",
};

const DOT: Record<string, string> = {
  AVAILABLE: "bg-status-available",
  RESERVED: "bg-status-reserved",
  CONTRACTED: "bg-status-contracted",
  SOLD: "bg-status-sold",
  BLOCKED: "bg-status-blocked",
  CLEARING: "bg-status-clearing",
};

export function Badge({
  className,
  status,
  tone,
  children,
  ...props
}: React.ComponentProps<"span"> & { status?: string; tone?: Tone }) {
  const t = tone ?? (status ? STATUS_TONE[status] : undefined) ?? "neutral";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] leading-5 font-bold whitespace-nowrap",
        TONES[t],
        className,
      )}
      {...props}
    >
      <span
        aria-hidden
        className={cn("size-1.5 rounded-full", (status && DOT[status]) || "bg-current opacity-70")}
      />
      {children}
    </span>
  );
}
