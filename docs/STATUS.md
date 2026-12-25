# Project Status — 2026-11-24

This report distinguishes verified local behavior from external approvals and production services that are not configured.

| Area | Current status | Evidence / limitation |
|---|---|---|
| Project cleanup | Complete | Root `.env` preserved; no credentials copied into source or docs |
| Frontend | Verified locally | Latest TypeScript check and production build passed; 70 Vitest tests passed |
| Portals | Implemented for college/demo scope | Owner has a dedicated dashboard, registration queues, company/client profiles, request and account controls, read-only client shipment inspection, and a persisted subscription-price editor; other roles retain their role-specific experiences and backend access checks |
| Company role portals | Implemented locally; authenticated workflows partially verified | Distinct Owner/Admin/Driver pages, scoped team and delivery views, reporting/challenges, Admin-reviewed Driver cargo requests, manually selected location input, and multi-delivery Google Maps itineraries are implemented. Migration `0022_owner_strike_review` is applied. Driver/Admin workflows have not been visually exercised against authenticated accounts. |
| Browser tests | Partially verified | Existing mock-mode Playwright run: 5 passed, 3 failed, 2 live-HTTP tests skipped. The focused Platform Owner navigation flow passed. Live checks verified dashboard, company/client lists, profiles, and shipment-list GETs at revision `0021`; no approval or account-control actions were triggered. Prompt 3 workflows outside these GETs remain unverified. |
| Backend regression | Partially verified | Focused role/auth/domain suite: 43 passed. The collectable broad suite (excluding two tests whose imported modules are absent) had 168 passed, 12 skipped, and 1 known SMS-provider boundary failure. |
| CI | Configured, not yet run remotely | GitHub Actions now covers backend migrations/PostgreSQL tests and frontend typecheck, unit, build, and mock browser tests |
| Database | At latest migration head `0023` | `0023_subscription_prices` was applied additively from `0022_owner_strike_review`; Alembic current and heads both report `0023_subscription_prices`. No reset or drop was run. |
| Authentication | Implemented for college/demo scope | Argon2, JWT, HMAC-bound TextBee OTP registration/phone change, tenant-scoped permissions, encrypted TOTP secrets, replay protection, hashed recovery codes, and single server-configured Owner bootstrap. TextBee credentials are still owner-configured. |
| Matching | Implemented with fail-closed rules | Deterministic eligibility, route-order, timing, budgets, capacities, bounded bundles, reservation and concurrent-acceptance protections; unknown hard checks never pass |
| Routing | Road-network adapter exists; HGV profile unverified | Candidate profile exists, but no verified India map/profile evidence; route-dependent matching remains ineligible |
| Regulatory checks | Framework implemented; authoritative adapters pending | Required checks remain `unknown` until trusted current jurisdiction-specific evidence is configured |
| Cargo sources | Manual and client CSV ingestion implemented | CSV import validates rows, deduplicates per client, records source IDs and file hash; it is not an authorized marketplace/public-source connector |
| Billing | Persisted monthly price catalog; payment processing remains demo-only | Company and Client Basic/Plus/Pro prices are stored separately; Ultra remains unconfigured until the Platform Owner sets it. Price changes are recorded and scheduled for each affected active subscription's next billing boundary, with deduplicated database-backed notifications to Company Owners/Admins or Clients. Existing subscription period timestamps are unchanged. This app has no invoice model or payment processor, and the database currently contains zero demo subscriptions. |
| Delivery evidence | Implemented for college/demo scope | Authenticated private uploads/downloads, tenant-scoped review, rejection/resubmission, notifications and audit; local disk only |
| Portal rework source evidence | Blocked | Audio was supplied outside the project tree but could not be reliably transcribed offline; no distinct Placement Portal reference folder/archive was found in the workspace |
| ML | LightGBM v1.1.0 | Seven predictors and two metadata files. See [simulation metrics](../ml/README.md). Live inference requires a rebuilt backend. |
| Production readiness | Not ready | Production storage/scanning/retention, provider credentials, legal/routing approvals, managed secrets, deployment configuration and broader live-browser coverage remain open |

## Latest local verification

- Backend: `python -m pytest tests/test_billing_demo.py tests/test_platform_owner_portal.py tests/test_otp_verification.py tests/test_registration_otp_schemas.py tests/test_mfa.py -q` passed (47 passed). Earlier broad run excluding `test_belgium_obu_inventory.py` and `test_ml_dataset_preparation.py` had 168 passed, 12 skipped, and 1 failure: `test_sms_does_not_send_when_provider_is_unconfigured`. The full suite cannot collect because those two test files import absent modules `scripts.inventory_belgium_obu` and `ml.features`.
- Frontend: `npm.cmd run typecheck` passed; `npm.cmd test` passed with 70 tests; `npm.cmd run build` passed. This includes the four-plan monthly subscription UI and the Ultra plan's unconfigured-limit guard.
- Playwright: `npm.cmd run e2e` — 5 passed, 3 failed, and 2 live-HTTP tests skipped. The failures are the existing mock OTP, Company Admin registration fixture, and fleet-driver fixture cases. `npm.cmd run e2e -- role-portals.spec.ts -g "platform owner"` passed.
- Alembic: `python -m alembic -c alembic.ini upgrade head` was run from `backend`; `current` and `heads` both report `0023_subscription_prices`. The migration adds catalog/history/notification tables and nullable subscription-price fields, records legacy plan/cycle values before normalization, and leaves billing-period timestamps unchanged. A read-only post-migration check found zero `demo_subscriptions` rows and the expected eight Company/Client catalog rows (Ultra is `NULL` for both).
- Live preview/API: the frontend server was responsive at `http://localhost:5173`, the backend OpenAPI returned HTTP 200, and the same Integrated Browser tab remained open. After the user's manual sign-in, the Owner dashboard showed exactly three KPI cards, the four-tier matrix, and all four notification categories; the subscription editor showed separate Company/Client monthly prices matching the database catalog. No price or subscription data was changed during visual inspection. Driver/Admin workflows were not visually exercised. The two historical HTTP 500s were not reproduced; their original URLs, response bodies, and matching tracebacks remain unknown, so no root cause or fix is claimed.
- Portal audio: the supplied 42-minute recording was decoded locally. A model download was blocked by host resolution, and the available offline Windows recognizer returned incoherent, very-low-confidence text. No audio-derived requirements were implemented; see `docs/PORTAL_REWORK_AUDIO_NOTES.md`.

## Work still requiring owner inputs or external services

- Review the completed Belgium OBU inventory for field semantics, units, timezone, privacy, and license terms. The archive is safely extracted and checksum-verified; licensing remains owner-reported, not independently reviewed, and the data is not suitable for Model A/B shipment labels.
- Approve Model A/B label meanings, target definitions, group/time split policy, and training/evaluation criteria. Training was not run.
- Review the India HGV profile and route evidence; obtain/prepare a suitable map graph before enabling HGV-verified matching.
- Approve current legal/regulatory rules and provide authorized provider contracts/credentials where integrations are desired.
- Configure production private object storage, malware scanning, retention/deletion controls, encrypted backups, and deployment-specific secrets.
- If either HTTP 500 recurs, capture its request URL/method/response body and the complete matching backend traceback. The two historical failures remain unidentified; the original requests and complete tracebacks are unavailable.
- After delivery completion, Drivers wait for a new persisted shipment assignment; the interface does not invent or reverse a return route.
- A dedicated session-refresh regression test was not found or run; OTP/MFA regression tests passed, and authentication was not rewritten for the Owner portal work.
- Provide a reliable local transcript or a supported offline ASR model for the supplied portal-rework recording. Identify the intended Placement Portal reference files if they are not in the current OAI workspace.
- Configure payment, SMS, identity, regulatory, deployment, domain, and TLS credentials only if needed beyond the college/demo scope.
- For TextBee specifically, configure `SMS_PROVIDER`, `TEXTBEE_API_KEY`, optional `TEXTBEE_DEVICE_ID`, and a separate high-entropy `OTP_HMAC_SECRET` only in the intended environment; run the real-SMS check only against an explicitly designated test account with confirmation.

## Non-negotiable invariants

- Preserve the existing root `.env`; do not delete, overwrite, or expose it.
- Only an explicitly configured, server-side Owner account may access the Owner portal; public signup excludes this role.
- A road route from an unverified car profile is not HGV-verified routing.
- Only `pass` on every required hard check can be eligible. `unknown` is never eligible.
- ML cannot override hard eligibility, and research datasets are not live listings without validated mapping and provenance.
- No live GPS tracking is implemented.
