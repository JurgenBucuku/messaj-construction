"use client";

import { Printer } from "lucide-react";
import { Button } from "./ui/button";

export function PrintButton({ label }: { label: string }) {
  return (
    <Button size="sm" onClick={() => window.print()}>
      <Printer aria-hidden /> {label}
    </Button>
  );
}
