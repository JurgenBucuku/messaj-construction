"use client";

import { useLocale, useTranslations } from "next-intl";
import { usePathname, useRouter } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";
import { cn } from "@/lib/utils";

export function LocaleSwitcher({ onDark = false }: { onDark?: boolean }) {
  const locale = useLocale();
  const t = useTranslations("app");
  const pathname = usePathname();
  const router = useRouter();
  return (
    <div
      role="group"
      aria-label={t("language")}
      className={cn(
        "inline-flex rounded-full border p-0.5 text-[11px] font-bold",
        onDark ? "border-white/15 bg-white/5" : "border-border bg-muted/60",
      )}
    >
      {routing.locales.map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          aria-pressed={l === locale}
          onClick={() => {
            // Keep where the user is: the query (project, building, floor, filters, ?batch=…)
            // and the #anchor, not just the path. Read at click time, so it is never stale.
            const { search, hash } = window.location;
            router.replace(`${pathname}${search}${hash}`, { locale: l });
          }}
          className={cn(
            "h-7 rounded-full px-2.5 uppercase transition-colors",
            l === locale
              ? "bg-primary text-primary-foreground shadow-sm"
              : onDark
                ? "text-white/70 hover:text-white"
                : "text-muted-foreground hover:text-foreground",
          )}
        >
          {l}
        </button>
      ))}
    </div>
  );
}
