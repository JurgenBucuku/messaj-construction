import "server-only";
import { cache } from "react";
import { api, type Me } from "./api";

/** Current user, fetched once per request (layout + page share it). */
export const getMe = cache(() => api<Me>("/auth/me"));

/** UI-only permission check (hides actions); the API enforces the real rule. */
export function can(me: Me, permission: string) {
  const globalPermissions = new Set([
    "audit:read",
    "integrations:manage",
    "users:manage",
    "settings:manage",
    "public:manage",
    "projects:write",
    "inventory:import",
    "customers:write",
    "units:block",
    "prices:write",
  ]);
  return (
    me.permissions.includes(permission) && (!me.project_restricted || !globalPermissions.has(permission))
  );
}

/** Current user or null for anonymous visitors of the public website. */
export const getMeOptional = cache(async () => {
  try {
    return await api<Me>("/auth/me");
  } catch {
    return null;
  }
});
