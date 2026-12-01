# OptiFreight AI — Intelligent Freight Optimization

OptiFreight AI is a full-stack post-delivery backhaul cargo matching application. It evaluates additional cargo against a truck's already-planned onward route. The original route remains fixed; deterministic eligibility checks run before any ranking or ML; unknown checks are never eligible; no live GPS is used.

## Current integrated structure

- `backend/` — FastAPI API, PostgreSQL persistence, authentication, cargo listings, matching, fleet and shipment endpoints.
- `frontend/` — React + TypeScript + Vite application with browser-demo and HTTP API adapters.
- `DATASETS/` — uploaded raw files, extracted datasets, processed copies, selected research repositories and manifests. Original source ZIPs are preserved in the companion `OAI_dataset_source_archives.zip`.
- `routing/` — OSRM configuration and demo corridor references.
- `docs/` — requirements, architecture, decisions, formulas, test plan and implementation progress.

## Locked rules

- Post-delivery backhaul matching only.
- The original onward route is fixed and must not be changed to fit a cargo listing.
- On-route delivery is the default.
- Optional off-route delivery is driver-controlled; the pickup and drop round-trip road excursions combined must be no more than 40.0 km. Exactly 40.0 km passes; more than 40.0 km fails.
- Job caps depend on original route distance; band edges belong to the lower band. Daily caps reset at midnight Asia/Kolkata and count the pickup date.
- Compatible bundles require same-category cargo, pickup and drop clusters each to have a smallest-enclosing-circle radius no greater than 5 km, aggregate payload and route-order load feasibility, compatible pickup windows, and aggregate distance/time budgets.
- Whole-trip distance and active-time budgets are checked separately.
- Unknown is not zero. Missing route, time, capacity, or cost information cannot be silently treated as a pass.
- Synthetic listings and synthetic-trained models must be labelled as such.
- Truck location is simulated or user-selected; no live GPS.
- Net contribution is revenue minus incremental costs, not gross revenue labelled as profit.

## Run on Windows

Prerequisites: Python 3.11+ (3.13 recommended for dependency compatibility), Node.js 20+, and PostgreSQL 16+. The legacy route geometry migration stores its value as text and does not require PostGIS.

1. Preserve the existing root `.env`. Do not overwrite it. `.env.example` is only a template for a new setup.
2. Run `setup.bat` to create/reuse `.venv` and install Python requirements.
3. Ensure PostgreSQL is running and the database named in `.env` exists.
4. Back up the database, review revisions in `backend/alembic/versions/` (current head: `0019_company_approval_status`), then run `migrate.bat` to apply pending migrations. Migrations are never run automatically by the app launcher.
5. Run `run_all.bat` to launch the FastAPI backend (`http://127.0.0.1:8000`) and Vite frontend (`http://localhost:5173`).
6. API docs: `http://127.0.0.1:8000/docs`; health: `http://127.0.0.1:8000/health`; database readiness: `http://127.0.0.1:8000/health/ready`.

For local development, set `VITE_API_MODE=http` and leave `VITE_API_BASE_URL` empty; Vite proxies `/api` to the local backend. Set `VITE_API_MODE=mock` only when intentionally running the demonstration adapter. Hosted deployment preparation and provider setup are documented in [docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md).

## Important implementation status

This is an active college/demo build, not a claim of production readiness. It has role-specific portal experiences, server-backed company onboarding and driver workflows, and opt-in server-backed TOTP MFA. The Platform Owner dashboard and registration queues are server-backed; migrations `0017_client_approval`, `0018_company_owner_requests`, and `0019_company_approval_status` persist client decisions, company requests, and company decisions. Company operational access also requires a completed profile and an active subscription. The supplied portal-rework audio was later provided outside the project tree, but could not be reliably transcribed locally; see `docs/PORTAL_REWORK_AUDIO_NOTES.md`. No audio-derived requirements are claimed as implemented. The current `OAI` workspace contains the project source tree; no distinct Placement Portal reference folder/archive was found. Authenticated screens share a ZIP-inspired navy/teal visual system while retaining the light-theme option. MFA requires a persistent `MFA_ENCRYPTION_KEY` and migration 0012. The current mock-mode Playwright suite is not fully green; see `docs/STATUS.md` for exact results. Live PostgreSQL browser flows are opt-in and not executed by the standard test run. Regulatory checks remain unknown until trusted authority adapters are configured; live road routing has not been verified for an HGV profile. No ML model has been trained; no model artifacts are bundled. Dataset integration is research-only until schema and licensing reviews map a dataset to a legitimate cargo source or training target.

Frontend dependencies are audited: `npm audit --audit-level=low` reports 0 vulnerabilities. The major-version dependency upgrades passed clean install, typecheck, unit tests, production build and Playwright smoke verification.

Optional PostgreSQL integration tests exercise real tenant isolation, private proof-file access, proof review/resubmission and concurrent cargo acceptance. After applying migrations, run from the project root in PowerShell:

```powershell
$env:OPTIFREIGHT_RUN_DB_TESTS = "1"
python -m pytest -q backend
Remove-Item Env:OPTIFREIGHT_RUN_DB_TESTS
```

The database-backed tests use unique records; all are rolled back or explicitly cleaned up.

### Optional live browser role tests

Start the PostgreSQL-backed API with the local `.env`, ensure the database is migrated, and set `TEXTBEE_API_KEY` in the root `.env` (registration requires a real SMS OTP; no OTP is ever shown in the UI). From a second PowerShell terminal:

```powershell
Set-Location frontend
$env:VITE_API_MODE = "http"
$env:OPTIFREIGHT_RUN_HTTP_E2E = "1"
npm.cmd run e2e -- http-auth.spec.ts http-role-portals.spec.ts
Remove-Item Env:VITE_API_MODE, Env:OPTIFREIGHT_RUN_HTTP_E2E
```

The Owner flow reads `PLATFORM_OWNER_EMAIL` and `PLATFORM_OWNER_PASSWORD` from the process environment or root `.env`; keep these values private. The live browser tests remove generated accounts, companies, and OTP records afterward. The configured Owner account is intentionally persistent.

### Tiered sample workspaces

`demo_accounts.csv` and `scripts/seed_demo_database.py` provide one sample client and company for each Basic, Plus, Pro, and Ultra plan. Each company has numbered, tier-labelled admins and drivers, active plan records, a fleet, and linked live, completed, pending, and cancelled cargo deliveries. Each tier also has a pending client report and driver cargo request so the corresponding review pages have sample work to display. The seeder only updates accounts and records marked synthetic; it does not delete records, and it refuses to overwrite an account or cargo row that is not marked synthetic. Seeded account passwords are supplied through `DEMO_SEED_PASSWORD` and are never printed by the seeder.

See `docs/IMPLEMENTATION_PROGRESS.md`, `docs/STATUS.md`, `docs/REGULATORY_COMPLIANCE.md`, `ml/README.md`, and `DATASETS/README.md`.

## Optional integrations and compliance modules
See `docs/FINAL_CODE_PASS_NOTES.md` for the optional E-Way Bill and identity-provider adapter contracts, Google Maps configuration, private document upload endpoints, hazardous-cargo evidence, fleet compliance fields, driver rest log and Indian axle/GVW reference calculation. These modules remain unverified until provider access, the local database, private file storage, actual documents and route data are configured and tested.

The integrated frontend defaults to the HTTP backend. Set `VITE_API_MODE=mock` only when intentionally running the demonstration adapter. The root `.env` may contain `VITE_GOOGLE_MAPS_EMBED_KEY`; without it the existing Leaflet minimap remains active.


## Registration and sign-in update

The public visual overview is the home page at `/` (also available at `/landing`); it links to the existing registration and sign-in flows. Signing in opens the protected portal home. Route changes show a shared loading screen while pages load.

New registrations now require a phone number and a one-time phone verification step. After verification, users sign in with their exact account name, verified phone number, or email plus password. If an account name is not unique, sign-in requires phone or email. Existing accounts without a phone number retain email/name password sign-in until their profile is updated.

The public registration selector offers exactly four roles: **Client**, **Company**, **Company Admin**, and **Driver**. Company Admin and Driver accounts must select an active approved company. The **Owner** portal is not publicly registrable: its single account is bootstrapped on first successful email/password sign-in using the server-only `PLATFORM_OWNER_EMAIL` and `PLATFORM_OWNER_PASSWORD` settings in the root `.env`. Never copy those credentials into frontend configuration or source control. The local JWT signing secret is also configured in `.env`; deployments must provision their own strong, persistent signing and MFA-encryption secrets.

**Phone verification (TextBee SMS):** registration and phone changes send a 6-digit OTP through TextBee. To enable it, paste your key into the root `.env` as `TEXTBEE_API_KEY=...` and restart the backend; that is the only required value (the provider is auto-selected and the OTP signing secret is derived from `JWT_SECRET_KEY`). The backend logs at startup whether phone verification is ready and, if not, exactly what is missing. Without a key, registration returns HTTP 503. See `docs/TEXTBEE_OTP_SETUP.md`.

The repository's migration head is `0019_company_approval_status`; apply it with `migrate.bat` (or `alembic upgrade head` from `backend`) before using the latest Platform Owner queues. The additive revisions preserve existing client/company approvals, start new client/company registrations pending, and persist company branding/detail-change requests. For other environments, back up PostgreSQL and review migrations before running `alembic upgrade head` from `backend`; migrations are not run by the application launcher. A local `MFA_ENCRYPTION_KEY` has been generated and validated in the existing root `.env`; its value is intentionally not documented. Use a separate stable key in each deployment, store it in a secret manager, and keep a protected backup. Losing or rotating an active key prevents decryption of enrolled authenticator secrets.

### Driver safety, profiles, and permanent bans

Migration `0016_driver_enforcement` adds tenant-scoped profile access, blacklist/reinstate history, client driver reports, reviewed strikes and challenges, permanent bans, and keyed identity fingerprints. Driver rest monitoring continues to run and its automatic blacklists remain reversible by authorized company roles. Five active strikes permanently ban a driver. No row is physically removed by these workflows.

Company Admin registration requires Aadhaar/PAN and both driver registration and fleet-driver entry require a driving licence for local ban-reuse prevention. Existing Company Admins can enroll their identifiers from their own profile. Users are shown a data-use notice. Values are HMACed before the OTP challenge is persisted or the enrollment request is completed; raw identifiers are not retained, exposed in profile APIs, or sent to a verification provider. Only a masked driving licence display value is retained. These identifiers are not government-verified. Existing company GSTIN/CIN values are fingerprinted when a company is banned and checked when a company profile is updated. Government APIs are not called by these workflows.

Permanent-ban SMS is gated off by default. `BAN_SMS_ENABLED=true` must be explicitly configured alongside TextBee before a real outbound ban message can be sent. Do not enable it in tests or without SMS authorization. The current backend tests and frontend tests do not require a live database or send SMS.

## Belgium OBU dataset

See `DATASETS/BELGIUM_OBU_PROFILE.md`. The raw dataset remains on the workstation and is not bundled into this ZIP. The inventory script now treats CSV files as headerless pending documentation, because the initial inventory showed that first-row data values had been misidentified as headers.
