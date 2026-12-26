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

- [x] A wrong password at the wizard's sign-in step is genuinely rejected, with the real
      reason the ERP gave, not silently accepted.
- [x] A nonexistent subsidiary/company ID at the wizard's subsidiary step is genuinely
      rejected before the wizard lets the operator continue. **Scoped down — see
      Resolution below.**
- [x] A correct password and a real subsidiary ID continue to pass, unchanged.

## Resolution

**Sign-in (fully fixed, live-verified against the real demo Odoo):** `test_sign_in` now
probes for real — `ErpInstanceService`'s own "native adapter check, else the generic
`AuthConfig` probe" order (`_probe_now`), so this is the exact same code path and the same
`ERP_PROBE_ALLOW_PRIVATE_ADDRESSES`-gated SSRF guard a registered connection's health check
already uses, not a second network path. For Odoo this resolves to
`ConfigEngineAdapter.test_connection_detail` → `OdooJsonRpcSender`'s real `common.authenticate`
JSON-RPC call — confirmed live: `wrongpassword123` is now genuinely rejected (401,
surfaced as "authentication failed"), `admin` still passes.

Two bugs had to be fixed along the way, both blocking a genuine check:
- The wizard's simplified two-field sign-in (`appId`+`secret`) has no `database`, which
  Odoo's JSON-RPC login requires. Added one optional field (`database`) to `sign_in`,
  shown only where it's needed — NetSuite's `auth_type` is `NONE` (its real auth is a
  per-request OAuth1 signature, see `erp_catalog.py`'s own comment on that — genuinely
  unverifiable by any strategy this probe has, same documented limit a *registered*
  NetSuite connection's own "test erp_instance" already has, not a new gap this ticket
  introduces), so it never needs or shows this field.
- `create_connection_from_draft` built `credentials={"appId": ...}`, but `AuthType.BASIC`
  and `OdooJsonRpcSender` both read `credentials["username"]` — "appId" was never read by
  either. Every wizard-created Odoo connection was silently authenticating with an empty
  username until this fix (independent of this ticket, but a passing sign-in test would
  otherwise still create a connection that can't log in — fixed it in the same change).
- The old `len(secret) < 8` check would have rejected the real demo password (`admin`,
  5 characters) outright, making "a correct password continues to pass" impossible to
  satisfy. Replaced with a non-empty check.
- A failed retest no longer touches the draft's own `secret_ref` (and so can never
  overwrite an already-tested, working secret) — the candidate secret is probed through a
  throwaway secret-store ref and only promoted once the probe actually succeeds.

**Subsidiary ID (scoped down to an honest copy fix, not a live lookup):** Odoo's only
real way to check whether a company id exists is a JSON-RPC `res.company` read, which
needs either (a) duplicating `OdooJsonRpcSender`'s JSON-RPC client inside this module
(`reference` can't import `integration`'s config_engine — ADR layering — so it can't reuse
the existing one), or (b) a new composition-level native hook mirroring
`_native_erp_probe_for`, plus an equivalent for NetSuite's mock before the check could be
called "real" for both ERPs the wizard actually supports. Either is a genuinely new,
security-relevant network call (outbound to an operator-supplied address) that deserves
review on its own, not as a corner of a different ticket's fix — disproportionate to add
here as a side effect of the sign-in fix above, which is this ticket's actual live-repro'd,
Critical finding.

Took the ticket's own offered alternative instead: the step's copy no longer claims a
check that doesn't happen ("We check each subsidiary ID exists in Odoo before you
continue" → "We don't check these against {ERP} yet — double-check..."). Revisit when a
real lookup is worth its own ticket (e.g. once `list_customers`'s capability-gated-adapter
pattern is extended to a `list_companies`/`verify_company` operation for Odoo, with a
NetSuite-mock equivalent).

**Live-verified end to end (2026-12-26), against the real dev stack, after restarting the
API process to pick up this fix (it had been running the pre-fix code):** ran the Connect
wizard for a new Odoo connection against the real local Odoo (`http://localhost:8069`,
patched in past step 2's `isHttpsUrl` schema via `saveConnectionDraft` directly, then
resumed the draft at step 3 in the browser, per plan).
- Wrong password (`wrongpassword123`) → "Sign-in failed. authentication failed." Genuinely
  rejected, real reason from Odoo's own JSON-RPC `common.authenticate`.
- Correct password (`admin`) + database `odoo` + username `admin` → "Odoo accepted the
  login." Genuinely accepted.
- Step 4's copy now reads "We don't check these against Odoo yet — double-check the
  subsidiary ID before you continue," confirming the honest-copy fix is live.
- Added a subsidiary (ID `1`) and confirmed via `connectionDraft` query that it's stored as
  `{"kind":"odoo_company","companyId":"1"}` — BE-34's fix is live too, not just unit-tested.
- Test draft cancelled afterward; nothing left behind in the real connections list.
