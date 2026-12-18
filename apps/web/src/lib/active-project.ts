/**
 * The "active project" chosen in the top bar, kept in a cookie so every project page opens on
 * it (Studio, inventory, import, sales, contracts, clearing, reports, overview). Pure helpers,
 * shared by the proxy (server) and the top-bar selector (client). The cookie is only a UI
 * default: the API still checks access to the project on every call.
 */
export const ACTIVE_PROJECT_COOKIE = "messaj_project";
const ONE_YEAR = 60 * 60 * 24 * 365;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const isProjectId = (value: string | null | undefined): value is string => !!value && UUID.test(value);

/** Query key holding the project on this (locale-less) path, or null when the page has none. */
export function projectParam(path: string): "project" | "project_id" | null {
  const parts = path.split("/").filter(Boolean);
  const [root, sub] = parts;
  if (root === "studio") return "project";
  if (parts.length === 1 && ["inventory", "sales", "contracts", "clearing"].includes(root)) return "project";
  if (root === "projects" && sub === "import" && parts.length === 2) return "project";
  if (parts.length === 1 && ["reports", "overview"].includes(root)) return "project_id";
  return null;
}

/** Project id in the path itself: /projects/{id}/... */
export function projectInPath(path: string): string | null {
  const id = /^\/projects\/([^/]+)/.exec(path)?.[1] ?? null;
  return isProjectId(id) ? id : null;
}

/**
 * The query to redirect to when a project page is opened without saying which project, or null.
 * A key that is present but empty ("all projects" in a page filter) is respected.
 */
export function withActiveProject(path: string, query: URLSearchParams, active: string | undefined) {
  const key = projectParam(path);
  if (!key || query.has(key) || !isProjectId(active)) return null;
  const next = new URLSearchParams(query);
  next.set(key, active);
  return next;
}

/** The project shown in the top bar: the page's own, else the saved one. */
export function currentProject(path: string, query: URLSearchParams, saved: string | null): string {
  const key = projectParam(path);
  const fromQuery = key ? query.get(key) : null;
  return (
    (isProjectId(fromQuery) ? fromQuery : null) ?? projectInPath(path) ?? (isProjectId(saved) ? saved : "")
  );
}

/** Where to go after choosing a project in the top bar (stay on the same kind of page). */
export function hrefForProject(path: string, id: string): string {
  const key = projectParam(path);
  if (key) return id ? `${path}?${key}=${encodeURIComponent(id)}` : `${path}?${key}=`;
  if (projectInPath(path) && id) return path.replace(/^\/projects\/[^/]+/, `/projects/${id}`);
  return path;
}

export function activeProjectCookie(id: string): string {
  return id
    ? `${ACTIVE_PROJECT_COOKIE}=${id}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax`
    : `${ACTIVE_PROJECT_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
}
