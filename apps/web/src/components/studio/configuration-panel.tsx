"use client";

import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { Button, buttonVariants } from "@/components/ui/button";
import { Link, useRouter } from "@/i18n/navigation";

type Issue = { problem?: string; issue?: string; view?: number; entity?: string };
type Preview = { batch_id: string; sha256: string; views: number; issues: Issue[] };

export function ConfigurationPanel({ project }: { project: string }) {
  const t = useTranslations("p04.configuration");
  const router = useRouter();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [drafts, setDrafts] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const url = `/api/architecture/configuration/${project}`;

  async function send(body: FormData | string) {
    setPending(true);
    setError("");
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: typeof body === "string" ? { "Content-Type": "application/json" } : {},
        body,
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) throw new Error(result?.message || t("error"));
      if (typeof body !== "string") setPreview(result);
      else {
        setDrafts(result.drafts);
        setPreview(null);
        router.refresh();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : t("error"));
    } finally {
      setPending(false);
    }
  }

  function previewFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPreview(null);
    setDrafts([]);
    const file = new FormData(event.currentTarget).get("configuration");
    if (file instanceof File) {
      const form = new FormData();
      form.set("file", file);
      void send(form);
    }
  }

  return (
    <details className="rounded-xl border border-border bg-card p-3 text-sm">
      <summary className="cursor-pointer font-semibold">{t("title")}</summary>
      <div className="mt-3 grid gap-3">
        <p className="text-muted-foreground">{t("description")}</p>
        <a className={buttonVariants({ size: "sm", variant: "outline", className: "w-fit" })} href={url}>
          {t("export")}
        </a>
        <form onSubmit={previewFile} className="flex flex-wrap items-end gap-2">
          <label className="grid gap-1">
            {t("file")}
            <input
              name="configuration"
              type="file"
              accept=".json,application/json"
              required
              onChange={() => {
                setPreview(null);
                setDrafts([]);
                setError("");
              }}
            />
          </label>
          <Button size="sm" type="submit" disabled={pending}>
            {t("preview")}
          </Button>
        </form>
        {error && (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        )}
        {preview && (
          <div className="grid gap-2">
            <p role="status">{t("summary", { count: preview.views })}</p>
            {preview.issues.length > 0 ? (
              <ul className="grid list-disc gap-1 ps-4 text-destructive">
                {preview.issues.map((issue, index) => (
                  <li key={index}>
                    {issue.view ? `${t("view")} ${issue.view} · ` : ""}
                    {(issue.problem ?? issue.issue ?? t("error")).replaceAll("_", " ")}
                    {issue.entity ? ` · ${issue.entity}` : ""}
                  </li>
                ))}
              </ul>
            ) : (
              <Button
                size="sm"
                className="w-fit"
                disabled={pending || !preview.views}
                onClick={() =>
                  void send(JSON.stringify({ batch_id: preview.batch_id, sha256: preview.sha256 }))
                }
              >
                {t("confirm")}
              </Button>
            )}
          </div>
        )}
        {drafts.length > 0 && (
          <div>
            <p role="status">{t("drafts", { count: drafts.length })}</p>
            <ul className="mt-1 grid gap-1">
              {drafts.map((id, i) => (
                <li key={id}>
                  <Link
                    className="text-primary underline"
                    href={`/studio/workspace?project=${project}&asset=${id}`}
                  >
                    {t("draft", { number: i + 1 })}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </details>
  );
}
