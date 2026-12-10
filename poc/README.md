# POC: configuring ERPs without adapter code

A small, separate proof of concept. It imports nothing from the product in `src/` and the
product imports nothing from it.

**What it proves:** a new ERP, and each installation of it, can be described as
configuration. One engine turns our order into the exact request that ERP needs. SAP
S/4HANA and NetSuite are configured here with no SAP- or NetSuite-specific code.

**What it does not do:** it never sends anything to an ERP. There are no logins, no
status polling and no notifications. "Dry run" shows the request that would be sent.

## What is where

| Path | What it is |
|---|---|
| `backend/app/engine/models.py` | The shape of an ERP profile and an instance, validated on load. Typos and unknown keys are errors. |
| `backend/app/engine/mapping.py` | Builds request values from mapping rules: copy, fixed value, template, repeat per line, lookup, value map, multiply, format, max length. |
| `backend/app/engine/merge.py` | Combines a profile with one instance's differences (JSON Merge Patch, `null` removes a field) and enforces what an instance may change. |
| `backend/app/engine/preview.py` | Dry run (the request an order produces), the field mapping table and the status rules test. |
| `backend/app/store.py` | Reads and saves configuration as JSON files. Refuses a profile change that would break an existing instance. |
| `backend/app/main.py` | HTTP API used by the UI. |
| `backend/config/` | Sample configuration: SAP S/4HANA and NetSuite profiles, three instances, one order. |
| `backend/tests/` | Tests of the logic against the sample configuration. |
| `frontend/` | React UI: ERP types, ERP instances, Dry run, Status rules. |
| `docs/screens/` | Screenshots of the UI. |

## The rules the engine enforces

| Rule | Where |
|---|---|
| A profile must have Submit order and Read status, and say where the ERP order ID is | `models.py` |
| Paths read from responses must be valid; unknown keys are rejected | `models.py` |
| Secrets cannot be stored in instance settings | `models.py` |
| An instance's login method must be one the profile allows | `merge.py` |
| Required instance settings must be filled in | `merge.py` |
| An instance may change only request bodies, query parameters, extracted values and extra status rules. Paths, login and error rules stay on the profile. | `merge.py` |
| Instance status rules are checked before the standard ones; first match wins; case and spaces are ignored | `merge.py`, `preview.py` |
| A product missing from the lookup list stops the order; it is never guessed | `mapping.py` |
| Values put into OData filters have their quotes doubled, so they cannot break out of the filter | `mapping.py` |
| A profile change that would break an existing instance is refused | `store.py` |

## What an operator can do

| Page | Actions (always visible; a button that cannot be used says why) |
|---|---|
| ERP types | **Add ERP type** (from a template or a copy) · **Add instance** · **Duplicate** · **Delete ERP type** (only when it has no instances) · edit every section in a form (General, Authentication, Instance settings, Operations, Status mapping, Error handling) or as JSON · Validate · Save changes |
| Instances | Select an ERP type, then **Add instance**: the form is generated from that type (allowed authentication methods, credential fields, instance settings with defaults, product mapping lists) · **Dry run** · **Show effective configuration** · **Delete** · Validate · Save changes |
| Dry run | Select an instance, edit the sample order, **Run dry run** |
| Status test | Select an instance, enter the ERP's response values, **Test** |

The sample SAP and NetSuite configuration is there to try things with. To start with
nothing, point the backend at an empty folder:
`POC_CONFIG_DIR=C:\temp\poc-empty ../../.venv/Scripts/python -m uvicorn app.main:app --port 8077`.

## Try the operator journey

1. **ERP types** → open SAP S/4HANA → **Duplicate**. Name `SAP S/4HANA, APAC edition` (the
   code fills in) → **Continue** → **Create ERP type**.
2. **Add instance**. Name `Northwind SAP, APAC production` (the ID fills in), base URL
   `https://apac.example.com`, user name `PORTAL`.
3. Click **Validate** before filling in the rest. Expected: sales organization is required.
4. Fill in sales organization `2010`. Under `materials`, **Add product**: `NW-LAP-14` →
   `TG11-LAP14`, and `NW-DOCK-U4` → `TG12-DOCKU4` → **Create instance**.
5. **Dry run**. Expected: a request to `https://apac.example.com/...` with
   `SalesOrganization` `2010`.
6. On the instance, **Delete**; then on the ERP type, **Delete ERP type** (disabled while the
   type still has instances).

## Run it

Backend (from `poc/backend`, using the repo's virtual environment, which already has every
package needed):

```
../../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8077
../../.venv/Scripts/python -m pytest -q
```

Frontend (from `poc/frontend`):

```
npm install
npm run dev
```

Then open http://localhost:5177.

The packages match the versions the product's `ui/` uses. If `npm install` cannot run (for
example because the disk is full), link the product's packages instead, from `poc/frontend`:
`cmd /c mklink /J node_modules ..\..\ui\node_modules`.
