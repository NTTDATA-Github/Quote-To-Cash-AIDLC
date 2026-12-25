# UX Audit — Tickets

Source: [ux-audit.md](../ux-audit.md). Each ticket below is a standalone markdown file with problem, rationale, recommended fix, and acceptance criteria. Grouped into four tracks:

- **design/** — pure visual/CSS fixes: no new logic, state, or endpoints.
- **frontend/** — logic, state, or layout changes, buildable against the existing fixture/mock data layer (no new backend required).
- **backend/** — needs real persistence, authorization, external integration, or server-side logic; several pair with a frontend ticket above.
- **polish/** — a deliberate visual/UX polish pass (not bug fixes): design-system foundations, depth and motion, empty/loading states, and other "make it feel professional and crafted" work, scoped 2026-12-24 after the rest of this backlog was asked whether it would deliver that on its own (it doesn't — see [PL-01](polish/PL-01-design-foundations.md) onward).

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

**Decisions made 2026-12-24** (see each ticket for the full reasoning): BE-11/BE-16
(products) → no catalog, redesign the UI ([FE-20](frontend/FE-20-remove-product-matching-ui.md));
BE-10 → stay file/email-only, no reseller Order API; BE-15's SAP question → stays
read-only/MCP-only. These narrow what's left to build; the open items below reflect that.

1. **Quick wins first** (design/ in full, plus FE-10, FE-11, FE-12, FE-13, FE-15, FE-16, FE-18) — small, isolated, no open product decisions.
2. **Wire it up early** (FE-19) — the GraphQL client, Keycloak sign-in, and role guards need no backend work at all (they're a port from `main`'s `ui/`), so there's no reason to wait on the BE-0x tickets to start this. Doing it early also means each BE-0x ticket can be checked against the real app as it lands, via the `VITE_DATA_SOURCE` switch, instead of all at once at the end.
3. **Medium-effort frontend** (FE-01 through FE-07, FE-14, FE-17, FE-20) — real UI work, still no backend dependency.
4. **Backend build order** (no decisions left pending): BE-15's remaining `poc/`/MCP-parity scope (now safe — BE-18 finished porting what it needed out of `poc/`) → BE-19 (sign-in invite, BE-12 slice 3, low priority — BE-14's email infra is ready to reuse) → BE-20 (request-limit/polling config, low priority) → BE-21 (connection-override approval hole, low priority, small) → BE-22 (resolved-conflicts history, low priority, decide-then-maybe-build) → BE-23 (reseller pause enforcement, medium priority, decide-then-build) → BE-24 (mapping assistant credentials/wiring gap) → BE-03, BE-04, BE-05 (independent, slot in anywhere). BE-01, BE-02, BE-06, BE-07, BE-08, BE-09, BE-10, BE-12 Slice 1, BE-13, BE-14, BE-17, BE-18 are closed.
5. **Polish pass** (independent of the backend order above — pure frontend/CSS, no backend dependency): [PL-01](polish/PL-01-design-foundations.md) first (everything else below draws on its tokens), then PL-02/PL-03/PL-05/PL-06/PL-07 in any order, then PL-04 once [FE-14](frontend/FE-14-assistant-boxes-standardize.md) is also being worked (they share the same three boxes — do them together, not PL-04 alone first). Can run in parallel with the backend/medium-effort-frontend tracks above; nothing here blocks or is blocked by them.
6. **BE-24**'s root cause is confirmed and its composition-wiring fix is already committed; what's left is re-verifying the real (non-stub) proposer live once real LLM credentials are configured in a test environment. Do that before PL-04/FE-14 polish the same boxes' visuals — no point polishing the look of a box whose answers aren't confirmed yet.

**BE-13 through BE-17 were added after the original gap analysis**, from hands-on conversation that followed it (testing the field-mapping chat panel live, walking the reseller order/quote lifecycle end to end, auditing what the config-engine migration itself left unfinished, naming the master-data-vs-O2C-flow distinction the backend never made explicit, and resolving — see [ADR-0028](../../../../docs/adr/0028-order-origin-push-draft-erp-confirms.md) — a real, undocumented contradiction between two shipped commits over where an order originates). This backlog was scoped from a UX audit plus a schema-field-by-field comparison — both bounded exercises — so treat it as the best list known so far, not a closed one; further hands-on use, especially of BE-06 through BE-12 once built, should keep surfacing gaps the same way these five did.

## Polish

A live walkthrough of `/login`, `/conflicts`, `/orders`, `/setup/subsidiaries`,
`/setup/erp-types`, and the Field Mapping screen (light/dark/mobile), prompted by the
question "will finishing the rest of this backlog make the product feel professional and
attractive?" The honest answer: closing DS/FE/BE gets a *correct, working* tool, not a
*polished* one — these are different problems. The app's design-token foundation
(`ui/src/styles/tokens.css`) is genuinely solid for color; everything below either extends
it or applies it. [PL-01](polish/PL-01-design-foundations.md) is the one prerequisite —
build it first, the rest draw from it.

| ID | Title | Severity |
|---|---|---|
| [PL-01](polish/PL-01-design-foundations.md) | Design-system foundations — spacing, radius, elevation, motion tokens | High |
| [PL-02](polish/PL-02-depth-and-motion.md) | Give surfaces real depth and give state changes real motion | Medium |
| [PL-03](polish/PL-03-empty-loading-error-states.md) | Shared empty, loading, and error-state components | High |
| [PL-04](polish/PL-04-assistant-visual-language.md) | Consistent visual language for the AI-assisted boxes (pairs with FE-14) | Medium |
| [PL-05](polish/PL-05-branded-shell-screens.md) | Give the login page and other full-page states the product's own identity | Medium |
| [PL-06](polish/PL-06-responsive-navigation.md) | Top nav has no real mobile pattern — it wraps instead of collapsing | High |
| [PL-07](polish/PL-07-iconography-and-table-polish.md) | Standardize iconography and polish dense tables/pill controls | Medium |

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
| [FE-19](frontend/FE-19-wire-ui-to-real-backend.md) | CLOSED — GraphQL client, Keycloak auth, VITE_DATA_SOURCE switch, role-gated routing | High |
| [FE-20](frontend/FE-20-remove-product-matching-ui.md) | Remove the wizard's product-matching step and SubsidiaryDetail's products summary (no catalog, by decision) | Medium |
| [FE-21](frontend/FE-21-wizard-assistant-entry-points.md) | Connect wizard has no assistant entry point at its highest-friction steps | Medium |

## Backend

| ID | Title | Severity |
|---|---|---|
| [BE-01](backend/BE-01-approval-workflow-auth.md) | CLOSED — generic approval primitive built, wired to ERP-type drafts and subsidiary moves | High |
| [BE-21](backend/BE-21-connection-override-approval-hole.md) | approveConnectionOverride has the same self-approval hole BE-01 fixed elsewhere | Low |
| [BE-02](backend/BE-02-assistant-real-nlu.md) | CLOSED — both fake assistant boxes (Connections, Overview) now do real extraction | Medium |
| [BE-03](backend/BE-03-search-ask-backend.md) | Real search/ask backend for the top nav box | Medium |
| [BE-04](backend/BE-04-rejected-order-po-number-datamodel.md) | Expose whether an order's reference is a real PO or an ERP-native fallback | Low |
| [BE-05](backend/BE-05-wizard-draft-persistence.md) | Persist wizard drafts server-side | Medium |
| [BE-06](backend/BE-06-conflict-grouping-bulk-resolve.md) | CLOSED — cause-grouping, bulk resolve/retry, connection incidents, approval-gated resolution | High |
| [BE-07](backend/BE-07-order-timeline-projection.md) | CLOSED — orderPage filtering/pagination, timeline projection, resend mutation | High |
| [BE-08](backend/BE-08-field-mapping-configuration-model.md) | CLOSED — versioned/diffed/approvable Field Mapping + Status Rules + Error Handling document, real Postgres persistence | High |
| [BE-09](backend/BE-09-subsidiary-pending-move-approval.md) | CLOSED — subsidiaries wired to real backend; BE-01's approval UI now functional there too | Medium |
| [BE-10](backend/BE-10-reseller-order-channels.md) | CLOSED — status/contactEmail/webhook health/event_types; no reseller Order API (decided) | Medium |
| [BE-11](backend/BE-11-product-catalog.md) | DECIDED: no product catalog — see [FE-20](frontend/FE-20-remove-product-matching-ui.md) | Medium |
| [BE-12](backend/BE-12-connection-health-and-detail.md) | Slice 1 CLOSED (health/checks/secrets/environment); dry run, Request Tester, sign-in invite split to BE-18/BE-19 | High |
| [BE-18](backend/BE-18-dry-run-request-tester.md) | CLOSED — real dry run + Request Tester off the ported POC engine, 15 defects fixed | Medium |
| [BE-19](backend/BE-19-signin-invite.md) | Sign-in invite — email a teammate to finish connection sign-in (BE-12 slice 3) | Low |
| [BE-20](backend/BE-20-request-limit-polling-config.md) | requestLimit/polling operational config for a connection | Low |
| [BE-22](backend/BE-22-resolved-conflicts-history.md) | No resolved-conflicts history view — Resolved tab empty against real backend | Low |
| [BE-23](backend/BE-23-reseller-pause-not-enforced.md) | Reseller "paused" status is cosmetic — not enforced in dispatch or order submission | Medium |
| [BE-24](backend/BE-24-mapping-assistant-falls-back-to-clarification.md) | Field Mapping / Overview assistant boxes answer every request with the same generic clarification, even their own placeholder example | High |
| [BE-13](backend/BE-13-mapping-chat-real-extraction.md) | CLOSED — real LLM extraction for the Field Mapping chat panel (copy/fixed transforms only, by design) | High |
| [BE-14](backend/BE-14-reseller-email-communication-loop.md) | CLOSED — reseller-facing email: quote-out, PO-in extraction, status-out fallback | High |
| [BE-15](backend/BE-15-finish-adapter-retirement.md) | DECIDED: SAP stays read-only/MCP-only — remaining scope is poc/ deletion, MCP parity | Medium |
| [BE-16](backend/BE-16-master-data-sync-layer.md) | DECIDED (products): no sync layer — customer/price-list/UOM-tax sub-questions still open | Medium |
| [BE-17](backend/BE-17-mapping-document-not-wired-to-delivery.md) | CLOSED — Field Mapping/Status Rules documents now drive live delivery and reconcile status | High |
