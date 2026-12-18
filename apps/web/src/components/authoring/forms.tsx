import { Archive, ArchiveRestore, Split } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Button } from "@/components/ui/button";
import { Field, FieldRow, Input, Select, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { Modal } from "@/components/ui/modal";
import { archiveStructure, unmergeUnit } from "@/lib/actions";
import type { Project } from "@/lib/api";
import { unitFormDefaults, type StructureUnit } from "@/lib/authoring";

const UNIT_TYPES = ["APARTMENT", "COMMERCIAL", "PARKING", "GARAGE", "STORAGE", "OTHER"];
const ORIENTATIONS = ["N", "S", "E", "W", "NE", "NW", "SE", "SW"];
const PROJECT_STATUSES = ["PLANNING", "IN_SALES", "COMPLETED"];

/** Project columns of the import's Projects sheet (the code is fixed after creation). */
export async function ProjectFields({ project }: { project?: Project }) {
  const t = await getTranslations();
  return (
    <>
      {!project && (
        <Field label={t("authoring.projectCode")} required hint={t("authoring.projectCodeHint")}>
          <Input name="project_code" required maxLength={16} placeholder="NEW1" />
        </Field>
      )}
      <FieldRow>
        <Field label={t("authoring.nameSq")} required>
          <Input name="name_sq" required maxLength={200} defaultValue={project?.name.sq ?? ""} />
        </Field>
        <Field label={t("authoring.nameEn")} hint={t("authoring.nameEnHint")}>
          <Input name="name_en" maxLength={200} defaultValue={project?.name.en ?? ""} />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("authoring.city")}>
          <Input name="city" maxLength={100} defaultValue={project?.city ?? ""} />
        </Field>
        <Field label={t("common.status")}>
          <Select name="status" defaultValue={project?.status ?? "PLANNING"}>
            {PROJECT_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`projects.status.${s}` as never)}
              </option>
            ))}
          </Select>
        </Field>
      </FieldRow>
      <Field label={t("authoring.address")}>
        <Input name="address" maxLength={300} defaultValue={project?.address ?? ""} />
      </Field>
      <FieldRow>
        <Field label={t("authoring.latitude")} hint="-90 … 90">
          <Input name="latitude" inputMode="decimal" defaultValue={project?.latitude ?? ""} />
        </Field>
        <Field label={t("authoring.longitude")} hint="-180 … 180">
          <Input name="longitude" inputMode="decimal" defaultValue={project?.longitude ?? ""} />
        </Field>
      </FieldRow>
      <p className="text-xs text-muted-foreground">{t("authoring.sameRules")}</p>
    </>
  );
}

/** Unit columns of the import's Units sheet; the same server-side validation applies. */
export async function UnitFields({
  unit,
  entrances,
  floors,
}: {
  unit: StructureUnit | null;
  entrances: string[];
  floors?: { id: string; label: string; current: boolean }[];
}) {
  const t = await getTranslations();
  const d = unitFormDefaults(unit);
  const locked = unit?.locked ?? false;
  return (
    <fieldset disabled={locked} className="grid gap-4">
      {locked && (
        <p className="rounded-md bg-warning-soft px-3 py-2 text-sm text-warning">
          {t("authoring.lockedUnit", { status: t(`status.${unit?.status}` as never) })}
        </p>
      )}
      <FieldRow>
        {!unit ? (
          <Field label={t("authoring.unitCode")} required hint={t("authoring.unitCodeHint")}>
            <Input name="unit_code" required maxLength={32} placeholder="A-101" />
          </Field>
        ) : (
          floors && (
            <Field label={t("inventory.floor")}>
              <Lookup
                name="floor_id"
                defaultValue={floors.find((f) => f.current)?.id ?? floors[0]?.id}
                options={floors.map((f) => ({ value: f.id, label: f.label }))}
              />
            </Field>
          )
        )}
        <Field label={t("inventory.entrance")}>
          <Lookup
            name="entrance_code"
            defaultValue={d.entrance_code}
            emptyOption="—"
            options={entrances.map((e) => ({ value: e, label: e }))}
          />
        </Field>
      </FieldRow>
      <FieldRow>
        <Field label={t("property.kind")} required>
          <Select name="property_type" defaultValue={d.property_type}>
            {UNIT_TYPES.map((k) => (
              <option key={k} value={k}>
                {t(`unitType.${k}` as never)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("inventory.typology")}>
          <Input name="typology" maxLength={16} defaultValue={d.typology} placeholder="2+1" />
        </Field>
      </FieldRow>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label={t("inventory.netArea")} required hint="m²">
          <Input name="net_area" required inputMode="decimal" defaultValue={d.net_area} />
        </Field>
        <Field label={t("inventory.area")} required hint="m²">
          <Input name="gross_area" required inputMode="decimal" defaultValue={d.gross_area} />
        </Field>
        <Field label={t("property.contractualArea")} hint="m²">
          <Input name="contract_area" inputMode="decimal" defaultValue={d.contract_area} />
        </Field>
      </div>
      <FieldRow>
        <Field label={t("inventory.orientation")}>
          <Select name="orientation" defaultValue={d.orientation}>
            <option value="">—</option>
            {ORIENTATIONS.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("authoring.currency")}>
          <Input name="currency" maxLength={3} defaultValue={d.currency} />
        </Field>
      </FieldRow>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label={t("authoring.pricingMethod")} hint={t("authoring.pricingHint")}>
          <Select name="pricing_method" defaultValue={d.pricing_method}>
            <option value="">{t("authoring.noPrice")}</option>
            <option value="PER_M2">{t("authoring.perM2")}</option>
            <option value="FIXED">{t("authoring.fixed")}</option>
          </Select>
        </Field>
        <Field label={t("authoring.pricePerM2")}>
          <Input name="price_per_m2" inputMode="decimal" defaultValue={d.price_per_m2} />
        </Field>
        <Field label={t("authoring.fixedPrice")}>
          <Input name="fixed_price" inputMode="decimal" defaultValue={d.fixed_price} />
        </Field>
      </div>
      {!unit && (
        <Field label={t("common.status")} hint={t("authoring.newStatusHint")}>
          <Select name="status" defaultValue="AVAILABLE">
            <option value="AVAILABLE">{t("status.AVAILABLE")}</option>
            <option value="BLOCKED">{t("status.BLOCKED")}</option>
          </Select>
        </Field>
      )}
      <Field label={t("authoring.notes")}>
        <Textarea name="notes" maxLength={2000} defaultValue={d.notes} />
      </Field>
      {unit && (
        <Field label={t("common.reason")} hint={t("common.auditedHint")}>
          <Input name="reason" maxLength={500} />
        </Field>
      )}
    </fieldset>
  );
}

/** Archive / restore with a mandatory, audited reason. Removal is never a delete. */
export async function ArchiveButton({
  kind,
  id,
  archived,
  label,
}: {
  kind: "buildings" | "entrances" | "floors" | "units";
  id: string;
  archived: boolean;
  label: string;
}) {
  const t = await getTranslations("authoring");
  const op = archived ? "restore" : "archive";
  return (
    <Modal
      title={t(op === "archive" ? "archiveTitle" : "restoreTitle", { label })}
      description={t(op === "archive" ? "archiveHint" : "restoreHint")}
      trigger={
        <Button type="button" size="sm" variant={archived ? "outline" : "ghost"}>
          {archived ? <ArchiveRestore aria-hidden /> : <Archive aria-hidden />}
          {t(op)}
        </Button>
      }
    >
      <ActionForm
        action={archiveStructure}
        submitLabel={t(op)}
        submitVariant={archived ? "default" : "destructive"}
      >
        <input type="hidden" name="kind" value={kind} />
        <input type="hidden" name="id" value={id} />
        <input type="hidden" name="op" value={op} />
        <Field label={t("reason")} required>
          <Textarea name="reason" required minLength={3} maxLength={500} />
        </Field>
      </ActionForm>
    </Modal>
  );
}

/** Undo a merge with a mandatory, audited reason: the original units come back. */
export async function SplitButton({ id, code }: { id: string; code: string }) {
  const t = await getTranslations("authoring");
  return (
    <Modal
      title={t("splitTitle", { code })}
      description={t("splitHint")}
      trigger={
        <Button type="button" size="sm" variant="ghost">
          <Split aria-hidden /> {t("split")}
        </Button>
      }
    >
      <ActionForm action={unmergeUnit} submitLabel={t("split")} submitVariant="destructive">
        <input type="hidden" name="id" value={id} />
        <Field label={t("reason")} required>
          <Textarea name="reason" required minLength={3} maxLength={500} />
        </Field>
      </ActionForm>
    </Modal>
  );
}
