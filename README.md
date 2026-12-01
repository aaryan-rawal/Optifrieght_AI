# OptiFreight AI — Intelligent Freight Optimization

> Post-delivery backhaul cargo matching with **fail-closed, deterministic eligibility rules**.
> The original onward route is fixed; deterministic checks run before any ranking or ML;
> unknown checks are never eligible; no live GPS is used.

OptiFreight AI is a full-stack application that helps a truck already committed to an onward
route find **additional, compatible cargo** along the way — without ever changing the original
route. It evaluates each candidate listing against hard, explainable rules (capacity, body
compatibility, route proximity, detour limits, time windows, job caps, distance/time budgets),
ranks the survivors with a transparent baseline (and, when model artifacts are present,
downstream ML), and persists every decision as an auditable matching run.

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [Features](#2-features)
3. [Technology Stack](#3-technology-stack)
4. [System Architecture](#4-system-architecture)
5. [Project Directory Structure](#5-project-directory-structure)
6. [Database Design](#6-database-design)
7. [API Documentation](#7-api-documentation)
8. [Important Technical Workflows](#8-important-technical-workflows)
9. [Installation](#9-installation)
10. [Environment Variables](#10-environment-variables)
11. [Running Locally with Docker](#11-running-locally-with-docker)
12. [Testing](#12-testing)
13. [Screenshots](#13-screenshots)
14. [Future Improvements](#14-future-improvements)
15. [Implementation Status & Verification Notes](#15-implementation-status--verification-notes)

---

## 1. Problem Statement

Trucks frequently travel an onward route with unused payload capacity. Carriers and drivers want
to monetize that spare capacity by picking up additional cargo **on the way** — but doing so
safely and legally is hard:

- Cargo must genuinely fit the route (on-route, or a bounded detour) and the truck (weight,
  body type, handling).
- Adding stops must not blow the trip's distance or active-time budget, violate pickup windows,
  or exceed per-trip / per-day job caps.
- Regulatory and safety obligations are jurisdiction- and date-dependent.
- "Missing data" must never be silently treated as "all good".

OptiFreight AI addresses this with a **deterministic, explainable, fail-closed** matching engine:
a candidate is eligible **only if every required hard check passes**. Anything unknown stays
unknown and is therefore not eligible. The system is explicit about what is verified versus
assumed, and it labels synthetic/demo data as such.

---

## 2. Features

### Implemented

- **Role-based portals** for five portal tiers: Platform Owner/Admin, Company (Owner / Admin /
  Manager / Staff / Cargo Owner), Client, and Driver. (Tier numbers describe portal placement
  only and never grant permissions — authorization uses explicit role + ownership checks.)
- **Phone-verified registration** via SMS one-time passcodes (TextBee), with resend cooldowns,
  attempt limits, and rate limiting. Registration returns HTTP 503 when SMS is not configured.
- **Authentication**: Argon2 password hashing, JWT bearer sessions, and **opt-in server-backed
  TOTP MFA** (Fernet-encrypted secrets, hashed recovery codes, replay protection).
- **Single Platform Owner bootstrap** from server-only credentials on first sign-in; the Owner
  role is never publicly registrable.
- **Manual & CSV cargo listings** with server-enforced expiry, per-client de-duplication, and
  source provenance (source record IDs + file hash). Synthetic demo listings are labelled.
- **Deterministic matching** (`/api/matching/run`) over fixed demo corridors and verified road
  routes, producing per-candidate checks, eligibility, rejection codes, cost/net-contribution,
  and a transparent baseline ranking.
- **Driver-specific matching** (`/api/matching/driver/find-cargo`) against an assigned,
  route-version-pinned shipment, with current-location and route-progress checks.
- **Compatible cargo bundling** — bounded-size bundles (2–3) of individually-eligible listings,
  re-checking aggregate payload, route-order load profile, cluster radii (≤5 km), pickup
  schedule, and aggregate distance/time budgets.
- **Shipment lifecycle** with row-locked, race-safe acceptance, status history, assignment, and
  driver rest-event tracking.
- **Delivery proofs**: authenticated private upload/download, tenant-scoped review,
  rejection/resubmission, notifications, and audit (local disk storage).
- **Fleet management**: drivers, trucks/containers, compliance metadata, and rest events.
- **Driver safety enforcement**: client reports, reviewed strikes, challenges, reversible
  blacklists, permanent bans, and keyed identity fingerprints (HMAC) for ban-reuse prevention.
- **Demo billing**: a persisted monthly plan-price catalog (Basic / Plus / Pro / Ultra) with
  scheduled next-cycle price changes and in-portal notifications. **This module never processes
  payments** — there is no invoice model or payment processor.
- **Platform Owner administration**: client/company approval queues, profile review,
  subscription-price editor, and an audit log.
- **In-portal notifications** and a **background driver-rest compliance monitor** (auto-blacklist
  after a configurable interval, fail-safe on error).
- **Transparent baseline scoring** and **ML wrappers** that run real LightGBM inference *only*
  when integrity-checked model artifacts are present, otherwise fall back to baseline.

### Planned / Stubbed / Not Enabled (explicitly **not** claimed as working)

- **Trained ML model artifacts** are **not bundled** in this checkout (`ml/models/` is absent).
  The training pipeline is implemented, but the backend runs in deterministic-baseline mode.
- **Model C** (optional neural model) is a placeholder that always returns `None`.
- **Live HGV road routing** is unverified: `OSRM_TRUCK_PROFILE_CONFIRMED` defaults to `false`,
  no India PBF/graph is included, so route-dependent checks remain `unknown`/unverified.
- **Regulatory checks** remain `unknown` until a trusted, current jurisdiction adapter is
  configured.
- **Payment processing** is out of scope (demo plan selection only).
- **Live GPS** is not implemented; driver location is user-reported.
- **Production hardening** (persistent object storage, malware scanning, retention, managed
  secrets) is not in place.

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript 5, Vite 8, React Router 7, TanStack React Query 5, Leaflet / React-Leaflet, `qrcode`, Fontsource (IBM Plex) |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`) |
| **Database** | PostgreSQL 16 (PostGIS image in CI), SQLAlchemy 2.0 (async) + `asyncpg`, Alembic, `psycopg` (sync, migrations), GeoAlchemy2 |
| **Auth/Security** | Argon2 (`argon2-cffi`), PyJWT, `cryptography` (Fernet for MFA), `phonenumbers`, HMAC (OTP + identity fingerprints) |
| **ML** | LightGBM, SHAP, pandas, numpy (training/eval pipeline; no artifacts shipped) |
| **Routing** | OSRM (self-hosted HGV profile via Docker), `requests` |
| **Testing** | pytest + pytest-asyncio (backend), Vitest + Testing Library (frontend unit), Playwright (e2e) |
| **CI/CD & Deploy** | GitHub Actions, Docker, Render (backend blueprint), Vercel (frontend), Neon (PostgreSQL) |

---

## 4. System Architecture

**Style:** modular monolith — one React SPA, one FastAPI service, PostgreSQL persistence, with
strict separation between deterministic domain logic, HTTP routes, persistence, and adapters.

```mermaid
flowchart LR
  subgraph Client
    FE[React + TypeScript + Leaflet<br/>Vite SPA]
  end

  subgraph Backend["FastAPI Backend (modular monolith)"]
    API[API Routers<br/>/api/*]
    AUTH[AuthN/Z<br/>Argon2 · JWT · TOTP MFA · SMS OTP]
    DOMAIN[Deterministic Domain<br/>rules · geo · finance · bundling]
    MATCH[Matching Engine]
    MLW[ML Wrappers + Gating]
    ADAPT[Routing & Source Adapters]
    JOBS[Background Jobs<br/>driver-rest monitor]
  end

  DB[(PostgreSQL<br/>asyncpg)]
  OSRM[(OSRM HGV<br/>road routing)]
  SMS[TextBee SMS]
  DISK[(Private uploads<br/>local disk)]

  FE -->|HTTPS /api| API
  API --> AUTH
  API --> MATCH
  MATCH --> DOMAIN
  MATCH --> MLW
  MATCH --> ADAPT
  ADAPT --> OSRM
  AUTH --> SMS
  API --> DB
  JOBS --> DB
  API --> DISK
```

### Request pipeline (matching)

```mermaid
flowchart TD
  A[Authenticate + authorize] --> B[Validate truck, route, request]
  B --> C[Load fixed original route]
  C --> D[Verify road route via OSRM adapter]
  D --> E[Load manual + demo cargo]
  E --> F[Deterministic hard checks]
  F --> G{Distance/time/bundle checks}
  G -- fail / unknown --> H[Not eligible + explain]
  G -- all pass --> I[Explicit cost + net contribution]
  I --> J[Transparent baseline rank]
  J --> K{ML artifacts present<br/>and integrity-valid?}
  K -- yes --> L[ML rank eligible candidates]
  K -- no --> M[Keep baseline ranking]
  H --> N[Persist MatchRun]
  L --> N
  M --> N
```

### Separation of concerns (backend)

- `backend/app/domain/` — pure geometry + deterministic rules (unit-testable without a DB).
- `backend/app/api/` — HTTP routes.
- `backend/app/models.py`, `db.py` — PostgreSQL models and async sessions.
- `backend/app/routing_adapters/` — OSRM behind a verified client + fail-closed fallback.
- `backend/app/source_adapters/` — manual / synthetic / CSV / public-API sources.
- `backend/app/ml_wrappers/` — ML inference gated behind deterministic eligibility.
- `backend/app/services/` — OTP, SMS, OCR, geocoding, compliance monitor, integrations.

---

## 5. Project Directory Structure

```
OptiFreight_AI/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, routers, exception handlers, lifespan
│   │   ├── config.py               # Pydantic settings (env-backed; no secrets in source)
│   │   ├── db.py                   # Lazy async engine/session (pool_pre_ping, recycle)
│   │   ├── models.py               # 24 SQLAlchemy tables (authoritative schema)
│   │   ├── database/models.py      # Compatibility re-export shim for Alembic/older imports
│   │   ├── schemas.py              # Pydantic request/response models
│   │   ├── role_hierarchy.py       # Portal tier map (placement only, not permissions)
│   │   ├── ml_features.py          # Feature contract (no-imputation)
│   │   ├── api/                    # Routers: auth, routes, cargo, matching, shipments,
│   │   │                           #   fleet, admin, integrations, billing, documents,
│   │   │                           #   driver_verification, workflows, delivery_proofs,
│   │   │                           #   enforcement, health
│   │   ├── authentication/         # security (Argon2/JWT), dependencies, MFA, router
│   │   ├── domain/                 # rules, geo, finance, bundling, routes, scoring,
│   │   │                           #   regulatory, plans, india_vehicle_limits
│   │   ├── explain/                # decision builder + human-readable explanations
│   │   ├── finance/                # costs, net contribution
│   │   ├── planner/                # generator, greedy, validator, budget/day counters
│   │   ├── ml_wrappers/            # gating, model_a/b/c, shap_explainer
│   │   ├── routing_adapters/       # client (OSRM), fallback (fail-closed), cache
│   │   ├── services/               # otp, sms, ocr, geocoding, unctad, integrations,
│   │   │                           #   driver_compliance_monitor
│   │   ├── simulator/              # scenario generator, seed data
│   │   └── source_adapters/        # csv_import, synthetic, public_api
│   ├── alembic/versions/           # 23 migrations (0001 … 0023_subscription_prices)
│   ├── tests/                      # 34 pytest files
│   ├── scripts/                    # cleanup_live_e2e, test_textbee_otp
│   ├── Dockerfile                  # python:3.11-slim, uvicorn on $PORT
│   ├── alembic.ini · pyproject.toml · requirements.txt · requirements-ocr.txt
├── frontend/
│   ├── src/
│   │   ├── api/                    # httpApi, client, mock adapter, types
│   │   ├── auth/                   # AuthProvider, permissions, Require* guards
│   │   ├── components/             # AppShell, DecisionPanel, maps, UI primitives
│   │   ├── pages/                  # 50+ role-specific portal pages
│   │   ├── state/                  # Branding / Locale / Theme / Workspace providers
│   │   ├── lib/ · hooks/ · styles/
│   │   └── __tests__/              # 22 Vitest files
│   ├── e2e/                        # Playwright specs (smoke, role-portals, http-*)
│   ├── public/                     # manifest, service worker, icons
│   ├── package.json · vite.config.ts · playwright.config.ts · vercel.json
├── ml/
│   ├── features.py · generate_synthetic_dataset.py · data_manifest.json
│   ├── training/                   # prepare_splits.py, train_models.py
│   └── reports/                    # model_a/b evaluation JSON (simulated labels)
├── routing/
│   ├── profiles/hgv.lua           # Baseline OSRM HGV profile
│   ├── Dockerfile.osrm · docker-compose.osrm.yml · build_osrm_data.sh
│   └── corridors.geojson
├── config/default.yaml            # Non-secret defaults
├── DATASETS/                      # Synthetic datasets + manifests (research only)
├── docs/                          # Architecture, data model, status, deployment, etc.
├── scripts/                       # seed_demo_database.py, inventory, checks
├── render.yaml                    # Render blueprint (backend)
├── requirements.txt               # → -r backend/requirements.txt
├── pytest.ini · setup.bat · run*.bat · migrate.bat
└── .env.example                   # Template only; never overwrite a real .env
```

---

## 6. Database Design

PostgreSQL via SQLAlchemy 2.0 async. Conventions: UUID string PKs, `DateTime(timezone=True)`
timestamps (stored UTC, shown in IST), `JSONB` for flexible payloads, **unknown = NULL (never 0)**.
All table relationships are expressed as foreign keys (no ORM `relationship()` declarations).
The authoritative schema is `backend/app/models.py` (24 tables); `backend/app/database/models.py`
only re-exports a subset for Alembic/legacy imports.

### Core entities

| Table | Purpose | Key columns / notes |
|---|---|---|
| `app_users` | Accounts (all roles) | `email` (unique), `phone` (unique, nullable), `role`, `approval_status`, `organization_id`, `profile` (JSONB), MFA fields, `banned`/`blacklisted`, `identity_fingerprints` |
| `organizations` | Companies | `owner_user_id` (FK, unique), `status`, `approval_status`, `profile` (JSONB) |
| `demo_subscriptions` | Plan selection | `scope_key` (unique), `plan`, `status`, `current_period_end`, `current/pending_price_inr` |
| `subscription_plan_prices` | Monthly price catalog | composite PK (`account_type`,`plan`), `monthly_price_inr` |
| `subscription_price_changes` (+ `_notifications`) | Price-change audit + notifications | previous/new price, dedup unique constraint |
| `manual_cargo` | Cargo listings | `owner_id`, `category`, `weight_kg`, `pickup`/`drop` (JSONB), windows, `assignment_status`, `expires_at`, `source_type`, `source_file_sha256` |
| `match_runs` | Matching audit | `user_id`, `route_id`, `route_version`, `response` (JSONB) |
| `shipments` | Accepted cargo jobs | `user_id`, `run_id`, `candidate_id`, `status`, `status_history` (JSONB), `route_polyline` |
| `fleet_drivers` | Driver profiles | `organization_id`, `email`, `license_fingerprint`, `banned`/`blacklisted`, `verification_status` |
| `fleet_containers` | Trucks | `driver_id`, `registration_number`, `truck` (JSONB), `documents` (JSONB) |
| `driver_rest_events` | Rest ledger | `driver_id`, `shipment_id`, `started_at`/`ended_at` |
| `delivery_proofs` | Proof uploads/reviews | `shipment_id`, `file_storage_key` (unique), `status` |
| `registration_otps` | SMS OTP challenges | `phone`, `otp_hash`, `purpose`, `verifier_version`, `delivery_status` |
| `mfa_login_challenges` | MFA login challenges | `user_id`, `expires_at`, `consumed` |
| `driver_reports` / `driver_strikes` / `strike_challenges` / `client_report_challenges` | Safety enforcement | reviewed strikes, appeals, one-pending-challenge constraint |
| `permanent_bans` / `ban_identities` | Append-only bans + HMAC fingerprints | ban-reuse prevention |
| `blacklist_events` / `platform_audit_logs` / `in_portal_notifications` / `company_owner_requests` / `driver_cargo_requests` | Audit, notifications, workflows | tenant/organization scoping |

### Relationships (FK graph, abridged)

```mermaid
erDiagram
  app_users ||--o{ manual_cargo : owns
  app_users ||--o{ match_runs : runs
  app_users ||--o{ shipments : creates
  app_users ||--o{ organizations : owns
  organizations ||--o{ company_owner_requests : receives
  fleet_drivers ||--o{ fleet_containers : has
  fleet_drivers ||--o{ driver_rest_events : logs
  shipments ||--o{ delivery_proofs : proves
  shipments ||--o{ driver_rest_events : tracks
  manual_cargo ||--o{ driver_cargo_requests : requested_by
  match_runs ||--o{ driver_cargo_requests : sourced_from
  driver_reports ||--o{ driver_strikes : produces
  driver_strikes ||--o{ strike_challenges : challenged_by
  demo_subscriptions ||--o{ subscription_price_change_notifications : notifies
```

> Many `organization_id` columns and `shipments.assigned_driver_id` / `fleet_container_id` are
> stored as plain string/UUID values **without** DB-level FK constraints (soft references).

### Migrations

Alembic, linear chain from `0001_initial` → **`0023_subscription_prices`** (current head).
Migrations are **never** run automatically by the app launcher; apply them explicitly (see below).

---

## 7. API Documentation

All routers are mounted under the **`/api`** prefix (except `/health`, defined directly on the app).
Interactive docs are available at **`/docs`** when the server is running. Authentication uses a
`Bearer` JWT. Role/ownership checks are enforced per route.

### Health
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/health/ready` | Database readiness (`SELECT 1`) |
| GET | `/api/health/ping` | Health router ping |

### Authentication — `/api/auth`
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register/start` | Begin registration, send SMS OTP (202) |
| POST | `/auth/register/verify` | Verify OTP, create account (201) |
| POST | `/auth/register` | Legacy endpoint (410 Gone) |
| POST | `/auth/login` | Sign in (name / phone / email + password); may return `mfa_required` |
| POST | `/auth/mfa/login/complete` | Complete MFA challenge |
| GET | `/auth/mfa` | MFA status |
| POST | `/auth/mfa/enrollment/start` · `/confirm` · `/disable` | Manage TOTP MFA |
| POST | `/auth/phone/change/start` · `/verify` | Change phone via OTP |
| POST | `/auth/identity/admin` | Enroll Company Admin identity fingerprints |
| GET | `/auth/me` | Current account |

### Routes — `/api/routes`
| GET | `/routes` · `/routes/{route_id}` | List / fetch demo corridors |
| POST | `/routes/{route_id}/verify` | Verify a route via OSRM |

### Cargo — `/api/cargo`
| GET/POST | `/cargo/manual` | List / create manual listing |
| POST | `/cargo/import/csv` | CSV import (201) |
| DELETE | `/cargo/manual/{cargo_id}` | Remove listing (204) |

### Matching — `/api/matching`
| POST | `/matching/run` | Run deterministic matching over a route |
| POST | `/matching/driver/find-cargo` | Driver matching on an assigned shipment |

### Shipments — `/api/shipments`
| POST/GET | `/shipments` | Accept (race-safe) / list |
| GET | `/shipments/{id}` | Fetch |
| POST | `/shipments/{id}/assignment` · `/advance` · `/cancel` | Lifecycle actions |

### Fleet — `/api/fleet`
| GET/POST/DELETE | `/fleet/drivers` · `/fleet/drivers/{id}` | Manage drivers |
| GET/POST/PUT/DELETE | `/fleet/containers` · `/{id}` | Manage trucks/containers |
| GET/POST | `/fleet/me/rest-status` · `/rest-events` · `/rest` | Rest tracking |
| PUT | `/fleet/containers/{id}/permit-metadata` | Permit metadata |
| POST | `/fleet/drivers/{id}/verify` | Driver verification |

### Billing (demo) — `/api/billing`
| GET/POST | `/billing/subscription` | View / select plan |
| POST | `/billing/subscription/cancel` | Cancel at period end |
| GET | `/billing/plan-prices` | View catalog |
| PUT | `/billing/plan-prices/{account_type}/{plan}` | Owner sets price |
| GET | `/billing/plan-price-changes` | Price-change history |

### Documents (private) — `/api/documents`
| POST | `/documents/vehicles/{id}/{type}` · `/drivers/{id}/{type}` · `/cargo/{id}/hazardous-safety` | Upload |
| POST | `/documents/ocr/preview` | OCR preview |

### Delivery Proofs — `/api/delivery-proofs`
| GET/POST | `/delivery-proofs` | List / submit (201) |
| POST | `/delivery-proofs/{id}/review` | Review |
| GET | `/delivery-proofs/{id}/file` | Download (private) |

### Integrations (optional) — `/api/integrations`
| GET | `/integrations/status` | Provider readiness |
| POST | `/integrations/ewaybill` · `/identity/verify` | Optional provider calls |

### Enforcement & Profiles — `/api/enforcement` (no prefix)
Profiles: `GET /profiles/me`, `/profiles`, `/profiles/{user_id}`,
`/profiles/drivers/{driver_id}`, `/profiles/companies/{organization_id}`, `/profiles/company`.
Reports: `GET /reportable-shipments`, `GET /client/accepted-companies`,
`POST/GET /reports`, `POST /reports/{id}/review`, `POST /reports/{id}/challenge`,
`POST /company/owner/reports/{id}/review`.
Strikes/challenges: `GET /strikes`, `/strikes/{id}`, `POST /strikes/{id}/challenge`,
`GET /challenges`, `POST /challenges/{id}/review`,
`POST /company/owner/challenges/{id}/review`, `POST /strikes/{id}/remove`.
Blacklists/bans: `POST /blacklists/{type}/{id}`, `GET /blacklists`,
`POST /bans/{type}/{id}`, `GET /bans`.

### Portal Workflows — `/api/workflows` (no prefix)
Companies/branding: `GET /companies`, `/company/branding`, `/companies/available`,
`/companies/{id}/admins`; `POST /company/requests/branding`, `/company/requests/details`.
Platform Owner: `GET /platform/dashboard`, `/platform/clients`, `/platform/companies/{id}`,
`/platform/companies/{id}/admins[/:admin]`, `/platform/companies/{id}/drivers[/:driver]`,
`/platform/clients/{id}[/shipments[/:shipment]]`, `/platform/audit`;
`PUT /platform/clients/{id}/review`, `/platform/companies/{id}/review`,
`/platform/company-requests/{id}/decision`.
Company/client profiles & dashboards: `GET/PUT /company/owner/profile`, `/company/admin/profile`,
`/driver/profile`, `POST /driver/profile/complete`, `GET /company/access`,
`GET /company/owner/dashboard`, `/company/owner/deliveries[/:id]`,
`/company/admin/dashboard`, `/company/admin/deliveries[/:id]`, `/client/shipments[/:id]`.
Driver cargo & requests: `GET /driver/cargo`, `POST /driver/cargo/{id}/request`,
`GET /driver/cargo-requests`, `POST /driver/cargo-requests/{id}/cancel`,
`GET /company/cargo-requests`, `POST /company/cargo-requests/{id}/review`,
`GET /driver/assignments`, `GET /company/owner/team/{kind}[/{id}]`,
`GET /company/admin/drivers[/:id]`.
Notifications: `GET /notifications`, `POST /notifications/read-all`,
`POST /notifications/{id}/read`.

> This is a representative map of the implemented routes; run the server and open `/docs`
> for the complete, always-current contract.

---

## 8. Important Technical Workflows

### 8.1 Deterministic eligibility (fail-closed)
`backend/app/domain/rules.py::evaluate_candidate` produces a list of checks, each with a verdict
of `pass` / `fail` / `unknown`. A candidate is **eligible only if every check is `pass`**;
any `fail` → not eligible; otherwise `unknown` → not eligible. Checks include capacity, listing
status, body compatibility (matrix), route mode (on/off-route with ≤40 km combined round-trip
excursion, inclusive), per-stop excursions, combined detour, pickup time window, and regulatory.

### 8.2 Matching run and transaction boundary
`POST /api/matching/run` loads the fixed route, verifies it via the routing adapter, loads open
manual + demo cargo, runs hard checks, adds stop-order / job-cap / distance-budget / time-budget
checks, computes explicit incremental cost and net contribution, ranks by transparent baseline,
optionally applies ML to already-eligible candidates, then persists a `MatchRun` and commits once.

### 8.3 Concurrency handling (race-safe acceptance)
`POST /api/shipments` locks the owner row (`SELECT … FOR UPDATE`) and each cargo listing
(`FOR UPDATE`) so simultaneous accepts cannot race trip caps, the daily cap, or duplicate
acceptance. Only `manual` source cargo with every check `pass` can be accepted; synthetic/mixed
cannot.

### 8.4 Bundling
`backend/app/domain/bundling.py` builds bounded bundles (default max size 3) from individually
eligible listings: same category, single pickup day, smallest-enclosing-circle pickup/drop radii
≤5 km, aggregate payload and route-order load feasibility (load never < 0 or > capacity),
feasible route-ordered pickup schedule, and aggregate distance/time budgets. Original singles are
preserved.

### 8.5 Background failure recovery
`services/driver_compliance_monitor.py` runs a 60-second loop during the app lifespan. If
`DRIVER_AUTO_BLACKLIST` is on, drivers with active work and no recent rest record are
auto-blacklisted (reversible). Any error is logged and swallowed so the API stays alive — the
monitor never claims compliance on failure. The engine is disposed on shutdown.

### 8.6 Authentication & MFA
Login verifies Argon2 password (or server Owner credentials with constant-time compare),
enforces approval/ban/company-status gates, and — if MFA is enabled — issues a short-lived
`MfaLoginChallenge` (rate-limited, replay-protected) completed via TOTP. JWTs require a ≥32-char
secret. OTP verifiers are HMAC-bound (derived from the JWT secret when not set explicitly).

### 8.7 Routing verification & fallback
`routing_adapters/client.py` calls OSRM and **verifies** the response (code, geometry, positive
metrics, WGS84 bounds, endpoint snap ≤ limit). A route is `verified` **only** if the primary
endpoint is a confirmed HGV profile. `fallback.py` is fail-closed: on `RoutingUnavailable` it
returns `verified: false` and never substitutes straight-line distance. External fallback is
off by default.

### 8.8 ML gating
`ml_wrappers/gating.py` only allows candidates whose `eligible == "pass"` and all checks `pass`.
`model_a.py` / `model_b.py` validate artifact name, version, feature schema, exact feature tuple,
and SHA-256 before loading; any mismatch → `predict()` returns `None` and ranking stays baseline.
With no artifacts present (this checkout), ML is effectively gated off by design.

---

## 9. Installation

**Prerequisites:** Python 3.11+ (3.13 recommended), Node.js 20+ (CI uses 22), PostgreSQL 16+,
and Docker (optional, for containerized runs / OSRM).

> The repository ships Windows helper scripts (`setup.bat`, `run*.bat`, `migrate.bat`). The
> cross-platform commands below are verified against the actual project configuration
> (`backend/requirements.txt`, `frontend/package.json`, `pytest.ini`, `alembic.ini`).

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Frontend
cd ../frontend
npm ci

# 3. Configure environment
cp ../.env.example ../.env        # then edit ../.env (never overwrite an existing .env)
```

Create the PostgreSQL database named in `DATABASE_URL`, then apply migrations:

```bash
cd backend
alembic upgrade head              # current head: 0023_subscription_prices
```

Run both services:

```bash
# Backend (from repo root)
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Frontend (separate terminal)
cd frontend && npm run dev        # http://localhost:5173 (proxies /api → :8000)
```

- API docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/health` · Readiness: `http://127.0.0.1:8000/health/ready`

For local development set `VITE_API_MODE=http` and leave `VITE_API_BASE_URL` empty (Vite proxies
`/api`). Use `VITE_API_MODE=mock` only for the built-in demonstration adapter.

---

## 10. Environment Variables

Secrets live **only** in the root `.env` (never in source, never in `VITE_*` variables).
See `.env.example` for the full annotated template. Key variables:

### Backend (server-only)
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Async PostgreSQL URL (`postgresql+asyncpg://…`) |
| `MIGRATION_DATABASE_URL` | Optional **direct** URL for Alembic (not a pooled endpoint) |
| `JWT_SECRET_KEY` | JWT signing secret, **≥32 chars** (required) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime (default 60) |
| `MFA_ENCRYPTION_KEY` | Fernet key for TOTP secrets (stable; don't rotate) |
| `PLATFORM_OWNER_EMAIL` / `PLATFORM_OWNER_PASSWORD` | Server-only Owner bootstrap |
| `CORS_ORIGINS` | Comma-separated exact allowed origins |
| `OSRM_URL` / `OSRM_FALLBACK_URL` / `OSRM_ALLOW_EXTERNAL_FALLBACK` / `OSRM_TIMEOUT_SECONDS` / `OSRM_MAX_SNAP_DISTANCE_KM` / `OSRM_TRUCK_PROFILE_CONFIRMED` | Routing |
| `TEXTBEE_API_KEY` (+ `TEXTBEE_DEVICE_ID`, `TEXTBEE_BASE_URL`) | SMS OTP (the only value you must set) |
| `OTP_*` (`OTP_TTL_SECONDS`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_ATTEMPTS`, `OTP_MAX_SENDS_PER_WINDOW`, `OTP_RATE_WINDOW_SECONDS`, `OTP_HMAC_SECRET`) | OTP policy |
| `BAN_SMS_ENABLED` | Outbound ban SMS (keep `false` unless authorized) |
| `DOCUMENT_STORAGE_DIR` / `MAX_DOCUMENT_UPLOAD_MB` | Private uploads |
| `DRIVER_REST_MISSED_AFTER_HOURS` / `DRIVER_AUTO_BLACKLIST` | Rest monitor |
| `IDENTITY_FINGERPRINT_SECRET` | HMAC secret for identity fingerprints |
| `EWAYBILL_*` / `IDENTITY_VERIFICATION_*` / `GEOCODING_*` / `UNCTAD_*` | Optional integrations |
| `APP_ENV` | `development` / `production` |

### Frontend (public, build-time; `VITE_`-prefixed only)
| Variable | Purpose |
|---|---|
| `VITE_API_MODE` | `http` (real API) or `mock` (demo data) |
| `VITE_API_BASE_URL` | Hosted backend origin (empty for local proxy) |
| `VITE_GOOGLE_MAPS_EMBED_KEY` | Optional Maps Embed key (else Leaflet minimap) |

> No secret values are reproduced in this README.

---

## 11. Running Locally with Docker

**Backend image** (`backend/Dockerfile`, Python 3.11-slim, binds `$PORT`, default 8000):

```bash
# From the repository root
docker build -f backend/Dockerfile -t optifreight-api:local .
docker run --rm -p 8000:8000 \
  --env-file .env \
  -e PORT=8000 \
  optifreight-api:local
```

The container expects a reachable PostgreSQL (set `DATABASE_URL` in `.env` / `-e`) and does not
run migrations automatically — apply `alembic upgrade head` against the target DB first.

**OSRM HGV routing** (`routing/`):

```bash
# 1. Supply a legally sourced PBF at routing/data/india.osm.pbf
# 2. Build the graph (extract → partition → customize)
sh routing/build_osrm_data.sh
# 3. Serve on :5000
docker compose -f routing/docker-compose.osrm.yml up -d
```

Keep `OSRM_TRUCK_PROFILE_CONFIRMED=false` until the HGV graph and representative routes have
been independently reviewed.

**Deployment blueprint:** `render.yaml` defines the backend web service (Docker, Singapore,
health check `/health/ready`, secrets marked `sync: false`). The frontend deploys to Vercel
(`frontend/vercel.json`) and the database to Neon. See `docs/DEPLOYMENT.md`.

---

## 12. Testing

> **Verification note:** the commands below are taken from the project's actual configuration.
> In the environment where this README was generated, backend and frontend dependencies were
> **not installed**, so the suites were **not re-executed here**. The "Documented results"
> reflect the project's own status report (`docs/STATUS.md`, 2026-11-24) and are labelled as
> such — they are not a fresh run.

### Backend (pytest)
```bash
cd backend
python -m pytest -q                 # full suite (see DB-gated note below)
```
`pytest.ini` sets `pythonpath = backend` and function-scoped async loops.

- **Pure unit tests** run without external services (domain rules, geo, finance, bundling,
  security, schemas, role hierarchy, routing verification with fake routing, ML loading/metrics,
  provider boundaries, etc.).
- **PostgreSQL-gated tests** require a migrated DB and `OPTIFREIGHT_RUN_DB_TESTS=1`:
  `test_mfa_postgres.py`, `test_otp_postgres.py`, `test_delivery_proofs_postgres.py`.

```bash
# With a migrated PostgreSQL available:
OPTIFREIGHT_RUN_DB_TESTS=1 python -m pytest -q backend
```

### Frontend (Vitest)
```bash
cd frontend
npm run typecheck
npm test                # vitest run
npm run build           # tsc --noEmit && vite build
```

### End-to-end (Playwright)
```bash
cd frontend
npm run e2e                                   # mock-mode demo browser tests
# Live HTTP role tests (require backend + migrated DB + TEXTBEE_API_KEY):
VITE_API_MODE=http OPTIFREIGHT_RUN_HTTP_E2E=1 npm run e2e -- http-auth.spec.ts http-role-portals.spec.ts
```

### CI
`.github/workflows/backend.yml` runs, on push/PR: a PostgreSQL (PostGIS) service, `alembic
upgrade head`, the backend suite with `OPTIFREIGHT_RUN_DB_TESTS=1`, and frontend
typecheck + unit tests + build + Playwright.

### Documented results (from `docs/STATUS.md`, 2026-11-24 — not re-run here)
- **Frontend:** typecheck passed; **70 Vitest tests passed**; production build passed.
- **Backend (focused):** 43 passed (role/auth/domain); broad collectable suite **168 passed,
  12 skipped**, with 1 known SMS-provider boundary failure
  (`test_sms_does_not_send_when_provider_is_unconfigured`).
- **Playwright (mock):** 5 passed, 3 failed, 2 live-HTTP skipped; focused Owner-navigation
  flow passed.
- **Alembic:** `current` and `heads` both report `0023_subscription_prices`.

---

## 13. Screenshots

> No screenshots are bundled in this repository. Add captures here once the app is running,
> e.g.:
>
> - `docs/screenshots/landing.png` — public landing page
> - `docs/screenshots/owner-dashboard.png` — Platform Owner dashboard
> - `docs/screenshots/matching-results.png` — matching candidates + decision panel
> - `docs/screenshots/delivery-proof.png` — proof upload/review

---

## 14. Future Improvements

- **Ship & verify ML artifacts**: train Models A/B, run integrity checks, and enable ML ranking
  with real (non-simulated) evaluation; implement Model C.
- **Verified HGV routing**: host a reviewed India HGV graph, validate representative corridors,
  then set `OSRM_TRUCK_PROFILE_CONFIRMED=true`.
- **Regulatory adapters**: integrate trusted, current jurisdiction sources so checks stop being
  `unknown`.
- **Payments**: add an invoicing + payment-provider integration (today billing is demo-only).
- **Production persistence**: move private uploads to durable object storage with malware
  scanning, retention/deletion, and encrypted backups.
- **Live GPS / telemetry** (with consent) to replace user-reported location.
- **Test coverage**: make the full backend suite collectable (two files import absent modules),
  fix the known SMS boundary test, and expand authenticated live-browser coverage.
- **Observability**: structured logging, metrics, tracing, and alerting.
- **Accessibility & i18n**: broaden locale coverage and audit WCAG conformance.

---

## 15. Implementation Status & Verification Notes

This is an **active college/demo build**, not a production-ready system. To keep claims honest:

**Verified from source during this audit**
- 24 DB tables, 23 linear migrations (head `0023_subscription_prices`), ~130 routes across 14
  routers, fail-closed matching with row-locked acceptance, background rest monitor, Argon2 +
  JWT + optional TOTP MFA + HMAC-bound SMS OTP, deterministic-baseline ranking with gated ML.

**Could NOT be verified in this environment (flagged, not assumed)**
- **Tests were not executed** (no installed backend/frontend dependencies); results quoted are
  the project's documented ones.
- **No ML model artifacts** are present (`ml/models/` absent); `ml/data_manifest.json` claims
  artifacts that are not in this checkout. Backend runs in baseline mode.
- **No live OSRM/HGV graph**; routing is illustrative and `OSRM_TRUCK_PROFILE_CONFIRMED=false`.
- **Migrations not applied here**; head derived from the revision graph, not a live DB.
- **No screenshots** exist in the repo.
- **Minor doc drift**: some docs cite older migration heads (`0016`/`0019`); the verified head
  is `0023`.

**Non-negotiable invariants (from the codebase)**
- Original route is immutable during matching; unknown checks are never eligible.
- ML can never override hard eligibility; synthetic data/models are labelled as such.
- No live GPS; net contribution = revenue − explicit incremental costs.

See `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/DEPLOYMENT.md`,
`ml/README.md`, and `routing/README.md` for deeper detail.
```
