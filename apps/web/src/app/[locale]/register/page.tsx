import { redirect } from "@/i18n/navigation";

/**
 * /register: customer registration lives in the single unified auth page (one entry
 * point for every role). Public registration only ever creates CUSTOMER accounts.
 */
export default async function RegisterPage({ params, searchParams }: PageProps<"/[locale]/register">) {
  const { locale } = await params;
  const next = (await searchParams).next;
  const qs = typeof next === "string" && /^\/(?![/\\])/.test(next) ? `&next=${encodeURIComponent(next)}` : "";
  redirect({ href: `/login?mode=register${qs}`, locale });
}
