# Admin console: how the code is organised

Design source of truth: `design/admin-console/` (`screens/*.html`, route map in its README). Copy wording from the design exactly.

## Layout

```
src/
  app/                 shell: top bar, profile menu, theme
  components/          shared, design-system components (import from "@/components")
  data/
    client.ts          respond(), NotFoundError, RejectedError
    api.ts, queries.ts, types.ts      ERP types (older module, same pattern)
    fixtures/          fixtures for the ERP types module
    <domain>/          one folder per domain: types.ts, fixtures.ts, api.ts, queries.ts
  features/<area>/     screens, each with co-located CSS Modules and tests
  lib/                 small pure helpers (format, ids, health)
  styles/              tokens.css (the only place hex colours live) and base.css
  router.tsx           the route tree
```

## Data

- Screens read data only through `queryOptions` from a domain `queries.ts`, and change it only through `useMutation` calling the domain `api.ts`.
- `api.ts` declares an interface with **function properties** (`load: (id: Id) => Promise<T>`) and a `fixtureApi` implementation using `respond()` from `data/client.ts`. Later the fixture implementation is replaced by GraphQL; screens don't change.
- `types.ts` describes what the operator GraphQL API will return. ISO strings for dates.
- `fixtures.ts` starts with the comment `/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */`. Fixture stores are in-memory and may be changed by mutations.
- After a mutation, update the cache with `queryClient.setQueryData` or `invalidateQueries` using the domain's `keys`.

## Components and CSS

- Use `@/components`: `Page, Stack, Cluster, Split, Divided, Panel, PageHeader, Badge, Button, ButtonLink, Table, TabNav, TabLink, NavList, NavListLink, NavListGroup, Segmented, Field, TextInput, Select, Caption, Muted, Label, Code, ErrorText, CodeBlock, Facts, Dialog, AssistantPrompt, QueryState, RouteError, NotBuilt`.
- Styles go in a co-located `*.module.css`. Colours, borders and backgrounds use the variables in `styles/tokens.css`. No inline `style`, no hex colours, class names in camelCase.
- Badges always carry a glyph and a word (the `Badge` component does this). Status wording and badge roles follow the design.

## Quality rules

- No `any`, no `as` casts (use `oneOf` from `@/lib/ids` to narrow form values), no non-null assertions outside tests, no `console.log`, no TODOs, no commented-out code.
- No control that does nothing: every button works against the fixture API with a visible result, or it is not rendered.
- New IDs come from `newId()` in `@/lib/ids`. No module-level mutable counters in components.
- Read route params and search with `getRouteApi("<route id>")`. Keep filter and selection state in the URL when it should survive a reload or be shareable.
- Accessibility: every control has a label, every section a heading, links navigate and buttons act, the current item has `aria-current`.
- Tests: Vitest and Testing Library. Each screen has a test file that renders the app at its URL with `renderApp()` from `src/test/renderApp.tsx` and covers the main behaviour. Pure logic gets unit tests.

## Checks

`npm run check` runs typecheck, ESLint, Stylelint, Prettier (check) and the tests. `npm run build` must stay clean.
