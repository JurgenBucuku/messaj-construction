# Proposed changes and migration sequencing

Project and Customer reference Company. User has one company_id. Unit derives project through Building. Floor uniqueness currently uses building and level; validate repeated floor numbers across entrances before changing keys. Introduce memberships with company, project and optional unit grants. Backfill from verified relationships; quarantine conflicting rows. Compare counts and balances before enforcing composite tenant references and scoped business keys. Run legacy and scoped reads side by side on fictional fixtures before cutover.

A unit merge/split needs predecessor and successor UUIDs, effective date, area reconciliation, active allocation locks and legal document references. Require signed consent and separate review for every reservation, payment and contract. Retire predecessor availability atomically. Preserve financial and title history. Architect proposes, engineer validates technical feasibility, sales approves commercial adjustments, site architect acknowledges the approved construction issue.

Clearing needs parties with roles and effective shares, linked contract versions, rights assignment chain, receipts allocated between own receivable and third-party liability, and disbursements against that liability. Gross bank inflow = own portion + third-party portion. Compensation reduces the supplier obligation separately. Test both signs of net settlement and reversal after onward sale. Final contract creation must reuse the sale key.

Migrate historical records in dependency order: project and units, customers, allocations, contracts, payments and allocations, opening balances, clearing, drawings and private scans. Stage external row IDs and checksums. Dry-run conflicts, reconcile by company/project/customer, approve per batch, retain rejected rows. Reverse unposted batches only; correct posted finance with linked reversals.


## P01.2 correction

The earlier multi-company migration proposal is superseded. One operational organization uses derived project ownership. Revision 0012 validates Unit floor and entrance ownership, adds audited project grants and stores replay keys scoped to a customer. It neither rewrites historical ownership nor changes the existing commercial ledger. Customer statements can filter properties, receipts, installments, active clearing and reservations by project.

Multi-unit contracts, cross-sale payments and invoice allocations still require a posted parent transaction and constrained allocation lines. For one currency, line amounts must sum exactly to the originating amount at its approved scale. When an allocation is missing, keep it in an exception queue instead of attributing it to a guessed project. Define currency conversion and third-party settlement policy with Finance.


## P01.3 revision 0013

The new unit_grants table is indexed by user and unit and has a unique user-unit pair. Changes are audited through the existing model listener. No property IDs changed. Technical profiles use the existing string role column. Ownership certificates are typed private documents using the existing validated scan and ownership workflow.

A composite foreign key from receipt (installment_id, sale_id) to installment (id, sale_id) enforces same-sale association. Receipt replay serializes by idempotency key and rejects mismatched sale, installment, method, date, amount or bank reference. Existing single-sale installment settlement remains FIFO. Clearing retains its existing multiple-unit relationship. Cross-sale or cross-project allocation, invoice attribution and exchange-rate decisions still require domain rules and are deferred to P06/P08.

Upgrade 0012 to 0013 was exercised on a separate populated fictional restore. Counts stayed at 230 units, 28 sales, 184 receipts and 9 documents. No original environment was migrated.
