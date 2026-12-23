---
id: BE-15
title: "DECIDED: SAP stays read-only/MCP-only — finish adapter retirement without it (poc/ deletion, MCP parity)"
category: backend
severity: Medium
source: follow-up on the config-engine migration (commit dd6a97b); SAP question decided 2026-12-24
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
- [ ] `scripts/mcp_erp.py` no longer constructs `NetSuiteAdapter`/`OdooAdapter` directly
      (it keeps constructing `SapAdapter` — that's still the real implementation).
- [ ] `NetSuiteAdapter`, `OdooAdapter`, and `poc/` are deleted from the repository.
      `SapAdapter` is **kept** — it is not being retired.
- [ ] Full test suite and import-linter contracts stay clean after deletion.
