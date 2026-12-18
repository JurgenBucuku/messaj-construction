import { Bell } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notificationText } from "@/components/shell/notifications";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { EmptyState, PageHeader } from "@/components/ui/layout";
import { Link } from "@/i18n/navigation";
import { markNotificationRead } from "@/lib/actions";
import { api, type AppNotification } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

export default async function StudioNotifications({ params }: PageProps<"/[locale]/studio/notifications">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [t, all] = await Promise.all([getTranslations(), api<AppNotification[]>("/notifications?limit=100")]);
  const list = all.filter((n) => n.kind.startsWith("asset_"));
  return (
    <div className="bn-enter grid gap-5">
      <PageHeader
        eyebrow={t("studio.eyebrow")}
        title={t("studio.nav.notifications")}
        description={t("studio.notifications.hint")}
      />
      {list.length === 0 ? (
        <EmptyState icon={Bell} title={t("notifications.empty")} />
      ) : (
        <ul className="grid gap-2">
          {list.map((n) => (
            <li
              key={n.id}
              data-notification={n.kind}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4"
            >
              <div className="min-w-0 text-sm">
                <p className="flex items-center gap-2 font-semibold">
                  {t(`notifications.kind.${n.kind}`)}
                  {!n.read_at && <Badge tone="info">{t("studio.notifications.new")}</Badge>}
                </p>
                <p className="text-muted-foreground">{notificationText(n, locale)}</p>
                <p className="text-[11px] text-muted-foreground">{formatDateTime(n.created_at, locale)}</p>
              </div>
              <div className="flex items-center gap-3">
                <Link
                  href={
                    n.kind === "asset_review_requested"
                      ? `/studio/reviews/${n.payload.asset_id}`
                      : `/studio/versions?project=${n.payload.project_id}&asset=${n.payload.asset_id}`
                  }
                  className="text-sm font-semibold text-primary hover:underline"
                >
                  {t("studio.assets.open")}
                </Link>
                {!n.read_at && (
                  <ActionForm
                    action={markNotificationRead}
                    submitLabel={t("studio.notifications.read")}
                    submitVariant="outline"
                    inline
                  >
                    <input type="hidden" name="id" value={n.id} />
                  </ActionForm>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
