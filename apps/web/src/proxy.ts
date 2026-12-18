import createMiddleware from "next-intl/middleware";
import { NextResponse, type NextRequest } from "next/server";
import { routing } from "./i18n/routing";
import { AUTH_COOKIE } from "./lib/auth-cookie";
import { ACTIVE_PROJECT_COOKIE, withActiveProject } from "./lib/active-project";

const intl = createMiddleware(routing);
const PUBLIC_ROOTS = new Set([
  "",
  "login",
  "register",
  "about",
  "residences",
  "apartments",
  "compare",
  "contact",
]);

// Optimistic check only (cookie present). Real authorization happens in the API on every call.
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const [, locale, ...rest] = pathname.split("/");
  const isLocalized = (routing.locales as readonly string[]).includes(locale);
  // Public website: landing, projects, apartments, comparison, contact and login.
  const isPublic = rest.length === 0 || PUBLIC_ROOTS.has(rest[0]);
  if (isLocalized && !isPublic && !request.cookies.has(AUTH_COOKIE)) {
    const login = new URL(`/${locale}/login`, request.url);
    login.searchParams.set("next", `/${rest.join("/")}${request.nextUrl.search}`);
    const response = NextResponse.redirect(login);
    response.headers.set("X-Robots-Tag", "noindex, nofollow");
    return response;
  }
  // Back-office project pages opened without a project use the one chosen in the top bar.
  if (isLocalized && !isPublic) {
    const query = withActiveProject(
      `/${rest.join("/")}`,
      request.nextUrl.searchParams,
      request.cookies.get(ACTIVE_PROJECT_COOKIE)?.value,
    );
    if (query) {
      const url = request.nextUrl.clone();
      url.search = query.toString();
      return NextResponse.redirect(url);
    }
  }
  const response = intl(request);
  if (!isPublic || rest[0] === "login") response.headers.set("X-Robots-Tag", "noindex, nofollow");
  return response;
}

export const config = {
  matcher: "/((?!api|_next|_vercel|.*\\..*).*)",
};
