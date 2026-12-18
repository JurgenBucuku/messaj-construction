# ADR 0005 — Browser tests run on an isolated, disposable stack

**Status:** accepted

**Decision.**
- Playwright runs against a separate Compose project (`messaj-e2e`), with its own database and object storage and the fictional seed.
- Tests create reservations, sales, imports and published assets, so they never run against the development data or Production.
- The stack is recreated (`down -v`, then `up`) before a full run.
- Rate limits are raised only on this stack, through `PUBLIC_RATE_LIMIT_PER_MINUTE` and `LOGIN_RATE_LIMIT_PER_MINUTE`; the defaults stay 10 and 20.

**Consequences.** A full run is reproducible and leaves the development environment untouched. Re-running the suite on the same stack fails on purpose: for example, the onboarding import then reports "unchanged".
