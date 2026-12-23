---
id: BE-12
title: "ErpInstanceType covers almost none of what the Connection detail page needs"
category: backend
severity: High
source: schema-gap-analysis (ui/src/data/connections/types.ts, tester/types.ts vs src/api/graphql/operator/schema.py and poc/)
---

## Area

Connections (`ui/src/data/connections/types.ts`) and the Request Tester
(`ui/src/data/tester/types.ts`) vs. `ErpInstanceType` (`types.py:95-113`) and
`Mutation.test_erp_endpoint` (`schema.py:1174-1199`).

## Problem

This is the largest single gap found in this pass. `ErpInstanceType` is: id, erp_type,
label, base_url, credentials, auth_type, `status` (`ACTIVE | PAUSED` only), secret_ref,
has_webhook_secret, has_adapter, mapping_status. `ConnectionDetail`
(`connections/types.ts:118-144`) wants considerably more, none of it present today:

- **Live health**, as a single derived value (`ConnectionHealth`:
  `working | cant_sign_in | unreachable | not_live | paused`). There is nothing to compute
  this from: `status` is only active/paused, and reachability/sign-in are only ever
  checked synchronously on demand (`testErpEndpoint`), never stored. `ConnectionIncident`
  in Conflicts (BE-06) and `SubsidiarySummary.problems`/`ConnectionOption.health` in
  Subsidiaries all need this same value.
- **Named checks with history** (`ConnectionCheck`: `sign_in | reachable | sending |
  reading`, each with an outcome, a timestamp, and answer time) — `testErpEndpoint` runs
  one check once, synchronously, and returns a single `ProbeSampleType`; nothing runs or
  stores the other three, and nothing keeps a history to show "last happened at."
- **Secret metadata** (`SecretInfo`: savedAt, savedBy, savedByYou, last4, expiresOn) —
  the backend has `secret_ref`/`has_webhook_secret` (booleans/opaque refs into Key Vault),
  not who saved it, when, or its last 4 characters.
- **`ownChanges`** (a connection's own field-mapping/status-rule/error-rule overrides,
  each with a state of `live | waiting_for_approval`) — this is the connection-level half
  of the "ERP type document" gap BE-08 already covers; it belongs with that work, not
  separately.
- **`requestLimit`** (max concurrent requests, in use) and **`polling`** (batch size,
  interval, backoff schedule for status checks) — operational configuration with no
  backend field at all. `RetryPolicy`/`ErrorSettings` (`ui/src/data/types.ts:180-193`) is
  the closest existing concept (also part of the BE-08 "ERP type document"), but it's
  about error retries, not the open-order status-polling cadence this wants.
- **`typeVersion`**, **`timeoutSeconds`**, **`since`** (when it went live), and
  **`environment`** (`production | sandbox`) — none stored.
- **Sign-in method mismatch**: `SignIn.method` includes `oauth_client_credentials`
  (`connections/types.ts:86`), but the real `AuthType` enum
  (`src/shared/erp_auth/types.py:11-20`) deliberately excludes it — its own docstring says
  anything needing a token-exchange handshake (OAuth2 client-credentials) "is a separate,
  later strategy." The UI assumes a login method the backend's declarative auth can't do
  yet; this needs resolving before the sign-in screen can be wired up, not just a missing
  field.
- **Dry run** (`DryRunResult`: checks, "what the ERP will receive," the raw request) and
  **sign-in invite** (`SignInInvite`: email a teammate to complete OAuth sign-in) for the
  Connect wizard. Dry run is exactly `poc/backend/app/engine/preview.py`'s job (see BE-08)
  — reuse it rather than rebuilding it. Sign-in invite is net-new: nothing today lets one
  operator hand off an in-progress connection setup to someone else to finish signing in.

The Request Tester (`tester/types.ts`) is closely related, and has a closer POC match than
dry run does: `PreparedRequest` (`url: UrlSegment[]` and `parts`/`headers`, each tagged
with its `origin`/`from`) is a strong match for `poc/backend/app/engine/live.py`'s
per-field "where did this value come from" tracking (`base_url`, `settings.<key>`,
`order.<field>`, `lookup:<list>`, etc. — the exact same source-tagging idea). `RunResult`'s
preview/live modes also line up with `live.py`'s "never fails, shows a marker" vs.
`preview.build_request`'s "raises on a real problem" split.

## Decision (2026-12-24): `oauth_client_credentials` sign-in

Drop it from the UI's `SignInMethod` rather than adding it to the real `AuthType` enum.
`src/shared/erp_auth/types.py`'s own docstring already defers OAuth2 client-credentials as
"a separate, later strategy" — a deliberate prior decision, same pattern as BE-11/15/16:
the UI assumed a capability the backend never built on purpose. No real connection in this
app's current scope (NetSuite/Odoo via the config engine; SAP read-only) needs it today.
Revisit only if a specific ERP connection genuinely requires it.

## Why it matters

The Connections list and detail pages are close to unusable against the real schema today
— health, the four checks, and secret metadata are the core of what that page shows.
Several other tickets' health concepts (BE-06's `ConnectionIncident`, Subsidiaries'
`ConnectionOption.health`) are downstream of whatever gets decided here, so this should be
resolved before those.

## Recommended fix

- Define `ConnectionHealth` as a resolver, not a stored field, computed from `status` plus
  the most recent check results — decide whether checks are run on a poll/schedule (stored,
  with history) or only on demand with the last result cached; the UI's "answerMs" and "at"
  timestamps imply at least some caching is expected.
- Extend the reachability check (`testErpEndpoint`) into the three siblings the UI wants
  (`sending`, `reading`, and a dedicated `sign_in` check distinct from reachability), and
  store each check's last outcome.
- Add the secret metadata fields (`saved_at`, `saved_by`, `last4`) alongside `secret_ref` —
  these are straightforward additions to whatever writes `secret_ref` today.
- `ownChanges`, `requestLimit`/`polling` (as part of the ERP type document), and dry run
  (reusing the POC's `preview.py`) should be scoped and built together with BE-08, not as
  separate work — they're facets of the same underlying document/engine.
- Sign-in invite is genuinely new: an emailed, time-limited link that lets someone other
  than the requesting operator complete OAuth sign-in for a connection being set up.
- `oauth_client_credentials`: decided above — remove it from the UI's `SignInMethod`, not
  the backend's scope.
- Build the Request Tester on `live.py`'s origin-tracking rather than inventing a second
  mechanism for "where did this value come from."

## Acceptance criteria

- [ ] `ErpInstanceType` (or a successor type) exposes a computed health value matching the
      UI's five states, backed by real check results.
- [ ] The four named checks (sign_in, reachable, sending, reading) can each be run and
      their last result/timestamp read back.
- [ ] Secret metadata (saved by, saved at, last 4 characters) is exposed without exposing
      the secret itself.
- [ ] `environment` (production/sandbox) is exposed on the connection.
- [ ] Dry run reuses the POC engine's preview logic (tracked jointly with BE-08).
- [ ] The Request Tester can build and show an origin-tagged request for any operation
      against any connection, in preview or live mode, reusing `live.py`'s tracking.
- [x] `oauth_client_credentials` sign-in: decided — removed from the UI, not added to the backend.
- [ ] Sign-in invite: a teammate can be emailed a link to complete sign-in on an in-progress
      connection.

## Related

- [BE-08](BE-08-field-mapping-configuration-model.md) — `ownChanges`, polling/retry config,
  and dry run are part of the same ERP-type-document/POC-engine work.
- [BE-06](BE-06-conflict-grouping-bulk-resolve.md) — `ConnectionIncident` needs the health
  value this ticket defines.
