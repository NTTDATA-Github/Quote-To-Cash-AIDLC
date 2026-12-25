---
id: FE-02
title: "\"Fix sign-in\" lands on a buried control, and on the wrong page at mobile width"
category: Frontend
severity: High
source: UX Audit §3
status: Closed (commit 42f7e94)
---

# "Fix sign-in" lands on a buried control, and on the wrong page at mobile width

**Page/component**: Conflicts' "Northwind SAP, US can't sign in" alert → `/setup/connections/sap-us`

## Problem
At desktop width, the "Fix sign-in" link lands on the connection detail page, but the actual fix ("Update sign-in") sits below the fold, past several other sections, with no button on the failing check card itself. At mobile width it's worse: the link lands on the top of the ERP connections *list* page, not the specific connection's detail at all — the same list-above-detail layout issue as FE-07.

## Why it matters
A link captioned "Fix sign-in" sets the expectation that the fix is immediately visible or one click away. Instead the user lands among several plausible-looking distractions before finding the real control — and on a phone, doesn't even land on the right connection first.

## Recommended fix
Put an "Update sign-in" button directly on the failing Sign-in check card (not only at the bottom of Connection details), or have "Fix sign-in" scroll to and highlight that section directly. The mobile list-above-detail part of this is shared with FE-07 and should be fixed together.

## Acceptance criteria
- [ ] Clicking "Fix sign-in" from Conflicts surfaces the actual fix control without requiring a scroll past unrelated sections
- [ ] At mobile width, "Fix sign-in" lands on the specific connection's detail, not the connections list

## Resolution (2026-12-24)
Two parts, as scoped:

1. **Desktop — the fix control itself.** `ConnectionDetailView.tsx`'s `Checks` component now renders an
   "Update sign-in" button directly on the Sign-in check card whenever that check's `outcome` is
   `"failed"` (the dialog-open state was lifted from the `Details` panel up to `ConnectionDetailView` so
   both the check card and the existing "Connection details" panel action can open the same
   `UpdateSignInDialog`). "Fix sign-in" from Conflicts already linked straight to
   `/setup/connections/$connectionId`; now that page surfaces the real control on the failing card
   itself, with no scroll past Header/Checks/OwnChanges/Subsidiaries needed.
2. **Mobile — wrong page.** Confirmed this was the exact same root cause as FE-07 (no `order`/visibility
   rule on `.layout`'s children, so the connections list rendered first and looked like a different
   page at narrow widths): fixed once there, verified it resolves this ticket's mobile case too, not
   fixed separately. "Fix sign-in" already targets the specific connection's detail route; with FE-07's
   fix, a user following that link at 375px now lands on that connection's detail (list hidden, back
   link shown) rather than appearing to land on the connections list.

New test coverage: `src/features/setup/connections/ConnectionsPage.test.tsx` asserts the "Update sign-in"
button is present and scoped to the Sign-in check card only when it's failing (`sap-us` fixture), absent
when passing (`sap-eu` fixture), and that it opens the same `UpdateSignInDialog` the existing "Connection
details" panel's button opens. The mobile-routing part is covered by the same tests as FE-07 (shared fix,
not duplicated).

Verified: `npm run check` passes (typecheck, eslint --max-warnings 0, stylelint, prettier --check, vitest).
