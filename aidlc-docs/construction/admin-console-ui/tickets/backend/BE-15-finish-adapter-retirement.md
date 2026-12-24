---
id: BE-15
title: "DECIDED: SAP stays read-only/MCP-only — finish adapter retirement without it (poc/ deletion, MCP parity)"
category: backend
severity: Medium
source: follow-up on the config-engine migration (commit dd6a97b); SAP question decided 2026-12-24
status: Closed (commit 0d101ed)
---

# Finish the ERP adapter retirement

## Decision (2026-12-24)

**SAP stays read-only/MCP-only.** No SAP profile for the config engine, no write-capable
SAP delivery — matches the existing ADR-0021/0022/0026 design, and `registry.py`'s own
comment already says this is deliberate, not unfinished. This ticket's remaining scope is
the `poc/` deletion and MCP parity work, which doesn't depend on that question either way.

**Related**: [BE-08](BE-08-field-mapping-configuration-model.md) — covers persisting and
exposing the config engine's *mapping/document* side through the operator schema; this
ticket covers finishing the *adapter retirement* the same engine work started but
deliberately left unfinished. The two can proceed independently.

## Problem

NetSuite and Odoo order delivery now run through the new declarative config engine
(`src/modules/integration/erp/config_engine/`), replacing their hand-written adapters,
proven against real Odoo. That work stopped short of its own stated goal on purpose, and
three pieces are still open:

1. **SAP was never registered for delivery at all — this isn't an unfinished migration.**
   Checked `registry.py`'s current comment directly: `SapAdapter` is real and read-only,
   used only by the MCP server (ADR-0026), and is "deliberately NOT registered" in
   production, before and after the config-engine swap — "that would flip it from
   'mapping-eligible via generic onboarding' to 'has adapter' and change platform routing
   semantics (ADR-0021/0022), which is a separate decision this registry doesn't get to
   make." So there is no SAP delivery path to migrate onto the engine; making SAP
   write-capable and registered is new scope requiring that ADR-0021/0022 decision, not a
   continuation of the NetSuite/Odoo work.
2. **`scripts/mcp_erp.py` still constructs `NetSuiteAdapter`/`SapAdapter` directly**, in its
   own separate adapter map, untouched by the registry swap. Its `list_items`/
   `list_customers` operations have no config-engine equivalent, which is what's actually
   blocking deletion of the old adapter classes — the registry no longer uses them, but
   this script still does.
3. **Neither the old adapter classes nor `poc/` have been deleted.** By design: deleting
   them now would break the MCP server and leave no reference implementation while SAP is
   still unmigrated.

## Why it matters

Leaving this unfinished means the codebase permanently carries both the old
hand-adapter pattern and the new config-engine pattern side by side, for no reason once
SAP is done — the exact "complexity doesn't shrink, it just moves, and now there are two
places to look" outcome the engine migration was meant to avoid for the ERPs it covers.

## Recommended fix

- **Do not write a SAP profile or register it for delivery** — decided, out of scope.
  `test_sap_differential.py`/`test_sap_engine_against_mock.py`, if they exist, were
  speculative; leave them as-is or remove them if they assume SAP will be registered,
  rather than treating them as a mandate to finish that work.
- Give the config engine a `list_items`/`list_customers` read capability (or equivalent)
  for NetSuite/Odoo so `scripts/mcp_erp.py` can be ported onto it instead of building its
  own adapters — SAP's MCP server access stays on `SapAdapter` directly, unaffected by
  this, since SAP was never going through the engine.
- Delete `NetSuiteAdapter` and `OdooAdapter` once the MCP server no longer needs them
  (per the point above) and the `poc/` folder entirely (`poc/backend`, `poc/frontend`,
  `poc/docs`, `poc/README.md`). **Keep `SapAdapter`** — it's still the real, live,
  read-only implementation the MCP server uses; it isn't being retired, only the two
  classes the engine migration actually replaced are.
- This also needs the Postgres persistence BE-08 is building for profiles/overrides —
  don't duplicate that storage work here; depend on it.

## Acceptance criteria

- [x] SAP order delivery via the config engine: decided — not building this.
- [x] `scripts/mcp_erp.py` no longer constructs `NetSuiteAdapter`/`OdooAdapter` directly
      (it keeps constructing `SapAdapter` — that's still the real implementation).
- [x] `NetSuiteAdapter`, `OdooAdapter`, and `poc/` are deleted from the repository.
      `SapAdapter` is **kept** — it is not being retired.
- [x] Full test suite and import-linter contracts stay clean after deletion.

## Resolution (2026-12-24)

**SAP decision unchanged**: confirmed again, directly in code, before touching anything —
`registry.py`'s `build_adapter_registry` still does not register SAP; `SapAdapter`
(`src/modules/integration/erp/infrastructure/sap_adapter.py`) is untouched and still the
one, real, read-only implementation `scripts/mcp_erp.py` drives for `--erp-type SAP`. No
SAP profile was written, no SAP delivery path was built. This ticket only did the two
things the "Decision" section scoped: finish MCP parity and delete `poc/`.

**Confirmed before deleting** (per this ticket's own instruction): `src/modules/integration/
erp/config_engine/` covers everything `poc/backend/app/engine/` had —
`domain/{models,mapping,status}.py` and `application/{preview,engine_adapter}.py` are its
direct successors (their own docstrings already said "ported from `poc/...`"); `merge.py`'s
per-instance-override restriction was superseded by `type_document`'s own, separate
connection-override mechanism (BE-08's closing report already confirmed no `merge.py`-style
code exists under `config_engine/` at all — nothing to port). Grepped the whole repo for
`"poc/"` first (`grep -rn "poc/" --include="*.py" --include="*.md" ...`); every remaining
hit outside `poc/` itself was either the unrelated `infra/aws-odoo-poc/` Terraform dir, a
historical/closed-ticket doc recording what already happened, or a provenance comment
("ported from `poc/...`") — nothing live imports it. Confirmed with `pytest`/`ruff`/
`lint-imports` green before and after.

**MCP parity (the actual blocker)**: gave the config engine a `list_items`/`list_customers`
read capability for NetSuite — two new one-step operations on the built-in NetSuite
`Profile` (`list_items`/`list_customers` added to `domain/models.py`'s `OperationName`
and to `builtin_profiles/netsuite.json`, both plain SuiteQL reads), bound onto
`ConfigEngineAdapter` the same capability-gated way `fetch_order` already was (present only
when the profile declares the operation — see `engine_adapter.py`'s `__init__` and new
`_list_items`/`_list_customers` methods). Odoo was deliberately left without them: the old
`OdooAdapter` never had `list_items`/`list_customers` either (only NetSuite did), and
`scripts/mcp_erp.py`'s `_ADAPTERS` map never constructed an Odoo adapter in the first place
— there was nothing to port for Odoo.

With that capability in place, `scripts/mcp_erp.py`'s `_ADAPTERS["NETSUITE"]` now builds a
`ConfigEngineAdapter` (profiles/sender/jsonrpc wired exactly like `registry.py` does, but as
its own separate instantiation — never `build_adapter_registry`, per the module's own
"this tooling never changes platform routing" rule, ADR-0026) instead of `NetSuiteAdapter`.
`_ADAPTERS["SAP"]` is unchanged. `list_items_op`/`list_customers_op` needed no change — they
were already written against `getattr(adapter, "list_items"/"list_customers", None)`, so
they degrade to an empty list for SAP exactly as before. Verified end-to-end against the
real mock NetSuite server (both by hand and via the pre-existing
`tests/integration/test_mcp_erp_ops.py::test_netsuite_list_items_and_customers`, which
turned out to already assume this exact shape).

**Deleted**: `poc/` entirely (`poc/backend`, `poc/frontend`, `poc/docs`, `poc/README.md`,
`poc/.gitignore` — 45 files); `NetSuiteAdapter`/`OdooAdapter`
(`src/modules/integration/erp/infrastructure/{netsuite,odoo}_adapter.py`) now that
`scripts/mcp_erp.py` no longer needs them and nothing else in `src/` did. Their own unit
tests (`src/modules/integration/erp/tests/test_{netsuite,odoo}_adapter.py`) went with them
— untestable once the class is gone. Also deleted the migration-era differential/parity
tests whose entire purpose was proving the engine reproduces the now-deleted classes exactly
(`tests/integration/test_{netsuite,odoo}_differential.py`,
`test_netsuite_adapter_against_mock.py` — fully superseded by the already-existing
`test_netsuite_engine_against_mock.py`, which mirrors the same scenarios against
`ConfigEngineAdapter` directly). Rewrote (not deleted) the two tests whose value outlives the
old classes: `test_engine_capability_parity.py` now asserts the registry's NETSUITE/ODOO
adapters' fixed expected surface directly instead of comparing to a constructed old adapter
(and documents that `list_items`/`list_customers` showing up on the registry's own NETSUITE
adapter is expected/harmless — profile-driven, not instance-type-driven, same "declared but
nothing production calls it" shape `fetch_order` already had); `test_delivery_through_real_
registry.py` dropped its old-adapter comparison but kept its real point — a real
`OrderReadyForDelivery` event reaching a real mock NetSuite server through the real registry
— now asserted directly against the mock's own recorded transaction.

**Stale-reference cleanup**: fixed every comment/docstring elsewhere in `src/`/`scripts/`
that named the two deleted files/classes as if they still existed (`registry.py`,
`config_engine/application/engine_adapter.py`'s module docstring, `config_engine/
infrastructure/oauth1.py`, `sap_adapter.py`, `scripts/mock_netsuite.py`,
`scripts/trigger_demo_conflicts.py`, `erp_catalog.py`, `erp_probe/generic.py`,
`type_document/tests/test_document_backed_profiles.py`'s cross-reference to the now-deleted
differential tests). Left historical/closed-ticket docs (`aidlc-docs/**`,
`docs/product-idea/configuration-engine-summary.md`) alone — they're records of what
happened, not currently-wrong claims about the live codebase, and this ticket's acceptance
criteria don't ask for a docs rewrite.

**Verified clean**: `pytest src tests -q` → 720 passed, 4 skipped (down from the 791/4
baseline — accounted for entirely by the ~2,300 lines of now-deleted adapter/differential
test files, whose coverage is subsumed by `config_engine/tests/*`,
`test_netsuite_engine_against_mock.py`, and `test_odoo_engine_against_fake_rpc.py`, not a
regression). `lint-imports` → "Contracts: 4 kept, 0 broken". `ruff format --check`/
`ruff check` clean on every touched file.

**Left out of scope, deliberately**: SAP write-capability/registration (out of scope per
this ticket's own "Decision" section — a separate ADR-0021/0022 call, not revisited here);
adding `list_items`/`list_customers` for SAP (it's read-only/MCP-only via `SapAdapter`
directly, unaffected by any of this, per the Decision); rewriting the historical docs that
mention `poc/` as something that already happened (BE-08's/BE-17's own closing reports,
`aidlc-docs/aidlc-state.md`, `docs/product-idea/configuration-engine-summary.md`) — none of
them claim `poc/` still exists going forward, so there was no stale *claim* to fix, just
history to leave alone.
