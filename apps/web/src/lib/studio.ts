import type { AssetPerms } from "@/components/architecture-editor";
import type { Me, StudioAsset } from "@/lib/api";
import { ASSET_PERMISSIONS } from "@/lib/rbac";

/** Architectural Studio capabilities of the current user (UI only; the API enforces). */
export function assetPerms(me: Me): AssetPerms {
  const has = (k: keyof typeof ASSET_PERMISSIONS) => me.permissions.includes(ASSET_PERMISSIONS[k]);
  return {
    upload: has("upload"),
    map: has("map"),
    edit: has("edit"),
    submit: has("submit"),
    publish: has("publish"),
    publishOwn: has("publishOwn"),
    archive: has("archive"),
  };
}

export function isPrivateDocument(asset: Pick<StudioAsset, "kind" | "content_type" | "document_purpose">) {
  return (
    (asset.kind === "ATTACHMENT" || asset.content_type === "application/pdf") &&
    asset.document_purpose !== "PUBLIC"
  );
}
