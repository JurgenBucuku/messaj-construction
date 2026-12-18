# Implementation dependencies

| Package | Predecessors | Exit evidence |
|---|---|---|
| P00 audit | Client source | Approve traceability, definitions and risks |
| P01 tenant and privacy | P00 approval, early P10 backup | Tenant-negative tests for requests, objects and aggregate exports |
| P02 public presentation | P01 | Mobile map/video, explicit publication policy and enumeration tests |
| P03 reservations | P01 | Transaction race, reminder/extension/release overlap |
| P04 architecture | P01, real reference assets | Reviewable geometry, engineer approval, construction issue history |
| P05 merge/split | P03, P04, legal approval | Locked allocation and historical lineage reconciliation |
| P06 clearing | P01, P03, finance/legal decisions | Party balances reconcile with property allocation and cash ownership |
| P07 post-sale | P03, P06 for beneficiary sales | Distinct contract, handover and title milestones |
| P08 finance/Alpha/reports | P01, P06, P07 | Metric parity across filters and exports; mock first, vendor tests separately |
| P09 delivery | P03 event semantics; provider/consent | Idempotency, outcome log, suppression and replay |
| P10 migration/recovery | Starts at P00; completion after P01–P09 | Restore rehearsal, reconciled historical import and signed UAT |

## P01.2 package sequence

The earlier P01 company-isolation package is superseded by P01.2. Complete project grants and scope verification first. Fit historical migration and restore verification around the same project hierarchy. Multi-sale allocations require finance rules and explicit reconciliation. The official website connection requires its source or integration surface, domain/origin and a test environment. The P04 upload wizard follows the validated asset ownership paths.
