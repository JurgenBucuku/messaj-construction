"use client";
import { useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { mapEmbedUrl, mapLinkUrl } from "@/lib/maps";

// Interactive Google map in a small window, with a button that opens the same map in a large
// modal and a link that opens it in Google Maps. Shared by the public site and the back-office.
export function MapPanel({
  latitude,
  longitude,
  name,
  heightClass = "h-80",
  className,
}: {
  latitude: string | number;
  longitude: string | number;
  name?: string;
  heightClass?: string;
  className?: string;
}) {
  const t = useTranslations("public.gallery");
  const locale = useLocale();
  const dialog = useRef<HTMLDialogElement>(null);
  const [expanded, setExpanded] = useState(false);
  const lat = Number(latitude);
  const lng = Number(longitude);
  return (
    <div className={className}>
      <iframe
        title={t("map")}
        src={mapEmbedUrl(lat, lng, { label: name, locale })}
        className={`${heightClass} w-full border-0`}
        loading="lazy"
        referrerPolicy="no-referrer"
      />
      <div className="flex flex-wrap gap-2 p-3">
        <Button
          variant="outline"
          onClick={() => {
            setExpanded(true);
            dialog.current?.showModal();
          }}
        >
          {t("expandMap")}
        </Button>
        <a
          href={mapLinkUrl(lat, lng)}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center rounded-md border border-border px-3 py-2 text-sm font-semibold hover:bg-muted"
        >
          {t("openGoogleMaps")} ↗
        </a>
      </div>
      <dialog
        ref={dialog}
        aria-label={name ?? t("map")}
        className="fixed inset-0 m-auto h-[90vh] w-[95vw] max-w-7xl rounded-xl bg-card p-4 text-foreground backdrop:bg-black/80"
        onClose={() => setExpanded(false)}
        onClick={(e) => {
          if (e.target === e.currentTarget) dialog.current?.close();
        }}
      >
        <div className="mb-3 flex items-center justify-between gap-2">
          <a
            href={mapLinkUrl(lat, lng)}
            target="_blank"
            rel="noopener noreferrer"
            className="text-sm font-semibold underline"
          >
            {t("openGoogleMaps")} ↗
          </a>
          <Button onClick={() => dialog.current?.close()}>{t("close")}</Button>
        </div>
        {expanded && (
          <iframe
            title={t("map")}
            src={mapEmbedUrl(lat, lng, { label: name, locale, zoom: 18 })}
            className="h-[calc(100%-3.5rem)] w-full rounded-lg border-0"
            referrerPolicy="no-referrer"
          />
        )}
      </dialog>
    </div>
  );
}
