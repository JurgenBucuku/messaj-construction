import { Ban, FileCheck2, FilePen, FilePlus2, Gavel, Stamp, Undo2 } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Button } from "@/components/ui/button";
import { Field, FieldRow, Input, Select, Textarea } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import {
  cancelContract,
  createAmendment,
  createFinalContract,
  decideRevocation,
  registerContract,
  requestRevocation,
  signContract,
} from "@/lib/actions";
import type { Contract, Me } from "@/lib/api";
import { can } from "@/lib/session";
import { formatEuro, todayIso } from "@/lib/utils";

const REVIEW_FLAGS = [
  "collections_reviewed",
  "installments_reviewed",
  "refund_reviewed",
  "alpha_reviewed",
] as const;

/**
 * Lifecycle actions for one contract (FR-016 / FR-023). Buttons only reflect what the
 * role may do; the API enforces state transitions, four-eyes approval and audit.
 */
export async function ContractActions({
  c,
  me,
  all,
  saleStatus,
}: {
  c: Contract;
  me: Me;
  all: Contract[];
  saleStatus?: string | null;
}) {
  const [t, locale] = await Promise.all([getTranslations(), getLocale()]);
  const type = c.contract_type ?? "PROMISE";
  const live = saleStatus !== "REVOKED" && saleStatus !== "CANCELLED";
  const hasFinal = all.some(
    (x) =>
      x.contract_type === "FINAL" &&
      x.parent_contract_id === c.id &&
      !["CANCELLED", "VOID"].includes(x.status),
  );
  const pendingRevocation = all.some(
    (x) =>
      x.contract_type === "REVOCATION" && x.parent_contract_id === c.id && x.status === "PENDING_APPROVAL",
  );
  const review = (c.review ?? {}) as Record<string, unknown>;
  const label = `${c.number} · ${t(`contracts.types.${type}`)}`;

  return (
    <div className="no-print flex flex-wrap gap-1">
      {can(me, "contracts:register") && ["ISSUED", "SIGNED", "FINALIZED"].includes(c.status) && (
        <Modal
          title={t("contracts.register")}
          description={label}
          trigger={
            <Button size="sm" variant="ghost">
              <Stamp aria-hidden /> {t("contracts.repKol")}
            </Button>
          }
        >
          <ActionForm action={registerContract} submitLabel={t("common.save")}>
            <input type="hidden" name="id" value={c.id} />
            <FieldRow>
              <Field label={t("contracts.rep")}>
                <Input
                  name="rep_number"
                  defaultValue={c.rep_number ?? ""}
                  maxLength={32}
                  placeholder="1234/26"
                />
              </Field>
              <Field label={t("contracts.kol")}>
                <Input
                  name="kol_number"
                  defaultValue={c.kol_number ?? ""}
                  maxLength={32}
                  placeholder="0078"
                />
              </Field>
            </FieldRow>
            <FieldRow>
              <Field label={t("contracts.notarizedOn")}>
                <Input name="notarized_on" type="date" defaultValue={c.notarized_on ?? ""} max={todayIso()} />
              </Field>
              <Field label={t("contracts.notary")}>
                <Input name="notary_name" defaultValue={c.notary_name ?? ""} maxLength={200} />
              </Field>
            </FieldRow>
            <Field label={t("contracts.reference")}>
              <Input name="reference_number" defaultValue={c.reference_number ?? ""} maxLength={64} />
            </Field>
            <p className="text-xs text-muted-foreground">{t("common.auditedHint")}</p>
          </ActionForm>
        </Modal>
      )}

      {c.status === "ISSUED" && type !== "REVOCATION" && live && can(me, "sales:approve") && (
        <Modal
          title={t("sales.signContract")}
          description={label}
          trigger={
            <Button size="sm">
              <FileCheck2 aria-hidden /> {t("sales.signContract")}
            </Button>
          }
        >
          <ActionForm action={signContract} submitLabel={t("sales.confirmSigned")}>
            <input type="hidden" name="id" value={c.id} />
            <Field label={t("sales.signedOn")}>
              <Input name="signed_on" type="date" defaultValue={todayIso()} max={todayIso()} />
            </Field>
            <p className="text-xs text-muted-foreground">
              {type === "FINAL" ? t("contracts.finalSignHint") : t("sales.signHint")}
            </p>
          </ActionForm>
        </Modal>
      )}

      {type === "PROMISE" && c.status === "SIGNED" && live && !hasFinal && can(me, "contracts:generate") && (
        <Modal
          title={t("contracts.createFinal")}
          description={label}
          trigger={
            <Button size="sm" variant="soft">
              <FilePlus2 aria-hidden /> {t("contracts.createFinal")}
            </Button>
          }
        >
          <ActionForm action={createFinalContract} submitLabel={t("contracts.createFinal")}>
            <input type="hidden" name="id" value={c.id} />
            <p className="text-sm text-muted-foreground">{t("contracts.finalHint")}</p>
            <Field label={t("sales.contractLanguage")}>
              <Select name="locale" defaultValue={c.locale}>
                <option value="sq">Shqip</option>
                <option value="en">English</option>
              </Select>
            </Field>
          </ActionForm>
        </Modal>
      )}

      {(type === "PROMISE" || type === "FINAL") &&
        c.status === "SIGNED" &&
        live &&
        can(me, "contracts:generate") && (
          <Modal
            title={t("contracts.amend")}
            description={label}
            trigger={
              <Button size="sm" variant="ghost">
                <FilePen aria-hidden /> {t("contracts.amend")}
              </Button>
            }
          >
            <ActionForm action={createAmendment} submitLabel={t("contracts.amend")}>
              <input type="hidden" name="id" value={c.id} />
              <input type="hidden" name="locale" value={c.locale} />
              <p className="text-sm text-muted-foreground">{t("contracts.amendHint")}</p>
              <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                <Textarea name="reason" required minLength={3} />
              </Field>
            </ActionForm>
          </Modal>
        )}

      {["DRAFT", "ISSUED"].includes(c.status) && type !== "REVOCATION" && can(me, "contracts:generate") && (
        <Modal
          title={t("contracts.cancel")}
          description={label}
          trigger={
            <Button size="sm" variant="ghost" className="text-destructive">
              <Ban aria-hidden /> {t("contracts.cancel")}
            </Button>
          }
        >
          <ActionForm action={cancelContract} submitLabel={t("contracts.cancel")} submitVariant="destructive">
            <input type="hidden" name="id" value={c.id} />
            <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
              <Textarea name="reason" required minLength={3} />
            </Field>
          </ActionForm>
        </Modal>
      )}

      {(type === "PROMISE" || type === "FINAL") &&
        ["SIGNED", "FINALIZED"].includes(c.status) &&
        live &&
        !pendingRevocation &&
        can(me, "contracts:revoke_request") && (
          <Modal
            title={t("contracts.requestRevocation")}
            description={label}
            trigger={
              <Button size="sm" variant="destructive-soft">
                <Undo2 aria-hidden /> {t("contracts.revoke")}
              </Button>
            }
          >
            <ActionForm
              action={requestRevocation}
              submitLabel={t("contracts.requestRevocation")}
              submitVariant="destructive"
            >
              <input type="hidden" name="id" value={c.id} />
              <p className="text-sm text-muted-foreground">{t("contracts.revocationHint")}</p>
              <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                <Textarea name="reason" required minLength={3} />
              </Field>
              <Field label={t("contracts.refundAmount")} hint={t("contracts.refundHint")}>
                <Input name="refund_amount" type="number" min={0} step="0.01" />
              </Field>
            </ActionForm>
          </Modal>
        )}

      {type === "REVOCATION" && c.status === "PENDING_APPROVAL" && can(me, "contracts:revoke_approve") && (
        <Modal
          wide
          title={t("contracts.decideRevocation")}
          description={label}
          trigger={
            <Button size="sm" variant="soft">
              <Gavel aria-hidden /> {t("contracts.decideRevocation")}
            </Button>
          }
        >
          <ActionForm action={decideRevocation} submitLabel={t("common.confirm")}>
            <input type="hidden" name="id" value={c.id} />
            <p className="text-sm text-muted-foreground">{t("contracts.decisionHint")}</p>
            <dl className="grid grid-cols-2 gap-2 rounded-md bg-muted/60 p-3 text-xs sm:grid-cols-4">
              {/* Labels live under contracts.review.<field>, named like the API fields. */}
              {(
                [
                  "agreement_total",
                  "collected",
                  "outstanding_installments",
                  "outstanding_amount",
                  "proposed_refund",
                ] as const
              )
                .filter((k) => review[k] !== undefined && review[k] !== null)
                .map((k) => (
                  <div key={k}>
                    <dt className="text-muted-foreground">{t(`contracts.review.${k}`)}</dt>
                    <dd className="tabular font-bold">
                      {typeof review[k] === "string" && /^-?\d+(\.\d+)?$/.test(review[k] as string)
                        ? formatEuro(review[k] as string, locale)
                        : String(review[k])}
                    </dd>
                  </div>
                ))}
            </dl>
            {Array.isArray(review.alpha_documents) && review.alpha_documents.length > 0 && (
              <p className="text-xs text-muted-foreground">
                {t("contracts.review.alpha")}:{" "}
                {(review.alpha_documents as { operation: string; status: string }[])
                  .map((a) => `${a.operation} (${a.status})`)
                  .join(", ")}
              </p>
            )}
            <fieldset className="grid gap-2">
              <legend className="mb-1 text-xs font-bold">{t("contracts.checklist")}</legend>
              {REVIEW_FLAGS.map((f) => (
                <label key={f} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" name={f} className="size-4 accent-[var(--primary)]" />
                  {t(`contracts.flags.${f}`)}
                </label>
              ))}
            </fieldset>
            <Field label={t("terms.decision")} required>
              <Select name="decision" defaultValue="approve">
                <option value="approve">{t("contracts.approveRevocation")}</option>
                <option value="reject">{t("contracts.rejectRevocation")}</option>
              </Select>
            </Field>
            <Field label={t("payment.note")}>
              <Textarea name="note" maxLength={1000} />
            </Field>
            <p className="text-xs text-muted-foreground">{t("contracts.noAutoRelease")}</p>
          </ActionForm>
        </Modal>
      )}
    </div>
  );
}
