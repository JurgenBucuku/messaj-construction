import { Cable, Link2, RefreshCcw, Scale, Send, ShieldCheck, ShieldOff } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { guardSection } from "@/components/no-access";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { DefinitionList, EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { alphaDispatch, alphaReconcile, alphaRequeue, alphaVerify, setAlphaMapping } from "@/lib/actions";
import {
  api,
  type AlphaMapping,
  type AlphaOutboxRow,
  type AlphaRecon,
  type AlphaRun,
  type AlphaStatus,
} from "@/lib/api";
import { formatDateTime, formatEuro } from "@/lib/utils";

const TABS = ["reconciliation", "mappings", "outbox", "runs"] as const;
/** Outbox states a human may act on. Verification is READ-only; requeue never re-sends blindly. */
const VERIFIABLE = new Set(["REMOTE_STATUS_UNKNOWN", "SENT_UNCONFIRMED", "NEEDS_REVIEW"]);
const REQUEUEABLE = new Set(["DEAD", "FAILED", "VERIFIED_NOT_FOUND"]);

/**
 * Alpha accounting integration (FR-022). READ + reconciliation only; WRITE stays disabled
 * unless ALPHA_WRITE_ENABLED=true in a verified test environment. Credentials never reach
 * the browser: the API reports only whether they are configured.
 */
export default async function AlphaPage({ params, searchParams }: PageProps<"/[locale]/alpha">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("alpha");
  if (denied) return denied;
  const sp = await searchParams;
  const tab = typeof sp.tab === "string" && (TABS as readonly string[]).includes(sp.tab) ? sp.tab : TABS[0];
  const issues = sp.issues === "1";

  const [t, st] = await Promise.all([getTranslations(), api<AlphaStatus>("/integrations/alpha/status")]);
  const [recon, mappings, outbox, runs] = await Promise.all([
    tab === "reconciliation"
      ? api<AlphaRecon>(`/integrations/alpha/reconciliation${issues ? "?only_issues=true" : ""}`)
      : null,
    tab === "mappings" ? api<AlphaMapping[]>("/integrations/alpha/mappings") : null,
    tab === "outbox" ? api<AlphaOutboxRow[]>("/integrations/alpha/documents") : null,
    tab === "runs" ? api<AlphaRun[]>("/integrations/alpha/runs") : null,
  ]);
  const outboxTotal = Object.values(st.outbox).reduce((a, n) => a + n, 0);
  const attention =
    (st.outbox.REMOTE_STATUS_UNKNOWN ?? 0) +
    (st.outbox.NEEDS_REVIEW ?? 0) +
    (st.outbox.DEAD ?? 0) +
    (st.outbox.FAILED ?? 0);

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={t("alpha.eyebrow")}
        title={t("alpha.title")}
        description={t("alpha.subtitle")}
        actions={
          <>
            <ActionForm action={alphaReconcile} submitLabel={t("alpha.reconcile")} inline />
            <ActionForm
              action={alphaDispatch}
              submitLabel={t("alpha.dispatch")}
              submitVariant="outline"
              confirm={t("alpha.dispatchConfirm")}
              inline
            />
          </>
        }
      />

      <div
        role="note"
        className="flex items-start gap-3 rounded-xl border border-border bg-muted/50 p-4 text-sm"
      >
        {st.write_enabled ? (
          <ShieldOff className="mt-0.5 size-5 shrink-0 text-destructive" aria-hidden />
        ) : (
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden />
        )}
        <p>{st.write_enabled ? t("alpha.writeOnWarning") : t("alpha.writeOffNotice")}</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={Cable}
          label={t("alpha.mode")}
          value={t(`alpha.modes.${st.mode}`)}
          note={st.connection}
          tone={st.mode === "live" ? "info" : "brand"}
        />
        <StatCard
          icon={st.write_enabled ? ShieldOff : ShieldCheck}
          tone={st.write_enabled ? "danger" : undefined}
          label={t("alpha.writes")}
          value={st.write_enabled ? t("alpha.enabled") : t("alpha.disabled")}
          note={st.credentials_configured ? t("alpha.credentialsSet") : t("alpha.credentialsMissing")}
        />
        <StatCard
          icon={Link2}
          label={t("alpha.mapped")}
          value={String(st.mapped_customers)}
          note={t("alpha.withBalance", { count: st.customers_with_balance })}
        />
        <StatCard
          icon={Send}
          tone={attention ? "warning" : undefined}
          label={t("alpha.outbox")}
          value={String(outboxTotal)}
          note={t("alpha.attention", { count: attention })}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{t("alpha.connection")}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 lg:grid-cols-2">
          <DefinitionList
            items={[
              [t("alpha.host"), st.base_host ?? "—"],
              [t("alpha.capabilities"), st.capabilities.length ? st.capabilities.join(", ") : "—"],
              [
                t("alpha.lastRun"),
                st.last_run
                  ? `${t(`alpha.kinds.${st.last_run.kind}`)} · ${formatDateTime(st.last_run.started_at, locale)}`
                  : "—",
              ],
              [
                t("alpha.lastReconciliation"),
                st.last_reconciliation ? formatDateTime(st.last_reconciliation.started_at, locale) : "—",
              ],
            ]}
          />
          <div className="flex flex-wrap content-start gap-2">
            {Object.entries(st.outbox).map(([k, n]) => (
              <Badge key={k} status={k}>
                {t(`alpha.status.${k}`)}: {n}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>

      <LinkTabs
        label={t("alpha.title")}
        active={tab}
        tabs={TABS.map((k) => ({ key: k, label: t(`alpha.tabs.${k}`), href: `/alpha?tab=${k}` }))}
      />

      {recon && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("alpha.tabs.reconciliation")}</CardTitle>
              <CardDescription>
                {recon.run
                  ? t("alpha.reconRun", { at: formatDateTime(recon.run.started_at, locale) })
                  : t("alpha.reconNever")}
              </CardDescription>
            </div>
            <Link
              href={issues ? "/alpha?tab=reconciliation" : "/alpha?tab=reconciliation&issues=1"}
              className="text-sm font-semibold text-primary hover:underline"
            >
              {issues ? t("alpha.showAll") : t("alpha.onlyIssues")}
            </Link>
          </CardHeader>
          <CardContent>
            {recon.lines.length === 0 ? (
              <EmptyState icon={Scale} title={t("alpha.noLines")} />
            ) : (
              <Table label={t("alpha.tabs.reconciliation")}>
                <THead>
                  <tr>
                    <Th>{t("common.customer")}</Th>
                    <Th>{t("alpha.externalCode")}</Th>
                    <Th className="text-right">{t("alpha.messajBalance")}</Th>
                    <Th className="text-right">{t("alpha.alphaBalance")}</Th>
                    <Th className="text-right">{t("alpha.difference")}</Th>
                    <Th>{t("inventory.status")}</Th>
                  </tr>
                </THead>
                <tbody>
                  {recon.lines.map((l) => (
                    <Tr key={l.customer_id}>
                      <Td>
                        <Link href={`/customers/${l.customer_id}`} className="font-bold hover:text-primary">
                          {l.customer_name}
                        </Link>
                        {l.detail && <p className="text-xs text-muted-foreground">{l.detail}</p>}
                      </Td>
                      <Td className="tabular">{l.external_code ?? "—"}</Td>
                      <Td numeric>{formatEuro(l.messaj_balance, locale)}</Td>
                      <Td numeric>{l.alpha_balance === null ? "—" : formatEuro(l.alpha_balance, locale)}</Td>
                      <Td numeric className="font-bold">
                        {l.difference === null ? "—" : formatEuro(l.difference, locale)}
                      </Td>
                      <Td>
                        <Badge status={l.status}>{t(`alpha.status.${l.status}`)}</Badge>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      {mappings && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("alpha.tabs.mappings")}</CardTitle>
              <CardDescription>{t("alpha.mappingsHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {mappings.length === 0 ? (
              <EmptyState icon={Link2} title={t("alpha.noMappings")} />
            ) : (
              <Table label={t("alpha.tabs.mappings")}>
                <THead>
                  <tr>
                    <Th>{t("common.customer")}</Th>
                    <Th>{t("alpha.reference")}</Th>
                    <Th>{t("alpha.externalCode")}</Th>
                    <Th className="text-right">{t("alpha.messajBalance")}</Th>
                    <Th>{t("alpha.lastSynced")}</Th>
                    <Th />
                  </tr>
                </THead>
                <tbody>
                  {mappings.map((m) => (
                    <Tr key={m.customer_id}>
                      <Td>
                        <Link href={`/customers/${m.customer_id}`} className="font-bold hover:text-primary">
                          {m.customer_name}
                        </Link>
                      </Td>
                      <Td className="tabular">{m.reference_code ?? "—"}</Td>
                      <Td className="tabular">
                        {m.external_code ?? <Badge status="UNMAPPED">{t("alpha.status.UNMAPPED")}</Badge>}
                      </Td>
                      <Td numeric>{formatEuro(m.messaj_balance, locale)}</Td>
                      <Td>{m.last_synced_at ? formatDateTime(m.last_synced_at, locale) : "—"}</Td>
                      <Td className="text-right">
                        <Modal
                          title={t("alpha.setMapping")}
                          description={m.customer_name}
                          trigger={
                            <Button variant="ghost" size="sm">
                              {t("alpha.setMapping")}
                            </Button>
                          }
                        >
                          <ActionForm action={setAlphaMapping} submitLabel={t("common.save")}>
                            <input type="hidden" name="customer_id" value={m.customer_id} />
                            <Field label={t("alpha.externalCode")}>
                              <Input
                                name="external_code"
                                defaultValue={m.external_code ?? ""}
                                maxLength={64}
                              />
                            </Field>
                            <p className="text-xs text-muted-foreground">{t("alpha.mappingClearHint")}</p>
                          </ActionForm>
                        </Modal>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      {outbox && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{t("alpha.tabs.outbox")}</CardTitle>
              <CardDescription>{t("alpha.outboxHint")}</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {outbox.length === 0 ? (
              <EmptyState icon={Send} title={t("alpha.noOutbox")} />
            ) : (
              <Table label={t("alpha.tabs.outbox")}>
                <THead>
                  <tr>
                    <Th>{t("alpha.operation")}</Th>
                    <Th>{t("inventory.status")}</Th>
                    <Th className="text-right">{t("alpha.attempts")}</Th>
                    <Th>{t("alpha.externalId")}</Th>
                    <Th>{t("alpha.created")}</Th>
                    <Th />
                  </tr>
                </THead>
                <tbody>
                  {outbox.map((o) => (
                    <Tr key={o.id}>
                      <Td>
                        <span className="font-bold">{o.operation}</span>
                        <p className="text-xs text-muted-foreground">{o.aggregate_type}</p>
                        {o.last_error && <p className="text-xs text-destructive">{o.last_error}</p>}
                      </Td>
                      <Td>
                        <Badge status={o.status}>{t(`alpha.status.${o.status}`)}</Badge>
                      </Td>
                      <Td numeric>{o.attempts}</Td>
                      <Td className="tabular">{o.external_id ?? "—"}</Td>
                      <Td className="whitespace-nowrap">{formatDateTime(o.created_at, locale)}</Td>
                      <Td className="text-right whitespace-nowrap">
                        {VERIFIABLE.has(o.status) && (
                          <ActionForm
                            action={alphaVerify}
                            submitLabel={t("alpha.verify")}
                            submitVariant="ghost"
                            inline
                          >
                            <input type="hidden" name="id" value={o.id} />
                          </ActionForm>
                        )}
                        {REQUEUEABLE.has(o.status) && (
                          <ActionForm
                            action={alphaRequeue}
                            submitLabel={t("alpha.requeue")}
                            submitVariant="ghost"
                            confirm={t("alpha.requeueConfirm")}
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

      {runs && (
        <Card>
          <CardHeader>
            <CardTitle>{t("alpha.tabs.runs")}</CardTitle>
          </CardHeader>
          <CardContent>
            {runs.length === 0 ? (
              <EmptyState icon={RefreshCcw} title={t("alpha.noRuns")} />
            ) : (
              <Table label={t("alpha.tabs.runs")}>
                <THead>
                  <tr>
                    <Th>{t("alpha.kind")}</Th>
                    <Th>{t("alpha.mode")}</Th>
                    <Th>{t("inventory.status")}</Th>
                    <Th>{t("alpha.started")}</Th>
                    <Th>{t("alpha.counts")}</Th>
                    <Th>{t("alpha.by")}</Th>
                  </tr>
                </THead>
                <tbody>
                  {runs.map((r) => (
                    <Tr key={r.id}>
                      <Td className="font-bold">{t(`alpha.kinds.${r.kind}`)}</Td>
                      <Td>{t(`alpha.modes.${r.mode}`)}</Td>
                      <Td>
                        <Badge status={r.status}>{t(`alpha.status.${r.status}`)}</Badge>
                        {r.error && <p className="text-xs text-destructive">{r.error}</p>}
                      </Td>
                      <Td className="whitespace-nowrap">{formatDateTime(r.started_at, locale)}</Td>
                      <Td className="text-xs text-muted-foreground">
                        {Object.entries(r.counts)
                          .map(([k, n]) => `${k}: ${n}`)
                          .join(" · ") || "—"}
                      </Td>
                      <Td>{r.triggered_by_name ?? "—"}</Td>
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
