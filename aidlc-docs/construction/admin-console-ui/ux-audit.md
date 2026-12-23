# UX Audit — Admin Console

**Scope**: the built `ui/` admin console as it runs today against its fixture data (no real backend yet — see note below), checked live in a browser at desktop and mobile (375px) widths, plus several intermediate widths for one layout bug. Evaluated against Nielsen's heuristics, cognitive load, learnability for a non-technical business user, consistency, and accessibility/interaction. Most findings were reproduced live by actually performing the action — submitting all three "assistant" boxes, resolving a 128-order cause twice, walking the 7-step Connect-an-ERP wizard with made-up values to a correctly-blocked "Go live," separately cancelling a fresh wizard, an Escape-key test and reopen via the app's own link, completing an Add subsidiary and a Change-where-orders-go submission, a "Copy" mapping attempt, a blocked production send, typing into "Search or ask" and pressing Enter, visiting a bad order URL — rather than inferred from a label. A handful are source-level observations, marked as such.

**Disclosure**: the Field Mapping chat panel (§16) was built earlier in this session, by the same assistant writing this audit. It's held to the same bar as everything else here, including a finding against it (§16).

**Note on fixtures**: this build runs on fictional sample data (`ui/src/data/*/fixtures.ts`) and in-memory mock stores (`ui/src/data/*/api.ts`), not a live backend — that's the project's own deliberate, documented build order (UI first against fixtures, backend screen-by-screen after). §20 is a sample-data quirk rather than a code-level bug once traced to source, and says so explicitly. A full-page reload was found to discard in-progress state everywhere this was tested (a wizard draft, a newly-added subsidiary) — this is the mock store's memory resetting, consistent across the whole build, and not treated as a defect of any one screen; it isn't expected to recur once drafts are persisted server-side. §11's stale nav badge and §6's wizard-picker gap are different in kind: each is a real structural defect (an un-invalidated query; a hand-maintained list disconnected from the real one) that would still show up against a live backend, and each finding says so.

---

## Direct answer: can a non-technical business user use this unaided?

By area, not as one blanket verdict:

- **Conflicts and Orders** (day-to-day triage): largely yes — both translate ERP mechanics into plain language well ("NetSuite has no item with this code," "SAP refused the login"). The real snags are narrower: Conflicts' main table overlaps badly at mobile width (§1), its "Show all N in Orders" link doesn't actually isolate the N it names (§12), a rejected order found directly in Orders (rather than via Conflicts) has no visible next step (§13), and on a phone, tapping any order buries its detail below the entire order list (§9).
- **Setup → ERP connections / Subsidiaries / Resellers** (configuration): yes for reading status and registering records — Add subsidiary and Change-where-orders-go were both completed successfully live — and the Connect-an-ERP wizard itself (walked to its final step) is genuinely well-built, with real step-by-step validation and a clear cancel-confirmation. The gap is recovering from a failure unaided — "Fix sign-in" from a Conflicts alert lands on a page where the actual fix button is below the fold with no inline call-to-action next to the failing check itself, and at mobile width lands on the connections list rather than the detail at all (§3).
- **Setup → ERP types** (Field mapping, Status rules, Errors and retries, Request tester): **no, not unaided.** These screens assume real technical fluency throughout — raw HTTP semantics in the Request tester (GET/POST, cURL export), literal ERP status codes in Status rules ("Billing status is any of C"), and raw error-matching syntax in Errors and retries ("403 with `x-csrf-token: Required`"). That's a reasonable scope decision for an IT/integration audience, but nothing in the product currently signals that this section is narrower in audience than the rest (§15).
- Separately, and regardless of audience: the app's entire "the assistant drafts, a human approves" safety model has no visible way to actually approve anything, anywhere it appears (§2) — confirmed on two independent surfaces, not one: "Draft v2 waiting for approval" sits on the ERP type Overview page with no approve control there, and submitting Change-where-orders-go produces its own "Waiting for approval" state with the same gap. The one menu whose own accessible name is "Profile menu: users, approvals, theme" opens to show only a name, a role, and theme/colour settings — no approvals screen at all. And the "Search or ask" box shown on every single page — the app's most prominent catch-all affordance — does nothing at all when used (§8).

## Coverage — what this pass did and didn't check

**Checked, including submitting real actions, reading source where a UI behaviour needed its mechanism confirmed, and testing several intermediate widths**: Conflicts (resolving a 128-order cause for real, twice, including across a dev-server restart, and watching the nav badge not follow; the "Every order" view, a flat, paginated 13-of-135 table with no issues found; width-tested at 1440, 900, 640, 480 and 375px to find where the grouped-by-cause table breaks), Orders (list — paginated 25-per-page, 30 orders total; detail timeline; the no-PO-number sample order; the "Show all 128 in Orders" deep link; `+ Filter`, including applying and removing a Status filter; a bad order ID in the URL; a no-match search; tapping an order and scrolling to its detail at 375px), Assistant (stub), all of Setup → ERP types for SAP S/4HANA (Overview incl. submitting its assistant box, Field mapping incl. the chat panel, an attempt to map an empty field via "Copy," and mobile width on the field list, Status rules, Errors and retries, Request tester incl. attempting a real send on its default production connection, JSON), Setup → ERP connections (list, a failing connection's full page at desktop and mobile width — confirmed "Fix sign-in" lands on the list at mobile width, not the detail — its assistant box submitted twice, the Update sign-in dialog including its Escape/focus behaviour, and the **entire Connect-an-ERP wizard**: all 7 steps walked with made-up values to a correctly-blocked "Go live" at step 7, Step 6 deliberately left with no products matched to test that block, plus a *separate*, freshly-started wizard cancelled via "Cancel setup" to confirm its warning dialog, plus a direct-URL reload mid-wizard), Setup → Subsidiaries (list, detail, a completed live Add subsidiary submission, and a completed live Change-where-orders-go submission reaching its own "Waiting for approval" state), Setup → Resellers (list + detail + Register reseller dialog at desktop and mobile width, including an Escape-key test, confirming focus moves to `<body>` rather than back to the triggering link, and reopening via the app's own link to confirm the field came back empty), `/setup/erp-types/new` reached from three entry points, the profile menu, and the "Search or ask" box (typing a real query and pressing Enter; confirmed in source that it has no handler of any kind). Also read in full for this round: every remaining file matching a repo-wide "approve" search, and every design screen under `design/admin-console/screens` for the same term.

**Not checked this pass — time-boxed, disclosed rather than guessed at**: a full keyboard tab-order sweep beyond the dialog-focus-return checks above, the other six field-mapping methods besides "Copy," and mobile width on the Field Mapping detail pane and chat panel specifically (the list view was checked at 375px; the open detail/chat state was not).

---

## Severity summary

| # | Finding | Severity |
|---|---|---|
| 1 | Conflicts causes table breaks between 640px and 480px wide | Critical |
| 2 | No way to approve anything "waiting for approval," anywhere in the app | High |
| 3 | "Fix sign-in" lands on a page where the actual fix is below the fold — and on the list, not the detail, at mobile width | High |
| 4 | Field Mapping has no way to actually choose a source field for a new/empty mapping | High |
| 5 | Two of three "assistant" boxes point to the same unbuilt JSON (advanced) page to verify their own output | High |
| 6 | Connect-an-ERP wizard's ERP picker omits Odoo, a live type, from its options | High |
| 7 | Bulk, hard-to-reverse resolutions have no confirmation step (verified live) | High |
| 8 | The "Search or ask" box on every page does nothing at all | High |
| 9 | On mobile, a selected item's detail renders below the entire list, on Orders and on ERP connections | High |
| 10 | "Add ERP type with the assistant" / "Not in the list?" / "Review [a stub type]" all dead-end at the same unbuilt onboarding stub | Medium |
| 11 | Nav badge doesn't update after resolving conflicts (verified live, twice) | Medium |
| 12 | "Show all 128 in Orders" filters by subsidiary, not by the specific cause | Medium |
| 13 | A rejected order found via Orders has no visible path to a fix | Medium |
| 14 | Register reseller: Escape silently discards a filled-in form | Medium |
| 15 | Setup → ERP types assumes technical fluency with no signal that it's IT-only | Medium |
| 16 | Three "assistant" boxes: inconsistent patterns, one orphaned regression, one mock matcher that rejects real phrasing | Medium |
| 17 | Field Mapping: filter change leaves a stale field selected in the detail pane | Medium |
| 18 | No dialog in the app returns focus to what opened it when it closes | Medium |
| 19 | The wizard lets you continue past unmatched products, then blocks Go-live for exactly that | Medium |
| 20 | A rejected order with no PO number is titled with its raw database ID (fixture, flagged not asserted) | Low |
| 21 | A missing-mapping outcome is styled in the same green as a successful one | Low |
| 22 | Raw internal/tenant IDs shown as prominent header metadata | Low |
| 23 | "Assistant" nav item leads to a stub with internal file-path text; JSON stub nests `<main>` inside `<main>` | Low |
| 24 | Conflicts' Type/Assigned/Status filters show only their current value, with no visible label | Low |

---

## 1. Conflicts page: the causes table breaks between 640px and 480px wide

**Page/component**: Conflicts (`/conflicts`), causes table — `ui/src/features/conflicts/Conflicts.module.css:114`
**Severity**: Critical

**Current behaviour, confirmed across five widths**: tested at 1440, 900, 640, 480 and 375px. It reads cleanly down to 640px. At 480px, column headers already overlap into garbled text ("PROBLEM" + "ORDERS" read as "PROBLEMS") and a row's orders-count overlaps the wrapped multi-line problem title beneath it. At 375px it's worse still, and the **Owner column is additionally cut off the right edge entirely** (not scrollable — `overflow: hidden` on a fixed-width grid wider than the viewport); Owner was still visible, just cramped, at 480px.

**Why it's confusing/difficult**: This is the screen a user checks for "what needs attention." Below the break, a reader can't tell which number belongs to which row, and at the narrowest width can't see who owns a cause at all.

**Root cause**: `grid-template-columns: minmax(0, 1fr) 70px 90px 110px 120px;` is this table's only layout rule, with no `@media` query anywhere in `Conflicts.module.css`. By contrast, `Mapping.module.css` has a real breakpoint (`@media (width <= 820px)`) and renders cleanly at 375px (see "working well"); the shared `Layout.tsx` Split component has no breakpoint either, but gets away with it because it only ever reflows two full-width blocks via `flex-wrap`, not a multi-column grid — the fixed-column grid here is what actually breaks.

**Recommended improvement**: Below a width breakpoint (somewhere between 640 and 480px), stack each cause as a card instead of a 5-column grid — the shape the Orders list already uses successfully at this width.

**Expected impact**: Makes the busiest triage page legible on a phone instead of actively misleading.

---

## 2. No way to approve anything "waiting for approval," anywhere in the app

**Page/component**: ERP type Overview ("Draft v2 waiting for approval"), Subsidiary detail's "Change where orders go," profile menu
**Severity**: High

**Current behaviour, confirmed live on two independent surfaces, and in source**: Overview shows a persistent "Draft v2 waiting for approval" chip and copy stating "nothing reaches orders until someone approves it," but the page itself has no approve control. Separately, submitting a subsidiary's "Change where orders go" dialog (tested live, end to end: picked a new connection, submitted "Send for approval") produces its own, differently-worded pending state — "Waiting for approval: moves to Northstar Odoo on 23 Dec 2026" — with the same gap: nothing anywhere lets anyone actually approve it. The profile menu button's own accessible name is "Profile menu: users, approvals, theme" — opening it shows only the signed-in user's name, their role (ADMIN), a dark-theme toggle, and a brand-colour picker. No users list, no approvals screen. A content-mode repo-wide search for `[Aa]pprov` across all of `ui/src` (excluding tests) returns 25 files; every one of them read in full is either a read-only check item ("Waiting for approval by someone else"), an `approvedBy`/`pendingMove` display field, a `requestMove` mutation whose own comment says "nothing changes until it is approved," or copy — never an approve button or an approve mutation, on either surface.

**This isn't just unbuilt — it doesn't appear to have been designed yet either, for either surface**: a design screen does exist with a working "Approve and use it" button and a full "things to check" review flow (`design/admin-console/screens/erp-type-assistant-draft.html`), but reading it closely (its "← All ERP types" back-link, "Discard draft" action, and "Drafted by the assistant" badge) shows it's the design for the separate new-ERP-type onboarding flow (§10's `/setup/erp-types/new` stub), not for reviewing an existing type's draft version. A full `[Aa]pprov` search of every file under `design/admin-console/screens` turns up only one other button-level match anywhere — the same one — plus passive copy everywhere else ("approves it," "approved by Ravi M.," "the move needs approval"). No design exists yet for approving either an ERP type's draft or a subsidiary's connection move.

**Why it's confusing/difficult**: This isn't a missing nice-to-have — "someone approves it" is the safety mechanism the entire assistant-drafts-changes model (§5, §16) and the subsidiary-move flow both depend on. Two unrelated parts of the app now independently promise a human will review something before it takes effect, and neither has any UI path for that human to act.

**Recommended improvement**: Design and build one shared approve/reject pattern, used by both surfaces — the new-ERP-type onboarding screen's review pattern (checks, "Approve and use it") is a reasonable starting point to adapt, even though it isn't built for either of these cases today.

**Expected impact**: Closes the loop on the one safety property this app's "someone decides before it takes effect" messaging depends on, in both places it currently appears.

---

## 3. "Fix sign-in" lands on a page where the actual fix has no inline action

**Page/component**: Conflicts' "Northwind SAP, US can't sign in" alert → `/setup/connections/sap-us`
**Severity**: High

**Current behaviour, confirmed live, at both desktop and mobile width**: The alert's "Fix sign-in" link lands on the connection detail page. At desktop width, the failing check itself ("Sign-in ✗ Failing — SAP refused the login. The secret may have changed.") sits in a row of four checks with no button attached to it. The page's top-right actions are "Try a request / Test now / Pause" — none of which fixes a bad secret. The actual fix, "Update sign-in," is below the fold, past "Checks we run," "Its own changes" (which itself contains a free-text assistant box — a plausible-looking place to try fixing this, covered separately in §16), and "Subsidiaries using it," inside "Connection details." At mobile width it's worse: clicking "Fix sign-in" lands not on the connection's detail at all, but on the top of the full ERP-connections *list* — the same list-above-detail pattern as §9 — so a user has to scroll past the list of connections first, then everything above "Update sign-in" on the detail itself, before reaching the fix.

**Why it's confusing/difficult**: A link captioned "Fix sign-in" sets the expectation that the fix is immediately visible or one click away. Instead the user lands among several plausible-looking distractions before finding the real control — and on a phone, doesn't even land on the right connection's detail first.

**Recommended improvement**: Put an "Update sign-in" button directly on the failing Sign-in check card, not only at the bottom of Connection details — or have the "Fix sign-in" link scroll to and highlight that section directly.

**Expected impact**: Turns a promised one-click fix back into an actual one-click fix.

---

## 4. Field Mapping has no way to choose a source field for a new mapping

**Page/component**: Setup → ERP types → Field mapping, "Made from" (`ui/src/features/setup/erp-types/mapping/FieldDetail.tsx:71-85`)
**Severity**: High

**Current behaviour, confirmed live**: Selecting the one unmapped field ("Tracking number") and clicking the "Copy" method changes the method label and shows "Changed from Not filled yet to Copy. Save the field to the draft to keep it." — but "Made from" still reads "No SAP field chosen yet," and no control anywhere on the page (dropdown, search, clickable chip) lets the user actually pick which SAP field to copy from. A full search of the mapping feature folder (`FieldDetail.tsx`, `TestIt.tsx`, `mappingWording.ts`, `Mapping.module.css`) turns up no picker, select, or source-choosing control of any kind — `field.sources` renders only as a read-only `<ul>`.

**Why it's confusing/difficult**: This is the core verb of a field-mapping screen — "map this ERP field to our field" — and for a field that doesn't already have a source, it cannot currently be done through this part of the UI. The copy ("Pick the SAP field that holds the tracking number, or describe it below") promises an interaction that doesn't exist in this build.

**Recommended improvement**: Add an actual source picker (a searchable list of the SAP fields available to map from) when "Copy," "Look up," or "Translate" is selected with no source chosen yet.

**Expected impact**: Makes it possible to map a new field at all, not only to view or tweak ones the fixture data already came with.

---

## 5. Two of three "assistant" boxes point to the same unbuilt page to verify their own result

**Page/component**: ERP type Overview's assistant box and the Field Mapping chat panel — both tested live by actually submitting a request
**Severity**: High

**Current behaviour, confirmed by sending real messages**:
- Overview's box, given "Cap PO numbers to 15 characters for US," replied inline: *"Drafted from: '…'. Review the change on the JSON (advanced) tab…"*
- The Field Mapping chat panel, given "Use the list price instead of net amount," replied: *"Drafted from: 'Unit price: …'. Review the change on the JSON (advanced) tab…"*

Both point to `/setup/erp-types/sap-s4/json`, which renders only "This screen is designed but not built yet." Overview's own Versions list ("See the changes") and Field Mapping's own formula explanation ("See it in the JSON") point to the same dead page. (The third box, at the connection level, behaves differently — see §16, where it's shown to have its own working inline review instead.)

**Why it's confusing/difficult**: For a "Draft v2 waiting for approval" that someone is presumably meant to review before approving (see §2 — which is itself missing), there is currently no way to see its exact contents through either of these two paths.

**Recommended improvement**: Ship a minimal read-only JSON/diff view for an existing type's draft.

**Expected impact**: Restores the verification step these two flows promise but don't deliver.

---

## 6. Connect-an-ERP wizard's ERP picker omits Odoo, a live type, from its options

**Page/component**: Setup → ERP connections → Connect an ERP, Step 1 (`ui/src/features/setup/connections/wizard/StepChooseErp.tsx`, data from `ui/src/data/connections/fixtures.ts:319`)
**Severity**: High

**Current behaviour**: Setup → ERP types lists three live types — SAP S/4HANA, NetSuite, and Odoo (already has 1 connection). The wizard's Step 1 offers only SAP S/4HANA and NetSuite as "Ready to connect." The only other option, "Not in the list?," dead-ends into the same unbuilt onboarding stub covered in §10. Adding a *second* connection to an ERP that already has one isn't itself a problem — walked live, start to finish, choosing SAP (which already had two connections, sap-eu and sap-us) worked without any issue through all 7 steps — the gap is specifically that Odoo never appears as an option at all, live or not.

**Why it's confusing/difficult**: A user with a live Odoo connection, wanting to connect a second Odoo company, has no way to do it from the wizard's own list and is routed instead to "Not in the list?," which looks like it's meant for a brand-new ERP type — not for an ERP the product already fully supports.

**What's actually going on**: `wizardErpTypeFixtures` is a separate, hand-maintained list of two entries, independent of the real ERP-types list it should mirror. The original design mockup (`design/admin-console/screens/connect-wizard.html`) only ever showed these same two ERPs, so this may simply never have been extended once Odoo went live, rather than a regression — either way, it's a real gap today, and would stay a gap against a real backend unless the two lists are unified.

**Recommended improvement**: Drive Step 1's options from the same data Setup → ERP types already uses.

**Expected impact**: Removes a hard dead end for a task this product otherwise supports everywhere else — connecting more than one instance of the same ERP.

**Worth noting**: this is the one real gap found in an otherwise well-built flow — the rest of the wizard was walked start to finish (see "What's already working well").

---

## 7. Bulk, hard-to-reverse conflict resolutions have no confirmation step — verified live, twice

**Page/component**: Conflicts detail panel, "What do you want to do?" (`ui/src/features/conflicts/GroupDetail.tsx`, data in `ui/src/data/conflicts/fixtures.ts:159-173`)
**Severity**: High

**Current behaviour, confirmed by actually doing it (twice, including after a full dev-server restart)**: The "Product not in NetSuite" cause covered 128 orders, all from one reseller (Summit Retail Partners) in this sample data. The flow is two steps — select "Reject the orders" (a radio; "Retry" is pre-selected by default), then press "Reject 128 orders" — but neither step is a confirmation: the second button commits immediately on the first press. All 128 resolved at once, with only a small inline "✓ Resolved — Saved on each order's history" note afterward. No step anywhere states the consequence before committing, and no undo follows it.

**Why it's confusing/difficult**: Nielsen's error-prevention and user-control heuristics call for a safety net sized to the action's blast radius, not just a second button. This flow tells a reseller, 128 times over, that an item isn't available, with nothing in either step warning that it's final — and the single-order version of this same flow already carries the words "This can't be undone," showing the team recognises the risk; the design just doesn't scale that caution with the order count. By contrast, the wizard's own "Cancel setup" (§ working-well) shows the right pattern: a confirm dialog that states the consequence in plain language before committing.

**Recommended improvement**: Add a confirm step scaled to severity — the submit button requires a second press above some order-count threshold, or routes through the `Dialog` component already in the library.

**Expected impact**: Prevents a two-click flow with no stated consequence from quietly telling a reseller, 128 times over, that an item is unavailable, with no way to undo it afterward.

---

## 8. The "Search or ask" box on every page does nothing at all

**Page/component**: Main nav search box (`ui/src/app/TopBar.tsx:100`)
**Severity**: High

**Current behaviour, confirmed live and in source**: Every page shows a "Search or ask" box with a "Ctrl K" badge next to it. Typing a real query ("Summit") directly into the box and pressing Enter does nothing — no results, no navigation, no error; the text just sits there. Pressing Ctrl+K anywhere on the page also does nothing (confirmed by typing immediately afterward and watching the text land in whatever field already had focus, not this one). Reading the component confirms why: `<input className={styles.searchInput} aria-label="Search or ask" placeholder="Search or ask" />` is a completely bare, uncontrolled input — no `onChange`, `onKeyDown`, or `onSubmit` anywhere in the file, and a repo-wide search for any keyboard-shortcut handling (`ctrl+k`, `metaKey`, `ctrlKey`, `KeyK`) returns no matches anywhere in `ui/src`.

**Why it's confusing/difficult**: This is the single most prominent, cross-page affordance in the product, labelled as if it does two things ("Search" the icon implies, "or ask" the placeholder says) and backed by a keyboard shortcut badge. A user who tries any of these three ways to use it gets total silence, with nothing in the UI to tell them it isn't built yet.

**Recommended improvement**: Wire up real search/ask behaviour, or remove the box (and its badge) until it exists.

**Expected impact**: Removes a broken promise that appears on every single page of the app, in the one spot a confused user is most likely to reach for first.

---

## 9. On mobile, a selected item's detail renders below the entire list, not next to it

**Page/component**: Orders (`ui/src/features/orders/OrdersPage.tsx:36-66`, `Orders.module.css:1-23`); the same pattern confirmed on the ERP connections page (§3)
**Severity**: High

**Current behaviour, confirmed live (scrolled all the way down to verify) and in source**: Tapping an order at 375px does navigate (the URL changes to `/orders/{id}`), but the detail view doesn't appear where the user is looking — it renders after the entire order list in the page's DOM order, confirmed by scrolling down past all 25 orders on the page (Orders paginates at 25; this sample data has 30 orders total — a real but smaller list than first thought) before the selected order's timeline appeared. `.layout` is `display:flex; flex-wrap:wrap` with no `order` CSS property on either `.aside` (the list) or `.main` (the detail), so at a width where they wrap, the list comes first and the detail is pushed below it. This isn't unique to Orders: clicking "Fix sign-in" from Conflicts at mobile width (§3) lands on the ERP connections page in the same state — the connections list first, the failing connection's own detail below it (a shorter list there, six connections, so a shorter scroll, but the same defect).

**Why it's confusing/difficult**: On a phone, the single most basic action on either page — tap an item, see what happened to it — requires scrolling past the rest of the list first, with no indication that anything happened until the user does.

**Recommended improvement**: On narrow widths, either hide the list and show only the detail (with a "back to list" control), or reorder so the detail renders first. This is a shared layout pattern, not a one-page fix.

**Expected impact**: Makes the single most common interaction in the app — pick something from a list, see its detail — usable on a phone, on both pages that share this layout.

---

## 10. "Add ERP type with the assistant" and related links all dead-end at the same unbuilt stub

**Page/component**: `/setup/erp-types/new`, reachable from Setup → ERP types' "Add ERP type with the assistant" button, the Microsoft Dynamics 365 row's "Review" action, and the wizard's "Not in the list?" link (§6)
**Severity**: Medium

**Current behaviour, confirmed live from all three entry points**: all three land on the same unbuilt stub ("This screen is designed but not built yet"). A full design for this exact screen does exist (`design/admin-console/screens/erp-type-assistant-draft.html`, see §2) — it just hasn't been built.

**Why it's confusing/difficult**: Unlike a single idle nav link, this is reached from a primary call-to-action button on the ERP types page, a specific existing row's own action, and the wizard's fallback path — three different, reasonable attempts to onboard a new ERP type all land on the same wall.

**Recommended improvement**: Build the already-designed flow, or remove/disable the three entry points until it exists.

**Expected impact**: Removes a dead end from the product's only path for adding an ERP type the wizard doesn't already know about.

---

## 11. The nav badge doesn't update after resolving conflicts

**Page/component**: Main nav "Conflicts" count (`ui/src/app/TopBar.tsx:38-39`, data in `ui/src/data/queries.ts:17-18` and `ui/src/data/fixtures/erpTypes.ts:14`)
**Severity**: Medium

**Current behaviour, confirmed live**: Immediately after resolving the 128-order cause (§7), the Conflicts page itself correctly updated to "4 causes · 7 orders." The nav badge next to "Conflicts" still read "99+" — checked again after a 3-second wait to rule out lag, with the same result.

**Root cause**: The badge reads a separate query (`consoleCounts`, `queryKey: ["consoleCounts"]`) backed by its own fixture constant (`openConflicts: 135`), refetched only on a 60-second interval and never invalidated by the resolve mutation — it isn't reading from the same data as the page showing it. The `135` itself is fixture data and happens not to change in this build no matter what's resolved, but the real defect is structural (a separate, un-invalidated query), and would still leave the badge visibly lagging a real backend by up to 60 seconds, not just in this sample environment.

**Why it's confusing/difficult**: The one number a user glances at from anywhere in the app to gauge "how much is left" stops being trustworthy the moment they act on any of it.

**Recommended improvement**: Invalidate (or derive) the nav count from the same conflicts query the page itself uses, rather than a separate, independently-fetched count.

**Expected impact**: The nav badge becomes a trustworthy running total instead of one that goes stale on every resolve.

---

## 12. "Show all 128 in Orders" filters by subsidiary, not by the cause itself

**Page/component**: Conflicts group detail's "Show all N in Orders" link (`href="/orders?problem=true&subsidiary=sub-netsuite-distribution"`)
**Severity**: Medium

**Current behaviour, confirmed by opening it**: This link carries only `problem=true` and the cause's subsidiary — not anything identifying the specific cause ("Product not in NetSuite: DOES-NOT-EXIST-SKU"). Opening it shows every problem order for NetSuite Distribution, which in this sample data also includes orders held for a *different* cause (credit hold, missing postal code) mixed into the same list the "128" promised.

**Why it's confusing/difficult**: A user who clicks this expecting "the 128 orders affected by this specific SKU problem" instead gets a broader, unlabeled mix, with no way from the Orders screen to tell which of the listed orders actually belong to the cause they came from.

**Recommended improvement**: Either carry the specific cause ID through as its own filter, or relabel the link to make clear it's a broader subsidiary view, not a scoped one.

**Expected impact**: A user triaging one specific cause doesn't have to cross-reference by hand to know whether an order in the list is actually part of what they're resolving.

---

## 13. A rejected order found via Orders has no visible path to a fix

**Page/component**: Orders detail for a rejected order (`ord_b87128ea26ba`), `OrderDetailView.tsx`
**Severity**: Medium

**Current behaviour**: The only two actions on a rejected order's detail page are "Resend update" (resends the status notification to the reseller) and "Download PO file." Neither addresses the actual rejection reason shown just below ("Refused by NetSuite — Item NS-DOCK-U4 is inactive"). There's no visible "retry," "edit," or link to wherever that gets fixed.

**Why it's confusing/difficult**: A user who finds a rejected order by searching Orders directly (rather than arriving via Conflicts) hits a dead end — the page explains what's wrong but offers nothing to do about it from where they are.

**Recommended improvement**: If the order belongs to an open conflict cause, link to it directly from the order detail page.

**Expected impact**: Closes a navigational gap between the two places this app can be reached about the same underlying problem.

---

## 14. Register reseller: Escape silently discards a filled-in form

**Page/component**: Setup → Resellers → Register reseller dialog (`ui/src/features/setup/resellers/RegisterResellerForm.tsx`)
**Severity**: Medium

**Current behaviour, confirmed live via the app's own navigation (open via the "Register reseller" link, not a direct URL)**: Typing a name ("Test Harbor Co") into the dialog and pressing Escape closes it immediately and silently, with no "discard changes?" prompt. Reopening the dialog afterward, via the same link, showed the Name field back to its placeholder state — the text is genuinely gone, not just hidden.

**Why it's confusing/difficult**: Escape as "close this" isn't unusual, but on a form with 10+ fields (name, reseller ID, contact email, subsidiaries, webhook endpoints, delivered statuses), a reflexive or accidental Escape loses everything typed with zero warning.

**Recommended improvement**: Only close silently while the form is still empty; once any field has a value, confirm before discarding.

**Expected impact**: Removes a silent-data-loss trap on a long form.

---

## 15. Setup → ERP types assumes technical fluency, with nothing signalling that it's IT-only

**Page/component**: Status rules, Errors and retries, Request tester
**Severity**: Medium

**Current behaviour**: Status rules shows raw ERP status-code logic verbatim ("When Billing status is any of C"); Errors and retries shows literal HTTP semantics ("403 with `x-csrf-token: Required`," "401," "400, message contains…"); the Request tester exposes GET/POST, query strings, headers, and a "Copy as cURL" action. None of this is mislabeled or broken — it's accurate, detailed, and genuinely useful to whoever configures ERP integrations. But nothing on these tabs (or on Setup's landing page) tells a visiting non-technical user that this section is different in kind from the rest of the app, which goes out of its way elsewhere to translate the same jargon into plain language.

**Why it's worth flagging**: A search of this project's inception requirements and construction docs (`aidlc-docs/inception`, `aidlc-docs/construction`) for any statement of an intended audience for these three tabs specifically came back empty, so whether this is a deliberate scope decision or an open question is currently undocumented either way.

**Recommended improvement**: A short note on these tabs (or the ERP type page generally) stating this area is for technical setup.

**Expected impact**: Sets the right expectation up front rather than letting a non-technical visitor assume the whole app is this dense.

---

## 16. Three "assistant" boxes: inconsistent patterns, one orphaned regression, one mock matcher that rejects real phrasing

**Page/component**: ERP type Overview ("Draft it"), ERP connection detail ("Propose change"), Field Mapping's side panel ("Send") — all three tested live, including a full accept-and-commit on the connection-level box
**Severity**: Medium

**Current behaviour, confirmed live and in source**:
- Overview's box explains its own scope ("This changes every SAP connection. To change one connection only, use its page in ERP connections") and, on success, points to the still-broken JSON page (§5).
- The connection-level box, given its own suggested example phrasing ("SAP rejects orders without a shipping condition here. Send 01."), produced a genuinely good result: an inline proposal with a plain-language summary, the exact JSON patch, three named checks (schema valid, 14/14 examples pass, a dry run including the new field), and "Add as a change for this connection" / "Discard" buttons. Accepting it added a listed, labelled change ("Field mapping · draft, waiting for approval") with its own Edit/Remove controls and a confirmation message — a better, safer pattern than either of the other two boxes, and worth crediting on its own (see "What's already working well"). Given a different, reasonably-phrased real-world request instead ("SAP keeps rejecting orders with no cost center," with no explicit value to send), the same box returned: *"The assistant couldn't tell which field and value to send. Try for example 'Send shipping condition 01.'"* Reading the matching logic (`ui/src/data/connections/api.ts:118-125`) confirms why: this is a small, hardcoded mock — a short keyword list matched against the request text, plus a regex requiring the literal word "send" followed by a value at the end of the sentence. It isn't a real language-understanding step, and my phrasing gave it neither a field keyword nor a "send X" value, so it was always going to fail regardless of how reasonably it was phrased — worth flagging now, before a real backend inherits the same rigid shape.
- Field Mapping's chat panel is the one whose own placeholder specifically invites "describe a change in your own words" (`MappingChatPanel.tsx:65`), and it does show a scope line above the conversation ("Talking about: {field}" or "Talking about the {ERP} mapping"). Tested by actually sending a message, though, it behaves like Overview's box (drafts, then points to JSON — §5) rather than like the connection-level box's richer inline review — so a user can tell *what* it's discussing, but not whether the resulting change applies to this one field, the whole type, or something narrower still.
- There's an orphaned piece of copy in the fixture data itself: "Pick the SAP field that holds the tracking number, or **describe it below**" (`ui/src/data/mapping/fixtures.ts:190,409`) — this refers to an inline per-field assistant box that sat directly below the formula card before this session's revamp replaced it with the side chat panel. The text was never updated and now points at nothing on the page.

**Why it's confusing/difficult**: Three boxes for the same underlying concept behave in three genuinely different ways — one with a strong inline review, two that redirect to a page that doesn't exist, and one backed by a narrow mock matcher that silently can't handle most phrasing. A user who learns the good pattern from the connection-level box has no reason to expect the other two to be worse, not just differently worded.

**Recommended improvement**: Bring Overview's and Field Mapping's boxes up to the connection-level box's own standard (inline proposal, checks, accept/discard) instead of a JSON redirect; fix or remove the orphaned "describe it below" copy; replace the mock matcher with real extraction before this reaches production, or at minimum broaden its keyword list and give a clearer in-the-moment prompt for the exact field/value it needs.

**Expected impact**: Takes the app's best-built version of this pattern and makes it the standard, rather than the exception.

---

## 17. Field Mapping: changing the field filter leaves a stale field selected in the detail pane

**Page/component**: Setup → ERP types → Field mapping, "Show" filter (`FieldMappingPage.tsx`, `MappingList.tsx`)
**Severity**: Medium

**Current behaviour, confirmed live**: With "Unit price" selected, switching "Show" to "Not filled yet · 1" correctly narrows the left list to just "Tracking number" — but the detail pane keeps showing "Unit price," a field no longer in the filtered list, until the user clicks the one remaining row.

**Why it's confusing/difficult**: The screen briefly shows two contradictory things — a list saying "there is 1 field, and it's Tracking number" next to a detail pane saying "you're looking at Unit price." A first-time user is likely to read this as the filter not having worked.

**Recommended improvement**: When the active filter no longer includes the selected field, auto-select the first field in the new list or clear to the page's existing empty state.

**Expected impact**: Removes a reproducible moment of confusion on the screen likely to get the most editing time in the console.

---

## 18. No dialog in the app returns focus to what opened it when it closes

**Page/component**: The shared `Dialog` component (`ui/src/components/Dialog/Dialog.tsx`), used by Register reseller (§14), Update sign-in, and other modal flows
**Severity**: Medium

**Current behaviour, confirmed in source and live on two separate dialogs**: The component's own comment states "focus is trapped, Escape closes it" — true while the dialog is open — but there is no code anywhere in the file that restores focus to the triggering element afterward. Confirmed live on two separate dialogs built from this same shared component, one route-based and one not: after opening Register reseller (a route) and pressing Escape, `document.activeElement` was `<body>`, not the "Register reseller" link that opened it; after opening Update sign-in (not a route — a dialog on the connection detail page) and pressing Escape, `document.activeElement` was again `<body>`, not the "Update sign-in" button that opened it. Both dialogs losing focus to `<body>` the same way, despite one changing the URL and one not, points to the shared `Dialog` component itself rather than either page — making it likely every dialog built from it has the same gap, not just these two.

**Why it's confusing/difficult**: This is the standard expectation for a modal dialog (part of the ARIA dialog pattern) precisely because it isn't optional for keyboard and screen-reader users — without it, closing a dialog silently drops them back at the top of the document with no sense of where they are, on every dialog in the app, not just these two.

**Recommended improvement**: Have `Dialog` store the element that had focus when it opened and restore it on close.

**Expected impact**: One shared-component fix that corrects keyboard/screen-reader navigation for every modal in the app at once.

---

## 19. The wizard lets you continue past unmatched products, then blocks Go-live for exactly that

**Page/component**: Connect-an-ERP wizard, Step 6 "Match portal products to your codes" and Step 7 "Test and go live"
**Severity**: Medium

**Current behaviour, confirmed live**: Step 6 lists three sample products with no code entered for any of them, and its own caption reads "You can add more matches any time. New products show up here when a held order needs one" — wording that reads as reassurance that this step is optional or deferrable. Clicking "Continue" with all three still unmatched is accepted without warning. Step 7 then runs a real test-order simulation and reports: *"The test order has products without a code, so it would be held"* as a **Failed** check (not a warning), with "Go live" correctly left disabled until it's fixed.

**Why it's confusing/difficult**: Step 6's own copy tells the user this can wait; Step 7 then treats the exact same gap as a hard blocker one screen later. A user who takes Step 6's wording at face value has no reason to expect Step 7 to stop them, and nothing on Step 6 itself says "at least one product must be matched before you can go live."

**Recommended improvement**: Either let Step 6 warn inline that an unmatched product will block go-live, or soften Step 7's framing to match Step 6's "add any time" promise (e.g. let the connection go live and hold orders for unmatched products, consistent with Step 6's own description of what happens for a later new product).

**Expected impact**: Removes a two-screens-apart contradiction in a flow that is otherwise the best-built part of the app (see "working well").

---

## 20. A rejected order with no PO number is titled with its raw database ID (fixture data — flagged as an open question, not an asserted bug)

**Page/component**: Orders list and detail header (`OrderDetailView.tsx:29-31`; sample data in `ui/src/data/orders/fixtures.ts:340-341`)
**Severity**: Low

**Current behaviour**: One sample order (`ord_b87128ea26ba`) shows that raw ID as its heading, with the same visual weight as every real PO number elsewhere.

**What's actually going on**: This order's `number` field (meant to hold the reseller's own PO reference) is hard-coded in the fixture to the same string as its internal `id` — there's no runtime fallback logic producing this; it's how this one sample row happens to be authored. It isn't established whether a real order can ever lack a reseller PO number in production.

**Why it's worth raising anyway**: If that state is possible, the UI as built would show exactly this to a non-technical reader. Worth a deliberate decision either way, rather than discovering it by accident later.

**Recommended improvement**: Confirm with backend/data design whether "no PO number yet" is a real state; if so, give it a constructed label instead of the database ID.

**Expected impact**: Settles, one way or the other, whether a fallback is needed at all.

---

## 21. A missing-mapping outcome is styled in the same green as a successful one

**Page/component**: Field Mapping's sample-result box (`FieldDetail.tsx:153-155`, `.sample` in `Mapping.module.css:332-342`)
**Severity**: Low

**Current behaviour**: The "With sample order…" box uses the success tokens (`--sf`/`--sb`) unconditionally, whether showing a real calculated value or stating that nothing is mapped at all ("Resellers see no tracking number").

**Why it's confusing/difficult**: Green is this app's own colour for "this worked" everywhere else (a passed check, a confirmed order). Using the same colour for "nothing is mapped yet" tells a scanning eye the opposite of what's true.

**Recommended improvement**: Use a neutral or warning tone for the "nothing mapped" case.

**Expected impact**: A field still needing attention no longer visually blends in with ones that don't.

---

## 22. Raw internal/tenant IDs shown as prominent header metadata

**Page/component**: Subsidiary detail ("Subsidiary `oc_1b7e40c2d913`"), Reseller detail ("`tnt_demo`" under the name), Orders detail ("Our order `ord_b6cea829ac44`")
**Severity**: Low

**Current behaviour**: All three show a database identifier at the same visual position as genuinely useful metadata, unexplained.

**Why it's confusing/difficult**: A non-technical reader has no use for `oc_1b7e40c2d913` or `tnt_demo`, and nothing distinguishes it from information they do need, like a status or a date — it just reads as clutter, or as a typo.

**Recommended improvement**: A "copy ID" affordance behind an icon or a details disclosure, rather than inline in the header on every page that has one.

**Expected impact**: One less unexplained string on pages a non-technical admin is meant to use directly.

---

## 23. "Assistant" nav item leads to a stub with internal text; the JSON stub nests `<main>` inside `<main>`

**Page/component**: Main navigation `/assistant`; `/setup/erp-types/sap-s4/json`
**Severity**: Low

**Current behaviour**: "Assistant" sits in the primary nav on every page and renders only "This screen is designed but not built yet," with an internal design-file path shown as if it were user-facing. Separately, the JSON (advanced) stub's accessibility tree shows a `<main>` landmark nested inside the page's own `<main>` — two competing "main content" landmarks on one page, which a screen reader would announce as two separate main regions.

**Why it's confusing/difficult**: A primary nav item that's always a dead end invites a click it can't reward, and the internal file-path text momentarily reads as a real error. The nested-`<main>` issue is invisible to a sighted user but leaves a screen-reader user unsure which "main content" region they're actually in.

**Recommended improvement**: Remove or clearly mark the nav entry as in-progress; fix the duplicate `<main>` (the stub placeholder should render inside a `<div>` or `<section>`, not its own `<main>`).

**Expected impact**: Removes one dead end from the nav every user sees, and one landmark-structure bug a screen-reader user would hit on any unbuilt-stub page (not just this one).

---

## 24. Conflicts' Type/Assigned/Status filters show only their current value, with no visible label

**Page/component**: Conflicts filter row (`ui/src/features/conflicts/ConflictsPage.tsx:61-115`)
**Severity**: Low

**Current behaviour, confirmed in source**: Each of these three selects does have an `aria-label` ("Type," "Assigned," "Status" — confirmed by reading the component), so a screen reader announces them correctly. But visually, only the Subsidiary filter has an actual `<label>Subsidiary</label>` printed above it; the other three show only their current selection ("All types," "Anyone," "Open and in review") with nothing printed on screen to say what each one filters by once a different option is chosen.

**Why it's worth flagging**: This is a sighted-user inconsistency, not a screen-reader gap — the Subsidiary filter already shows the right pattern right next to the other three.

**Recommended improvement**: Give the other three the same visible `<label>` treatment Subsidiary already has.

**Expected impact**: A small, concrete visual-consistency fix matching a pattern already proven on the same page.

---

## What's already working well (for contrast, not exhaustive)

- **The Connect-an-ERP wizard**, walked to its final step with made-up values, is genuinely well-built: it correctly blocks continuing past Sign-in until "Save and test sign-in" passes, correctly blocks "Go live" when the test-order run reports a failed check (with a direct "Fix it" link back to the step that caused it), and "Cancel setup," tried separately on a fresh wizard, opens a clear confirmation ("What you entered so far is deleted. No connection is created and nothing is sent to your ERP.") before discarding anything — a sharp contrast with §7's unconfirmed bulk resolve. Its real gaps are §6 and §19.
- **Add subsidiary and Change-where-orders-go both completed successfully, live** — a new subsidiary was created, and a submission scheduling an existing one's move to a different connection saved cleanly with clear confirmation copy. Their only shared gap is §2 — nothing anywhere can approve the move once requested.
- **The connection-level assistant box's full accept flow** (§16) is a genuinely strong pattern, verified end-to-end: an inline proposal, three named checks, and a labelled, reversible "draft, waiting for approval" entry with its own Edit/Remove controls once accepted. This is the standard the other two assistant boxes should be brought up to.
- **Conflicts' grouped-by-cause model** is a strong call — collapsing 128 identical failures into one decision is the right cognitive-load reduction, the bulk-resolution copy ("We resend all 128 orders, 8 at a time, within NetSuite's request limit") explains a system constraint in plain language, and its "Every order" flat view (checked this round: a clean, paginated 13-of-135 table) is a solid escape hatch for anyone who wants the ungrouped list instead.
- **The Orders detail timeline** (received → checked → sent → status read → delivery attempt, with inline retry on a failed webhook) is clear and already matches how a support person would narrate an order's life out loud. Orders' own empty state is also solid in content — a no-match search correctly shows "No orders match these filters." and a bad order ID in the URL correctly shows "Couldn't load this. Order was not found." — though both sit below the order list in the page layout (the same pattern as §9), so neither is visible without scrolling past it first. Orders' `+ Filter` control (checked this round: Received/Status/Subsidiary) also filters correctly and labels its active filters clearly.
- **The Request tester's production-send guard is real, not just a warning label** — verified by switching its default connection (already a production one) to "Send for real" and choosing the "Send the order" (POST) step: the Run button itself was disabled, and the result panel pre-emptively read "Blocked on live systems — Sending orders for real only works on a test system, so no real order is ever created by accident."
- **Field Mapping's field list, a connection's detail page, and the Register reseller dialog all hold up well at 375px** — confirmed live, not just at Conflicts' breakpoint: tabs wrap and the dialog resizes cleanly, with no overlap. One exception on the same screen: Field Mapping's Direction toggle ("What we put into SAP" / "What we read back from SAP") stays two boxes side by side rather than stacking, so its text wraps awkwardly across two lines each — a smaller version of §1's problem, worth a look alongside it. The field detail pane and chat panel weren't checked at this width (disclosed above).
- **Setup → ERP types' "How Setup fits together" glossary** is a good, low-cost learnability aid exactly where a new admin needs it.
- **Field mapping's plain-language formula rendering** ("Divide NetAmount by RequestedQuantity, round to 2 decimals…" next to the raw expression) is a good dual-affordance for mixed technical/non-technical readers.
- Inline validation (e.g. "A secret has at least 8 characters" on Update sign-in) is a solid, enterprise-grade pattern — the Register-reseller dialog's content is equally solid; its only real issues are the ones in §14 and §18, not what it asks for.
