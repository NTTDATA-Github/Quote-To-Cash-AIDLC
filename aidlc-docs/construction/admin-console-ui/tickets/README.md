# UX Audit — Tickets

Source: [ux-audit.md](../ux-audit.md). Each ticket below is a standalone markdown file with problem, rationale, recommended fix, and acceptance criteria. Grouped into four tracks:

- **design/** — pure visual/CSS fixes: no new logic, state, or endpoints.
- **frontend/** — logic, state, or layout changes, buildable against the existing fixture/mock data layer (no new backend required).
- **backend/** — needs real persistence, authorization, external integration, or server-side logic; several pair with a frontend ticket above.
- **polish/** — a deliberate visual/UX polish pass (not bug fixes): design-system foundations, depth and motion, empty/loading states, and other "make it feel professional and crafted" work, scoped 2026-12-24 after the rest of this backlog was asked whether it would deliver that on its own (it doesn't — see [PL-01](polish/PL-01-design-foundations.md) onward).

## Status as of 2026-12-26: 72 of 73 tickets closed (two partially); one decided to stay open by design

Reconciled against each ticket file's own `status:` frontmatter, not just this README's
tables (a prior pass had let the tables drift stale relative to several already-closed
tickets — fixed here).

- **[BE-24](backend/BE-24-mapping-assistant-falls-back-to-clarification.md)** — Closed,
  partial: the stub-vs-real routing bug is fixed and live-verified against a real
  GPT-4o-via-Foundry proposer (not the original "Claude via Foundry" — traced to
  `infra/azure`'s Terraform only ever provisioning an OpenAI-format model, no Claude
  deployment exists; switched providers to match what's actually deployed). One acceptance
  criterion split out as **[BE-29](backend/BE-29-mapping-chat-no-field-id-scoping.md)**,
  now itself closed.
- **[BE-30](backend/BE-30-no-seed-data-for-type-documents.md)** — closed 2026-12-26: added
  a real seed path (`scripts/seed_demo.py`) for `sap-s4`/`netsuite`/`odoo` `TypeDocument`s
  covering `copy`/`calculate`/`condition`/`fixed` transforms, status rules, error rules and
  a retry schedule, in both the memory and postgres profiles — every `technical_name`/
  `rule.from`/status-rule key checked against the real builtin profiles and
  `OrderReaderAdapter`'s real order scope (not just plausible-sounding), and proved correct
  via a direct `DocumentBackedProfileRepository` check, not just asserted. Live-verified in
  the browser: a chat message naming a real seeded field resolved via `fields_by_id` to the
  real field id and, once accepted, genuinely changed the stored document (confirmed by a
  direct `fieldMappings` re-query) — the first real proof that BE-24's field resolution
  actually works, not just that the LLM call succeeds. A second check, direct against
  `proposeFieldMappingChange` (bypassing the UI, since its chat panel prefixes the message
  with the open field's own label text, which would have confounded this), sent a message
  naming no field at all, once with no `fieldId` (an honest clarification came back) and
  once with a real seeded `fieldId` (it resolved against that field) — BE-29's scoping
  works end to end, though which exact code branch fired isn't distinguishable from this
  test alone (unit tests cover that). The real Request Tester
  (`prepareTesterRequest`, not `runFieldMappingTest` as an earlier pass claimed) was
  exercised directly against a temporary sandbox connection. Two items recorded rather than
  attempted: the Field Mapping/Overview/Status Rules/Errors pages' own display (and the
  JSON/diff editor) are still 100% fixture-backed and don't read this new real data at all
  — filed as **[BE-31](backend/BE-31-mapping-pages-still-fixture-only.md)** (new, Medium,
  open); and a real-delivery gap found while verifying this, and live-reproduced (not just
  traced) — the UI/chat's lowercase `erpType` key and a registered connection's uppercase
  `erp_type` are never reconciled anywhere, so a document saved through the real console
  can never reach a real delivered order — filed as
  **[BE-32](backend/BE-32-type-document-erp-type-key-case-mismatch.md)** (new, High, open).
  Both are separately-scoped decisions, not quick follow-ons.

**[BE-28](backend/BE-28-retry-backoff-schedule-not-app-level.md)** and
**[BE-29](backend/BE-29-mapping-chat-no-field-id-scoping.md)** — both new, both closed
2026-12-25: BE-28 built the app-level retry-schedule sweep BE-27 had explicitly deferred;
BE-29 wired the mapping chat's real `field_id` scoping (and fixed a real backend gap the
live verification surfaced: the real LLM-backed proposer never used it as a fallback when
the model's own answer didn't resolve — only the in-memory stub did). Both independently
re-verified 2026-12-26: full test suite (820 backend, 161 UI) and lint all pass; the
riskiest code claims in both (the fallback-only-not-override logic, the no-policy-path-
unchanged guarantee, the no-race-with-the-queue guarantee, the attempt-sequence continue-
vs-restart logic, the migration, the worker-role wiring) spot-checked directly and
confirmed correct.

Everything else below is closed — see each ticket's own `## Resolution`/`## Closed`
section for what was actually built, what was deliberately left out (and why), and how it
was verified.

## The revamp ran on fixtures, not the real backend — historical context, now resolved

*(Original framing, kept for context on why BE-06 through BE-12 and FE-19 exist — all are
now closed.)* The admin console's React app (`ui/`) originally queried only a local
in-memory mock layer (`ui/src/data/*/api.ts`) — no network call of any kind reached the
real GraphQL backend, even though one already existed and already worked with the
*previous* `ui/` (see `main` branch). `BE-06` through `BE-12` and `FE-19` came from a
field-by-field comparison of this revamp's data layer against the existing operator
GraphQL schema (`src/api/graphql/operator/`), plus two things found along the way:

- A standalone proof of concept at `poc/backend/app/engine/` implemented most of the
  mapping/status-rule/dry-run engine the Field Mapping and Connections pages needed (see
  BE-08, BE-12, BE-18) — ported into `src/`, then the POC itself deleted (BE-15).
- A product catalog (BE-11) was deliberately removed from the backend in an earlier
  increment, not simply never built — confirmed, not reversed (see BE-11/BE-16/FE-20).

### What matched, what needed new fields, what was net-new (as originally scoped)

| Domain | Already matched | Needed new fields/args on existing types | Net-new concept |
|---|---|---|---|
| Orders | Core order, lines, parties (`OperatorOrder`) | Filtering/pagination, line item codes, resend mutation — [BE-07](backend/BE-07-order-timeline-projection.md) | Narrative timeline projection — BE-07 |
| Conflicts | Per-order conflict record (`OrderConflictType`), resolve/assign/retry | — | Cause-grouping, bulk actions, connection incidents, approval-gated resolution — [BE-06](backend/BE-06-conflict-grouping-bulk-resolve.md) |
| Connections | Instance registration/credentials (`ErpInstanceType`) | Health, named checks, secret metadata, type version, timeout — [BE-12](backend/BE-12-connection-health-and-detail.md) | Request limits, status-polling config, dry run, sign-in invite — BE-12, BE-18, BE-19, BE-20 |
| Subsidiaries | Route assignment (`set_erp_route`) | `status`, `problems`, `timeZone`, `currency`, location, reseller usage — [BE-09](backend/BE-09-subsidiary-pending-move-approval.md) | Pending-move approval, ERP-company picker — BE-09 |
| Resellers | Webhook registration, quotes/orders | `status`, `contactEmail`, endpoint health, `updateTypes` passthrough — [BE-10](backend/BE-10-reseller-order-channels.md) | Email-based PO intake (not a reseller-facing API, by decision) — BE-14 |
| Field Mapping / ERP type doc | One-shot onboarding proposal (`MappingJobType`) | — | Versioned document, transform kinds, missing-value policy, live test, connection overrides, live delivery wiring — [BE-08](backend/BE-08-field-mapping-configuration-model.md)/[BE-17](backend/BE-17-mapping-document-not-wired-to-delivery.md), ported from the `poc/` engine |
| Product catalog | Per-quote-line product/price (no catalog, by design) | — | Confirmed removed by design, not rebuilt — BE-11/BE-16/[FE-20](frontend/FE-20-remove-product-matching-ui.md) |
| Approvals (cross-cutting) | Roles, `require_role`, `performed_by` audit | Pending state + approve/reject action — [BE-01](backend/BE-01-approval-workflow-auth.md) | — |
| Wiring the UI | A working GraphQL client + Keycloak auth existed on `main`'s `ui/` | — | Ported the client/auth, implemented `VITE_DATA_SOURCE` — [FE-19](frontend/FE-19-wire-ui-to-real-backend.md) |

## What's left

**Nothing left to build.** The only open item is
**[BE-31](backend/BE-31-mapping-pages-still-fixture-only.md)** (Medium), and it's open by
decision, not by omission: the Field Mapping/Overview/Status Rules/Errors pages and the
JSON/diff editor still read `mappingFixtures`, not the real `TypeDocument` backend BE-30
seeded and BE-32 fixed the live-delivery path for. Reassessed once BE-32 landed and
decided to stay fixture-only for now — BE-32 only closed the id/casing gap, not the three
structural reasons BE-31's own fix section names (display-type mismatch, no backend
catalog concept, draft/version state reconciliation). Revisit before the first real
customer onboarding, per the ticket's own trigger.

### Found during a strict, feature-by-feature end-to-end walkthrough (2026-12-26), all now closed

Driven as a real user over the real backend (not reading code first) — five real findings,
all independently reproduced live, not traced, and all fixed and independently
re-verified since:

- **[BE-32](backend/BE-32-type-document-erp-type-key-case-mismatch.md)** (High) — the
  UI/chat's lowercase `erpType` key and a registered connection's uppercase `erp_type` were
  never reconciled, so a document an operator edited through the real console could never
  reach a real delivered order. Independently reconfirmed four separate ways before the
  fix (two direct GraphQL queries, the real Request Tester UI, a real already-delivered
  order's own technical-request view). Fixed via `normalize_erp_type` at every
  `TypeDocumentService` boundary, proven at the wire level: a document saved under the
  lowercase key now genuinely patches a real submitted Odoo order's request body.
- **[BE-33](backend/BE-33-wizard-signin-and-subsidiary-checks-not-real.md)** (**Critical**)
  — the Connect wizard's "test sign-in" accepted a deliberately wrong password
  ("Odoo accepted the login"); its subsidiary step accepted a nonexistent subsidiary ID.
  The single most consequential finding of this pass: every "Go live" this engagement had
  verified was verified on top of a wizard that couldn't actually fail these two checks,
  because it never tried. Sign-in now genuinely probes the real ERP (same probe/SSRF-guard
  path a registered connection's own health check uses) and only saves a secret once a
  real probe succeeds; the subsidiary-id check was scoped down to an honest copy fix
  rather than a disproportionate new network call, recorded plainly in the ticket.
- **[BE-34](backend/BE-34-wizard-subsidiary-hardcoded-netsuite-kind.md)** (Medium) — a
  subsidiary added while connecting Odoo was saved with `erpCompany.kind` hardcoded to
  `"netsuite_subsidiary"`. Now derived per the real ERP type.
- **[BE-35](backend/BE-35-nav-badge-conflict-count-hardcoded.md)** (High) — the nav bar's
  "N open" conflict count was `erpFx.consoleCounts = { openConflicts: 135 }`, a hardcoded
  fixture — the exact "99+ hardcoded" count asked about at the very start of this
  engagement; [FE-10](frontend/FE-10-nav-badge-invalidation.md) (closed) only ever fixed
  its cache-invalidation timing, never the fact that the number itself was never real.
  Now a real `openConflictCount` query; confirmed no badge shows at zero real conflicts.
- **[FE-22](frontend/FE-22-copyid-invalid-dom-nesting.md)** (Low) — a real console error
  (`validateDOMNesting`) on every page using `CopyId` (DS-04's component). Fixed, with a
  regression test confirmed to actually catch the bug (reverted the fix locally and
  watched it fail, before restoring it).

Elsewhere in this pass, confirmed genuinely working, not just claimed: BE-25's "Go live"
persisting a real connection; the subsidiary pending-move approval workflow end to end
(request as one user, approve as another, self-approval correctly impossible); real
server-side validation rejecting a connection reassignment that would violate
"one connection per subsidiary"; the real literal search box finding and navigating to a
real order; PL-06's mobile nav collapse and dark mode rendering cleanly together.

**BE-13 through BE-35 were added after the original gap
analysis**, from hands-on conversation and a production-readiness pass that followed it
(testing the field-mapping chat panel live, walking the reseller order/quote lifecycle end
to end, auditing what the config-engine migration left unfinished, a read-only audit of
what was still real vs. fixture across `ui/src/data/*/api.ts`, and resolving — see
[ADR-0028](../../../../docs/adr/0028-order-origin-push-draft-erp-confirms.md) — a real,
undocumented contradiction between two shipped commits over where an order originates).
Treat this backlog as the best list known so far, not a closed one — further hands-on use
should keep surfacing gaps the same way these did.

## Polish

A live walkthrough of `/login`, `/conflicts`, `/orders`, `/setup/subsidiaries`,
`/setup/erp-types`, and the Field Mapping screen (light/dark/mobile), prompted by the
question "will finishing the rest of this backlog make the product feel professional and
attractive?" The honest answer at the time: closing DS/FE/BE gets a *correct, working*
tool, not a *polished* one — these were different problems, now both done.

| ID | Status | Severity |
|---|---|---|
| [PL-01](polish/PL-01-design-foundations.md) | CLOSED — spacing/radius/elevation/motion tokens added to `tokens.css`, the one prerequisite the rest drew from | High |
| [PL-02](polish/PL-02-depth-and-motion.md) | CLOSED — real elevation + enter/exit motion for Dialog, dropdowns, tab switches, row/nav hover | Medium |
| [PL-03](polish/PL-03-empty-loading-error-states.md) | CLOSED — shared `EmptyState`/`ErrorState`/`Skeleton` components, replacing plain-text placeholders | High |
| [PL-04](polish/PL-04-assistant-visual-language.md) | CLOSED — done together with FE-14, as scoped | Medium |
| [PL-05](polish/PL-05-branded-shell-screens.md) | CLOSED — shared logo/name lockup extracted; login and other full-page states carry it | Medium |
| [PL-06](polish/PL-06-responsive-navigation.md) | CLOSED — real mobile nav collapse pattern below the existing 640px breakpoint | High |
| [PL-07](polish/PL-07-iconography-and-table-polish.md) | CLOSED — `lucide-react` adopted as the one icon library; sticky headers/hover on long tables | Medium |

## Design

| ID | Status | Severity |
|---|---|---|
| [DS-01](design/DS-01-conflicts-mobile-breakpoint.md) | CLOSED — Conflicts' causes table stacks as cards below 640px, with mobile-only micro-labels | Critical |
| [DS-02](design/DS-02-erp-types-audience-banner.md) | CLOSED — shared `IntegrationNote` banner marks Status rules/Errors/Tester as technical-only | Medium |
| [DS-03](design/DS-03-missing-mapping-styling.md) | CLOSED — missing-mapping sample box uses a neutral tone instead of success-green | Low |
| [DS-04](design/DS-04-raw-id-disclosure.md) | CLOSED — raw IDs moved behind a `CopyId` disclosure instead of full-weight header text | Low |
| [DS-05](design/DS-05-conflicts-filter-labels.md) | CLOSED — Conflicts' Type/Assigned/Status filters get the same visible label Subsidiary had | Low |
| [DS-06](design/DS-06-field-mapping-toggle-wrap.md) | CLOSED — Field Mapping's Direction toggle stacks vertically below 480px | Low |

## Frontend

| ID | Status | Severity |
|---|---|---|
| [FE-01](frontend/FE-01-field-mapping-source-picker.md) | CLOSED — real source-field picker, no backend change needed | High |
| [FE-02](frontend/FE-02-fix-signin-mobile-layout.md) | CLOSED | High |
| [FE-03](frontend/FE-03-json-diff-view.md) | CLOSED — minimal read-only JSON (advanced) view against real, already-complete data | High |
| [FE-04](frontend/FE-04-wizard-odoo-option.md) | CLOSED — wizard's ERP picker now derived from the real catalog, Odoo included | High |
| [FE-05](frontend/FE-05-bulk-resolve-confirmation.md) | CLOSED — bulk conflict resolve above 1 order now confirms first | High |
| [FE-06](frontend/FE-06-search-ask-basic-wireup.md) | CLOSED — search wired (paired with BE-03); "ask" deliberately not built | High |
| [FE-07](frontend/FE-07-mobile-list-detail-layout.md) | CLOSED — shared root cause fixed once, in both Orders' and Connections' layout CSS | High |
| [FE-08](frontend/FE-08-add-erp-type-stub.md) | CLOSED — real "add ERP type with the assistant" review flow built | Medium |
| [FE-09](frontend/FE-09-approve-reject-ui-mock.md) | CLOSED — found already built real (not mocked) by the BE-01 session, ahead of this ticket | High |
| [FE-10](frontend/FE-10-nav-badge-invalidation.md) | CLOSED — resolving a conflict invalidates the nav badge's own query instead of a 60s wait | Medium |
| [FE-11](frontend/FE-11-show-all-orders-filter-fix.md) | CLOSED — "Show all N" relabeled to say it's every problem order for the subsidiary, not just this cause | Medium |
| [FE-12](frontend/FE-12-rejected-order-fix-path.md) | CLOSED — a rejected order's detail page links to its open conflict cause when one exists | Medium |
| [FE-13](frontend/FE-13-register-reseller-escape-guard.md) | CLOSED — Escape on a filled-in Register reseller form now confirms before discarding | Medium |
| [FE-14](frontend/FE-14-assistant-boxes-standardize.md) | CLOSED — the JSON-redirect behavior this ticket targeted was already gone by the time it was picked up | Medium |
| [FE-15](frontend/FE-15-field-mapping-stale-selection.md) | CLOSED — changing Field Mapping's filter past the selected field falls back to the filtered list's first row | Medium |
| [FE-16](frontend/FE-16-dialog-focus-return.md) | CLOSED — the shared Dialog restores focus to what opened it on close | Medium |
| [FE-17](frontend/FE-17-wizard-step-mismatch.md) | CLOSED — resolved by construction once FE-20 removed the product-matching step this bug lived in | Medium |
| [FE-18](frontend/FE-18-assistant-nav-stub-cleanup.md) | CLOSED — dead-end Assistant nav entry removed; JSON stub's nested `<main>` fixed | Low |
| [FE-19](frontend/FE-19-wire-ui-to-real-backend.md) | CLOSED — GraphQL client, Keycloak auth, VITE_DATA_SOURCE switch, role-gated routing | High |
| [FE-20](frontend/FE-20-remove-product-matching-ui.md) | CLOSED — both product-matching surfaces removed, per BE-11/BE-16's "no catalog, ever" decision | Medium |
| [FE-21](frontend/FE-21-wizard-assistant-entry-points.md) | CLOSED, partially and honestly — Field Mapping step gets the real chat panel; see ticket for the other step's scope note | Medium |
| [FE-22](frontend/FE-22-copyid-invalid-dom-nesting.md) | CLOSED — fixed the `<p>` nesting in both places it occurred, with a regression test confirmed to actually catch it | Low |

## Backend

| ID | Status | Severity |
|---|---|---|
| [BE-01](backend/BE-01-approval-workflow-auth.md) | CLOSED — generic approval primitive built, wired to ERP-type drafts and subsidiary moves | High |
| [BE-02](backend/BE-02-assistant-real-nlu.md) | CLOSED — both fake assistant boxes (Connections, Overview) now do real extraction | Medium |
| [BE-03](backend/BE-03-search-ask-backend.md) | CLOSED, scoped to literal search — "ask" deliberately deferred, not built | Medium |
| [BE-04](backend/BE-04-rejected-order-po-number-datamodel.md) | CLOSED — `client_reference_is_erp_native` exposed end to end | Low |
| [BE-05](backend/BE-05-wizard-draft-persistence.md) | CLOSED — new `connection_drafts` backend module persists wizard drafts server-side | Medium |
| [BE-06](backend/BE-06-conflict-grouping-bulk-resolve.md) | CLOSED — cause-grouping, bulk resolve/retry, connection incidents, approval-gated resolution | High |
| [BE-07](backend/BE-07-order-timeline-projection.md) | CLOSED — orderPage filtering/pagination, timeline projection, resend mutation | High |
| [BE-08](backend/BE-08-field-mapping-configuration-model.md) | CLOSED — versioned/diffed/approvable Field Mapping + Status Rules + Error Handling document, real Postgres persistence | High |
| [BE-09](backend/BE-09-subsidiary-pending-move-approval.md) | CLOSED — subsidiaries wired to real backend; BE-01's approval UI now functional there too | Medium |
| [BE-10](backend/BE-10-reseller-order-channels.md) | CLOSED — status/contactEmail/webhook health/event_types; no reseller Order API (decided) | Medium |
| [BE-11](backend/BE-11-product-catalog.md) | CLOSED, DECIDED — no product catalog; no backend work needed once FE-20 removed the UI | Medium |
| [BE-12](backend/BE-12-connection-health-and-detail.md) | CLOSED — all 8 acceptance criteria met (dry run + Tester via BE-18, sign-in invite via BE-19) | High |
| [BE-13](backend/BE-13-mapping-chat-real-extraction.md) | CLOSED — real LLM extraction for the Field Mapping chat panel (copy/fixed transforms only, by design) | High |
| [BE-14](backend/BE-14-reseller-email-communication-loop.md) | CLOSED — reseller-facing email: quote-out, PO-in extraction, status-out fallback | High |
| [BE-15](backend/BE-15-finish-adapter-retirement.md) | CLOSED — SAP decision reconfirmed in code; `poc/` deleted; `mcp_erp.py` given MCP parity | Medium |
| [BE-16](backend/BE-16-master-data-sync-layer.md) | CLOSED, DECIDED — no sync layer for products, customer master, or price lists; UOM/tax stays submission-scoped | Medium |
| [BE-17](backend/BE-17-mapping-document-not-wired-to-delivery.md) | CLOSED — Field Mapping/Status Rules documents now drive live delivery and reconcile status | High |
| [BE-18](backend/BE-18-dry-run-request-tester.md) | CLOSED — real dry run + Request Tester off the ported POC engine, 15 defects fixed | Medium |
| [BE-19](backend/BE-19-signin-invite.md) | CLOSED — sign-in invite email, reusing BE-14's `EmailSender` | Low |
| [BE-20](backend/BE-20-request-limit-polling-config.md) | CLOSED — requestLimit/polling operational config added directly on `ErpInstance` | Low |
| [BE-21](backend/BE-21-connection-override-approval-hole.md) | CLOSED — self-approval hole fixed, built on BE-26's draft/live/retired split | Low |
| [BE-22](backend/BE-22-resolved-conflicts-history.md) | CLOSED — decided worth building; resolved-conflicts history view added | Low |
| [BE-23](backend/BE-23-reseller-pause-not-enforced.md) | CLOSED — decided on real enforcement; reseller pause now blocks dispatch/order submission | Medium |
| [BE-24](backend/BE-24-mapping-assistant-falls-back-to-clarification.md) | CLOSED, partial — stub-vs-real routing fixed and live-verified against real GPT-4o-via-Foundry; field_id scoping split to BE-29 | High |
| [BE-25](backend/BE-25-golive-creates-nothing.md) | CLOSED — "Go live" now creates a real, persisted `ErpInstance` via `createConnectionFromDraft` | Critical |
| [BE-26](backend/BE-26-instance-override-draft-clobbers-live.md) | CLOSED — instance overrides got the same draft/live/retired split as type documents, fixing the clobber bug | High |
| [BE-27](backend/BE-27-error-retry-settings-not-enforced.md) | CLOSED, partial by design — error-action rules wired to live delivery; retry/backoff schedule split out as BE-28 | Medium |
| [BE-28](backend/BE-28-retry-backoff-schedule-not-app-level.md) | CLOSED — app-level retry sweep (`RetrySweeper`/`RetryScheduler`, new `next_retry_at` column); no live schedule leaves delivery unchanged | Medium |
| [BE-29](backend/BE-29-mapping-chat-no-field-id-scoping.md) | CLOSED — real `fieldId` sent as a GraphQL variable; also fixed the real proposer never using it as a fallback (only the stub did) | Medium |
| [BE-30](backend/BE-30-no-seed-data-for-type-documents.md) | CLOSED — real `sap-s4`/`netsuite`/`odoo` TypeDocuments seeded (both profiles), chat field resolution live-verified against them | Critical |
| [BE-31](backend/BE-31-mapping-pages-still-fixture-only.md) | DECIDED — staying fixture-only for now; BE-32 only closed the id/casing gap, not this ticket's three structural reasons | Medium |
| [BE-32](backend/BE-32-type-document-erp-type-key-case-mismatch.md) | CLOSED — `erp_type` casing normalized everywhere; a document saved under the UI's key proven, at the wire level, to patch a real submitted order | High |
| [BE-33](backend/BE-33-wizard-signin-and-subsidiary-checks-not-real.md) | CLOSED — the wizard's "test sign-in" now genuinely probes the real ERP; a wrong password is genuinely rejected | Critical |
| [BE-34](backend/BE-34-wizard-subsidiary-hardcoded-netsuite-kind.md) | CLOSED — `erpCompany.kind` now derived per the real ERP type instead of a hardcoded NetSuite literal | Medium |
| [BE-35](backend/BE-35-nav-badge-conflict-count-hardcoded.md) | CLOSED — a real `openConflictCount` query replaces the hardcoded `135`; confirmed no badge shows at zero real conflicts | High |
