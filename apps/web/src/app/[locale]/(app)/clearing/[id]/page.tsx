import { Ban, FilePlus2, Gavel, HandCoins, Send, Undo2 } from "lucide-react";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ContractActions } from "@/components/contract-actions";
import { DocumentsPanel } from "@/components/documents-panel";
import { guardSection } from "@/components/no-access";
import { NotesPanel } from "@/components/notes-panel";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldRow, Input, Select, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { DefinitionList, PageHeader, StatCard } from "@/components/ui/layout";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import {
  cancelClearing,
  clearingContract,
  decideClearing,
  recordClearingSettlement,
  reverseClearingSettlement,
  submitClearing,
} from "@/lib/actions";
import { api, ApiError, type ClearingDetail, type ContractRow } from "@/lib/api";
import { can, getMe } from "@/lib/session";
import { cn, formatDate, formatEuro, todayIso } from "@/lib/utils";

export default async function ClearingDetailPage({ params }: PageProps<"/[locale]/clearing/[id]">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("clearing");
  if (denied) return denied;
  let a: ClearingDetail;
  try {
    a = await api<ClearingDetail>(`/clearing-agreements/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const [t, me] = await Promise.all([getTranslations(), getMe()]);
  const contracts = a.contracts.length
    ? await api<ContractRow[]>(`/contracts?contract_type=CLEARING&q=${encodeURIComponent(a.number)}`).catch(
        () => [],
      )
    : [];
  const settleable = ["ACTIVE", "PARTIALLY_SETTLED"].includes(a.status);
  const T = a.totals;

  return (
    <div className="bn-enter grid gap-6">
      <PageHeader
        eyebrow={`${t("clearing.eyebrow")} · ${a.project_code}`}
        title={`${a.number} · ${a.partner_name}`}
        description={
          <>
            <Badge status={a.status}>{t(`status.${a.status}`)}</Badge> {formatDate(a.agreement_date, locale)}
            {a.expected_completion && ` → ${formatDate(a.expected_completion, locale)}`}
          </>
        }
        back={{ href: "/clearing", label: t("clearing.title") }}
        actions={
          <>
            {a.status === "DRAFT" && can(me, "clearing:write") && (
              <ActionForm
                inline
                action={submitClearing}
                submitLabel={
                  <>
                    <Send aria-hidden /> {t("clearing.submit")}
                  </>
                }
              >
                <input type="hidden" name="id" value={a.id} />
              </ActionForm>
            )}
            {a.status === "PENDING_APPROVAL" && can(me, "clearing:approve") && (
              <Modal
                title={t("clearing.decide")}
                description={a.number}
                trigger={
                  <Button size="sm" variant="soft">
                    <Gavel aria-hidden /> {t("clearing.decide")}
                  </Button>
                }
              >
                <ActionForm action={decideClearing} submitLabel={t("common.confirm")}>
                  <input type="hidden" name="id" value={a.id} />
                  <p className="text-xs text-muted-foreground">{t("terms.fourEyes")}</p>
                  <Field label={t("terms.decision")} required>
                    <Select name="decision" defaultValue="approve">
                      <option value="approve">{t("terms.approve")}</option>
                      <option value="reject">{t("terms.reject")}</option>
                    </Select>
                  </Field>
                  <Field label={t("payment.note")}>
                    <Textarea name="note" maxLength={1000} />
                  </Field>
                </ActionForm>
              </Modal>
            )}
            {a.status !== "CANCELLED" && can(me, "clearing:write") && (
              <Modal
                title={t("clearing.contract")}
                description={a.number}
                trigger={
                  <Button size="sm" variant="outline">
                    <FilePlus2 aria-hidden /> {t("clearing.contract")}
                  </Button>
                }
              >
                <ActionForm action={clearingContract} submitLabel={t("sales.generateContract")}>
                  <input type="hidden" name="id" value={a.id} />
                  <Field label={t("sales.contractLanguage")}>
                    <Select name="locale" defaultValue={locale}>
                      <option value="sq">Shqip</option>
                      <option value="en">English</option>
                    </Select>
                  </Field>
                </ActionForm>
              </Modal>
            )}
            {["DRAFT", "PENDING_APPROVAL", "ACTIVE"].includes(a.status) && can(me, "clearing:write") && (
              <Modal
                title={t("clearing.cancel")}
                description={a.number}
                trigger={
                  <Button size="sm" variant="destructive-soft">
                    <Ban aria-hidden /> {t("clearing.cancel")}
                  </Button>
                }
              >
                <ActionForm
                  action={cancelClearing}
                  submitLabel={t("clearing.cancel")}
                  submitVariant="destructive"
                >
                  <input type="hidden" name="id" value={a.id} />
                  <p className="text-sm text-muted-foreground">{t("clearing.cancelHint")}</p>
                  <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                    <Textarea name="reason" required minLength={3} />
                  </Field>
                </ActionForm>
              </Modal>
            )}
          </>
        }
      />

      {a.cancel_reason && (
        <p role="status" className="rounded-md border border-border bg-muted px-4 py-3 text-sm">
          <b>{t("clearing.cancelled")}</b> {a.cancel_reason}
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label={t("clearing.propertyValue")} value={formatEuro(T.property_value, locale)} />
        <StatCard
          tone="info"
          label={t("clearing.compensationValue")}
          value={formatEuro(T.compensation_value, locale)}
        />
        <StatCard
          tone={Number(T.difference) < 0 ? "danger" : "brand"}
          label={t("clearing.difference")}
          value={formatEuro(T.difference, locale)}
          note={
            Number(T.difference) > 0
              ? t("clearing.partnerPays")
              : Number(T.difference) < 0
                ? t("clearing.messajPays")
                : t("clearing.balanced")
          }
        />
        <StatCard
          tone="warning"
          label={t("clearing.compensationRemaining")}
          value={formatEuro(T.compensation_remaining, locale)}
          note={`${t("clearing.differenceRemaining")}: ${formatEuro(T.difference_remaining, locale)}`}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("clearing.units")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Table label={t("clearing.units")}>
              <THead>
                <tr>
                  <Th>{t("inventory.unit")}</Th>
                  <Th className="text-right">{t("clearing.agreedValue")}</Th>
                  <Th>{t("common.status")}</Th>
                </tr>
              </THead>
              <tbody>
                {a.units.map((u) => (
                  <Tr key={u.id}>
                    <Td>
                      <Link href={`/inventory/${u.unit_id}`} className="font-bold hover:text-primary">
                        {u.unit_code}
                      </Link>
                    </Td>
                    <Td numeric>{formatEuro(u.agreed_value, locale)}</Td>
                    <Td className="text-xs">
                      {u.released_at
                        ? `${t("clearing.released")} ${formatDate(u.released_at, locale)}`
                        : t("clearing.held")}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("clearing.items")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Table label={t("clearing.items")}>
              <THead>
                <tr>
                  <Th>{t("clearing.category")}</Th>
                  <Th>{t("clearing.itemDescription")}</Th>
                  <Th className="text-right">{t("clearing.agreedValue")}</Th>
                </tr>
              </THead>
              <tbody>
                {a.items.map((i) => (
                  <Tr key={i.id}>
                    <Td className="text-xs">{t(`clearing.categories.${i.category}`)}</Td>
                    <Td>{i.description}</Td>
                    <Td numeric>{formatEuro(i.agreed_value, locale)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>{t("clearing.settlements")}</CardTitle>
            <CardDescription>{t("clearing.settlementsHint")}</CardDescription>
          </div>
          {settleable && can(me, "clearing:settle") && (
            <Modal
              title={t("clearing.recordSettlement")}
              description={a.number}
              trigger={
                <Button size="sm">
                  <HandCoins aria-hidden /> {t("clearing.recordSettlement")}
                </Button>
              }
            >
              <ActionForm
                action={recordClearingSettlement}
                submitLabel={t("clearing.recordSettlement")}
                idempotent
              >
                <input type="hidden" name="id" value={a.id} />
                <FieldRow>
                  <Field label={t("clearing.kind")} required>
                    <Select name="kind" defaultValue="COMPENSATION">
                      <option value="COMPENSATION">{t("status.COMPENSATION")}</option>
                      <option value="DIFFERENCE_PAYMENT">{t("status.DIFFERENCE_PAYMENT")}</option>
                    </Select>
                  </Field>
                  <Field label={t("payment.amount")} required>
                    <Input name="amount" type="number" min={0.01} step="0.01" required />
                  </Field>
                </FieldRow>
                <FieldRow>
                  <Field label={t("clearing.settledOn")} required>
                    <Input
                      name="settled_on"
                      type="date"
                      required
                      defaultValue={todayIso()}
                      max={todayIso()}
                    />
                  </Field>
                  <Field label={t("clearing.item")}>
                    <Lookup
                      name="item_id"
                      defaultValue=""
                      emptyOption="—"
                      options={a.items.map((i) => ({ value: i.id, label: i.description }))}
                    />
                  </Field>
                </FieldRow>
                <FieldRow>
                  <Field label={t("sales.method")} hint={t("clearing.methodHint")}>
                    <Select name="method" defaultValue="">
                      <option value="">—</option>
                      <option value="BANK">{t("payment.BANK")}</option>
                      <option value="CASH">{t("payment.CASH")}</option>
                    </Select>
                  </Field>
                  <Field label={t("clearing.reference")}>
                    <Input name="reference" maxLength={128} />
                  </Field>
                </FieldRow>
                <Field label={t("payment.note")}>
                  <Textarea name="note" maxLength={1000} />
                </Field>
              </ActionForm>
            </Modal>
          )}
        </CardHeader>
        <CardContent>
          {a.settlements.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("clearing.noSettlements")}</p>
          ) : (
            <Table label={t("clearing.settlements")}>
              <THead>
                <tr>
                  <Th>{t("clearing.settledOn")}</Th>
                  <Th>{t("clearing.kind")}</Th>
                  <Th>{t("clearing.reference")}</Th>
                  <Th className="text-right">{t("payment.amount")}</Th>
                  <Th>{t("payment.recordedBy")}</Th>
                  <Th className="sr-only">{t("common.actions")}</Th>
                </tr>
              </THead>
              <tbody>
                {a.settlements.map((st) => (
                  <Tr key={st.id} className={cn(st.reversed && "opacity-55")}>
                    <Td className="whitespace-nowrap">{formatDate(st.settled_on, locale)}</Td>
                    <Td>
                      <Badge status={st.kind}>{t(`status.${st.kind}`)}</Badge>
                      {st.method && <span className="ml-1 text-xs">{t(`payment.${st.method}`)}</span>}
                    </Td>
                    <Td className="text-muted-foreground">{st.reference ?? st.note ?? "—"}</Td>
                    <Td
                      numeric
                      className={cn(
                        "font-semibold",
                        st.kind === "REVERSAL" && "text-destructive",
                        st.reversed && "line-through",
                      )}
                    >
                      {st.kind === "REVERSAL" ? "−" : ""}
                      {formatEuro(st.amount, locale)}
                    </Td>
                    <Td className="text-muted-foreground">{st.recorded_by_name ?? "—"}</Td>
                    <Td className="text-right">
                      {st.kind !== "REVERSAL" && !st.reversed && can(me, "clearing:settle") && (
                        <Modal
                          title={t("payment.reverse")}
                          description={`${formatEuro(st.amount, locale)} · ${formatDate(st.settled_on, locale)}`}
                          trigger={
                            <Button size="sm" variant="ghost">
                              <Undo2 aria-hidden /> {t("payment.reverse")}
                            </Button>
                          }
                        >
                          <ActionForm
                            action={reverseClearingSettlement}
                            submitLabel={t("payment.reverse")}
                            submitVariant="destructive"
                          >
                            <input type="hidden" name="id" value={st.id} />
                            <p className="text-sm text-muted-foreground">{t("clearing.reverseHint")}</p>
                            <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                              <Textarea name="reason" required minLength={3} />
                            </Field>
                          </ActionForm>
                        </Modal>
                      )}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("clearing.details")}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4">
            <DefinitionList
              items={[
                [t("clearing.partnerName"), a.partner_name],
                [t("clearing.taxId"), a.partner_tax_id ?? "—"],
                [
                  t("clearing.linkedCustomer"),
                  a.customer_id ? (
                    <Link key="c" href={`/customers/${a.customer_id}`} className="hover:text-primary">
                      {a.customer_name}
                    </Link>
                  ) : (
                    "—"
                  ),
                ],
                [
                  t("clearing.differenceMethod"),
                  a.difference_settlement_method ? t(`terms.methods.${a.difference_settlement_method}`) : "—",
                ],
                [t("clearing.createdBy"), a.created_by_name ?? "—"],
                [
                  t("clearing.approvedBy"),
                  a.approved_by_name ? `${a.approved_by_name} · ${formatDate(a.approved_at, locale)}` : "—",
                ],
                [t("clearing.alphaRef"), a.alpha_reference ?? "—"],
              ]}
            />
            {contracts.length > 0 && (
              <ul className="grid gap-2">
                {contracts.map((c) => (
                  <li key={c.id} className="grid gap-2 rounded-md border border-border px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm">
                        <b>{c.number}</b>
                        <small className="block text-muted-foreground">
                          {t("contracts.rep")} {c.rep_number ?? "—"} · {t("contracts.kol")}{" "}
                          {c.kol_number ?? "—"}
                        </small>
                      </span>
                      <Badge status={c.status}>{t(`status.${c.status}`)}</Badge>
                    </div>
                    <ContractActions c={c} me={me} all={contracts} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <NotesPanel entityType="clearing" entityId={a.id} />
      </div>
      <DocumentsPanel
        owner={{ clearing_agreement_id: a.id }}
        defaultType="CLEARING_AGREEMENT"
        contracts={contracts.map((c) => ({ id: c.id, number: c.number }))}
      />
    </div>
  );
}
