import { getTranslations } from "next-intl/server";
import type { Customer } from "@/lib/api";
import { Field, FieldRow, Input, Select, Textarea } from "./ui/form";

export async function CustomerFields({ c }: { c?: Customer }) {
  const t = await getTranslations("customers");
  return (
    <>
      <FieldRow>
        <Field label={t("kind")}>
          <Select name="kind" defaultValue={c?.kind ?? "PERSON"}>
            <option value="PERSON">{t("PERSON")}</option>
            <option value="COMPANY">{t("COMPANY")}</option>
          </Select>
        </Field>
        <Field label={t("companyName")} hint={t("companyHint")}>
          <Input name="company_name" defaultValue={c?.company_name ?? ""} maxLength={200} />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("firstName")}>
          <Input name="first_name" defaultValue={c?.first_name ?? ""} maxLength={100} autoComplete="off" />
        </Field>
        <Field label={t("lastName")}>
          <Input name="last_name" defaultValue={c?.last_name ?? ""} maxLength={100} autoComplete="off" />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("phone")}>
          <Input
            name="phone"
            type="tel"
            defaultValue={c?.phone ?? ""}
            placeholder="+355 69 …"
            maxLength={32}
          />
        </Field>
        <Field label={t("email")}>
          <Input name="email" type="email" defaultValue={c?.email ?? ""} maxLength={254} />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("idNumber")}>
          <Input name="id_number" defaultValue={c?.id_number ?? ""} maxLength={32} />
        </Field>
        <Field label={t("language")}>
          <Select name="preferred_locale" defaultValue={c?.preferred_locale ?? "sq"}>
            <option value="sq">Shqip</option>
            <option value="en">English</option>
          </Select>
        </Field>
      </FieldRow>
      <Field label={t("address")}>
        <Input name="address" defaultValue={c?.address ?? ""} maxLength={300} />
      </Field>
      <Field label={t("notes")}>
        <Textarea name="notes" defaultValue={c?.notes ?? ""} maxLength={5000} className="min-h-20" />
      </Field>
    </>
  );
}
