# Code Generation Plan — Admin console UI, static data first

**Unit:** U10 (Admin console), reordered to run first on the user's instruction (2026-12-17): "start with UI with some static data and slowly add APIs and requrired backend for it".
**Approach:** build every screen against a typed data layer that returns fictional fixtures. Each later backend unit replaces one fixture-backed query with a GraphQL call, without touching the screen.
**Location:** `ui/` (the old operator UI is deleted in Step 1, recoverable from git history). Design source: `design/admin-console/`.
**Branch:** `revamp/admin-console`.

## Design of the data layer

- `ui/src/data/types.ts` holds the domain types the screens use. They are written to match the planned operator GraphQL schema.
- `ui/src/data/api.ts` defines an `Api` interface with one async method per screen query and mutation. `fixtureApi` implements it from `ui/src/data/fixtures/`, with a small artificial delay so loading states are real.
- `ui/src/data/queries.ts` exports TanStack Query `queryOptions` per query. Screens use only these.
- Swapping a method from `fixtureApi` to `graphqlApi` is the whole UI change when its backend lands.

## Steps

- [x] **Step 1 — Scaffold.** Delete the old `ui/` sources. New Vite + React 18 + TypeScript strict app with TanStack Router (code-based route tree), TanStack Query, self-hosted IBM Plex, Vitest and Testing Library.
- [x] **Step 2 — Design system.** `tokens.css` (light, dark, teal, blue from the export), `base.css` (the export's shared classes: panel, buttons, badge, caption, chip, table, list item, label, inputs), `Badge` with role and glyph, `Panel`, `PageHeader`, theme and brand switch persisted per browser.
- [x] **Step 3 — Shell and routes.** Top bar (Conflicts with count, Orders, Assistant, Setup, search box, profile menu), Setup tabs, every route from `design/admin-console/README.md`. Screens not built yet show their title and a "not built yet" note.
- [x] **Step 4 — Setup › ERP types.** List, ERP type header with version picker and tabs, Overview (assistant change box, connections using it, versions). Tests.
- [x] **Step 4b — Engineering standards** (user, 2026-12-17: "Follow industry standatds ... No code smell"). ESLint 9 (typescript-eslint strict + stylistic type-checked, react, react-hooks, jsx-a11y strict, inline `style` forbidden), Stylelint (standard + CSS Modules, no hex outside tokens), Prettier. CSS Modules per component; shared components in `ui/src/components/`; `npm run check` runs every gate.
- [~] **Step 5 — ERP type tabs.** Done: Status rules, Errors and retries. Pending: Field mapping, Request tester, JSON (advanced). Field mapping (both directions, transform detail, missing-value policy, live test, saved examples), Status rules (ordered rules, nested groups, try values with trace), Errors and retries, Request tester (operations, provenance, preview and live modes), JSON (type and merged views, checks, assistant proposal).
- [ ] **Step 6 — Assistant draft of a new ERP type.**
- [ ] **Step 7 — ERP connections.** List and detail (checks, own changes, assistant, subsidiaries, details, limits). Connect wizard (7 steps, saved per step).
- [ ] **Step 8 — Subsidiaries, Add subsidiary, Resellers, Register reseller.**
- [ ] **Step 9 — Orders.** List with filters and detail with timeline and lines.
- [ ] **Step 10 — Conflicts.** Incident banner, cause groups, detail with decisions.
- [ ] **Step 11 — Assistant.** Conversations, answer with filters, chart, reasons table, suggested fix.
- [ ] **Step 12 — Quality.** Accessibility pass (axe), keyboard paths, `npm run build` and `npm test` clean, summary in `aidlc-docs/construction/admin-console-ui/code/`.

Backend units follow screen by screen after the UI exists; each one switches its queries from fixtures to GraphQL.
