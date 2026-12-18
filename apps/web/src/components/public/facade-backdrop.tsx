import { FACADE_DIM, type FacadeStyle } from "@/lib/facade-style";

/**
 * Drawn once inside a facade `<svg>` (viewBox 0..1) before the floor polygons: the gradient the
 * lit floor is filled with, and the dark layer of the spotlight effect with a hole over the lit
 * floor (it fades in and out; `spotPath` keeps the last hole so the fade-out stays smooth).
 */
export function FacadeBackdrop({
  gradientId,
  style,
  spotPath,
  spotOn,
}: {
  gradientId: string;
  style: FacadeStyle;
  spotPath: string;
  spotOn: boolean;
}) {
  return (
    <>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={style.color} stopOpacity="1" />
          <stop offset="1" stopColor={style.color} stopOpacity="0.5" />
        </linearGradient>
      </defs>
      <path
        d={spotPath}
        fillRule="evenodd"
        fill="#020617"
        fillOpacity={spotOn && style.effect === "SPOTLIGHT" ? FACADE_DIM : 0}
        className="pointer-events-none transition-[fill-opacity] duration-200 motion-reduce:transition-none"
        data-testid="facade-dim"
      />
    </>
  );
}
