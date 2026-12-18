# Alpha capability and reconciliation audit

LiveAlphaAdapter.capabilities returns an empty set. Its ping checks reachability only. No Messaj Construction test-company contract has been verified here. No remote call was made. Keep ALPHA_WRITE_ENABLED=false.

| Operation | Evidence | Authority and release gate |
|---|---|---|
| /klientpost, /klientGjendje | Candidate customer/balance operations. Customer upsert and balance interface exist with mock provider. | Messaj Construction owns CRM identity. Finance approves company-specific mapping. Alpha supplies timestamped ledger balance. |
| /furnitorepost | Name present in local Postman collection | Alpha supplier ledger. Validate direction, authentication and pagination. |
| /dergoShitjeBlerje | Collection mentions operation; sales invoice represented by adapter | Approved Messaj Construction sale is commercial authority. Alpha is fiscal posting authority. Validate sale and purchase document types independently. |
| /arkaBanka | Candidate only; mock collection operation | Messaj Construction owns collection allocation. Reconcile against Alpha bank/cash posting. |
| /importoEksportin | Collection mentions operation | No verified mapping to mandates, clearing, cost allocation or invoices. |
| Statements, fiscal PDF | No verified original PDF or statement contract | Require authorized test company, sample response, document ID and company/customer binding. |

Use tenant-qualified external reference plus operation and immutable document version for idempotency. Preserve request digest and audit outcome. Timeout means unknown; do not resubmit or treat empty lookup as absence. Keep source system and direction to prevent loops. Private invoice view/download/print must reauthorize the ERP role or portal owner at each access, fetch verified original, and use short-lived access with audit history.
