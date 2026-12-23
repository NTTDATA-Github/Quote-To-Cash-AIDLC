# UX Audit — Tickets

Source: [ux-audit.md](../ux-audit.md). Each ticket below is a standalone markdown file with problem, rationale, recommended fix, and acceptance criteria. Grouped into three tracks:

- **design/** — pure visual/CSS fixes: no new logic, state, or endpoints.
- **frontend/** — logic, state, or layout changes, buildable against the existing fixture/mock data layer (no new backend required).
- **backend/** — needs real persistence, authorization, external integration, or server-side logic; several pair with a frontend ticket above.

## The revamp runs on fixtures, not on the real backend

The admin console's React app (`ui/`) queries only a local in-memory mock layer
(`ui/src/data/*/api.ts`) today — no network call of any kind reaches the real GraphQL
backend, even though one already exists and already worked with the *previous* `ui/`
(see `main` branch: it has `api/`/`auth/` folders this revamp replaced). `BE-06` through
`BE-12` and `FE-19` below come from a field-by-field comparison of this revamp's data
layer against the existing operator GraphQL schema (`src/api/graphql/operator/`), plus two
things found along the way that change how big some of these gaps actually are:

- A standalone, already-working proof of concept at `poc/backend/app/engine/` implements
  most of the mapping/status-rule/dry-run engine the Field Mapping and Connections pages
  need (see BE-08, BE-12) — that work is "integrate and persist this," not "design from
  scratch."
- A product catalog (BE-11) was deliberately removed from the backend in an earlier
  increment, not simply never built — reintroducing it reverses that decision and is worth
  confirming, not assuming.

### What matches, what needs new fields, what's net-new

One row per domain, naming the ticket(s) that cover each gap. "Matches" means the existing
schema already models this; it's listed so the gap tickets aren't mistaken for a verdict on
the whole domain.

| Domain | Already matches | Needs new fields/args on existing types | Net-new concept |
|---|---|---|---|
| Orders | Core order, lines, parties (`OperatorOrder`) | Filtering/pagination on `orders`, line item codes, resend mutation — [BE-07](backend/BE-07-order-timeline-projection.md) | Narrative timeline projection — BE-07 |
| Conflicts | Per-order conflict record (`OrderConflictType`), resolve/assign/retry | — | Cause-grouping, bulk actions, connection incidents, approval-gated resolution — [BE-06](backend/BE-06-conflict-grouping-bulk-resolve.md) |
| Connections | Instance registration/credentials (`ErpInstanceType`) | Health, named checks, secret metadata, type version, timeout — [BE-12](backend/BE-12-connection-health-and-detail.md) | Request limits, status-polling config, dry run, sign-in invite — BE-12, BE-08 |
| Subsidiaries | Route assignment (`set_erp_route`) | `status`, `problems`, `timeZone`, `currency`, location, reseller usage — [BE-09](backend/BE-09-subsidiary-pending-move-approval.md) | Pending-move approval, ERP-company picker — BE-09 |
| Resellers | Webhook registration, quotes/orders | `status`, `contactEmail`, endpoint health, `updateTypes` passthrough — [BE-10](backend/BE-10-reseller-order-channels.md) | Inbound Order API / file upload / auto-create (conflicts with ADR-0008 — decision needed) — BE-10 |
| Field Mapping / ERP type doc | One-shot onboarding proposal (`MappingJobType`) | — | Versioned document, transform kinds, missing-value policy, live test, connection overrides — [BE-08](backend/BE-08-field-mapping-configuration-model.md), ported from the `poc/` engine |
| Product catalog | Per-quote-line product/price (no catalog, by design) | — | A shared catalog — but see BE-11's note: this was deliberately removed, confirm before rebuilding |
| Approvals (cross-cutting) | Roles, `require_role`, `performed_by` audit | Pending state + approve/reject action — [BE-01](backend/BE-01-approval-workflow-auth.md) | — |
| Wiring the UI | A working GraphQL client + Keycloak auth exists on `main`'s `ui/`; `.env`'s URL is already correct for it | — | Port the client/auth into this revamp, implement the `VITE_DATA_SOURCE` switch — [FE-19](frontend/FE-19-wire-ui-to-real-backend.md) |

## Suggested order

1. **Quick wins first** (design/ in full, plus FE-10, FE-11, FE-12, FE-13, FE-15, FE-16, FE-18) — small, isolated, no open product decisions.
2. **Wire it up early** (FE-19) — the GraphQL client, Keycloak sign-in, and role guards need no backend work at all (they're a port from `main`'s `ui/`), so there's no reason to wait on the BE-0x tickets to start this. Doing it early also means each BE-0x ticket can be checked against the real app as it lands, via the `VITE_DATA_SOURCE` switch, instead of all at once at the end.
3. **Medium-effort frontend** (FE-01 through FE-07, FE-14, FE-17) — real UI work, still no backend dependency.
4. **Decide, then build** (FE-08, FE-09 + BE-01 through BE-17) — these need a product/design decision or backend work before or alongside the frontend change. Rough dependency order: BE-08's config-engine-vs-codegen decision and BE-12's connection-health decision first (several others read off them), then BE-01 (the shared approval workflow), then BE-06 and BE-09 (which build on BE-01's approval state). BE-10 and BE-11 each need a decision before any code at all. BE-13 depends on BE-08 (no mapping data model to write into otherwise). BE-15 depends on BE-08's Postgres persistence work (don't duplicate the storage layer). **BE-16 should be decided before or alongside BE-11** — BE-11 poses a per-entity, one-off choice that BE-16 reframes as one reusable pattern; deciding BE-11 first risks a decision BE-16 then has to undo. **BE-17 is the direct completion of BE-08** — the document model and UI are real, but nothing in delivery or status reconciliation reads them yet; do it right after BE-08, before trusting the Field Mapping screen as a real control.

**BE-13 through BE-17 were added after the original gap analysis**, from hands-on conversation that followed it (testing the field-mapping chat panel live, walking the reseller order/quote lifecycle end to end, auditing what the config-engine migration itself left unfinished, naming the master-data-vs-O2C-flow distinction the backend never made explicit, and resolving — see [ADR-0028](../../../../docs/adr/0028-order-origin-push-draft-erp-confirms.md) — a real, undocumented contradiction between two shipped commits over where an order originates). This backlog was scoped from a UX audit plus a schema-field-by-field comparison — both bounded exercises — so treat it as the best list known so far, not a closed one; further hands-on use, especially of BE-06 through BE-12 once built, should keep surfacing gaps the same way these five did.

## Design

| ID | Title | Severity |
|---|---|---|
| [DS-01](design/DS-01-conflicts-mobile-breakpoint.md) | Conflicts causes table breaks at mobile width | Critical |
| [DS-02](design/DS-02-erp-types-audience-banner.md) | Signal that ERP types' technical tabs are IT-only | Medium |
| [DS-03](design/DS-03-missing-mapping-styling.md) | Missing-mapping outcome styled the same green as success | Low |
| [DS-04](design/DS-04-raw-id-disclosure.md) | Raw internal IDs shown as prominent header metadata | Low |
| [DS-05](design/DS-05-conflicts-filter-labels.md) | Conflicts' filters show no visible label | Low |
| [DS-06](design/DS-06-field-mapping-toggle-wrap.md) | Field Mapping's Direction toggle wraps badly on mobile | Low |

## Frontend

| ID | Title | Severity |
|---|---|---|
| [FE-01](frontend/FE-01-field-mapping-source-picker.md) | Field Mapping has no way to choose a source field | High |
| [FE-02](frontend/FE-02-fix-signin-mobile-layout.md) | "Fix sign-in" lands on a buried control, wrong page on mobile | High |
| [FE-03](frontend/FE-03-json-diff-view.md) | Build the missing JSON (advanced) view for a draft | High |
| [FE-04](frontend/FE-04-wizard-odoo-option.md) | Connect-an-ERP wizard's ERP picker omits Odoo | High |
| [FE-05](frontend/FE-05-bulk-resolve-confirmation.md) | Bulk conflict resolutions have no confirmation step | High |
| [FE-06](frontend/FE-06-search-ask-basic-wireup.md) | "Search or ask" box does nothing at all | High |
| [FE-07](frontend/FE-07-mobile-list-detail-layout.md) | Mobile: selected item's detail renders below the list | High |
| [FE-08](frontend/FE-08-add-erp-type-stub.md) | Build the already-designed "add ERP type" flow | Medium |
| [FE-09](frontend/FE-09-approve-reject-ui-mock.md) | Build a shared approve/reject UI (mocked) | High |
| [FE-10](frontend/FE-10-nav-badge-invalidation.md) | Nav badge doesn't update after resolving conflicts | Medium |
| [FE-11](frontend/FE-11-show-all-orders-filter-fix.md) | "Show all N in Orders" filters by subsidiary, not cause | Medium |
| [FE-12](frontend/FE-12-rejected-order-fix-path.md) | Rejected order found via Orders has no fix path | Medium |
| [FE-13](frontend/FE-13-register-reseller-escape-guard.md) | Register reseller: Escape discards a filled-in form | Medium |
| [FE-14](frontend/FE-14-assistant-boxes-standardize.md) | Standardize the three assistant boxes, fix orphaned copy | Medium |
| [FE-15](frontend/FE-15-field-mapping-stale-selection.md) | Field Mapping filter change leaves a stale selection | Medium |
| [FE-16](frontend/FE-16-dialog-focus-return.md) | No dialog returns focus to what opened it | Medium |
| [FE-17](frontend/FE-17-wizard-step-mismatch.md) | Wizard allows continuing past unmatched products, then blocks go-live | Medium |
| [FE-18](frontend/FE-18-assistant-nav-stub-cleanup.md) | "Assistant" nav stub and nested `<main>` | Low |
| [FE-19](frontend/FE-19-wire-ui-to-real-backend.md) | Wire the revamped UI to the real backend | High |

## Backend

| ID | Title | Severity |
|---|---|---|
| [BE-01](backend/BE-01-approval-workflow-auth.md) | Pending state + approve/reject for drafts and moves (roles/audit already exist) | High |
| [BE-02](backend/BE-02-assistant-real-nlu.md) | Replace both remaining fake assistant boxes (Connections, Overview) with real extraction | Medium |
| [BE-03](backend/BE-03-search-ask-backend.md) | Real search/ask backend for the top nav box | Medium |
| [BE-04](backend/BE-04-rejected-order-po-number-datamodel.md) | Expose whether an order's reference is a real PO or an ERP-native fallback | Low |
| [BE-05](backend/BE-05-wizard-draft-persistence.md) | Persist wizard drafts server-side | Medium |
| [BE-06](backend/BE-06-conflict-grouping-bulk-resolve.md) | No conflict grouping, bulk resolution, or connection incidents | High |
| [BE-07](backend/BE-07-order-timeline-projection.md) | Orders query has no filtering/pagination or narrative timeline | High |
| [BE-08](backend/BE-08-field-mapping-configuration-model.md) | Field Mapping's data model doesn't exist yet — but a POC engine covers most of it | High |
| [BE-09](backend/BE-09-subsidiary-pending-move-approval.md) | SubsidiaryType is missing most fields, including pending-move approval | Medium |
| [BE-10](backend/BE-10-reseller-order-channels.md) | Reseller order channels (API/files/auto-create) — conflicts with ADR-0008 | Medium |
| [BE-11](backend/BE-11-product-catalog.md) | No product catalog — was deliberately removed; confirm before rebuilding | Medium |
| [BE-12](backend/BE-12-connection-health-and-detail.md) | ErpInstanceType covers almost none of what Connection detail needs | High |
| [BE-13](backend/BE-13-mapping-chat-real-extraction.md) | Field Mapping's chat panel has no understanding at all — it echoes, it doesn't extract | High |
| [BE-14](backend/BE-14-reseller-email-communication-loop.md) | No channel reaches the realistic reseller — quote-out, PO-in, status-out | High |
| [BE-15](backend/BE-15-finish-adapter-retirement.md) | Finish the ERP adapter retirement (SAP, poc/ deletion, MCP parity) | Medium |
| [BE-16](backend/BE-16-master-data-sync-layer.md) | No master-data-sync layer — products, customers, price lists, UOM/tax each handled differently or not at all | High |
| [BE-17](backend/BE-17-mapping-document-not-wired-to-delivery.md) | Field-mapping/status-rule documents (BE-08) don't drive live delivery yet — request-building still reads the static builtin profiles | High |
