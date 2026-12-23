# Revamp Target Architecture

**Status:** decided by AI on the user's instruction ("Decide all best patterns and architect the whole system", 2026-12-17). It is the basis for Application Design. Items that depend on the open follow-up questions are marked **[pending]**.
**Goal:** every one of the 19 screens in `~/Downloads/ERP connections portal redesign - Admin console (1).html` works against a real backend. A new ERP is onboarded through configuration only.

---

## 1. Design principles

The system is data-intensive: many orders, a few dozen slow and unreliable external systems, and a long tail of state per order. The architecture follows from ten principles.

| # | Principle | What it means here |
|---|---|---|
| P1 | **One system of record** | PostgreSQL holds every business fact and every pending piece of work. There are no dual writes to a database plus a message broker. |
| P2 | **Work is data** | Every side effect on the outside world (ERP call, reseller webhook, health probe, status poll) is a row in a durable job table, written in the same transaction as the business change that caused it. |
| P3 | **Immutable facts, derived views** | Orders are event streams. ERP calls are an append-only log. Configuration versions are immutable and content-addressed. Read models are derived and can be rebuilt. |
| P4 | **Idempotent end to end** | Reseller `Idempotency-Key`, a unique order reference per reseller, "look before you resend" after an ambiguous ERP outcome, dedupe keys on inbound webhooks, event IDs on outbound webhooks. |
| P5 | **Isolation per connection** | Each ERP connection has its own concurrency limit, health state and incident. One failing ERP never slows the others. |
| P6 | **Pure core, effects at the edges** | The configuration engine is pure functions: render, interpret, evaluate. HTTP and the database live outside it. Preview, dry run, saved examples, parity replay and property tests all use the same code as production. |
| P7 | **Pin what ran** | Every ERP call records the hash of the exact effective configuration it used. In-flight orders keep their configuration and connection when either changes. |
| P8 | **Evolve schemas explicitly** | The profile document carries `schema_version` with upgrade functions. Database changes go through Alembic, written expand-then-contract. |
| P9 | **Observable by default** | One correlation ID per order across every job hop. OpenTelemetry traces, metrics per connection, structured logs. |
| P10 | **Secure by construction** | Secrets are never in the database or in configuration files, only Key Vault references. Redaction happens while a request is rendered. Outbound calls go through the SSRF guard. AI proposes and never applies (ADR-0024 kept). |

---

## 2. System context

```mermaid
flowchart LR
    OP["Operators: ADMIN, INTEGRATION, ORDER_OPS"]
    RS["Resellers: order API, files, webhooks"]
    IT["IT contact with one-time invite link"]
    O2C["O2C platform"]
    ERP["ERP systems: SAP S/4HANA, NetSuite, Odoo, others by configuration"]
    LLM["Azure AI Foundry"]
    ENTRA["Microsoft Entra ID"]
    KV["Azure Key Vault"]
    OP -- "Admin console over GraphQL" --> O2C
    RS -- "REST v1 and order files" --> O2C
    O2C -- "signed webhooks" --> RS
    IT -- "write one connection secret" --> O2C
    O2C -- "HTTP: REST JSON, OData v2, JSON-RPC" --> ERP
    ERP -- "webhooks where supported" --> O2C
    O2C -- "drafts and proposals" --> LLM
    OP --> ENTRA
    O2C --> ENTRA
    O2C --> KV
```

Text alternative: operators use the Admin console, which calls the platform over GraphQL and signs in through Entra ID. Resellers send orders over REST or as files and receive signed webhooks. An IT contact can write one connection secret through an invite link. The platform calls ERPs over three generic API styles, receives ERP webhooks, asks Azure AI Foundry for drafts, and reads secrets from Key Vault.

---

## 3. Runtime architecture

```mermaid
flowchart TB
    UI["Admin console: React SPA on Azure Static Web Apps"]
    API["api process: FastAPI with GraphQL /operator, REST /v1, /erp-webhooks, health"]
    WK["worker processes: job runner, schedulers"]
    PG[("PostgreSQL 16: facts, jobs, read models, ERP call log")]
    KV[("Key Vault")]
    AI["Azure AI Foundry"]
    ERP["ERPs"]
    RSE["Reseller endpoints"]
    UI --> API
    API --> PG
    WK --> PG
    PG -. "LISTEN/NOTIFY wake-up" .-> WK
    API --> KV
    WK --> KV
    WK --> ERP
    WK --> RSE
    API --> AI
    WK --> AI
    ERP --> API
```

Text alternative: the SPA calls the API. The API and workers share PostgreSQL. Workers are woken through LISTEN/NOTIFY and claim jobs. Only workers call ERPs and reseller endpoints. Both processes read secrets from Key Vault. AI calls come from the API (interactive) and workers (background drafting).

**Two deployables, one codebase.** `api` scales on HTTP load. `worker` scales on job backlog. Both are stateless.

**Removed from the runtime:** Azure Service Bus, the outbox relay, Keycloak, erp-agent-service, the MCP server, and the Odoo and mock containers in deployed environments. Odoo and mocks stay in `docker-compose` for development and tests only.

### Why PostgreSQL replaces Service Bus

- **Volume fits.** The design target is 100,000 orders a day (about 1 per second on average, 20 per second at peak) and about 10 jobs per order. A `FOR UPDATE SKIP LOCKED` job table handles thousands of claims a second on one Flexible Server.
- **Transactions.** Enqueueing in the same transaction as the business write removes the outbox relay and the dual-write class of bugs.
- **Features Service Bus can't give us:**
  - a per-connection concurrency limit ("at most 6 at once")
  - fair claiming across connections
  - retry schedules stored with the job and taken from the ERP type
  - a give-up deadline
  - "hold every job for this connection" during an incident
  - bulk release of 128 jobs at 8 at a time

  All of these are SQL over one table.
- **Fewer moving parts.** One fewer Azure service to secure, monitor, pay for and fail over.

The job runner is written in-house (about 400 lines in `platform/jobs`). The libraries I looked at (procrastinate, pgqueuer) have no "N at once per key" limit or fair claiming across keys, and these are the core of P5.

---

## 4. Code organisation

One package, `o2c`, split into bounded contexts. Each context has the same internal layers. Contexts talk to each other only through the context's `api.py` (public application interface) or through domain events delivered as jobs.

```
src/o2c/
  platform/            shared technical capabilities, no business rules
    db/                SQLAlchemy Core engine, unit of work, migrations helpers
    jobs/              durable job table, runner, scheduler, per-key concurrency, backoff
    http/              httpx client factory, SSRF guard, timeouts
    secrets/           Key Vault client, secret metadata
    auth/              Entra JWT validation, roles, reseller API keys, invite tokens
    telemetry/         OpenTelemetry setup, structlog, correlation IDs
    ids.py, clock.py, errors.py, pagination.py
  engine/              PURE. ERP configuration engine (no I/O, no framework)
    schema/            pydantic models of the ERP type document, JSON Schema export, upgraders
    expr/              lark grammar for "Calculate", allow-listed functions
    paths.py           RFC 9535 JSONPath reads
    transforms.py      copy, look up, translate, by condition, fixed, format, calculate, each
    render.py          operation + context -> HTTP request with per-segment provenance
    interpret.py       response -> extracted values, status rule result, error rule result
    rules.py           condition trees: all/any, is any of, is none of, empty, contains, >, <
    overlay.py         type version + connection changes -> effective document with provenance
    styles/            rest_json, sap_odata_v2, json_rpc envelopes (generic per protocol, not per ERP)
    redact.py, trace.py
  setup/               ERP types, versions, approvals, saved examples, connections,
                       connection changes, subsidiaries, routes, resellers, ERP customer IDs,
                       reseller endpoints, API keys, products, product codes
  gateway/             executes engine plans: auth strategies, CSRF handshake, token cache,
                       per-connection concurrency, ERP call log, health probes
  orders/              order intake (reseller API, files, operator), quote check,
                       Order aggregate (event-sourced), lifecycle, timeline and search read models
  quotes/              quotes and quote lines
  sync/                delivery workflow, tiered status polling, shipments, invoices,
                       inbound ERP webhook inbox
  notifications/       reseller webhook delivery (Standard Webhooks), endpoint health, auto-pause
  exceptions/          conflicts, cause groups, group decisions, connection incidents
  assistant/           drafting ERP types from documents, JSON change proposals,
                       conflict hints, analytics questions over a fixed query catalog
  api/
    operator/          Strawberry GraphQL, one module per screen area
    reseller/          FastAPI REST v1, OpenAPI published
    erp_webhooks/      inbound endpoints
    health.py
  bootstrap.py         builds each context from settings (small, per context)
  worker.py            worker entrypoint
```

Each context contains:

```
<context>/
  domain/              entities, value objects, rules, events. Imports only o2c.engine (if needed) and stdlib
  application/         use cases (commands and queries), ports
  adapters/            Postgres repositories, gateway clients
  api.py               the only thing other contexts may import
  tests/
```

**Import-linter contracts (enforced in CI):**
1. `o2c.engine` imports nothing from `o2c` and no framework, database or HTTP library.
2. `domain` layers import no `adapters`, `application` or framework.
3. A context imports another context only through `<other>.api`.
4. `o2c.api.*` imports only context `api.py` modules and `platform.auth`.
5. Nothing imports `o2c.api` except `bootstrap` and the ASGI entrypoint.

There is no single composition file. `bootstrap.py` calls one `build()` per context.

---

## 5. The configuration engine

### 5.1 Layers

```mermaid
flowchart LR
    T["ERP type version: immutable, hash"]
    C["Connection changes: approved patch list"]
    S["Connection settings: address, sign-in, limits"]
    B["Subsidiary ERP company"]
    E["Effective configuration: hash, provenance per field"]
    T --> E
    C --> E
    S --> E
    B --> E
```

Text alternative: an immutable ERP type version, the connection's approved changes, the connection's settings and the subsidiary's ERP company merge into an effective configuration, with a hash and a record of where each field came from.

- **ERP type version.** States: `draft`, `in_review`, `live`, `retired`. A type has at most one live version and one open draft. Approval needs a second ADMIN (four-eyes). Once approved, a version is never changed.
- **Connection changes.** Field-level patch operations (RFC 6902 subset: `add`, `replace`, `remove` at a field path). A field without a patch keeps following the type, which is what "fields you do not change keep following it" means. Changes also go through approval. When a new type version goes live, every connection's changes are re-applied and validated. A connection whose changes no longer apply stays on the old version and is flagged.
- **Effective configuration.** Stored by content hash (`effective_config`). Recomputed when any input changes. Every ERP call records the hash it used (P7).

### 5.2 Document shape

The document format is the one in the HTML's JSON tab. Its top-level keys are `erp_type`, `version`, `schema_version`, `api_style`, `auth`, `instance_settings`, `company_fields`, `operations`, `status_rules`, `errors`, `retry` and `polling`. The pydantic models use `extra="forbid"`, so unknown keys are rejected. The JSON Schema is exported from the models and used by the UI editor and as the structured-output schema for the assistant.

- `instance_settings` and `company_fields` declare what a connection and a subsidiary must supply. The wizard and the Add subsidiary forms are generated from them, for example "Each connection will need: web address, app login, company ID".
- Operations: `find_existing`, `submit`, `fetch_status`, `fetch_shipments`, `fetch_invoices`, `cancel`, `list_companies` (optional), `verify_company` (optional), `test_sign_in`.

### 5.3 Expressions

- **Reading** response values uses RFC 9535 JSONPath through `python-jsonpath`.
- **Writing** request fields uses structured transforms (`from`, `lookup`, `value_map`, `when/else`, `value`, `format`, `max_length`, `each/map`, `missing`).
- **Calculate** uses a small `lark` grammar: arithmetic, comparisons, and an allow-list of functions (`round`, `substring`, `min`, `max`, `concat`, `coalesce`, `upper`, `lower`, `date`). There is no attribute access, no loops and no `eval`, and evaluation is bounded in steps.
- **Missing-value policy** per field: `empty`, `hold` (the order is held and a conflict raised with the field name) or `default_from`.

### 5.4 Protocol styles, not ERP adapters

ERP-specific code is gone. Three generic protocol styles remain, because protocols are a small fixed set:

| Style | Handles | Used by |
|---|---|---|
| `rest_json` | JSON bodies, query and path templates, pagination by link or offset | NetSuite, Dynamics, most modern ERPs |
| `sap_odata_v2` | `d` and `d.results` envelopes, `/Date(ms)/` dates, `$filter` quoting, CSRF token fetch and retry once on 403 | SAP S/4HANA |
| `json_rpc` | JSON-RPC 2.0 envelope, `execute_kw` call shape, session login | Odoo |

Auth strategies in `gateway`: `basic`, `api_key_header`, `bearer`, `oauth2_client_credentials` (token cached until expiry), `oauth1_hmac_sha256` (NetSuite TBA), `client_certificate` (mTLS, certificate from Key Vault), `odoo_session`. The ERP type lists the allowed methods. The connection picks one.

### 5.5 One code path for every mode

| Mode | Render | Transport | Interpret | Side effects |
|---|---|---|---|---|
| Saved examples, "Test it" | yes | none | yes | none |
| Request tester "Preview only" | yes | none (shows last real answer) | yes | none |
| Request tester "Send for real" | yes | real (test environments only for writes) | yes | ERP call log |
| Wizard "Try it with a test order" (dry run) | yes | sign-in and reads only | yes | none on ERP |
| Production delivery | yes | real | yes | events, jobs, log |
| Parity replay | yes | recorded | yes | report only |

The rule "sending orders for real only works on a test system" is enforced on the server: `submit` and `cancel` from the tester are refused when `connection.environment = production`.

---

## 6. Order flow and the delivery workflow

### 6.1 Intake

- **Reseller REST v1:** `POST /v1/orders` with a required `Idempotency-Key`. An order is unique per reseller and client reference. Each line is checked against an issued quote, within the 2% price tolerance.
- **Files:** Excel or CSV, mapped to orders by a per-reseller file format. The format reuses the engine's transforms (P6).
- **Operator:** the same command as the API, recorded as entered by an operator.
- **Auto-create:** after N clean orders, a reseller's file orders are created without operator review.

### 6.2 Delivery state machine (per order, per connection)

```mermaid
stateDiagram-v2
    [*] --> Ready
    Ready --> Submitting: job claimed within connection limit
    Submitting --> Sent: ERP returned order id
    Submitting --> WaitRetry: transient error rule
    Submitting --> Verify: timeout after sending
    Submitting --> NeedsDecision: terminal error rule
    Submitting --> HeldByIncident: sign-in failed or ERP unreachable
    Verify --> Sent: find_existing found it
    Verify --> Submitting: not found
    WaitRetry --> Submitting: next run time from retry schedule
    WaitRetry --> NeedsDecision: give-up deadline passed
    HeldByIncident --> Ready: incident resolved
    NeedsDecision --> Ready: operator retries or fixes
    NeedsDecision --> Cancelled: operator cancels or rejects
    Sent --> [*]
    Cancelled --> [*]
```

Text alternative: a ready order is submitted when a job slot is free for its connection. Success sends it. A transient error waits and retries on the ERP type's schedule until a deadline, then needs a decision. A timeout after sending triggers a lookup before any resend. A terminal error needs a decision. A sign-in or reachability failure holds the order under a connection incident (no per-order conflict) until the incident is resolved.

- The retry schedule comes from the ERP type (`retry.schedule`, for example 1, 5, 15, 30 minutes, then hourly, with `give_up_after: 24h`).
- **Connection incidents:** the first sign-in or reachability failure opens one incident for the connection. That incident is the Conflicts banner: "7 orders waiting, none lost". Every job for the connection is held. The health probe closes the incident and releases the jobs.
- **Bulk decisions:** a decision on a cause group (for example "Retry 128 orders") releases the jobs. The connection's concurrency limit throttles them (the HTML's "8 at a time").

### 6.3 Status, shipments and invoices

- **Tiered polling** from the type's `polling` block. Each open order has a `next_check_at`. A per-connection scheduler job reads due orders in batches (for example 50 every 15 minutes, every 2 hours after 14 days, never once closed).
- **Inbound webhooks** are stored in an inbox with a dedupe key. Each one schedules an immediate status read for its order, so ERP webhooks are a hint, and the read is the truth.
- **Status rules** produce a canonical status or `NO_CHANGE`. If nothing matches, the status is kept and a warning recorded. The matched rule and the native values are stored on the order event, so the timeline can say "NetSuite said 'Pending Fulfillment', which translates to Confirmed".
- **"4 earlier status checks, no change"** comes from the ERP call log, not from order events, so polling never bloats order streams.

---

## 7. Data architecture

### 7.1 Stores and their roles

| Kind | Tables (main ones) | Pattern |
|---|---|---|
| Configuration (system of record) | `erp_type`, `erp_type_version`, `saved_example`, `connection`, `connection_change`, `effective_config`, `subsidiary`, `subsidiary_route`, `reseller`, `reseller_account`, `reseller_endpoint`, `api_key`, `product`, `product_code`, `quote`, `quote_line`, `file_format`, `invite` | Normalised, versioned rows, JSONB for documents, approval columns |
| Order facts | `order_event` (stream_id, version, type, payload, recorded_at) | Event sourcing, optimistic concurrency on (stream_id, version) |
| Order read models | `order_view`, `order_line_view`, `order_timeline`, `order_search` | Projected **in the same transaction** as the events (strongly consistent for the UI), rebuildable from events |
| Work | `job` (kind, dedupe_key, concurrency_key, run_at, deadline, attempts, state, lease_until, last_error) | Durable queue, SKIP LOCKED, partial indexes on ready jobs |
| Integration log | `erp_call` (connection, order, operation, config hash, redacted request and response, status, duration, matched rule, outcome) | Append-only, **monthly partitions**, dropped after 90 days |
| Inbox and outbox to resellers | `inbound_event`, `webhook_delivery` | Dedupe keys, delivery attempts |
| Exceptions | `cause_group`, `conflict`, `connection_incident`, `health_check` | Grouped by a cause key, one decision per group |
| Audit | `audit_log` | Append-only. The application role has INSERT and SELECT only (no UPDATE or DELETE), which makes it tamper-evident (SECURITY-14) |

### 7.2 Keys, indexes and size

- IDs are UUIDv7: time-ordered, index-friendly, safe to expose. Public prefixed IDs for display (`ord_`, `qot_`, `tnt_`).
- `order_event` at 100,000 orders a day and about 10 events each is about 1 million rows a day. It is partitioned by month on `recorded_at`, with a BRIN index on time and a B-tree on (stream_id, version).
- `erp_call` is the largest table (polling dominates). It is partitioned by month, and the 90-day retention drops whole partitions with no DELETE churn.
- Orders list filters (last 7 days, has a problem, subsidiary, status) are served by composite indexes on `order_view`. Free-text search uses `pg_trgm` on order numbers and reseller names.
- The job table uses a partial index `WHERE state = 'ready'` on (run_at), and one on (concurrency_key) `WHERE state = 'running'`.

### 7.3 Consistency boundaries

- A command changes one aggregate (an order stream or a configuration record), its read model, and enqueues its jobs, all in one transaction.
- Cross-context effects are jobs, so they are at-least-once and handlers are idempotent (each has a dedupe key).
- ERP side effects are the only non-transactional step. P4 covers them: find_existing before resend, and an idempotency reference sent to the ERP where the type supports it.

### 7.4 Analytics (Assistant screen)

- The assistant answers from a **fixed catalog of parameterised, read-only queries** over the read models: rejections by reason, orders per week, top resellers and similar. The LLM picks a query and its parameters through tool calls. It never writes SQL.
- Queries run on a read-only database role with a statement timeout. Every answer shows "data as of".
- A read replica is added only if analytics load shows up in API latency. The design does not need it at the target volume.

---

## 8. APIs

| API | Style | Notes |
|---|---|---|
| Operator | GraphQL (Strawberry) at `/graphql/operator` | Schema split by screen area (setup, orders, conflicts, assistant). Relay cursor pagination, DataLoaders for N+1, typed error unions on mutations. Query depth and cost limits. Generated TypeScript types for the UI |
| Reseller | REST v1 at `/v1` (FastAPI, OpenAPI 3.1) | API keys `o2c_<env>_<prefix>_<secret>` stored as SHA-256 hashes, shown once. `Idempotency-Key` on POST. Rate limit per key. Cursor pagination with `updated_since` |
| Reseller webhooks | Standard Webhooks spec | `webhook-id`, `webhook-timestamp`, `webhook-signature` (HMAC-SHA256), retried every 10 minutes, endpoint auto-paused after 24 hours of failures, up to 5 endpoints per reseller |
| ERP webhooks | `POST /erp-webhooks/{connection_id}` | Verification method declared by the ERP type (HMAC header or path token), inbox and dedupe |
| IT invite | `POST /invites/{token}/secret` | Single-use, 72-hour token stored hashed, scoped to one connection's secret, rate-limited and audited. Its page is outside the operator app |

---

## 9. Security

- **Identity:** Microsoft Entra ID for operators, with app roles ADMIN, INTEGRATION and ORDER_OPS. MFA comes from Entra Conditional Access. The API validates tokens with PyJWT and cached JWKS. Keycloak is removed.
- **Authorization:** deny by default. Role checks are in one module, `platform/auth`. Reseller API keys can only reach that reseller's objects (object-level checks against IDOR).
- **Secrets:**
  - ERP secrets, webhook signing secrets and client certificates live in Key Vault.
  - The database stores the reference and metadata only: who saved it, when, the last 4 characters and the expiry date. There is a reminder 14 days before expiry.
  - The UI can replace a secret but never read it.
- **Configuration safety:** the save-time check rejects any secret-looking value in a configuration document. Base URLs pass the SSRF guard (no private ranges, no metadata IPs, HTTPS only in production).
- **Redaction:** at render time, auth headers, tokens and declared personal-data fields are replaced before anything is logged or stored.
- **Assistant:** no secret access, only redacted samples, structured outputs validated against the schema, and proposals land in drafts only.
- **Web:** CSP without `unsafe-inline`, HSTS, and the other required headers on the SPA host and the API.
- **Supply chain:** hashed lock files (`uv`), `pip-audit` and `npm audit` in CI, container image scanning, Renovate for updates.

---

## 10. Libraries

Each library is chosen for a specific business need. The full justification goes into NFR Requirements.

### Backend (Python 3.12)

| Need | Library | Why this one |
|---|---|---|
| HTTP API and OpenAPI for resellers | FastAPI, uvicorn | Already in use, typed, generates the reseller OpenAPI document |
| Operator GraphQL | Strawberry | Already in use, typed, DataLoaders, fits a screen-shaped API |
| Models and validation, config document schema | pydantic v2, pydantic-settings | Strict models with `extra="forbid"`, JSON Schema export for the UI and the LLM |
| Database access | SQLAlchemy 2.0 **Core** (no ORM), psycopg 3 with a pool | Explicit SQL for SKIP LOCKED, partitions, JSONB and bulk work. No ORM identity-map surprises at volume |
| Migrations | Alembic | Already in use |
| Outbound HTTP | httpx | Timeouts, HTTP/2, client certificates, mockable with respx |
| OAuth 1.0a HMAC-SHA256 and OAuth 2.0 client credentials | Authlib | Maintained, both flows in one library, replaces hand-written NetSuite signing |
| JSONPath | python-jsonpath | Implements RFC 9535, the standard the HTML's `$.d.SalesOrder` paths follow |
| Calculate expressions | lark | Small, safe grammar with no `eval` |
| Spreadsheet intake | openpyxl, stdlib `csv` | Reads xlsx without Excel, streams large files |
| PDF text for assistant drafting | pypdf | Pure Python, no system dependencies |
| LLM | openai SDK (Azure OpenAI endpoint of Azure AI Foundry) | Structured outputs against our JSON Schema, tool calling for analytics |
| Azure | azure-identity, azure-keyvault-secrets, azure-keyvault-certificates | Managed identity, no stored credentials |
| Tokens | PyJWT[crypto] | Entra JWT validation |
| Telemetry and logs | azure-monitor-opentelemetry, opentelemetry-instrumentation-(fastapi, httpx, psycopg), structlog | One trace per order across jobs, JSON logs with correlation IDs |
| Packaging and lock | uv | Fast, hashed, reproducible locks (SECURITY-10) |
| Tests | pytest, hypothesis, respx, testcontainers (Postgres), pytest-xdist | Property tests for the engine, real Postgres for job and partition logic, HTTP replay for parity |
| Quality | ruff, mypy (strict for `engine` and `platform`), import-linter | Existing gates, stricter where the risk is |

**Dropped:** azure-servicebus, azure-monitor-query, the anthropic SDK, the bedrock clients, the hand-written ERP signing code, and the in-house `erp_auth` and `erp_probe` packages (replaced by gateway auth strategies and engine dry runs).

### Admin console (TypeScript)

| Need | Library | Why |
|---|---|---|
| UI runtime and build | React 18, Vite, TypeScript (strict) | Already in use |
| Routing with filter state in the URL | TanStack Router | Type-safe search parameters for the Orders and Conflicts filters, shareable links |
| Server state | TanStack Query with graphql-request | Caching, background refresh, optimistic updates |
| Typed GraphQL | GraphQL Code Generator (client preset) | Types generated from the operator schema, so UI and API can't drift |
| Large tables | TanStack Table, TanStack Virtual | 12,480 orders and 128-order groups without lag |
| Forms | react-hook-form, zod | The wizard, Add subsidiary and Register reseller forms, validated with the same rules as the API |
| JSON editor | CodeMirror 6 with codemirror-json-schema | The "JSON (advanced)" tab with live schema checks, line markers and diff |
| Charts | Recharts | The small bar charts on the Assistant screen |
| Sign-in | @azure/msal-react | Entra ID |
| Fonts | @fontsource/ibm-plex-sans, @fontsource/ibm-plex-mono | Self-hosted, as the project rules require |
| Tests | Vitest, Testing Library, Playwright, axe-core | Unit, end-to-end and accessibility |

---

## 11. Deployment (Azure)

| Component | Service | Notes |
|---|---|---|
| api, worker | Azure Container Apps | Separate apps. Worker scales on the job backlog metric |
| Admin console | Azure Static Web Apps | Security headers configured, no server code |
| Database | Azure Database for PostgreSQL Flexible Server 16 | Zone-redundant HA (single region, F2 = E, F3 = A), PITR backups, TLS only, encrypted at rest |
| Secrets and certificates | Key Vault | RBAC, managed identity per app, least privilege |
| LLM | Azure AI Foundry | Private endpoint where available |
| Telemetry | Application Insights, Log Analytics | Alerts on incidents, job lag, auth failures |
| Images | Azure Container Registry | Scanned |
| Ingress | Container Apps ingress with access logs **[pending: Front Door with WAF if internet-facing reseller API]** | |

**Removed Terraform modules:** messaging (Service Bus), keycloak, agent, mocks, odoo, and the whole `infra/aws-odoo-poc`.

---

## 12. What happens to the old code

| Old | Fate | Replaced by |
|---|---|---|
| `src/modules/integration/erp/infrastructure/*_adapter.py`, `registry.py`, `domain/status_mapping.py` | Deleted after the parity unit | `engine` + `gateway` + ERP type profiles for Odoo, NetSuite and SAP |
| `src/modules/integration/mapping/*` (proposals, code-generation launch, canonical schema registry) | Deleted | Field mapping inside ERP type versions, assistant proposals |
| `erp-agent-service/`, `Dockerfile.agent`, Terraform `modules/agent` | Deleted | `assistant` context (in-process, proposes JSON only) |
| `scripts/mcp_erp.py`, `Dockerfile.mcp`, `requirements-mcp.txt` | Deleted | Not needed |
| `src/shared/messaging` (Service Bus, outbox relay) | Deleted | `platform/jobs` |
| `src/shared/erp_auth`, `src/shared/erp_probe` | Deleted | `gateway` auth strategies, engine dry run |
| `src/shared/llm` (four providers) | Deleted | `assistant` with one Azure AI Foundry client |
| `src/composition.py` (1,406 lines) | Deleted | `bootstrap.py` plus one `build()` per context |
| `src/api/graphql/operator/schema.py`, `types.py` | Deleted | `o2c/api/operator/*` per screen area |
| `src/modules/integration/conflicts`, `deadletters` | Rewritten into `exceptions` | Cause groups and incidents. Dead letters disappear as a concept: failed jobs become conflicts or incidents |
| `src/modules/sales/*`, `reference/*`, `webhooks_*` | Rewritten into `orders`, `quotes`, `setup`, `sync`, `notifications` | The good parts (event-sourced order, quote pricing, Standard-Webhooks-style signing, SSRF guard) are carried over, not copied |
| `ui/` | Replaced | New Admin console |
| `poc/` | Deleted after its ideas are ported into `engine` | |
| `migrations/versions/0001-0029` | Replaced by a new baseline (F1 = A: no production data kept) | |
| `infra/aws-odoo-poc/`, Keycloak realm export, `Dockerfile.keycloak` | Deleted | Entra ID |
| `scripts/mock_netsuite.py`, `mock_sap.py` | Moved to `tests/fixtures/erp/` as recorded-traffic servers | |
| ADRs 0003, 0006, 0021, 0022, 0025, 0026 | Marked superseded by new ADRs written in Application Design | |

---

## 13. Proposed units of work (input to Units Generation)

| Unit | Scope | Deletes |
|---|---|---|
| U1 Platform | New repo layout, `platform/*`, job runner, telemetry, Entra auth, baseline migration, CI gates | `shared/messaging`, `composition.py` (once all contexts move) |
| U2 Engine | Schema, expressions, paths, transforms, render, interpret, rules, overlay, styles, property tests | `poc/` |
| U3 Setup | ERP types, versions, approval, examples, connections, changes, effective config, subsidiaries, routes, resellers, products, product codes, invites | `reference/*`, `mapping/*`, `ERP_CATALOG` |
| U4 Gateway | Auth strategies, CSRF, token cache, concurrency, ERP call log, health probes, incidents | `shared/erp_auth`, `shared/erp_probe` |
| U5 Orders and quotes | Intake (REST v1, files, operator), quote check, event-sourced order, read models | `sales/ordering`, `sales/quoting` |
| U6 Sync | Delivery workflow, tiered polling, shipments, invoices, inbound webhooks | `integration/erp/application/*`, `webhooks_inbound`, `sales/shipment`, `sales/invoicing` |
| U7 Notifications | Reseller webhooks, endpoint health, auto-pause | `webhooks_outbound` |
| U8 Exceptions | Cause groups, conflicts, group decisions, incidents banner | `conflicts`, `deadletters` |
| U9 ERP profiles and parity | Odoo, NetSuite and SAP types, recorded-traffic parity, then deletion of the adapters | All `*_adapter.py`, `registry.py`, `status_mapping.py`, MCP |
| U10 Operator API and Admin console | GraphQL per area, all 19 screens, design tokens, self-hosted fonts | `ui/`, old GraphQL |
| U11 Assistant | Drafting from documents, change proposals, conflict hints, analytics catalog | `erp-agent-service/`, `shared/llm` |
| U12 Infrastructure | Terraform update, removals, alerts, dashboards | `infra/aws-odoo-poc`, Service Bus, Keycloak, agent and mock modules |
