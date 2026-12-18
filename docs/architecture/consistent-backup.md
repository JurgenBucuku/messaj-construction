# Consistent database and object-storage backup

Use a maintenance window agreed with operations. Disable external writers, stop web/API writers, mail/Alpha/background processes and drain active transactions. Confirm no upload tasks remain. Keep PostgreSQL running for pg_dump -Fc. Stop the object-store process for a filesystem-level archive, then archive its complete volume read-only. If using an external object store, use a storage-provider versioned snapshot coordinated with this same write-free period.

Keep both archives private and preserve timestamps, database revision, deployment configuration references and checksums. Resume normal services after the pair completes. PostgreSQL's transactional dump plus the stopped object store produce a consistent pair only if the entire capture is free of writers.

Restore both archives into new volumes in a private network. Start the API with external email and Alpha disabled. Verify the schema revision, all stored object references and SHA-256, an authorized document download and denial for an unauthorized role and an unauthenticated client. Establish measured recovery objectives outside this fictional rehearsal.

P01.3 rehearsal stopped only the fictional API, frontend and MinIO used by Playwright. It restored revision 0013 and verified 290 object references with zero missing objects and zero checksum mismatches. Finance download returned 200 with matching bytes. Architect returned 403 and anonymous returned 401. Existing development and production services were outside the rehearsal.
