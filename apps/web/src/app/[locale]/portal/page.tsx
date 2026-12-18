import { Bell, Building2, CalendarClock, FileText, Heart, KeyRound, Wallet } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ActionForm } from "@/components/ui/action-form";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DefinitionList, EmptyState, LinkTabs, PageHeader, StatCard } from "@/components/ui/layout";
import { Table, Td, Th, THead, Tr } from "@/components/ui/table";
import { Link } from "@/i18n/navigation";
import { cancelPortalRequest, portalRequest } from "@/lib/actions";
import { api } from "@/lib/api";
import { publicApi, type PublicUnitSearch } from "@/lib/public";
import { getMe } from "@/lib/session";
import { formatArea, formatDate, formatDateTime, formatEuro, localized } from "@/lib/utils";

type Installment = {
  sale_id: string;
  unit_code: string;
  seq: number;
  due_date: string;
  amount: string;
  remaining: string;
  method: string;
  overdue: boolean;
};
type Overview = {
  customer_name: string;
  reference_code: string | null;
  email: string | null;
  totals: {
    contracted: string;
    paid: string;
    outstanding: string;
    overdue: string;
    next_due: Installment | null;
  };
  properties: {
    sale_id: string;
    unit_id: string;
    project_code: string;
    project_name: Record<string, string>;
    building: string;
    unit_code: string;
    unit_type: string;
    typology: string | null;
    floor: number;
    gross_area: string;
    status: string;
    contract_value: string;
    paid: string;
    outstanding: string;
    signed_at: string | null;
  }[];
  upcoming: Installment[];
  payments: { unit_code: string; received_on: string; amount: string; method: string; kind: string }[];
  reservations: {
    unit_code: string;
    project_code: string;
    status: string;
    reserved_at: string;
    expires_at: string;
  }[];
  contracts: {
    id: string;
    unit_code: string;
    contract_type: string;
    number: string;
    status: string;
    signed_at: string | null;
  }[];
  documents: { id: string; doc_type: string; title: string; created_at: string }[];
  notes: { title: string | null; body: string; created_at: string }[];
};
type MyRequest = {
  id: string;
  reference: string;
  kind: string;
  status: string;
  unit_id: string | null;
  unit_code: string | null;
  project_code: string | null;
  preferred_date: string | null;
  preferred_slot: string | null;
  message: string | null;
  created_at: string;
};
type PortalNotification = {
  id: string;
  kind: string;
  payload: Record<string, string>;
  created_at: string;
  read_at: string | null;
};

const TABS = [
  "overview",
  "properties",
  "requests",
  "reservations",
  "contracts",
  "payments",
  "documents",
  "design",
  "visits",
  "favorites",
  "notifications",
  "profile",
] as const;
type Tab = (typeof TABS)[number];
const OPEN = new Set(["NEW", "ASSIGNED", "IN_PROGRESS", "PENDING_APPROVAL"]);

/** Customer Portal: the signed-in customer's own data only (enforced by the API). */
export default async function PortalPage({ params, searchParams }: PageProps<"/[locale]/portal">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const tab: Tab = (TABS as readonly string[]).includes(String(sp.tab)) ? (sp.tab as Tab) : "overview";
  const [t, tr, tu, me, data, requests] = await Promise.all([
    getTranslations("portal"),
    getTranslations("requests"),
    getTranslations("unitType"),
    getMe(),
    api<Overview>("/portal/overview"),
    api<MyRequest[]>("/portal/requests"),
  ]);
  const href = (k: Tab) => (k === "overview" ? "/portal" : `/portal?tab=${k}`);
  const reqRows = (list: MyRequest[]) =>
    list.length === 0 ? (
      <EmptyState
        icon={CalendarClock}
        title={t("noRequests")}
        action={
          <Link href="/apartments" className={buttonVariants({ size: "sm" })}>
            {t("browse")}
          </Link>
        }
      />
    ) : (
      <Table label={t("tabs.requests")}>
        <THead>
          <tr>
            <Th>{tr("reference")}</Th>
            <Th>{tr("kind")}</Th>
            <Th>{tr("unit")}</Th>
            <Th>{tr("preferredDate")}</Th>
            <Th>{tr("statusLabel")}</Th>
            <Th>{tr("created")}</Th>
            <Th />
          </tr>
        </THead>
        <tbody>
          {list.map((r) => (
            <Tr key={r.id}>
              <Td className="font-mono text-xs">{r.reference}</Td>
              <Td>{tr(`kinds.${r.kind}`)}</Td>
              <Td>
                {r.unit_id ? (
                  <Link href={`/apartments/${r.unit_id}`} className="font-semibold hover:underline">
                    {r.unit_code}
                  </Link>
                ) : (
                  (r.project_code ?? "—")
                )}
              </Td>
              <Td>
                {r.preferred_date
                  ? `${formatDate(r.preferred_date, locale)}${r.preferred_slot ? ` · ${tr(`slots.${r.preferred_slot}`)}` : ""}`
                  : "—"}
              </Td>
              <Td>
                <Badge status={r.status}>{tr(`statuses.${r.status}`)}</Badge>
              </Td>
              <Td>{formatDate(r.created_at, locale)}</Td>
              <Td>
                {OPEN.has(r.status) && (
                  <ActionForm
                    action={cancelPortalRequest}
                    submitLabel={t("cancel")}
                    submitVariant="ghost"
                    confirm={t("cancelConfirm")}
                    inline
                  >
                    <input type="hidden" name="id" value={r.id} />
                  </ActionForm>
                )}
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    );

  let favorites: PublicUnitSearch | null = null;
  let notifications: PortalNotification[] = [];
  if (tab === "favorites") {
    const ids = await api<string[]>("/portal/favorites");
    favorites = ids.length
      ? await publicApi<PublicUnitSearch>(`/units?ids=${ids.slice(0, 12).join(",")}&limit=12`)
      : null;
  }
  if (tab === "notifications" || tab === "overview")
    notifications = await api<PortalNotification[]>("/portal/notifications");

  const body = (() => {
    switch (tab) {
      case "overview":
        return (
          <div className="grid gap-6">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard icon={Building2} label={t("stats.properties")} value={data.properties.length} />
              <StatCard icon={Wallet} label={t("stats.paid")} value={formatEuro(data.totals.paid, locale)} />
              <StatCard
                icon={Wallet}
                tone="warning"
                label={t("stats.outstanding")}
                value={formatEuro(data.totals.outstanding, locale)}
              />
              <StatCard
                icon={CalendarClock}
                tone={Number(data.totals.overdue) > 0 ? "danger" : "info"}
                label={t("stats.nextDue")}
                value={data.totals.next_due ? formatEuro(data.totals.next_due.remaining, locale) : "—"}
                note={data.totals.next_due ? formatDate(data.totals.next_due.due_date, locale) : undefined}
              />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>{t("openRequests")}</CardTitle>
                </CardHeader>
                <CardContent>
                  {requests.filter((r) => OPEN.has(r.status)).length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("noOpenRequests")}</p>
                  ) : (
                    <ul className="grid gap-2 text-sm">
                      {requests
                        .filter((r) => OPEN.has(r.status))
                        .slice(0, 5)
                        .map((r) => (
                          <li key={r.id} className="flex items-center justify-between gap-2">
                            <span>
                              <b>{tr(`kinds.${r.kind}`)}</b> {r.unit_code ? `· ${r.unit_code}` : ""}
                            </span>
                            <Badge status={r.status}>{tr(`statuses.${r.status}`)}</Badge>
                          </li>
                        ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>{t("latestUpdates")}</CardTitle>
                </CardHeader>
                <CardContent>
                  {notifications.length === 0 && data.notes.length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("noUpdates")}</p>
                  ) : (
                    <ul className="grid gap-2 text-sm">
                      {notifications.slice(0, 4).map((n) => (
                        <li key={n.id}>
                          {t("notification", {
                            reference: n.payload.reference ?? "",
                            status: tr(`statuses.${n.payload.status ?? "NEW"}`),
                          })}
                          <span className="ml-2 text-xs text-muted-foreground">
                            {formatDateTime(n.created_at, locale)}
                          </span>
                        </li>
                      ))}
                      {data.notes.slice(0, 3).map((n, i) => (
                        <li key={i} className="rounded-md bg-muted/60 p-2">
                          {n.title && <b className="block">{n.title}</b>}
                          {n.body}
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
        );
      case "properties":
        return data.properties.length === 0 ? (
          <EmptyState
            icon={Building2}
            title={t("noProperties")}
            action={
              <Link href="/apartments" className={buttonVariants({ size: "sm" })}>
                {t("browse")}
              </Link>
            }
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {data.properties.map((p) => (
              <Card key={p.sale_id}>
                <CardHeader>
                  <CardTitle>
                    {p.unit_code} · {localized(p.project_name, locale)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <DefinitionList
                    items={[
                      [t("type"), `${tu(p.unit_type)}${p.typology ? ` · ${p.typology}` : ""}`],
                      [t("location"), `${p.building} · ${t("floor")} ${p.floor}`],
                      [t("area"), formatArea(p.gross_area, locale)],
                      [t("contractValue"), formatEuro(p.contract_value, locale)],
                      [t("paid"), formatEuro(p.paid, locale)],
                      [t("outstanding"), formatEuro(p.outstanding, locale)],
                      [t("signedAt"), p.signed_at ? formatDate(p.signed_at, locale) : "—"],
                    ]}
                  />
                </CardContent>
              </Card>
            ))}
          </div>
        );
      case "requests":
        return (
          <div className="grid gap-5">
            <ActionForm action={portalRequest} submitLabel={tr("submitInquiry")}>
              <label>
                {tr("kind")}{" "}
                <select name="kind" className="rounded border bg-card p-2">
                  {["CONTACT", "FINANCIAL", "CONTRACT_DOCUMENT", "ACCOUNT_SUPPORT"].map((k) => (
                    <option key={k} value={k}>
                      {tr(`kinds.${k}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {tr("note")}{" "}
                <textarea
                  name="message"
                  required
                  maxLength={4000}
                  className="block w-full rounded border bg-card p-2"
                />
              </label>
            </ActionForm>
            {reqRows(requests.filter((r) => !["DESIGN_CHANGE", "VISIT"].includes(r.kind)))}
          </div>
        );
      case "visits":
        return reqRows(requests.filter((r) => r.kind === "VISIT"));
      case "design":
        return (
          <div className="grid gap-6">
            {data.properties.length > 0 ? (
              <Card>
                <CardHeader>
                  <CardTitle>{t("newDesign")}</CardTitle>
                </CardHeader>
                <CardContent>
                  <ActionForm action={portalRequest} submitLabel={t("sendDesign")}>
                    <input type="hidden" name="kind" value="DESIGN_CHANGE" />
                    <label className="grid gap-1.5 text-xs font-semibold">
                      {t("property")}
                      <select
                        name="unit_id"
                        required
                        className="h-10 rounded-md border border-input bg-background px-3 text-sm"
                      >
                        {data.properties.map((p) => (
                          <option key={p.sale_id} value={p.unit_id}>
                            {p.unit_code} · {localized(p.project_name, locale)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="grid gap-1.5 text-xs font-semibold">
                      {t("designDescription")}
                      <textarea
                        name="message"
                        required
                        rows={4}
                        maxLength={4000}
                        className="rounded-md border border-input bg-background p-3 text-sm"
                      />
                    </label>
                    <p className="text-[11px] text-muted-foreground">{t("designNote")}</p>
                  </ActionForm>
                </CardContent>
              </Card>
            ) : (
              <p className="text-sm text-muted-foreground">{t("designNeedsProperty")}</p>
            )}
            {reqRows(requests.filter((r) => r.kind === "DESIGN_CHANGE"))}
          </div>
        );
      case "reservations":
        return data.reservations.length === 0 ? (
          <EmptyState icon={KeyRound} title={t("noReservations")} />
        ) : (
          <Table label={t("tabs.reservations")}>
            <THead>
              <tr>
                <Th>{t("unit")}</Th>
                <Th>{t("project")}</Th>
                <Th>{tr("statusLabel")}</Th>
                <Th>{t("reservedAt")}</Th>
                <Th>{t("expiresAt")}</Th>
              </tr>
            </THead>
            <tbody>
              {data.reservations.map((r, i) => (
                <Tr key={i}>
                  <Td className="font-semibold">{r.unit_code}</Td>
                  <Td>{r.project_code}</Td>
                  <Td>
                    <Badge status={r.status}>{t(`reservationStatus.${r.status}`)}</Badge>
                  </Td>
                  <Td>{formatDate(r.reserved_at, locale)}</Td>
                  <Td>{formatDate(r.expires_at, locale)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        );
      case "contracts":
        return data.contracts.length === 0 ? (
          <EmptyState icon={FileText} title={t("noContracts")} />
        ) : (
          <Table label={t("tabs.contracts")}>
            <THead>
              <tr>
                <Th>{t("number")}</Th>
                <Th>{t("unit")}</Th>
                <Th>{tr("statusLabel")}</Th>
                <Th>{t("signedAt")}</Th>
              </tr>
            </THead>
            <tbody>
              {data.contracts.map((c) => (
                <Tr key={c.id}>
                  <Td className="font-mono text-xs">{c.number}</Td>
                  <Td>{c.unit_code}</Td>
                  <Td>
                    <Badge status={c.status}>{t(`contractStatus.${c.status}`)}</Badge>
                  </Td>
                  <Td>{c.signed_at ? formatDate(c.signed_at, locale) : "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        );
      case "payments":
        return (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>{t("upcoming")}</CardTitle>
              </CardHeader>
              <CardContent>
                {data.upcoming.length === 0 ? (
                  <p className="text-sm text-muted-foreground">{t("noUpcoming")}</p>
                ) : (
                  <Table label={t("upcoming")}>
                    <THead>
                      <tr>
                        <Th>{t("unit")}</Th>
                        <Th>{t("dueDate")}</Th>
                        <Th className="text-right">{t("amount")}</Th>
                      </tr>
                    </THead>
                    <tbody>
                      {data.upcoming.map((i) => (
                        <Tr key={`${i.sale_id}-${i.seq}`}>
                          <Td>
                            {i.unit_code} · #{i.seq}
                          </Td>
                          <Td>
                            {formatDate(i.due_date, locale)}{" "}
                            {i.overdue && <Badge tone="danger">{t("overdue")}</Badge>}
                          </Td>
                          <Td numeric>{formatEuro(i.remaining, locale)}</Td>
                        </Tr>
                      ))}
                    </tbody>
                  </Table>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>{t("history")}</CardTitle>
              </CardHeader>
              <CardContent>
                {data.payments.length === 0 ? (
                  <p className="text-sm text-muted-foreground">{t("noPayments")}</p>
                ) : (
                  <Table label={t("history")}>
                    <THead>
                      <tr>
                        <Th>{t("unit")}</Th>
                        <Th>{t("date")}</Th>
                        <Th className="text-right">{t("amount")}</Th>
                      </tr>
                    </THead>
                    <tbody>
                      {data.payments.map((p, i) => (
                        <Tr key={i}>
                          <Td>{p.unit_code}</Td>
                          <Td>{formatDate(p.received_on, locale)}</Td>
                          <Td numeric>{formatEuro(p.amount, locale)}</Td>
                        </Tr>
                      ))}
                    </tbody>
                  </Table>
                )}
                <p className="mt-3 text-[11px] text-muted-foreground">{t("paymentsNote")}</p>
              </CardContent>
            </Card>
          </div>
        );
      case "documents":
        return data.documents.length === 0 ? (
          <EmptyState icon={FileText} title={t("noDocuments")} description={t("documentsNote")} />
        ) : (
          <ul className="grid gap-2">
            {data.documents.map((d) => (
              <li
                key={d.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3"
              >
                <span>
                  <b className="block text-sm">{d.title}</b>
                  <small className="text-muted-foreground">{formatDate(d.created_at, locale)}</small>
                </span>
                <a
                  href={`/api/portal-documents/${d.id}`}
                  className={buttonVariants({ size: "sm", variant: "outline" })}
                >
                  {t("download")}
                </a>
              </li>
            ))}
          </ul>
        );
      case "favorites":
        return !favorites || favorites.items.length === 0 ? (
          <EmptyState
            icon={Heart}
            title={t("noFavorites")}
            description={t("favoritesNote")}
            action={
              <Link href="/apartments" className={buttonVariants({ size: "sm" })}>
                {t("browse")}
              </Link>
            }
          />
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {favorites.items.map((u) => (
              <li key={u.id} className="rounded-xl border border-border bg-card p-4">
                <Link
                  href={`/apartments/${u.id}`}
                  className="font-display text-xl font-medium hover:underline"
                >
                  {u.code}
                </Link>
                <p className="text-xs text-muted-foreground">
                  {localized(u.project_name, locale)} · {formatArea(u.gross_area, locale)}
                </p>
              </li>
            ))}
          </ul>
        );
      case "notifications":
        return notifications.length === 0 ? (
          <EmptyState icon={Bell} title={t("noUpdates")} />
        ) : (
          <ul className="grid gap-2">
            {notifications.map((n) => (
              <li key={n.id} className="rounded-lg border border-border bg-card px-4 py-3 text-sm">
                {t("notification", {
                  reference: n.payload.reference ?? "",
                  status: tr(`statuses.${n.payload.status ?? "NEW"}`),
                })}
                <span className="ml-2 text-xs text-muted-foreground">
                  {formatDateTime(n.created_at, locale)}
                </span>
              </li>
            ))}
          </ul>
        );
      case "profile":
        return (
          <Card className="max-w-xl">
            <CardContent className="pt-6">
              <DefinitionList
                items={[
                  [t("name"), data.customer_name],
                  [t("email"), data.email ?? me.email],
                  [t("reference"), data.reference_code ?? "—"],
                ]}
              />
              <p className="mt-4 text-xs text-muted-foreground">{t("profileNote")}</p>
              <Link
                href="/login?mode=forgot"
                className={buttonVariants({ size: "sm", variant: "outline", className: "mt-4" })}
              >
                {t("changePassword")}
              </Link>
            </CardContent>
          </Card>
        );
    }
  })();

  return (
    <div className="grid gap-6">
      <PageHeader
        eyebrow={t("title")}
        title={t("welcome", { name: data.customer_name })}
        description={t("subtitle")}
      />
      <div className="overflow-x-auto">
        <LinkTabs
          label={t("title")}
          active={tab}
          tabs={TABS.map((k) => ({ key: k, label: t(`tabs.${k}`), href: href(k) }))}
        />
      </div>
      {body}
    </div>
  );
}
