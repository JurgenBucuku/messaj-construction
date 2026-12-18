"use client";
import { UploadCloud } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/form";
import { useRouter } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

/** Upload one FormData with real progress (XHR) through the Import Center proxy. */
export function xhrUpload(
  endpoint: string,
  data: FormData,
  onProgress: (pct: number) => void,
  signal?: AbortSignal,
): Promise<{ ok: boolean; status: number; body: unknown }> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/onboarding/${endpoint}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = null;
      }
      resolve({ ok: xhr.status >= 200 && xhr.status < 300, status: xhr.status, body });
    };
    xhr.onerror = () => resolve({ ok: false, status: 0, body: null });
    xhr.onabort = () => resolve({ ok: false, status: -1, body: null });
    signal?.addEventListener("abort", () => xhr.abort());
    xhr.send(data);
  });
}

export function apiMessage(body: unknown, fallback: string) {
  if (body && typeof body === "object") {
    const b = body as { message?: string; detail?: unknown };
    if (typeof b.message === "string") return b.message;
    if (typeof b.detail === "string") return b.detail;
  }
  return fallback;
}

/** Drag-and-drop zone (also a normal, keyboard-accessible file input). */
export function DropZone({
  accept,
  multiple = false,
  onFiles,
  label,
  hint,
  disabled,
}: {
  accept: string;
  multiple?: boolean;
  onFiles: (files: File[]) => void;
  label: string;
  hint: string;
  disabled?: boolean;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <label
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!disabled) onFiles(Array.from(e.dataTransfer.files).slice(0, multiple ? 500 : 1));
      }}
      className={cn(
        "grid cursor-pointer place-items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors",
        over ? "border-primary bg-primary/5" : "border-border hover:border-primary/60",
        disabled && "pointer-events-none opacity-60",
      )}
    >
      <UploadCloud className="size-7 text-primary" aria-hidden />
      <span className="text-sm font-semibold">{label}</span>
      <span className="text-xs text-muted-foreground">{hint}</span>
      <input
        ref={input}
        type="file"
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        className="sr-only"
        onChange={(e) => {
          onFiles(Array.from(e.target.files ?? []));
          if (input.current) input.current.value = "";
        }}
      />
    </label>
  );
}

/** Inventory workbook upload → dry-run batch (nothing is written until confirmed). */
export function InventoryUpload({ projectId }: { projectId?: string }) {
  const t = useTranslations("onboarding");
  const router = useRouter();
  const [pct, setPct] = useState<number | null>(null);
  const [error, setError] = useState("");
  const upload = async (files: File[]) => {
    if (!files[0]) return;
    setError("");
    setPct(0);
    const data = new FormData();
    data.set("file", files[0]);
    if (projectId) data.set("project_id", projectId);
    const r = await xhrUpload("imports/inventory", data, setPct);
    setPct(null);
    if (!r.ok) return setError(apiMessage(r.body, t("uploadFailed")));
    const id = (r.body as { id: string }).id;
    router.push(`/projects/import?${projectId ? `project=${projectId}&` : ""}tab=inventory&batch=${id}`);
    router.refresh();
  };
  return (
    <div className="grid gap-2">
      <DropZone
        accept=".xlsx,.csv"
        onFiles={upload}
        label={t("inventory.drop")}
        hint={t("inventory.dropHint")}
        disabled={pct !== null}
      />
      {pct !== null && <Progress value={pct} label={t("uploading")} />}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

export function Progress({ value, label }: { value: number; label: string }) {
  return (
    <div
      className="grid gap-1"
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div className="h-2 overflow-hidden rounded-full bg-muted">
        <div className="h-full bg-primary transition-[width]" style={{ width: `${value}%` }} />
      </div>
      <span className="text-[11px] text-muted-foreground">
        {label} {value}%
      </span>
    </div>
  );
}

const TEMPLATE_TYPES = ["RESERVATION", "PROMISE", "FINAL", "REVOCATION", "AMENDMENT", "CLEARING"] as const;

/** New DOCX template version (validated server-side; starts as DRAFT). */
export function TemplateUpload() {
  const t = useTranslations("onboarding.templates");
  const tc = useTranslations("onboarding");
  const router = useRouter();
  const [type, setType] = useState<string>("PROMISE");
  const [locale, setLocale] = useState("sq");
  const [pct, setPct] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const upload = async (files: File[]) => {
    if (!files[0]) return;
    const data = new FormData();
    data.set("file", files[0]);
    data.set("contract_type", type);
    data.set("locale", locale);
    setPct(0);
    const r = await xhrUpload("contract-templates", data, setPct);
    setPct(null);
    setMsg(
      r.ok ? { ok: true, text: t("uploaded") } : { ok: false, text: apiMessage(r.body, tc("uploadFailed")) },
    );
    if (r.ok) router.refresh();
  };
  return (
    <div className="grid gap-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("type")}>
          <Select value={type} onChange={(e) => setType(e.target.value)}>
            {TEMPLATE_TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`types.${x}`)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("locale")}>
          <Select value={locale} onChange={(e) => setLocale(e.target.value)}>
            <option value="sq">SQ</option>
            <option value="en">EN</option>
          </Select>
        </Field>
      </div>
      <DropZone
        accept=".docx"
        onFiles={upload}
        label={t("drop")}
        hint={t("dropHint")}
        disabled={pct !== null}
      />
      {pct !== null && <Progress value={pct} label={tc("uploading")} />}
      {msg && (
        <p
          role={msg.ok ? "status" : "alert"}
          className={cn("text-sm", msg.ok ? "text-success" : "text-destructive")}
        >
          {msg.text}
        </p>
      )}
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="justify-self-start"
        onClick={() => setMsg(null)}
      >
        {tc("clear")}
      </Button>
    </div>
  );
}
