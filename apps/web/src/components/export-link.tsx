import { Download } from "lucide-react";
import { buttonVariants } from "./ui/button";

type Kind = "units" | "sales" | "installments" | "customers";

/** File download from the /api/export route handler (a plain <a download>, not navigation). */
export function ExportLink({
  kind,
  label,
  variant = "outline",
}: {
  kind: Kind;
  label: string;
  variant?: "outline" | "ghost";
}) {
  const href = `/api/export/${kind}`;
  return (
    <a href={href} download className={buttonVariants({ variant, size: "sm" })}>
      <Download aria-hidden /> {label}
    </a>
  );
}
