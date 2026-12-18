# Contract templates (DOCX)

**ERP → Projects → Import Center → Contract templates.**
- **Administrators** upload and activate templates (`settings:manage`).
- **Users with `contracts:generate`** can see templates and generate contracts (Administrator, Sales Manager).

## Rules

- **Format:** DOCX only, without macros. A PDF reference document is not a template and is rejected.
- **Versions:** every upload creates a new **version** in `DRAFT` status. **Activate** makes it the version used for new contracts of that type and language; the previous active version becomes `RETIRED`. Nothing is deleted.
- **Types:**
  - Reservation agreement, Promise of sale, Final sales agreement;
  - Revocation agreement, Amendment, Clearing agreement.
- **Languages:** SQ and EN; the code is `<type>_<lang>`, e.g. `promise_sq`.
- **Generated document:** `POST /contracts/{id}/docx` fills the active template with the contract's agreed terms. The result is a working draft for review; it never changes the contract status.
- **Recorded version:** the template version is recorded on draft, pending or issued contracts. **Signed contracts are never regenerated or overwritten** when a template changes.

## Placeholders

Write placeholders as `{{ name }}`. Spaces inside the braces are allowed. Any name not in the list below fails validation, so a typo can never produce an empty field.

| Placeholder | Meaning |
|---|---|
| `company.name` | Company name |
| `customer.full_name`, `customer.id_number`, `customer.address`, `customer.phone`, `customer.email` | Customer |
| `project.name`, `project.address` | Project |
| `building.code`, `entrance.code`, `floor.level`, `unit.code`, `unit.type` | Property |
| `unit.gross_area`, `unit.contract_area` | Areas (m²) |
| `agreement.price_per_m2`, `agreement.total`, `agreement.currency` | Negotiated terms |
| `agreement.payment_method`, `agreement.installments` | Payment agreement; the instalments become one line each, joined by "; " |
| `contract.number`, `contract.type`, `contract.rep`, `contract.kol`, `contract.date`, `contract.notary` | Contract register |

## Preparing a template in Word

1. Start from MESSAJ CONSTRUCTION's approved contract text.
2. Type each placeholder in one go (for example `{{ unit.code }}`). If Word splits a placeholder into several formatting runs, it still works: the whole paragraph is read as one text.
3. Formatting of the paragraph that holds a placeholder is taken from the first run of that paragraph. Keep a placeholder's paragraph in a single format if exact formatting matters.
4. Upload, check the **Preview** (placeholders are shown as `[name]`), then **Activate**.

`docs/onboarding-sample/templates/` contains six fictional templates that use every placeholder. The development seed installs them as active v1 templates; they are clearly marked as fictional.
