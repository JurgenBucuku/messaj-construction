import { History } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { historyChanges, type HistoryEvent } from "@/lib/authoring";
import { formatDateTime } from "@/lib/utils";

/**
 * Change history from the append-only audit log: who, when, what changed (before -> after)
 * and the reason. Used for projects, buildings, floors and units.
 */
export async function HistoryPanel({
  events,
  title,
  labels = {},
}: {
  events: HistoryEvent[];
  title?: string;
  /** entity id -> human label (e.g. unit code), shown instead of the raw id. */
  labels?: Record<string, string>;
}) {
  const [t, locale] = await Promise.all([getTranslations("history"), getLocale()]);
  const field = (k: string) => (t.has(`field.${k}`) ? t(`field.${k}` as never) : k);
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <History className="size-4" aria-hidden /> {title ?? t("title")}
          </CardTitle>
          <CardDescription>{t("hint")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {events.length === 0 ? (
          <EmptyState title={t("empty")} />
        ) : (
          <Table label={title ?? t("title")}>
            <THead>
              <tr>
                <Th>{t("when")}</Th>
                <Th>{t("who")}</Th>
                <Th>{t("what")}</Th>
                <Th>{t("changes")}</Th>
              </tr>
            </THead>
            <tbody>
              {events.map((e) => (
                <Tr key={e.id} data-history={e.action}>
                  <Td className="whitespace-nowrap">{formatDateTime(e.occurred_at, locale)}</Td>
                  <Td>
                    {e.actor_name ?? t("system")}
                    {e.actor_role && (
                      <span className="block text-[11px] text-muted-foreground">{e.actor_role}</span>
                    )}
                  </Td>
                  <Td>
                    <b>{t.has(`action.${e.action}`) ? t(`action.${e.action}` as never) : e.action}</b>{" "}
                    {t.has(`entity.${e.entity_type}`) ? t(`entity.${e.entity_type}` as never) : e.entity_type}{" "}
                    <span className="text-muted-foreground">{labels[e.entity_id] ?? ""}</span>
                    {e.reason && <span className="block text-xs text-muted-foreground">{e.reason}</span>}
                  </Td>
                  <Td>
                    <ul className="grid gap-0.5 text-xs">
                      {historyChanges(e).map((c) => (
                        <li key={c.field}>
                          <span className="font-semibold">{field(c.field)}</span>:{" "}
                          {c.before !== null && (
                            <>
                              <span className="text-muted-foreground line-through">{c.before}</span> →{" "}
                            </>
                          )}
                          {c.after ?? "—"}
                        </li>
                      ))}
                    </ul>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
