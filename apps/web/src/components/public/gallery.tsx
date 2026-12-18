"use client";
import { useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { MapPanel } from "@/components/map-panel";

export function Gallery({ images, name }: { images: string[]; name: string }) {
  const t = useTranslations("public.gallery");
  const dialog = useRef<HTMLDialogElement>(null);
  const [index, setIndex] = useState(0);
  if (!images.length) return null;
  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {images.map((src, i) => (
          <button
            key={src}
            type="button"
            onClick={() => {
              setIndex(i);
              dialog.current?.showModal();
            }}
            aria-label={t("open", { n: i + 1 })}
            className="overflow-hidden rounded-xl border border-border"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={src}
              alt={name + " · " + (i + 1)}
              loading="lazy"
              className="aspect-[4/3] w-full object-cover"
            />
          </button>
        ))}
      </div>
      <dialog
        ref={dialog}
        aria-label={name}
        className="fixed inset-0 m-auto max-h-[95vh] w-[95vw] max-w-7xl rounded-xl bg-card p-4 text-foreground backdrop:bg-black/80"
        onClick={(e) => {
          if (e.target === e.currentTarget) dialog.current?.close();
        }}
      >
        <div className="mb-3 flex justify-between gap-2">
          <Button onClick={() => setIndex((index + images.length - 1) % images.length)}>
            {t("previous")}
          </Button>
          <Button onClick={() => dialog.current?.close()}>{t("close")}</Button>
          <Button onClick={() => setIndex((index + 1) % images.length)}>{t("next")}</Button>
        </div>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={images[index]}
          alt={name + " · " + (index + 1)}
          className="max-h-[78vh] w-full object-contain"
        />
      </dialog>
    </>
  );
}

export function LocationMap({
  latitude,
  longitude,
  name,
}: {
  latitude: string;
  longitude: string;
  name?: string;
}) {
  const t = useTranslations("public.gallery");
  const [consent, setConsent] = useState(false);
  return (
    <section aria-label={t("location")} className="overflow-hidden rounded-xl border border-border">
      <h2 className="px-4 pt-4 text-lg font-bold">{t("location")}</h2>
      {consent ? (
        <MapPanel latitude={latitude} longitude={longitude} name={name} heightClass="h-96" className="pt-3" />
      ) : (
        <div className="m-4 grid h-72 place-items-center rounded-lg bg-muted p-6 text-center">
          <div>
            <MapPin className="mx-auto mb-3 size-8 text-primary" aria-hidden />
            <p className="mb-4 text-sm text-muted-foreground">{t("privacy")}</p>
            <Button onClick={() => setConsent(true)}>{t("map")}</Button>
          </div>
        </div>
      )}
    </section>
  );
}
