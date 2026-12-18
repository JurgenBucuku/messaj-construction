import { cn } from "@/lib/utils";

/** Messaj Construction mark on a white tile (the navy letters need a light background). */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span className={cn("grid shrink-0 place-items-center rounded-xl bg-white shadow-sm", className)}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/mark.png" alt="" className="size-[82%] object-contain" />
    </span>
  );
}
