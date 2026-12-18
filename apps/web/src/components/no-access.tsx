import { ShieldX } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { homePath, isStaff, ROLE_NAV, type NavKey } from "@/lib/rbac";
import { getMe } from "@/lib/session";
import { buttonVariants } from "./ui/button";

/**
 * Section guard for direct URL access. Navigation already hides sections a role cannot
 * use, and the API rejects the calls (403); this renders a clear page instead of an error.
 * Returns null when access is allowed.
 */
export async function guardSection(section: NavKey) {
  const me = await getMe();
  const globalSections: NavKey[] = ["admin", "alpha", "website"];
  if (
    isStaff(me.role) &&
    ROLE_NAV[me.role].includes(section) &&
    (!me.project_restricted || !globalSections.includes(section))
  )
    return null;
  const t = await getTranslations();
  return (
    <div className="bn-enter grid place-items-center gap-3 rounded-[22px] border border-border bg-card px-6 py-20 text-center shadow-card">
      <span className="grid size-14 place-items-center rounded-2xl bg-warning-soft text-warning">
        <ShieldX className="size-6" aria-hidden />
      </span>
      <h1 className="font-display text-2xl font-medium">{t("access.title")}</h1>
      <p className="max-w-md text-sm text-muted-foreground">
        {t("access.text", { role: t(`roles.${me.role}`), section: t(`nav.${section}`) })}
      </p>
      <Link href={homePath(me.role)} className={buttonVariants({ className: "mt-2" })}>
        {t("access.back")}
      </Link>
    </div>
  );
}
