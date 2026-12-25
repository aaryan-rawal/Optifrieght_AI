# Backend Status

Last verified: 2026-11-22. For the cross-project status and full external-input checklist, see [`../../docs/STATUS.md`](../../docs/STATUS.md).

- Backend regression suite: 111 passed, 6 skipped when run from the project root with `python -m pytest backend\tests -q`.
- The latest run did not enable the opt-in PostgreSQL tests and did not connect to or modify a database.
- The repository Alembic graph has one head: `0014_cargo_csv_provenance`. The configured local database remains at the previously verified `0012_server_mfa`; migrations 0013 and 0014 have not been applied locally.
- CSV cargo ingestion is client-only, validates rows, deduplicates source IDs per client, and stores a file hash. It is not a public freight API integration.
- Uploaded compliance and delivery files remain on private local disk. POSIX files are created with restrictive permissions; production object storage, malware scanning, retention, and backup controls are not configured.
- HGV routing, regulatory checks, and optional identity/SMS/payment providers remain unverified or demo-only until owner approvals, authoritative data, and credentials are supplied.
