# Admin console UI — progress

## Steps 1-4 (2026-12-17)
- Old operator UI removed from `ui/` (recoverable from git history before branch `revamp/admin-console`).
- New app: Vite 5, React 18.3, TypeScript 5.6 strict (`noUncheckedIndexedAccess`), TanStack Router 1.171 (code-based, typed links and search params), TanStack Query 5, self-hosted IBM Plex via @fontsource, Vitest 2 + Testing Library.
- Design source copied to `design/admin-console/` (export plus 19 unpacked screens and a route map).
- Tokens (`ui/src/styles/tokens.css`) copied from the export: light, dark, teal, blue. Shared classes in `base.css`, layout in `layout.css`.
- Data layer: `data/types.ts` (shapes of the future operator GraphQL), `data/api.ts` (`Api` interface, `fixtureApi`), `data/queries.ts` (queryOptions). Fixtures are labelled fictional.
- Shell: top bar with conflict count, main nav, search box, profile menu (theme, brand); Setup tabs; every designed route registered; unbuilt screens show "designed but not built yet".
- Screens built: ERP types list; ERP type header with version picker and tabs; Overview (assistant change box, read-only on live versions; connections using it; versions).
- Gates: `npm run build` clean (tsc --noEmit + vite build); `npm test` 7 passed. No Python changed, so ruff, lint-imports and pytest were not affected.

## Step 4b and part of Step 5 (2026-12-17)
- Standards: ESLint 9 flat config (typescript-eslint strictTypeChecked + stylisticTypeChecked, react, react-hooks, jsx-a11y strict, no inline `style`), Stylelint (standard + CSS Modules; hex colours only in `tokens.css`), Prettier. `npm run check` = typecheck, eslint, stylelint, prettier --check, vitest.
- Global CSS reduced to tokens and base (fonts, reset, typography, focus). Every component and screen uses a co-located CSS Module.
- Component library `ui/src/components/`: Layout (Page, Stack, Cluster, Split, Divided), Panel, PageHeader, Badge, Button and ButtonLink, Table, TabNav and TabLink, Segmented, Field/TextInput/Select, Text (Caption, Muted, Label, Code, ErrorText), AssistantPrompt, Feedback (QueryState, RouteError, NotBuilt).
- Data layer: `Api` uses function properties; fixture store is in-memory and editable on drafts only (live versions refuse changes with `RejectedError`). `fixtures/engine.ts` is a stand-in for the backend status-rule evaluation and is deleted when `tryStatusRules` moves to GraphQL.
- Status rules tab: rule list with "Rules for" connection picker, editor (name, all/any, nested groups, add and remove conditions, outcome, reason, delete), "Try values" with per-rule trace, save to draft and discard. Pure tree edits in `ruleTree.ts`.
- Errors and retries tab: rules table with built-in rules, add and edit form (react-hook-form + zod), retry schedule, give-up time, message path.
- Gates: tsc clean, eslint 0 problems, stylelint clean, prettier clean, vitest 37 passed (6 files), vite build clean. Verified Status rules visually at 1440 px against the design. No Python changed.
