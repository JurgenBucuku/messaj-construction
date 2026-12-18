import { CheckCircle2, Hand, Inbox, UserPlus } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { NotesPanel } from "@/components/notes-panel";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { DefinitionList, EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  approveRequest,
  assignRequest,
  claimRequest,
  saveRequestRoute,
  setRequestStatus,
} from "@/lib/actions";
import { api, apiOptional } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { cn, formatDate, formatDateTime } from "@/lib/utils";

type Row = {
  id: string;
  reference: string;
  kind: string;
  status: string;
  customer_id: string | null;
  customer_name: string;
  contact_email: string | null;
  contact_phone: string | null;
  project_code: string | null;
  unit_id: string | null;
  unit_code: string | null;
  preferred_date: string | null;
  preferred_slot: string | null;
  assigned_to_id: string | null;
  assigned_to_name: string | null;
  reservation_id: string | null;
  source: string;
  created_at: string;
};
type Detail = Row & {
  message: string | null;
  proposed_price_per_m2: string | null;
  proposed_due_date: string | null;
  decision_note: string | null;
  consent_at: string | null;
  unit_status: string | null;
  can_approve: boolean;
  can_assign: boolean;
  events: {
    action: string;
    from_status: string | null;
    to_status: string | null;
    note: string | null;
    actor_name: string | null;
    created_at: string;
  }[];
};
type Assignee = { id: string; full_name: string; role: string };

const SCOPES = ["open", "mine", "unassigned", "all"] as const;
const KINDS = [
  "RESERVATION",
  "INFORMATION",
  "VISIT",
  "FOLLOW_UP",
  "DESIGN_CHANGE",
  "CONTACT",
  "FINANCIAL",
  "CONTRACT_DOCUMENT",
  "ACCOUNT_SUPPORT",
] as const;
const OPEN = ["NEW", "ASSIGNED", "IN_PROGRESS", "PENDING_APPROVAL"];
const MANUAL = ["IN_PROGRESS", "PENDING_APPROVAL", "REJECTED", "CLOSED"];

/**
 * Customer Requests (staff). Managers see and assign everything; agents see their own plus
 * the shared queue; finance and architects only what is assigned to them (enforced by the API).
 * Approving a reservation request is the only step that changes inventory.
 */
export default async function RequestsPage({ params, searchParams }: PageProps<"/[locale]/requests">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("requests");
  if (denied) return denied;
  const sp = await searchParams;
  const scope = (SCOPES as readonly string[]).includes(String(sp.scope)) ? String(sp.scope) : "open";
  const kind = (KINDS as readonly string[]).includes(String(sp.kind)) ? String(sp.kind) : "";
  const selected = typeof sp.id === "string" && /^[0-9a-f-]{36}$/i.test(sp.id) ? sp.id : null;

  const q = new URLSearchParams();
  if (scope === "mine" || scope === "unassigned") q.set("scope", scope);
  if (OPEN.includes(String(sp.status))) q.set("status_filter", String(sp.status));
  else if (scope === "open") OPEN.forEach((s) => q.append("status_filter", s));
  if (kind) q.set("kind", kind);
  const [t, me, rows] = await Promise.all([getTranslations(), getMe(), api<Row[]>(`/requests?${q}`)]);
  const canAssign = can(me, "requests:assign");
  const [detail, assignees, projects, routes] = await Promise.all([
    selected ? apiOptional<Detail>(`/requests/${selected}`) : null,
    canAssign ? api<Assignee[]>("/requests/assignees") : ([] as Assignee[]),
    canAssign ? api<{ id: string; code: string }[]>("/projects") : [],
    canAssign
      ? api<{ kind: string; project_id: string | null; recipient_id: string; auto_assign: boolean }[]>(
          "/requests/routing",
        )
      : [],
  ]);
  const link = (o: Record<string, string>) => {
    const p = new URLSearchParams({ ...(scope !== "open" && { scope }), ...(kind && { kind }), ...o });
    return `/requests${p.size ? `?${p}` : ""}`;
  };
  const tr = (k: string) => t(`requests.${k}`);
  const count = (s: string) => rows.filter((r) => r.status === s).length;

  return (
    <div className="grid gap-6">
      <PageHeader eyebrow={t("nav.requests")} title={tr("title")} description={tr("subtitle")} />
      {canAssign && (
        <details className="rounded-xl border border-border bg-card p-4">
          <summary className="cursor-pointer font-semibold">{tr("routing")}</summary>
          <ul className="my-3 text-sm">
            {routes.map((rule) => (
              <li key={String(rule.project_id) + rule.kind}>
                {projects.find((p) => p.id === rule.project_id)?.code ?? tr("allProjects")} ·{" "}
                {tr(`kinds.${rule.kind}`)} · {assignees.find((a) => a.id === rule.recipient_id)?.full_name} ·{" "}
                {rule.auto_assign ? tr("autoAssign") : tr("notifyOnly")}
              </li>
            ))}
          </ul>
          <ActionForm action={saveRequestRoute} submitLabel={tr("saveRoute")}>
            <Field label={t("nav.projects")}>
              <Lookup
                name="project_id"
                defaultValue=""
                emptyOption={tr("allProjects")}
                options={projects.map((p) => ({ value: p.id, label: p.code }))}
              />
            </Field>
            <Field label={tr("kind")}>
              <Select name="kind">
                {KINDS.filter(
                  (k) => me.role === "ADMIN" || !["FINANCIAL", "ACCOUNT_SUPPORT"].includes(k),
                ).map((k) => (
                  <option key={k} value={k}>
                    {tr(`kinds.${k}`)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={tr("assignee")}>
              <Lookup
                name="recipient_id"
                required
                defaultValue={assignees[0]?.id ?? ""}
                options={assignees.map((a) => ({
                  value: a.id,
                  label: a.full_name,
                  description: t(`roles.${a.role}`),
                }))}
              />
            </Field>
            <label>
              <input type="checkbox" name="auto_assign" /> {tr("autoAssign")}
            </label>
          </ActionForm>
        </details>
      )}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={Inbox} label={tr("statuses.NEW")} value={count("NEW")} />
        <StatCard icon={UserPlus} tone="info" label={tr("statuses.ASSIGNED")} value={count("ASSIGNED")} />
        <StatCard icon={Hand} tone="info" label={tr("statuses.IN_PROGRESS")} value={count("IN_PROGRESS")} />
        <StatCard
          icon={CheckCircle2}
          tone="warning"
          label={tr("statuses.PENDING_APPROVAL")}
          value={count("PENDING_APPROVAL")}
        />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <LinkTabs
          label={tr("scope")}
          active={scope}
          tabs={SCOPES.map((s) => ({ key: s, label: tr(`scopes.${s}`), href: link({ scope: s }) }))}
        />
        <nav aria-label={tr("kind")} className="flex flex-wrap gap-1.5">
          {["", ...KINDS].map((k) => (
            <Link
              key={k || "all"}
              href={link({ kind: k })}
              aria-current={k === kind ? "true" : undefined}
              className={cn(
                "rounded-full border px-3 py-1 text-xs font-semibold",
                k === kind ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
              )}
            >
              {k ? tr(`kinds.${k}`) : tr("allKinds")}
            </Link>
          ))}
        </nav>
      </div>

      <div className={cn("grid gap-6", detail && "xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]")}>
        <div className="min-w-0">
          {rows.length === 0 ? (
            <EmptyState icon={Inbox} title={tr("empty")} />
          ) : (
            <Table label={tr("title")}>
              <THead>
                <tr>
                  <Th>{tr("reference")}</Th>
                  <Th>{tr("kind")}</Th>
                  <Th>{tr("customer")}</Th>
                  <Th>{tr("unit")}</Th>
                  <Th>{tr("assignee")}</Th>
                  <Th>{tr("statusLabel")}</Th>
                  <Th>{tr("created")}</Th>
                </tr>
              </THead>
              <tbody>
                {rows.map((r) => (
                  <Tr key={r.id} className={cn(r.id === selected && "bg-secondary/40")}>
                    <Td>
                      <Link
                        href={link({ id: r.id })}
                        className="font-mono text-xs font-semibold text-primary hover:underline dark:text-secondary-foreground"
                      >
                        {r.reference}
                      </Link>
                    </Td>
                    <Td>{tr(`kinds.${r.kind}`)}</Td>
                    <Td>{r.customer_name}</Td>
                    <Td>{r.unit_code ?? r.project_code ?? "—"}</Td>
                    <Td>
                      {r.assigned_to_name ?? <span className="text-muted-foreground">{tr("queue")}</span>}
                    </Td>
                    <Td>
                      <Badge status={r.status}>{tr(`statuses.${r.status}`)}</Badge>
                    </Td>
                    <Td>{formatDate(r.created_at, locale)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </div>

        {detail && (
          <div className="grid content-start gap-4">
            <Card>
              <CardHeader>
                <div className="flex w-full flex-wrap items-center justify-between gap-2">
                  <CardTitle>
                    {tr(`kinds.${detail.kind}`)} ·{" "}
                    <span className="font-mono text-sm">{detail.reference}</span>
                  </CardTitle>
                  <Badge status={detail.status}>{tr(`statuses.${detail.status}`)}</Badge>
                </div>
              </CardHeader>
              <CardContent className="grid gap-4">
                <DefinitionList
                  items={[
                    [
                      tr("customer"),
                      detail.customer_id ? (
                        <Link
                          href={`/customers/${detail.customer_id}`}
                          className="font-semibold hover:underline"
                        >
                          {detail.customer_name}
                        </Link>
                      ) : (
                        detail.customer_name
                      ),
                    ],
                    [
                      tr("contact"),
                      [detail.contact_email, detail.contact_phone].filter(Boolean).join(" · ") || "—",
                    ],
                    [
                      tr("unit"),
                      detail.unit_code
                        ? `${detail.unit_code}${detail.unit_status ? ` (${t(`status.${detail.unit_status}`)})` : ""}`
                        : (detail.project_code ?? "—"),
                    ],
                    [
                      tr("preferredDate"),
                      detail.preferred_date
                        ? `${formatDate(detail.preferred_date, locale)}${detail.preferred_slot ? ` · ${tr(`slots.${detail.preferred_slot}`)}` : ""}`
                        : "—",
                    ],
                    [tr("source"), tr(`sources.${detail.source}`)],
                    [tr("assignee"), detail.assigned_to_name ?? tr("queue")],
                    [tr("consent"), detail.consent_at ? formatDateTime(detail.consent_at, locale) : "—"],
                  ]}
                />
                {detail.message && (
                  <p className="rounded-md bg-muted/60 p-3 text-sm whitespace-pre-wrap">{detail.message}</p>
                )}
                {detail.reservation_id && (
                  <Link
                    href="/reservations"
                    className="text-sm font-semibold text-primary hover:underline dark:text-secondary-foreground"
                  >
                    {tr("openReservation")}
                  </Link>
                )}
                {detail.decision_note && (
                  <p className="text-xs text-muted-foreground">
                    {tr("decisionNote")}: {detail.decision_note}
                  </p>
                )}

                {OPEN.includes(detail.status) && (
                  <div className="grid gap-4 border-t border-border pt-4">
                    {(!detail.assigned_to_id ||
                      (detail.assigned_to_id === me.id && detail.status === "NEW")) &&
                      can(me, "requests:handle") && (
                        <ActionForm action={claimRequest} submitLabel={tr("claim")} submitVariant="outline">
                          <input type="hidden" name="id" value={detail.id} />
                        </ActionForm>
                      )}
                    {detail.can_assign && (
                      <ActionForm action={assignRequest} submitLabel={tr("assign")} submitVariant="outline">
                        <input type="hidden" name="id" value={detail.id} />
                        <Field label={tr("assignee")}>
                          <Lookup
                            name="user_id"
                            required
                            defaultValue={detail.assigned_to_id ?? ""}
                            placeholder="—"
                            options={assignees
                              .filter((a) => detail.kind === "DESIGN_CHANGE" || a.role !== "ARCHITECT")
                              .map((a) => ({
                                value: a.id,
                                label: a.full_name,
                                description: t(`roles.${a.role}`),
                              }))}
                          />
                        </Field>
                      </ActionForm>
                    )}
                    {can(me, "requests:handle") && (
                      <ActionForm
                        action={setRequestStatus}
                        submitLabel={tr("updateStatus")}
                        submitVariant="outline"
                      >
                        <input type="hidden" name="id" value={detail.id} />
                        <Field label={tr("newStatus")}>
                          <Select name="status" required defaultValue="">
                            <option value="" disabled>
                              —
                            </option>
                            {MANUAL.filter(
                              (s) =>
                                s !== detail.status &&
                                (s !== "PENDING_APPROVAL" || detail.status === "IN_PROGRESS") &&
                                (s !== "IN_PROGRESS" ||
                                  ["ASSIGNED", "PENDING_APPROVAL"].includes(detail.status)),
                            ).map((s) => (
                              <option key={s} value={s}>
                                {tr(`statuses.${s}`)}
                              </option>
                            ))}
                          </Select>
                        </Field>
                        {detail.kind === "RESERVATION" && detail.status === "IN_PROGRESS" && (
                          <>
                            <Field label={tr("negotiated")}>
                              <Input name="proposed_price_per_m2" type="number" step="0.01" min="0.01" />
                            </Field>
                            <Field label={tr("bankDue")}>
                              <Input name="proposed_due_date" type="date" />
                            </Field>
                          </>
                        )}
                        <Field label={tr("note")}>
                          <Textarea name="note" rows={2} maxLength={2000} />
                        </Field>
                      </ActionForm>
                    )}
                    {detail.can_approve && detail.status === "PENDING_APPROVAL" && (
                      <ActionForm
                        action={approveRequest}
                        submitLabel={tr("approve")}
                        confirm={tr("approveConfirm")}
                      >
                        <input type="hidden" name="id" value={detail.id} />
                        {detail.kind === "RESERVATION" && (
                          <div className="grid gap-3 sm:grid-cols-2">
                            <Field label={tr("days")} hint={tr("daysHint")}>
                              <Input name="days" type="number" min={1} max={60} />
                            </Field>
                            <Field label={tr("negotiated")} hint={tr("negotiatedHint")}>
                              <span>
                                {detail.proposed_price_per_m2} EUR/m² · {tr("bankDue")}{" "}
                                {detail.proposed_due_date}
                              </span>
                            </Field>
                          </div>
                        )}
                        <Field label={tr("note")}>
                          <Textarea name="note" rows={2} maxLength={2000} />
                        </Field>
                        <p className="text-[11px] text-muted-foreground">
                          {detail.kind === "RESERVATION" ? tr("approveReservationNote") : tr("approveNote")}
                        </p>
                      </ActionForm>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>{tr("history")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ol className="grid gap-2 text-sm">
                  {detail.events.map((e, i) => (
                    <li key={i} className="border-l-2 border-border pl-3">
                      <b>{tr(`events.${e.action}`)}</b>
                      {e.to_status && ` → ${tr(`statuses.${e.to_status}`)}`}
                      <span className="block text-[11px] text-muted-foreground">
                        {e.actor_name ?? tr("system")} · {formatDateTime(e.created_at, locale)}
                      </span>
                      {e.note && <span className="block text-xs">{e.note}</span>}
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
            <NotesPanel entityType="request" entityId={detail.id} />
          </div>
        )}
      </div>
    </div>
  );
}
