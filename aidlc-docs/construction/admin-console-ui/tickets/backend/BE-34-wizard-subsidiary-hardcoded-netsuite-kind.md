---
id: BE-34
title: Connect wizard's subsidiary step hardcodes erpCompany.kind to netsuite_subsidiary regardless of the ERP actually being connected
category: backend
severity: Medium
source: strict end-to-end walkthrough (2026-12-26) — found live while testing BE-33, in the same Odoo wizard run
---

# A subsidiary added while connecting Odoo gets labeled a NetSuite subsidiary

## Problem

Confirmed directly via the real GraphQL response: walking the Connect wizard for a new
**Odoo** connection, step 4 ("Subsidiaries") saved a subsidiary whose `erpCompany` was:

```json
{"kind": "netsuite_subsidiary", "subsidiaryId": "99999"}
```

`kind` should reflect the ERP actually being connected (an Odoo-flavored company
reference), not a hardcoded `"netsuite_subsidiary"` literal regardless of `typeId`. This is
separate from [BE-33](BE-33-wizard-signin-and-subsidiary-checks-not-real.md) (that ticket
is about the id never being checked against anything; this one is about the stored *kind*
being wrong outright, independent of whether the id is ever validated).

## Why it matters

Anything downstream that reads `erpCompany.kind` to decide how to interpret
`subsidiaryId` (routing logic, display copy, future per-ERP validation once BE-33 is
fixed) would misinterpret this field for every non-NetSuite ERP connected through this
wizard — currently invisible because nothing reads `kind` yet, but exactly the kind of
latent, silent bug that only surfaces once something finally does.

## Recommended fix

Derive `erpCompany.kind` from the draft's actual `typeId` (the ERP chosen in step 1), the
same way the sign-in step already adapts its own field labels per ERP type (confirmed
working correctly elsewhere in this same wizard — the "change where orders go" dialog on
the Subsidiaries page already does this right, picking the correct label per connection's
real type; this wizard step doesn't).

## Acceptance criteria

- [x] A subsidiary added while connecting an Odoo/SAP/other non-NetSuite ERP gets the
      correct `erpCompany.kind` for that ERP, not `"netsuite_subsidiary"`.
- [x] A NetSuite connection still gets `"netsuite_subsidiary"`, unchanged.

## Resolution

`ui/src/features/setup/connections/wizard/schemas.ts` gained `erpCompanyFor(typeId,
subsidiaryId)`, a three-way branch on the draft's own `typeId` (the ERP chosen in step 1,
already available to this step): `"netsuite"` → `{kind: "netsuite_subsidiary", ...}`,
`"odoo"` → `{kind: "odoo_company", companyId: subsidiaryId}`, everything else (SAP and any
future catalog entry) → `{kind: "generic_subsidiary", subsidiaryId}`. Wired into
`StepSubsidiaries.tsx` in place of the hardcoded literal. Covered by a new
`schemas.test.ts` (two tests: the NetSuite case unchanged, the Odoo case now
`odoo_company`/`companyId`).

**Live-verified together with BE-33** (same wizard run, 2026-12-26): walked a real Odoo
connection through the wizard end to end and queried the saved draft directly —
`"erpCompany":{"kind":"odoo_company","companyId":"1"}` — no more hardcoded
`netsuite_subsidiary`. See BE-33's own ticket for the full walkthrough (sign-in, then this
same subsidiary step, in one continuous session).
