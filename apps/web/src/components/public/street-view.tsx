"use client";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { useTranslations } from "next-intl";

export type StreetLighting = "DAY" | "DUSK" | "NIGHT";
export type StreetPicture = {
  key: string;
  /** The same camera by lighting; a missing dusk/night picture darkens the day one. */
  images: { DAY: string } & Partial<Record<StreetLighting, string>>;
  title: string;
  caption: string;
};

const LIGHTS: StreetLighting[] = ["DAY", "DUSK", "NIGHT"];

const AUTOPLAY_MS = 9000;
const REDUCED = "(prefers-reduced-motion: reduce)";
const onMotionChange = (done: () => void) => {
  const query = window.matchMedia(REDUCED);
  query.addEventListener("change", done);
  return () => query.removeEventListener("change", done);
};

const pad = (n: number) => String(n).padStart(2, "0");

/**
 * Street view: the complex at eye level, one full-screen render at a time (gallery pictures
 * with view key "street-<n>", in order). The current picture drifts slowly; moving on swings
 * it away in the direction of travel while the next one swings in, and its name rises in.
 * Cards at the bottom show every place; the tour moves on by itself unless the visitor is
 * looking at the cards or asked for reduced motion.
 */
export function StreetView({
  views,
  mode,
  active,
  onClose,
}: {
  views: StreetPicture[];
  mode: StreetLighting;
  active: boolean;
  onClose: () => void;
}) {
  const t = useTranslations("public.immersive");
  const [at, setAt] = useState(0);
  const [prev, setPrev] = useState<number | null>(null);
  const [dir, setDir] = useState(1);
  const [paused, setPaused] = useState(false);
  const [full, setFull] = useState(false);
  const drag = useRef<number | null>(null);
  const cards = useRef<HTMLDivElement>(null);

  const go = useCallback(
    (step: number) => {
      if (views.length < 2) return;
      setDir(step > 0 ? 1 : -1);
      setPrev(at);
      setAt((at + step + views.length) % views.length);
    },
    [at, views.length],
  );
  const jump = (n: number) => n !== at && go(n - at);

  // The tour moves on by itself; the progress line on the current card shows when.
  const reduced = useSyncExternalStore(
    onMotionChange,
    () => window.matchMedia(REDUCED).matches,
    () => false,
  );
  const autoplay = active && !paused && !reduced && views.length > 1;
  useEffect(() => {
    if (!autoplay) return;
    const timer = window.setTimeout(() => go(1), AUTOPLAY_MS);
    return () => window.clearTimeout(timer);
  }, [autoplay, go]);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement | null)?.closest("input, textarea, select")) return;
      if (e.key === "ArrowRight") go(1);
      else if (e.key === "ArrowLeft") go(-1);
      else if (e.key === "Escape" && !document.fullscreenElement) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, go, onClose]);

  // Keep the current card in sight on a narrow screen.
  useEffect(() => {
    // Scroll the strip only: scrollIntoView would also move the clipped view around it.
    const strip = cards.current;
    const card = strip?.children[at] as HTMLElement | undefined;
    if (strip && card && strip.scrollWidth > strip.clientWidth) {
      strip.scrollTo({
        left: card.offsetLeft - (strip.clientWidth - card.clientWidth) / 2,
        behavior: "smooth",
      });
    }
  }, [at]);

  useEffect(() => {
    const sync = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  const toggleFull = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void document.documentElement.requestFullscreen?.();
  };

  const down = (e: ReactPointerEvent) => {
    if ((e.target as HTMLElement).closest("button")) return;
    drag.current = e.clientX;
  };
  const up = (e: ReactPointerEvent) => {
    if (drag.current !== null && Math.abs(e.clientX - drag.current) > 60) {
      go(e.clientX < drag.current ? 1 : -1);
    }
    drag.current = null;
  };

  const view = views[at];
  return (
    <div
      className="xs-st"
      data-on={active || undefined}
      aria-hidden={!active}
      role="region"
      aria-roledescription="carousel"
      aria-label={t("street")}
      style={{ "--dir": dir } as CSSProperties}
      onPointerDown={down}
      onPointerUp={up}
      onPointerCancel={() => (drag.current = null)}
    >
      {views.map((v, n) => {
        // Only the current, the last and the next place are drawn, in every lighting, so the
        // switch crossfades without loading every picture of the tour up front.
        const near = n === at || n === prev || n === (at + 1) % views.length;
        return (
          <div key={v.key} className="xs-stShot" data-state={n === at ? "on" : n === prev ? "out" : "off"}>
            <div className="xs-stFrame">
              {near &&
                LIGHTS.map((m) => (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    key={m}
                    src={v.images[m] ?? v.images.DAY}
                    alt={n === at && m === mode ? v.title : ""}
                    className="xs-stImage"
                    data-on={m === mode || undefined}
                    data-fallback={!v.images[m] && m !== "DAY" ? m : undefined}
                    draggable={false}
                    decoding="async"
                  />
                ))}
            </div>
          </div>
        );
      })}
      <div className="xs-stShade" aria-hidden />

      <div className="xs-stTitle" key={view.key} aria-live="polite">
        <p className="xs-stEyebrow">
          <span>{t("streetLevel")}</span>
          <i aria-hidden />
          <span>
            {pad(at + 1)} / {pad(views.length)}
          </span>
        </p>
        <h2>{view.title}</h2>
      </div>

      <div className="xs-stTools">
        <button
          type="button"
          className="xs-circle"
          aria-label={t(full ? "exitFullscreen" : "fullscreen")}
          aria-pressed={full}
          onClick={toggleFull}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
            {full ? (
              <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
            ) : (
              <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
            )}
          </svg>
        </button>
        <button type="button" className="xs-circle" aria-label={t("previous")} onClick={() => go(-1)}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
            <path d="M15 5l-7 7 7 7" />
          </svg>
        </button>
        <button type="button" className="xs-circle" aria-label={t("next")} onClick={() => go(1)}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
            <path d="M9 5l7 7-7 7" />
          </svg>
        </button>
      </div>

      <div
        className="xs-stCards"
        ref={cards}
        role="tablist"
        aria-label={t("street")}
        onPointerEnter={(e) => e.pointerType === "mouse" && setPaused(true)}
        onPointerLeave={() => setPaused(false)}
      >
        {views.map((v, n) => (
          <button
            key={v.key}
            type="button"
            role="tab"
            aria-selected={n === at}
            tabIndex={active ? 0 : -1}
            onClick={() => jump(n)}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={v.images.DAY} alt="" loading="lazy" decoding="async" draggable={false} />
            <span>
              <strong>{v.title}</strong>
              {v.caption && <small>{v.caption}</small>}
            </span>
            {n === at && autoplay && (
              <i
                key={at}
                className="xs-stProgress"
                style={{ animationDuration: `${AUTOPLAY_MS}ms` }}
                aria-hidden
              />
            )}
          </button>
        ))}
      </div>
    </div>
  );
}
