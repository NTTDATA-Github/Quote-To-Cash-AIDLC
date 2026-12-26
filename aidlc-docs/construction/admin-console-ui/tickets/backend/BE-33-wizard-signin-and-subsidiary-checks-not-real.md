---
id: BE-33
title: The Connect wizard's "test sign-in" and "check subsidiary ID" steps never actually verify anything against the real ERP
category: backend
severity: Critical
source: strict end-to-end walkthrough (2026-12-26), testing the Connect wizard as a real user with a genuinely wrong password
---

# The wizard's two "we checked this" promises are both false

**Related**: [BE-25](BE-25-golive-creates-nothing.md) made "Go live" itself real; this ticket
is about the two verification steps that happen *before* it, which "Go live" — and every
ticket that built on top of it — has always trusted at face value.

## Problem

Confirmed live, not traced: walked the full Connect-an-ERP wizard for a new Odoo
connection, deliberately entering a **wrong password** (`wrongpassword123` — the real demo
Odoo password is `admin`) at step 3, "Sign-in." The UI responded:

> "Odoo accepted the login. Secret saved today by you, ending in ••d123."

**No real network call happened.** `ConnectionDraftService.test_sign_in`
(`src/modules/reference/connection_drafts/application/service.py:80`) only checks
`len(secret.strip()) < 8`, then stores the secret and reports success — there is no probe,
no HTTP call, nothing that touches the actual ERP at all. A real, working probe already
exists for exactly this (`GenericErpProbe`, `src/shared/erp_probe/generic.py`) but is never
called here.

Step 4, "Subsidiaries," makes the same false promise in its own copy: *"We check each
subsidiary ID exists in Odoo before you continue."* Entered subsidiary ID `99999` (not a
real Odoo company) — accepted without complaint. The mutation that runs here
(`saveConnectionDraft`) is a plain save, with no ERP lookup of any kind.

**Net effect**: every acceptance criterion every prior Connect-wizard ticket
(BE-05/BE-18/BE-25/FE-04/FE-17/FE-21) has ever verified "end to end" was verified on top of
a wizard that cannot actually fail sign-in or a bad subsidiary ID — because it never tried.
A real operator who fat-fingers their password or copies the wrong Odoo company ID gets
told everything worked, and only discovers the mistake when real orders start failing
after go-live.

## Why it matters

This is the single most consequential finding of this walkthrough: "Go live" (BE-25) is
real and does persist a genuine connection — but the two checks that are supposed to catch
a bad setup *before* that happen are cosmetic. Confidence in this wizard currently rests on
them.

## Recommended fix

- `test_sign_in` should call `GenericErpProbe` (or the equivalent real connectivity/auth
  check for the chosen `method`) with the draft's actual address/credentials, and only
  report success if that probe genuinely succeeds — surfacing the real failure reason
  Odoo/NetSuite/SAP gives back, the same way a registered connection's own health check
  already does.
- The subsidiary-id step needs an equivalent real lookup against the ERP (list/verify the
  company/subsidiary id) before accepting it, or its own copy should stop claiming one
  happens.
- Both should run with the same `ERP_PROBE_ALLOW_PRIVATE_ADDRESSES`-gated SSRF guard the
  real probe already has, not a second, separate network path.

## Acceptance criteria

- [ ] A wrong password at the wizard's sign-in step is genuinely rejected, with the real
      reason the ERP gave, not silently accepted.
- [ ] A nonexistent subsidiary/company ID at the wizard's subsidiary step is genuinely
      rejected before the wizard lets the operator continue.
- [ ] A correct password and a real subsidiary ID continue to pass, unchanged.
