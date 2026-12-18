import { Link } from "@/i18n/navigation";
import { History, PlugZap, RotateCcw, ShieldCheck, UserCog, UserPlus } from "lucide-react";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, FieldRow, Input, Select } from "@/components/ui/form";
import { EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { createUser, retryOutbox, updateUser, updateUserAccess } from "@/lib/actions";
import { api, type AuditEvent, type OutboxItem, type Project, type Unit, type UserAccount } from "@/lib/api";
import { ROLES } from "@/lib/rbac";
import { getMe } from "@/lib/session";
import { formatDateTime, localized } from "@/lib/utils";

const TABS = ["users", "audit", "integrations"] as const;

export default async function AdminPage({ params, searchParams }: PageProps<"/[locale]/admin">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("admin");
  if (denied) return denied;
  const sp = await searchParams;
  const tab = TABS.find((x) => x === sp.tab) ?? "users";
  const [t, me] = await Promise.all([getTranslations(), getMe()]);
  const [users, audit, outbox, summary] = await Promise.all([
    api<UserAccount[]>("/users"),
    tab === "audit" ? api<AuditEvent[]>("/audit-events?limit=200") : Promise.resolve([]),
    tab === "integrations" ? api<OutboxItem[]>("/integrations/outbox") : Promise.resolve([]),
    api<Record<string, number>>("/integrations/outbox/summary"),
  ]);
  const selected =
    tab === "users"
      ? users.find((u) => u.id === sp.access && u.role !== "ADMIN" && u.role !== "CUSTOMER")
      : null;
  const [grants, projects, units] = selected
    ? await Promise.all([
        api<{ restricted: boolean; project_ids: string[]; unit_ids: string[] }>(
          `/users/${selected.id}/projects`,
        ),
        api<Project[]>("/projects"),
        api<Unit[]>("/units"),
      ])
    : ([null, [], []] as const);
  const names = Object.fromEntries(users.map((u) => [u.id, u.full_name]));

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader eyebrow={t("admin.eyebrow")} title={t("admin.title")} description={t("admin.subtitle")} />
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard
          icon={UserCog}
          label={t("admin.activeUsers")}
          value={users.filter((u) => u.is_active).length}
          note={t("admin.totalUsers", { count: users.length })}
        />
        <StatCard
          icon={PlugZap}
          tone="info"
          label={t("admin.outboxPending")}
          value={(summary.PENDING ?? 0) + (summary.FAILED ?? 0)}
          note={t("admin.outboxSent", { count: summary.SENT ?? 0 })}
        />
        <StatCard icon={ShieldCheck} tone="warning" label={t("admin.outboxDead")} value={summary.DEAD ?? 0} />
      </div>
      <LinkTabs
        label={t("admin.title")}
        active={tab}
        tabs={TABS.map((k) => ({ key: k, label: t(`admin.tab.${k}`), href: `/admin?tab=${k}` }))}
      />

      {selected && grants && (
        <Card>
          <CardContent className="grid gap-4 pt-5">
            <h2 className="font-display text-xl">
              {t("admin.propertyAccess")} · {selected.full_name}
            </h2>
            <p className="text-sm text-muted-foreground">{t("admin.assignmentHelp")}</p>
            <ActionForm key={selected.id} action={updateUserAccess} submitLabel={t("common.save")}>
              <input type="hidden" name="id" value={selected.id} />
              <Field label={t("admin.propertyAccess")}>
                <Select name="scope" defaultValue={grants.restricted ? "restricted" : "all"}>
                  {selected.role !== "ENGINEER" && selected.role !== "SITE_ARCHITECT" && (
                    <option value="all">{t("inventory.allProjects")}</option>
                  )}
                  <option value="restricted">{t("admin.onlyAssignments")}</option>
                </Select>
              </Field>
              <Field label={t("admin.assignedProjects")}>
                <Select name="project_ids" multiple size={6} defaultValue={grants.project_ids}>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} · {localized(p.name, locale)}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t("admin.assignedUnits")}>
                <Select name="unit_ids" multiple size={8} defaultValue={grants.unit_ids}>
                  {units.map((u) => (
                    <option key={u.id} value={u.id}>
                      {[u.project_code, u.building_code, u.entrance_code, u.floor_level, u.code]
                        .filter((part) => part != null && part !== "")
                        .join(" · ")}
                    </option>
                  ))}
                </Select>
              </Field>
            </ActionForm>
          </CardContent>
        </Card>
      )}

      {tab === "users" && (
        <Card>
          <CardContent className="grid gap-4 pt-5">
            <div className="flex justify-end">
              <Modal
                title={t("admin.newUser")}
                trigger={
                  <Button size="sm">
                    <UserPlus aria-hidden /> {t("admin.newUser")}
                  </Button>
                }
              >
                <ActionForm action={createUser} submitLabel={t("common.save")}>
                  <FieldRow>
                    <Field label={t("admin.fullName")} required>
                      <Input name="full_name" required minLength={2} />
                    </Field>
                    <Field label={t("customers.email")} required>
                      <Input name="email" type="email" required autoComplete="off" />
                    </Field>
                  </FieldRow>
                  <FieldRow>
                    <Field label={t("admin.role")} required>
                      <Select name="role" defaultValue="SALES_AGENT">
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {t(`roles.${r}`)}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label={t("customers.language")}>
                      <Select name="locale" defaultValue="sq">
                        <option value="sq">Shqip</option>
                        <option value="en">English</option>
                      </Select>
                    </Field>
                  </FieldRow>
                  <Field label={t("admin.password")} required hint={t("admin.passwordHint")}>
                    <Input
                      name="password"
                      type="password"
                      required
                      minLength={10}
                      autoComplete="new-password"
                    />
                  </Field>
                </ActionForm>
              </Modal>
            </div>
            <Table label={t("admin.tab.users")}>
              <THead>
                <tr>
                  <Th>{t("admin.fullName")}</Th>
                  <Th>{t("admin.role")}</Th>
                  <Th>{t("common.status")}</Th>
                  <Th>{t("customers.since")}</Th>
                  <Th className="sr-only">{t("common.actions")}</Th>
                </tr>
              </THead>
              <tbody>
                {users.map((u) => (
                  <Tr key={u.id}>
                    <Td>
                      <b className="block">{u.full_name}</b>
                      <span className="text-[11px] text-muted-foreground">{u.email}</span>
                    </Td>
                    <Td>{t(`roles.${u.role}`)}</Td>
                    <Td>
                      <Badge tone={u.is_active ? "success" : "neutral"}>
                        {u.is_active ? t("admin.active") : t("admin.inactive")}
                      </Badge>
                    </Td>
                    <Td className="text-muted-foreground">{formatDateTime(u.created_at, locale)}</Td>
                    <Td className="text-right">
                      {u.role !== "ADMIN" && u.role !== "CUSTOMER" && (
                        <Link href={`/admin?access=${u.id}`} className="px-2 text-sm text-primary">
                          {t("admin.propertyAccess")}
                        </Link>
                      )}
                      <Modal
                        title={t("admin.editUser")}
                        description={u.email}
                        trigger={
                          <Button size="sm" variant="ghost">
                            {t("common.edit")}
                          </Button>
                        }
                      >
                        <ActionForm action={updateUser} submitLabel={t("common.save")}>
                          <input type="hidden" name="id" value={u.id} />
                          <Field label={t("admin.fullName")}>
                            <Input name="full_name" defaultValue={u.full_name} minLength={2} />
                          </Field>
                          <FieldRow>
                            <Field label={t("admin.role")}>
                              <Select name="role" defaultValue={u.role} disabled={u.id === me.id}>
                                {ROLES.map((r) => (
                                  <option key={r} value={r}>
                                    {t(`roles.${r}`)}
                                  </option>
                                ))}
                              </Select>
                            </Field>
                            <Field label={t("common.status")}>
                              <Select
                                name="is_active"
                                defaultValue={String(u.is_active)}
                                disabled={u.id === me.id}
                              >
                                <option value="true">{t("admin.active")}</option>
                                <option value="false">{t("admin.inactive")}</option>
                              </Select>
                            </Field>
                          </FieldRow>
                          <Field label={t("admin.newPassword")} hint={t("admin.passwordHint")}>
                            <Input
                              name="password"
                              type="password"
                              minLength={10}
                              autoComplete="new-password"
                            />
                          </Field>
                        </ActionForm>
                      </Modal>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      )}

      {tab === "audit" &&
        (audit.length === 0 ? (
          <EmptyState icon={History} title={t("admin.noAudit")} />
        ) : (
          <Table label={t("admin.tab.audit")}>
            <THead>
              <tr>
                <Th>{t("admin.when")}</Th>
                <Th>{t("admin.who")}</Th>
                <Th>{t("admin.action")}</Th>
                <Th>{t("admin.entity")}</Th>
                <Th>{t("admin.change")}</Th>
                <Th>{t("common.reason")}</Th>
              </tr>
            </THead>
            <tbody>
              {audit.map((e) => (
                <Tr key={e.id}>
                  <Td className="whitespace-nowrap text-muted-foreground">
                    {formatDateTime(e.occurred_at, locale)}
                  </Td>
                  <Td>
                    {(e.actor_id && names[e.actor_id]) ?? t("admin.system")}
                    {e.actor_role && (
                      <span className="block text-[11px] text-muted-foreground">
                        {t(`roles.${e.actor_role}` as never)}
                      </span>
                    )}
                  </Td>
                  <Td>
                    <Badge
                      tone={
                        e.action === "delete" || e.action.includes("cancel")
                          ? "danger"
                          : e.action === "create"
                            ? "success"
                            : "info"
                      }
                    >
                      {e.action}
                    </Badge>
                  </Td>
                  <Td>
                    <span className="font-medium">{e.entity_type}</span>
                    <span className="block font-mono text-[10px] text-muted-foreground">
                      {e.entity_id.slice(0, 8)}
                    </span>
                  </Td>
                  <Td className="max-w-80">
                    <code className="line-clamp-2 font-mono text-[11px] break-all text-muted-foreground">
                      {e.after
                        ? Object.entries(e.after)
                            .slice(0, 4)
                            .map(
                              ([k, v]) =>
                                `${k}: ${e.before?.[k] !== undefined ? `${String(e.before[k])} → ` : ""}${String(v)}`,
                            )
                            .join(" · ")
                        : "—"}
                    </code>
                  </Td>
                  <Td className="max-w-56 text-xs">{e.reason ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        ))}

      {tab === "integrations" && (
        <Card>
          <CardContent className="grid gap-4 pt-5">
            <p className="rounded-md bg-info-soft px-4 py-3 text-sm text-info">{t("admin.alphaNote")}</p>
            {outbox.length === 0 ? (
              <EmptyState icon={PlugZap} title={t("admin.outboxEmpty")} />
            ) : (
              <Table label={t("admin.tab.integrations")}>
                <THead>
                  <tr>
                    <Th>{t("admin.when")}</Th>
                    <Th>{t("admin.operation")}</Th>
                    <Th>{t("admin.entity")}</Th>
                    <Th>{t("common.status")}</Th>
                    <Th className="text-right">{t("admin.attempts")}</Th>
                    <Th>{t("admin.error")}</Th>
                    <Th className="sr-only">{t("common.actions")}</Th>
                  </tr>
                </THead>
                <tbody>
                  {outbox.map((o) => (
                    <Tr key={o.id}>
                      <Td className="whitespace-nowrap text-muted-foreground">
                        {formatDateTime(o.created_at, locale)}
                      </Td>
                      <Td className="font-mono text-xs">{o.operation}</Td>
                      <Td>{o.aggregate_type}</Td>
                      <Td>
                        <Badge status={o.status}>{o.status}</Badge>
                      </Td>
                      <Td numeric>{o.attempts}</Td>
                      <Td className="max-w-64 truncate text-xs text-muted-foreground">
                        {o.last_error ?? "—"}
                      </Td>
                      <Td className="text-right">
                        {(o.status === "FAILED" || o.status === "DEAD") && (
                          <ActionForm
                            action={retryOutbox}
                            submitLabel={
                              <>
                                <RotateCcw aria-hidden /> {t("admin.retry")}
                              </>
                            }
                            submitVariant="ghost"
                            inline
                          >
                            <input type="hidden" name="id" value={o.id} />
                          </ActionForm>
                        )}
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
