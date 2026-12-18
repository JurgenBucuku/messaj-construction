import { Eye, Lock, StickyNote } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { addNote } from "@/lib/actions";
import { apiOptional, type Note } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { formatDateTime } from "@/lib/utils";

/**
 * Notes for one record (FR-017). Internal notes are never shown in public APIs; the
 * visibility flag is set explicitly by the author. Edits are audited by the API.
 */
export async function NotesPanel({
  entityType,
  entityId,
}: {
  entityType: Note["entity_type"];
  entityId: string;
}) {
  const me = await getMe();
  if (!can(me, "notes:read")) return null;
  const [t, locale, notes] = await Promise.all([
    getTranslations(),
    getLocale(),
    apiOptional<Note[]>(`/notes?entity_type=${entityType}&entity_id=${entityId}`),
  ]);
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <StickyNote className="size-4" aria-hidden /> {t("notes.title")}
          </CardTitle>
          <CardDescription>{t("notes.hint")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="grid gap-3">
        {(notes ?? []).length === 0 && <p className="text-sm text-muted-foreground">{t("notes.empty")}</p>}
        <ol className="grid gap-2">
          {(notes ?? []).map((n) => (
            <li key={n.id} className="rounded-md border border-border px-3 py-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                <span>
                  {n.author_name ?? "—"} · {formatDateTime(n.created_at, locale)}
                  {n.updated_at !== n.created_at && ` · ${t("notes.edited")}`}
                </span>
                <Badge tone={n.visibility === "INTERNAL" ? "neutral" : "info"}>
                  {n.visibility === "INTERNAL" ? (
                    <Lock className="size-3" aria-hidden />
                  ) : (
                    <Eye className="size-3" aria-hidden />
                  )}
                  {t(`notes.${n.visibility}`)}
                </Badge>
              </div>
              {n.title && <p className="mt-1 text-sm font-bold">{n.title}</p>}
              <p className="mt-1 text-sm whitespace-pre-wrap">{n.body}</p>
            </li>
          ))}
        </ol>
        {can(me, "notes:write") && (
          <ActionForm action={addNote} submitLabel={t("notes.add")} className="border-t border-border pt-3">
            <input type="hidden" name="entity_type" value={entityType} />
            <input type="hidden" name="entity_id" value={entityId} />
            <Field label={t("notes.titleField")}>
              <Input name="title" maxLength={200} />
            </Field>
            <Field label={t("notes.body")} required>
              <Textarea name="body" required minLength={1} maxLength={4000} />
            </Field>
            <Field label={t("notes.visibility")} hint={t("notes.visibilityHint")}>
              <Select name="visibility" defaultValue="INTERNAL">
                <option value="INTERNAL">{t("notes.INTERNAL")}</option>
                <option value="CUSTOMER_VISIBLE">{t("notes.CUSTOMER_VISIBLE")}</option>
              </Select>
            </Field>
          </ActionForm>
        )}
      </CardContent>
    </Card>
  );
}
