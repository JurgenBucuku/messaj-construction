import { getTranslations } from "next-intl/server";
import { recordPayment } from "@/lib/actions";
import { todayIso } from "@/lib/utils";
import { ActionForm } from "./ui/action-form";
import { Field, FieldRow, Input, Select, Textarea } from "./ui/form";

/** Payment entry (R04/R06). Idempotent: one key per logical submission. */
export async function PaymentForm({
  saleId,
  installmentId,
  amount,
  method,
}: {
  saleId: string;
  installmentId?: string;
  amount?: string | number;
  method?: string;
}) {
  const t = await getTranslations();
  return (
    <ActionForm action={recordPayment} submitLabel={t("payment.record")} idempotent>
      <input type="hidden" name="sale_id" value={saleId} />
      {installmentId && <input type="hidden" name="installment_id" value={installmentId} />}
      <FieldRow>
        <Field label={t("payment.amount")} required>
          <Input
            name="amount"
            type="number"
            min={0.01}
            step="0.01"
            required
            defaultValue={amount ? Number(amount) : undefined}
          />
        </Field>
        <Field label={t("payment.receivedOn")} required>
          <Input name="received_on" type="date" required defaultValue={todayIso()} max={todayIso()} />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("sales.method")} required>
          <Select name="method" defaultValue={method ?? "BANK"}>
            <option value="BANK">{t("payment.BANK")}</option>
            <option value="CASH">{t("payment.CASH")}</option>
          </Select>
        </Field>
        <Field label={t("payment.reference")} hint={t("payment.referenceHint")}>
          <Input name="bank_reference" maxLength={100} placeholder="BKT-123456" />
        </Field>
      </FieldRow>
      <Field label={t("payment.note")}>
        <Textarea name="note" maxLength={1000} className="min-h-16" />
      </Field>
    </ActionForm>
  );
}
