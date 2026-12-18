import { Archive, Download, Eye, EyeOff, FileText, Upload, UserCheck } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Lookup } from "@/components/ui/lookup";
import { Modal } from "@/components/ui/modal";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { archiveDocument, shareDocument, uploadDocument } from "@/lib/actions";
import { apiOptional, DOCUMENT_TYPES, type DocumentItem } from "@/lib/api";
import { mayUploadDocument } from "@/lib/rbac";
import { can, getMe } from "@/lib/session";
import { formatDateTime } from "@/lib/utils";

type Owner = {
  contract_id?: string;
  sale_id?: string;
  customer_id?: string;
  unit_id?: string;
  clearing_agreement_id?: string;
  /** Project-level documents (permits, specifications); uploaded by project authors. */
  project_id?: string;
};

const size = (b: number) =>
  b > 1_048_576 ? `${(b / 1_048_576).toFixed(1)} MB` : `${Math.ceil(b / 1024)} KB`;

/**
 * Scanned documents (FR-024): private storage only, downloads stream through
 * /api/documents/{id} (authorized + access-logged by the API). New uploads stay in
 * QUARANTINE until type sniffing and the malware scan pass.
 */
export async function DocumentsPanel({
  owner,
  defaultType = "OTHER",
  contracts,
}: {
  owner: Owner;
  defaultType?: DocumentItem["doc_type"];
  contracts?: { id: string; number: string }[];
}) {
  const me = await getMe();
  if (!can(me, "documents:read")) return null;
  const qs = new URLSearchParams(Object.entries(owner).filter(([, v]) => v) as [string, string][]);
  const [t, locale, docs] = await Promise.all([
    getTranslations(),
    getLocale(),
    apiOptional<DocumentItem[]>(`/documents?${qs}`),
  ]);
  const list = docs ?? [];
  // Document ownership by role: only offer the types this role may upload (API enforces).
  const types = DOCUMENT_TYPES.filter((d) => mayUploadDocument(me.role, d));
  const replaceable = list.filter((d) => d.status === "AVAILABLE" && mayUploadDocument(me.role, d.doc_type));

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle className="flex items-center gap-2">
            <FileText className="size-4" aria-hidden /> {t("documents.title")}
          </CardTitle>
          <CardDescription>{t("documents.hint")}</CardDescription>
        </div>
        {can(me, "documents:upload") &&
          types.length > 0 &&
          (!owner.project_id || can(me, "projects:write")) && (
            <Modal
              title={t("documents.upload")}
              description={t("documents.uploadHint")}
              trigger={
                <Button size="sm" variant="outline" className="no-print">
                  <Upload aria-hidden /> {t("documents.upload")}
                </Button>
              }
            >
              <ActionForm action={uploadDocument} submitLabel={t("documents.upload")}>
                {Object.entries(owner).map(([k, v]) =>
                  v && !(k === "contract_id" && contracts) ? (
                    <input key={k} type="hidden" name={k} value={v} />
                  ) : null,
                )}
                <Field label={t("documents.file")} required hint={t("documents.fileHint")}>
                  <Input name="file" type="file" required accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.webp" />
                </Field>
                <Field label={t("documents.type")} required>
                  <Select name="doc_type" defaultValue={types.includes(defaultType) ? defaultType : types[0]}>
                    {types.map((d) => (
                      <option key={d} value={d}>
                        {t(`documents.types.${d}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                {contracts && contracts.length > 0 && (
                  <Field label={t("contracts.contract")}>
                    <Lookup
                      name="contract_id"
                      defaultValue={owner.contract_id ?? ""}
                      emptyOption="—"
                      options={contracts.map((c) => ({ value: c.id, label: c.number }))}
                    />
                  </Field>
                )}
                {replaceable.length > 0 && (
                  <Field label={t("documents.replaces")} hint={t("documents.replacesHint")}>
                    <Lookup
                      name="replaces_id"
                      defaultValue=""
                      emptyOption="—"
                      options={replaceable.map((d) => ({
                        value: d.id,
                        label: `${d.original_filename} · v${d.version}`,
                      }))}
                    />
                  </Field>
                )}
              </ActionForm>
            </Modal>
          )}
      </CardHeader>
      <CardContent>
        {list.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("documents.empty")}</p>
        ) : (
          <Table label={t("documents.title")}>
            <THead>
              <tr>
                <Th>{t("documents.file")}</Th>
                <Th>{t("documents.type")}</Th>
                <Th>{t("common.status")}</Th>
                <Th>{t("documents.uploadedBy")}</Th>
                <Th className="sr-only">{t("common.actions")}</Th>
              </tr>
            </THead>
            <tbody>
              {list.map((d) => (
                <Tr
                  key={d.id}
                  className={d.status === "SUPERSEDED" || d.status === "ARCHIVED" ? "opacity-60" : ""}
                >
                  <Td>
                    <b className="block max-w-56 truncate text-sm" title={d.original_filename}>
                      {d.original_filename}
                    </b>
                    <small className="text-muted-foreground">
                      v{d.version} · {size(d.size_bytes)} · {d.mime_type}
                    </small>
                    {d.customer_visible && (
                      <Badge tone="info" className="mt-1">
                        <UserCheck className="size-3" aria-hidden /> {t("documents.customerVisible")}
                      </Badge>
                    )}
                  </Td>
                  <Td className="text-xs">{t(`documents.types.${d.doc_type}`)}</Td>
                  <Td>
                    <Badge status={d.status}>{t(`documents.status.${d.status}`)}</Badge>
                    {d.status === "REJECTED" && d.scan_result && (
                      <span
                        className="block max-w-48 truncate text-[11px] text-destructive"
                        title={d.scan_result}
                      >
                        {d.scan_result}
                      </span>
                    )}
                  </Td>
                  <Td className="text-xs text-muted-foreground">
                    {d.uploaded_by_name ?? "—"}
                    <span className="block">{formatDateTime(d.created_at, locale)}</span>
                  </Td>
                  <Td>
                    <div className="flex justify-end gap-1">
                      {(d.status === "AVAILABLE" || d.status === "SUPERSEDED" || d.status === "ARCHIVED") && (
                        <>
                          <a
                            href={`/api/documents/${d.id}?disposition=inline`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className={buttonVariants({ size: "icon", variant: "ghost" })}
                            aria-label={t("documents.view")}
                          >
                            <Eye aria-hidden />
                          </a>
                          <a
                            href={`/api/documents/${d.id}`}
                            download
                            className={buttonVariants({ size: "icon", variant: "ghost" })}
                            aria-label={t("documents.download")}
                          >
                            <Download aria-hidden />
                          </a>
                        </>
                      )}
                      {can(me, "documents:manage") &&
                        (d.customer_visible ||
                          (d.status === "AVAILABLE" && (d.customer_id || d.sale_id || d.contract_id))) && (
                          <ActionForm
                            action={shareDocument}
                            inline
                            submitVariant="ghost"
                            confirm={d.customer_visible ? undefined : t("documents.shareConfirm")}
                            submitLabel={
                              d.customer_visible ? (
                                <span className="inline-flex items-center gap-1 text-xs">
                                  <EyeOff className="size-4" aria-hidden /> {t("documents.unshare")}
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-xs">
                                  <UserCheck className="size-4" aria-hidden /> {t("documents.share")}
                                </span>
                              )
                            }
                          >
                            <input type="hidden" name="id" value={d.id} />
                            <input
                              type="hidden"
                              name="customer_visible"
                              value={String(!d.customer_visible)}
                            />
                          </ActionForm>
                        )}
                      {d.status === "AVAILABLE" && can(me, "documents:manage") && (
                        <Modal
                          title={t("documents.archive")}
                          description={d.original_filename}
                          trigger={
                            <Button size="icon" variant="ghost" aria-label={t("documents.archive")}>
                              <Archive aria-hidden />
                            </Button>
                          }
                        >
                          <ActionForm
                            action={archiveDocument}
                            submitLabel={t("documents.archive")}
                            submitVariant="destructive"
                          >
                            <input type="hidden" name="id" value={d.id} />
                            <p className="text-sm text-muted-foreground">{t("documents.archiveHint")}</p>
                            <Field label={t("common.reason")} required hint={t("common.auditedHint")}>
                              <Textarea name="reason" required minLength={3} />
                            </Field>
                          </ActionForm>
                        </Modal>
                      )}
                    </div>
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
