import { cn } from "@/lib/utils";

/**
 * Messaj Construction mark, transparent background. The navy letters disappear on dark
 * surfaces, so there is a light variant: `on="dark"` always uses it, `on="light"` never,
 * and the default follows the theme (`dark` class).
 */
export function BrandMark({ className, on }: { className?: string; on?: "dark" | "light" }) {
  const img = (src: string, extra?: string) => (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt="" className={cn("size-full object-contain", extra)} />
  );
  return (
    <span className={cn("inline-block shrink-0", className)}>
      {on === "dark"
        ? img("/brand/mark-light.png")
        : on === "light"
          ? img("/brand/mark.png")
          : (
            <>
              {img("/brand/mark.png", "dark:hidden")}
              {img("/brand/mark-light.png", "hidden dark:block")}
            </>
          )}
    </span>
  );
}
