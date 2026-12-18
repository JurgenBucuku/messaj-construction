"use client";
import { useEffect, useRef, type MouseEvent, type ReactNode } from "react";
import { Link, useRouter } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

/**
 * "Camera" transition between the buildings of a project on the public explorer.
 * Leaving: the facade zooms towards the side where the next building stands (the renders
 * show the neighbour building beside the current one) and blurs out. Arriving: the new
 * facade settles from a slight zoom, then the floor list fades in. Users who ask the system
 * for reduced motion get a plain navigation.
 */
type Side = "left" | "right";
// Set by the tab that was clicked, read by the facade that mounts after the navigation.
let arriving: { side: Side; at: number } | null = null;
const ARRIVAL_WINDOW_MS = 20_000; // the next page may take a while to render in development

const markArrival = (side: Side | null) => {
  arriving = side ? { side, at: Date.now() } : null;
};
const arrivalPending = () => !!arriving && Date.now() - arriving.at <= ARRIVAL_WINDOW_MS;
// Set when a floor is opened from the facade, read by the floor plan that mounts after it.
let floorArrival = 0;
export const markFloorArrival = () => {
  floorArrival = Date.now();
};
const clearFloorArrival = () => {
  floorArrival = 0;
};
const floorArrivalPending = () => Date.now() - floorArrival <= ARRIVAL_WINDOW_MS;
export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const stageOf = (root: ParentNode) => root.querySelector<HTMLElement>("[data-stage]");

export function FacadeStage({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = ref.current;
    const stage = root && stageOf(root);
    const image = stage?.querySelector<SVGSVGElement>("svg");
    if (!arriving || !arrivalPending() || !stage || !image || reducedMotion()) return;
    stage.style.overflow = "hidden";
    image.style.transformOrigin = arriving.side === "right" ? "35% 50%" : "65% 50%";
    const enter = image.animate(
      [
        { transform: "scale(1.25)", opacity: 0, filter: "blur(8px)" },
        { transform: "scale(1)", opacity: 1, filter: "blur(0)" },
      ],
      { duration: 1000, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
    );
    const list = root.querySelector<HTMLElement>("aside");
    const listIn = list?.animate(
      [
        { opacity: 0, transform: "translateX(12px)" },
        { opacity: 1, transform: "none" },
      ],
      { duration: 450, delay: 700, easing: "ease-out", fill: "backwards" },
    );
    enter.finished
      .then(() => {
        markArrival(null);
        stage.style.overflow = "";
      })
      .catch(() => {});
    return () => {
      enter.cancel();
      listIn?.cancel();
      stage.style.overflow = "";
    };
  }, []);
  return (
    <div ref={ref} data-facade-stage>
      {children}
    </div>
  );
}

/**
 * The floor plan opened from the facade: it comes closer out of a blur (the camera "arrives"
 * at the floor), then its flats light up one after the other.
 */
export function PlanStage({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = ref.current;
    const stage = root && stageOf(root);
    const image = stage?.querySelector<SVGSVGElement>("svg");
    if (!floorArrivalPending() || !stage || !image || reducedMotion()) return;
    stage.style.overflow = "hidden";
    const animations: Animation[] = [
      image.animate(
        [
          { transform: "scale(0.82)", opacity: 0, filter: "blur(10px)" },
          { transform: "scale(1)", opacity: 1, filter: "blur(0)" },
        ],
        { duration: 900, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
      ),
      ...[...image.querySelectorAll<SVGPolygonElement>("polygon[data-target]")].map((polygon, i) =>
        polygon.animate(
          [
            { fillOpacity: 0 },
            { fillOpacity: 0.6, offset: 0.4 },
            { fillOpacity: Number(polygon.getAttribute("fill-opacity") ?? 0) },
          ],
          { duration: 700, delay: 650 + i * 45, easing: "ease-out", fill: "backwards" },
        ),
      ),
    ];
    void animations[0].finished
      .then(() => {
        clearFloorArrival();
        stage.style.overflow = "";
      })
      .catch(() => {});
    return () => {
      animations.forEach((a) => a.cancel());
      stage.style.overflow = "";
    };
  }, []);
  return <div ref={ref}>{children}</div>;
}

export function BuildingTabs({
  label,
  items,
}: {
  label: string;
  items: { code: string; href: string; current: boolean; children: ReactNode }[];
}) {
  const router = useRouter();
  const currentIndex = items.findIndex((item) => item.current);

  const travel = (event: MouseEvent<HTMLAnchorElement>, index: number) => {
    if (items[index].current || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
      return;
    }
    event.preventDefault();
    const href = items[index].href;
    const side: Side = index > currentIndex ? "right" : "left";
    const stage = document.querySelector<HTMLElement>("[data-facade-stage] [data-stage]");
    const image = stage?.querySelector<SVGSVGElement>("svg");
    const go = () => router.push(href, { scroll: false });
    if (!stage || !image || reducedMotion()) {
      markArrival(null);
      go();
      return;
    }
    markArrival(side);
    stage.style.overflow = "hidden";
    image.style.transformOrigin = side === "right" ? "80% 55%" : "20% 50%";
    const leave = image.animate(
      [
        { transform: "scale(1)", opacity: 1, filter: "blur(0)" },
        { transform: "scale(1.9)", opacity: 0.15, filter: "blur(6px)" },
      ],
      { duration: 700, easing: "cubic-bezier(0.65, 0, 0.35, 1)", fill: "forwards" },
    );
    stage.parentElement
      ?.querySelector<HTMLElement>("aside")
      ?.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300, fill: "forwards" });
    // Navigate before the zoom ends, so the next facade is usually ready when it does.
    window.setTimeout(go, 350);
    void leave.finished.catch(() => {});
  };

  return (
    <nav aria-label={label} className="mt-5 flex flex-wrap gap-2">
      {items.map((item, index) => (
        <Link
          key={item.code}
          href={item.href}
          scroll={false}
          aria-current={item.current ? "true" : undefined}
          onMouseEnter={() => router.prefetch(item.href)}
          onClick={(event) => travel(event, index)}
          className={cn(
            "rounded-full border px-4 py-1.5 text-sm font-semibold transition-colors motion-reduce:transition-none",
            item.current
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border bg-card hover:border-primary",
          )}
        >
          {item.children}
        </Link>
      ))}
    </nav>
  );
}
