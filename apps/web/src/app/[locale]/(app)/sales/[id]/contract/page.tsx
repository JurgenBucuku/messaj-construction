import { notFound } from "next/navigation";
import { guardSection } from "@/components/no-access";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { PrintButton } from "@/components/print-button";
import { Link } from "@/i18n/navigation";
import { api, ApiError, type SaleDetail } from "@/lib/api";
import { formatArea, formatDate, formatEuro, localized } from "@/lib/utils";

/** Printable sale contract (R05), rendered in the contract version's language. */
export default async function ContractPage({ params }: PageProps<"/[locale]/sales/[id]/contract">) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const denied = await guardSection("sales");
  if (denied) return denied;
  let s: SaleDetail;
  try {
    s = await api<SaleDetail>(`/sales/${id}`);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) notFound();
    throw e;
  }
  const contract =
    s.contracts.find((c) => c.status === "SIGNED") ?? s.contracts.find((c) => c.status === "ISSUED");
  if (!contract) notFound();
  const cl = contract.locale === "en" ? "en" : "sq";
  const t = await getTranslations({ locale: cl, namespace: "contract" });
  const ui = await getTranslations("sales");

  return (
    <div className="grid gap-4">
      <div className="no-print flex items-center justify-between">
        <Link
          href={`/sales/${s.id}`}
          className="text-xs font-semibold text-muted-foreground hover:text-foreground"
        >
          ← {ui("backToSale")}
        </Link>
        <PrintButton label={ui("print")} />
      </div>
      <article
        lang={cl}
        className="mx-auto w-full max-w-[820px] rounded-lg border border-border bg-white p-10 text-[#1b2a35] shadow-card sm:p-14 print:border-0 print:p-0 print:shadow-none"
      >
        <header className="flex items-start justify-between border-b-2 border-[#087f73] pb-6">
          <div>
            <p className="font-display flex items-center gap-3 text-3xl font-semibold text-[#087f73]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/brand/mark.png" alt="" className="size-12" />
              Messaj Construction
            </p>
            <p className="text-xs text-[#55656f]">
              {s.seller.name} · NIPT {s.seller.id_number}
            </p>
          </div>
          <div className="text-right text-xs text-[#55656f]">
            <p className="font-bold text-[#1b2a35]">{contract.number}</p>
            <p>
              {t("version")} {contract.version} · {formatDate(contract.issued_at, cl)}
            </p>
          </div>
        </header>
        <h1 className="font-display mt-8 text-center text-[28px] font-semibold">{t("title")}</h1>
        <p className="mt-1 text-center text-sm text-[#55656f]">{t("subtitle")}</p>

        <section className="mt-8 grid gap-6 text-[14px] leading-relaxed sm:grid-cols-2">
          <div>
            <h2 className="text-[11px] font-bold tracking-[0.14em] text-[#087f73] uppercase">
              {t("seller")}
            </h2>
            <p className="mt-1 font-semibold">{s.seller.name}</p>
            <p>NIPT: {s.seller.id_number}</p>
          </div>
          <div>
            <h2 className="text-[11px] font-bold tracking-[0.14em] text-[#087f73] uppercase">{t("buyer")}</h2>
            <p className="mt-1 font-semibold">{s.customer.name}</p>
            <p>
              {t("idNumber")}: {s.customer.id_number ?? "________________"}
            </p>
            <p>{s.customer.address ?? ""}</p>
          </div>
        </section>

        <ol className="mt-8 grid list-decimal gap-4 pl-5 text-[14px] leading-relaxed">
          <li>
            <b>{t("objectTitle")}.</b>{" "}
            {t("object", {
              unit: s.unit.code,
              project: localized(s.project_name, cl),
              floor: s.floor ?? "",
              typology: s.unit.typology ?? "",
              area: formatArea(s.unit.gross_area, cl),
              net: formatArea(s.unit.net_area, cl),
            })}
          </li>
          <li>
            <b>{t("priceTitle")}.</b> {t("price", { price: formatEuro(s.final_price, cl) })}
          </li>
          <li>
            <b>{t("planTitle")}.</b> {t("plan", { count: s.installments.length })}
            <table className="mt-3 w-full border-collapse text-[13px]">
              <thead>
                <tr className="border-b border-[#cfd8dd] text-left text-[11px] tracking-wide text-[#55656f] uppercase">
                  <th className="py-1.5">#</th>
                  <th className="py-1.5">{t("dueDate")}</th>
                  <th className="py-1.5 text-right">{t("amount")}</th>
                </tr>
              </thead>
              <tbody>
                {s.installments
                  .filter((i) => i.status !== "CANCELLED")
                  .map((i) => (
                    <tr key={i.id} className="border-b border-[#eef2f4]">
                      <td className="py-1.5">{i.seq}</td>
                      <td className="py-1.5">{formatDate(i.due_date, cl)}</td>
                      <td className="tabular py-1.5 text-right">{formatEuro(i.amount, cl)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </li>
          <li>
            <b>{t("deliveryTitle")}.</b> {t("delivery")}
          </li>
          <li>
            <b>{t("lateTitle")}.</b> {t("late")}
          </li>
          <li>
            <b>{t("lawTitle")}.</b> {t("law")}
          </li>
        </ol>

        <footer className="mt-16 grid grid-cols-2 gap-10 text-center text-sm">
          {[t("seller"), t("buyer")].map((role) => (
            <div key={role}>
              <div className="h-16 border-b border-[#1b2a35]" />
              <p className="mt-2 font-semibold">{role}</p>
            </div>
          ))}
        </footer>
        <p className="mt-10 text-center text-[10px] text-[#8a979f]">{t("demoNotice")}</p>
      </article>
    </div>
  );
}
