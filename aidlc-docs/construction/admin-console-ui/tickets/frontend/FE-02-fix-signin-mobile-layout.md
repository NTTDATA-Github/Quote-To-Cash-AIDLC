---
id: FE-02
title: "\"Fix sign-in\" lands on a buried control, and on the wrong page at mobile width"
category: Frontend
severity: High
source: UX Audit §3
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
