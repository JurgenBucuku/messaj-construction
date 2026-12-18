import * as React from "react";
import { cn } from "@/lib/utils";

/** Scrollable table with a sticky header; numeric cells use tabular figures. */
export function Table({ className, label, ...props }: React.ComponentProps<"table"> & { label?: string }) {
  return (
    <div className="max-h-[70vh] max-w-full overflow-auto rounded-md border border-border">
      <table aria-label={label} className={cn("w-full border-collapse text-[13px]", className)} {...props} />
    </div>
  );
}

export function THead(props: React.ComponentProps<"thead">) {
  return <thead className="sticky top-0 z-[1] bg-muted/95 backdrop-blur" {...props} />;
}

export function Th({ className, ...props }: React.ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn(
        "px-3 py-2.5 text-left text-[10.5px] font-bold tracking-[0.06em] whitespace-nowrap text-muted-foreground uppercase",
        className,
      )}
      {...props}
    />
  );
}

export function Tr({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr className={cn("border-t border-border transition-colors hover:bg-muted/50", className)} {...props} />
  );
}

export function Td({ className, numeric, ...props }: React.ComponentProps<"td"> & { numeric?: boolean }) {
  return (
    <td
      className={cn("px-3 py-2.5 align-middle", numeric && "text-right tabular whitespace-nowrap", className)}
      {...props}
    />
  );
}
