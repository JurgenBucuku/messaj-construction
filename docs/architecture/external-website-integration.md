# MESSAJ CONSTRUCTION official website integration contract

Base path: `/api/v1`. The ERP's existing public Next.js site is the local demonstration and reference client. MESSAJ CONSTRUCTION can consume the public read interface server-to-server, or link to the explorer and Customer Portal. Embedding requires the official site's origin and frame policy to be reviewed.

| Capability | Method and path | Contract |
|---|---|---|
| Catalog | GET /public/projects and /public/projects/{code-or-slug} | Published project presentations and building/entrance/floor navigation. Project statistics count published projects. Inventory count fields are null. |
| Architecture | GET /public/projects/{code-or-slug}/architecture | Approved web assets with polygons, scoped to the published project. |
| Files | GET /public/architecture/{uuid}/file or /pdf | Only eligible published files. CAD sources and internal contract files use private ERP resources. |
| Units | GET /public/units, /public/units/{uuid}, /public/projects/{key}/floors/{level} | Property UUID, presented areas, typology, neutral INQUIRY status, optional published standard price. Result counts refer to catalog rows only. Sold/reserved filters return 422. |
| Public contact | POST /public/inquiries | Anonymous information, visit or contact submission with contact and consent. Returns a request reference. |
| Reservation | POST /portal/requests | Customer bearer session. Accepts unit UUID and optional corroborating project UUID. Idempotency-Key supports retries. |
| Customer Portal | GET /portal/overview | Authenticated customer only, including only their own data and approved documents. |

A property UUID is stable across commercial transitions. The project code or slug resolves the public project. Obtain the unit UUID from the catalog or drawing mapping. An optional project UUID in a reservation request can be omitted by clients that only consume the public feed. The backend resolves the project from the unit and validates any supplied association. Do not translate codes into UUIDs client-side.

Authenticated reservation example:

```http
POST /api/v1/portal/requests
Authorization: Bearer <customer-session>
Idempotency-Key: reservation-3c9888e2
Content-Type: application/json

{"kind":"RESERVATION","unit_id":"79eece18-b755-42c8-a542-07973eed2746"}
```

A successful response is HTTP 201 with a request identifier, reference and workflow status. The same key and normalized payload for the same customer return the existing request, including after its status changes. A different payload with the same key returns 409. Other responses include 401 for authentication, 403 for missing customer permissions, 404 for missing or ineligible identifiers, 409 for an unavailable unit or duplicate active request, 422 for invalid inputs, and 429 for rate limits. Frontends should display the localized message and preserve the key across a retry. Staff review creates inventory reservations through the existing transactional approval flow.

Use HTTPS at deployment. Prefer official server calls or navigation to the hosted portal. Public discovery requires no credentials. Customer writes require the customer's own authenticated session. A future confidential server-to-server interface needs separately provisioned credentials and a verified origin. Do not share ERP staff tokens with the official website. Configure CORS only for verified origins if direct browser access is chosen. Inquiries and customer writes use PostgreSQL-backed rate limiting. Confirm reverse proxy trusted IP configuration before relying on per-client limits.

Prices default off at API settings level and require the applicable project price switch. The catalog does not classify units as sold, reserved or available. A customer can infer current eligibility from a reservation attempt. Catalog removals and previously cached responses may also reveal changes. Purge old proxy/CDN responses when deploying privacy changes.

The official website platform, hosting, domain, origin, client authentication and handoff design still need inspection and end-to-end validation. No changes were made to the official site.

Local integration configuration uses PUBLIC_SITE_ENABLED, PUBLIC_SHOW_PRICES, CORS_ORIGINS, PUBLIC_RATE_LIMIT_PER_MINUTE and LOGIN_RATE_LIMIT_PER_MINUTE. Use the public base URL in the consuming application. The direct browser option requires a reviewed HTTPS origin and explicit CORS configuration. See .env.example for sample settings.


## P01.3 privacy verification

Browser and API tests confirm that a reservation changes the ERP status while public discovery and floor overlays keep the neutral inquiry representation. The calculator starts with a blank hypothetical amount when the price publication switches suppress the standard price. Public architectural responses contain approved identifiers, placement, dimensions, normalized coordinates and the illustrative marker. The geometry response filters historic polygon mappings that point outside their floor or contain non-coordinate data. Public artifact URLs enforce the scope of the published drawing. An original PDF must be separately approved and match the same project, building, entrance, floor and unit. Commerce endpoints require their respective customer or staff authorization. The official MESSAJ CONSTRUCTION website, origin and deployment configuration remain unverified.
