"use client";
import {
  Bell,
  Building2,
  ClipboardCheck,
  FileArchive,
  History,
  LayoutDashboard,
  Layers,
  LayoutGrid,
  PencilRuler,
  Shapes,
  SquareDashedMousePointer,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

const ITEMS = [
  { key: "dashboard", href: "/studio", icon: LayoutDashboard },
  { key: "projects", href: "/studio/projects", icon: Building2 },
  { key: "workspace", href: "/studio/workspace", icon: PencilRuler },
  { key: "assets", href: "/studio/assets", icon: LayoutGrid },
  { key: "facade", href: "/studio/facade", icon: SquareDashedMousePointer },
  { key: "floor", href: "/studio/floor-plans", icon: Layers },
  { key: "apartments", href: "/studio/apartments", icon: Shapes },
  { key: "technical", href: "/studio/technical", icon: FileArchive },
  { key: "changes", href: "/design", icon: PencilRuler },
  { key: "versions", href: "/studio/versions", icon: History },
  { key: "reviews", href: "/studio/reviews", icon: ClipboardCheck },
  { key: "notifications", href: "/studio/notifications", icon: Bell },
] as const;

/** Secondary navigation of the Architectural Studio workspace. */
export function StudioNav({ pending, unread, role }: { pending: number; unread: number; role: string }) {
  const t = useTranslations("studio.nav");
  const pathname = usePathname();
  return (
    <nav aria-label={t("label")} className="no-print -mx-1 overflow-x-auto">
      <ul className="flex min-w-max gap-1 rounded-xl bg-muted p-1">
        {ITEMS.filter(({ key }) => {
          if (role === "SITE_ARCHITECT") return ["dashboard", "assets", "technical"].includes(key);
          if (role === "ENGINEER")
            return ["dashboard", "assets", "technical", "changes", "versions"].includes(key);
          return true;
        }).map(({ key, href, icon: Icon }) => {
          const active = href === "/studio" ? pathname === href : pathname.startsWith(href);
          const count = key === "reviews" ? pending : key === "notifications" ? unread : 0;
          return (
            <li key={key}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-semibold whitespace-nowrap transition-colors",
                  active
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <Icon className="size-3.5" aria-hidden />
                {t(key)}
                {count > 0 && (
                  <span className="grid min-w-4.5 place-items-center rounded-full bg-primary px-1 text-[10px] leading-4.5 text-primary-foreground">
                    {count}
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
