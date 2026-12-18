# ADR 0013. Architectural views and release authorization

MESSAJ CONSTRUCTION keeps one operational organization. A floor is a building-level inventory record. Entrance-specific drawings use the existing separate entrance association. The system keeps every existing inventory identifier and exposes a common drawing for a selected entrance only when its applicability was declared.

The public drawing release and a document's purpose are separate. Publishing a technical attachment is an internal workflow event. A public attachment requires the public purpose, an independent publication decision and a link to the exact drawing asset version. Existing PDF assets with unspecified purpose are private. Public delivery checks the current release on every request, and generated PDFs use the approved drawing and public-safe metadata.

Mapped views derive expected UUIDs from the validated building, entrance and floor. Reviewer-authorized exclusions name the affected UUID and retain a reason in the audit. A drawing cannot be published with incomplete mandatory mappings or invalid topology. A shared edge between adjacent regions is valid. Geometry does not carry inventory statuses or authoritative areas.

A view is the project/building, optional entrance/floor/unit, drawing kind and a stable `view_key`. Several views can share the same property context. Replacement versions use the same key. Existing rows belong to the `default` view. Assets can keep several independent region UUIDs with the same target. Older readers get a representative polygon per target. SVG import proposes mappings from explicit identifiers and supported closed outlines. It preserves the original in private storage separately from the sanitized drawing served by the API.

The client v2.1 requirements source remains outstanding. Validation and role decisions in this ADR are local technical acceptance rules for the stated P04 scope.

Technical decisions belong to an asset UUID and submission revision. An Engineer must have the relevant grant and explicit assignment. A separate publisher approves the release. Construction documents and linked design revisions require a fresh technical decision. A design request can refer to its original, proposed and approved unit-plan versions and an authorized existing sale reference.

Construction release records identify the approved asset, technical revision, issuer, named recipient and receipt timestamp. A recipient needs a current project grant. A release for the same drawing context, view code and recipient supersedes the prior issue. Archival withdraws file access. Restoration copies immutable source and mapping to a new draft and records its origin.

Configuration imports resolve existing media by scope and checksum, revalidate under transaction locks and deduplicate confirmed imports by canonical digest. The shared Explorer gets its public and internal data through distinct permission-checked APIs. The internal inventory requests a refresh on focus and every 30 seconds while visible.
