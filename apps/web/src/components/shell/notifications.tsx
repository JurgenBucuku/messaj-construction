import {
  AlarmClock,
  Bell,
  CalendarClock,
  CalendarDays,
  CircleCheck,
  CircleX,
  DraftingCompass,
  Euro,
  Inbox,
} from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { ClosingDetails } from "./closing-details";
import { apiOptional, type AppNotification } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { cn, formatDateTime, formatEuro } from "@/lib/utils";

const ICON = {
  installment_due: Euro,
  installment_overdue: AlarmClock,
  monthly_collections: CalendarDays,
  reservation_expiring: CalendarClock,
  customer_request: Inbox,
  asset_review_requested: DraftingCompass,
  asset_published: CircleCheck,
  asset_rejected: CircleX,
};

/** Notification bell: a <details> disclosure, so it works without client JS. */
export async function NotificationBell() {
  const [t, tr, locale, items, me] = await Promise.all([
    getTranslations("notifications"),
    getTranslations("requests"),
    getLocale(),
    apiOptional<AppNotification[]>("/notifications?limit=8"),
    getMe(),
  ]);
  // Roles without collections access (e.g. the Architect) see their list in the studio.
  // Sales agents have neither, so their requests queue is where their notifications lead.
  const allHref = can(me, "payments:read")
    ? "/collections?tab=notifications"
    : can(me, "architectural_assets:view")
      ? "/studio/notifications"
      : "/requests";
  const list = items ?? [];
  const unread = list.filter((n) => !n.read_at).length;
  return (
    <ClosingDetails className="group relative">
      <summary
        aria-label={t("title")}
        className="relative grid size-9 cursor-pointer list-none place-items-center rounded-full border border-border bg-card text-muted-foreground transition-colors hover:text-foreground [&::-webkit-details-marker]:hidden"
      >
        <Bell className="size-4" aria-hidden />
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 grid min-w-4.5 place-items-center rounded-full bg-destructive px-1 text-[10px] leading-4.5 font-bold text-white dark:text-[#2a0f10]">
            {unread}
          </span>
        )}
      </summary>
      <div className="bn-enter absolute right-0 z-30 mt-2 w-[min(360px,calc(100vw-24px))] overflow-hidden rounded-lg border border-border bg-elevated shadow-2xl">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <b className="text-sm">{t("title")}</b>
          <Link href={allHref} className="text-xs font-semibold text-primary dark:text-secondary-foreground">
            {t("all")}
          </Link>
        </div>
        {list.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-muted-foreground">{t("empty")}</p>
        ) : (
          <ul className="max-h-96 divide-y divide-border overflow-y-auto">
            {list.map((n) => {
              const Icon = ICON[n.kind] ?? Bell;
              const href = notificationHref(n);
              const subject = requestTitle(n, tr);
              const body = (
                <>
                  <span
                    className={cn(
                      "grid size-8 shrink-0 place-items-center rounded-lg",
                      n.kind === "installment_overdue" || n.kind === "asset_rejected"
                        ? "bg-destructive-soft text-destructive"
                        : "bg-secondary text-secondary-foreground",
                    )}
                  >
                    <Icon className="size-4" aria-hidden />
                  </span>
                  <div className="min-w-0 text-[13px]">
                    <p className="font-semibold">
                      {t(`kind.${n.kind}`)}
                      {subject && <span className="font-normal text-muted-foreground"> · {subject}</span>}
                    </p>
                    <p className="truncate text-muted-foreground">{notificationText(n, locale)}</p>
                    <p className="mt-0.5 text-[11px] text-muted-foreground">
                      {formatDateTime(n.created_at, locale)}
                    </p>
                  </div>
                </>
              );
              const row = cn("flex gap-3 px-4 py-3", !n.read_at && "bg-secondary/40");
              return (
                <li key={n.id}>
                  {href ? (
                    <Link href={href} className={cn(row, "transition-colors hover:bg-secondary/70")}>
                      {body}
                    </Link>
                  ) : (
                    <div className={row}>{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </ClosingDetails>
  );
}

/** Where a notification leads, when it is about one record. */
export function notificationHref(n: AppNotification): string | null {
  const p = n.payload;
  if (n.kind === "customer_request" && p.request_id) return `/requests?id=${p.request_id}`;
  if (p.sale_id) return `/sales/${p.sale_id}`;
  return null;
}

/** A request notification's subject: its kind, plus "cancelled" when the customer withdrew it. */
export function requestTitle(n: AppNotification, tr: (key: string) => string): string | null {
  if (n.kind !== "customer_request") return null;
  const p = n.payload;
  const kind = p.kind ? tr(`kinds.${p.kind}`) : "";
  return p.status === "CANCELLED" ? `${kind} · ${tr("statuses.CANCELLED")}` : kind;
}

export function notificationText(n: AppNotification, locale: string) {
  const p = n.payload;
  if (n.kind === "customer_request")
    return [p.reference, [p.project, p.unit].filter(Boolean).join(" "), p.customer]
      .filter(Boolean)
      .join(" · ");
  if (n.kind.startsWith("asset_"))
    return [p.project_code, p.filename, `v${p.version}`, p.note].filter(Boolean).join(" · ");
  if (n.kind === "monthly_collections")
    return `${p.month} · ${p.installments} · ${formatEuro(p.balance, locale)}`;
  if (n.kind === "reservation_expiring") return `${p.project} ${p.unit} · ${p.customer}`;
  return `${p.project} ${p.unit} · ${p.customer} · ${formatEuro(p.amount, locale)}`;
}
