import { setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { StudioNav } from "@/components/studio/studio-nav";
import { getMe } from "@/lib/session";
import { apiOptional, type AppNotification, type StudioSummary } from "@/lib/api";

/** Architectural Studio: the Architect's workspace (Administrators and Sales Managers review). */
export default async function StudioLayout({ children, params }: LayoutProps<"/[locale]/studio">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("studio");
  if (denied) return denied;
  const [summary, notes, me] = await Promise.all([
    apiOptional<StudioSummary>("/studio/summary"),
    apiOptional<AppNotification[]>("/notifications?unread_only=true&limit=50"),
    getMe(),
  ]);
  const unread = (notes ?? []).filter((n) => n.kind.startsWith("asset_")).length;
  return (
    <div className="grid gap-5">
      <StudioNav role={me.role} pending={summary?.states.PENDING_REVIEW ?? 0} unread={unread} />
      {children}
    </div>
  );
}
