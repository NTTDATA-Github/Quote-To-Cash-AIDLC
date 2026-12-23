# Admin console design (source of truth for the revamp)

`admin-console-export.html` is the original bundled export ("ERP connections portal redesign - Admin console"). Open it in a browser to see the screens.

`screens/` holds each screen's markup, unpacked from the export so it can be read and diffed. The `{{...}}` placeholders and the `class Component` scripts are the design tool's preview logic, not production code.

| Screen | File | Route in `ui/` |
|---|---|---|
| Top bar | `top-bar.html` | shell on every page |
| Conflicts | `conflicts.html` | `/conflicts` |
| Orders | `orders.html` | `/orders`, `/orders/$orderId` |
| Assistant | `assistant.html` | `/assistant` |
| ERP types | `erp-types.html` | `/setup/erp-types` |
| ERP type header and tabs | `erp-type-header.html` | layout of `/setup/erp-types/$typeId/*` |
| Overview | `erp-type-overview.html` | `/setup/erp-types/$typeId` |
| Field mapping | `erp-type-field-mapping.html` | `/setup/erp-types/$typeId/mapping` |
| Status rules | `erp-type-status-rules.html` | `/setup/erp-types/$typeId/status` |
| Errors and retries | `erp-type-errors.html` | `/setup/erp-types/$typeId/errors` |
| Request tester | `erp-type-request-tester.html` | `/setup/erp-types/$typeId/tester` |
| JSON (advanced) | `erp-type-json.html` | `/setup/erp-types/$typeId/json` |
| Assistant draft | `erp-type-assistant-draft.html` | `/setup/erp-types/new` |
| ERP connections | `erp-connections.html` | `/setup/connections` |
| Connect wizard | `connect-wizard.html` | `/setup/connections/new` |
| Subsidiaries | `subsidiaries.html` | `/setup/subsidiaries` |
| Add subsidiary | `add-subsidiary.html` | `/setup/subsidiaries/new` |
| Resellers | `resellers.html` | `/setup/resellers` |
| Register reseller | `register-reseller.html` | `/setup/resellers/new` |

## Rules carried into the implementation

- Colours come only from the tokens in `ui/src/styles/tokens.css`, which copy the export's token table (light and dark, teal and blue brand). No new hex values in components.
- IBM Plex Sans and Mono are self-hosted through `@fontsource`. The export loads them from Google Fonts; the implementation does not.
- Every badge has a word and a glyph (✓ success, ◐ progress, ▲ warning, ✕ danger, ○ neutral).
- Sample data in the export is fictional. The UI uses it only as clearly labelled fixtures until each API lands.
- Reseller-facing output never shows ERP names, instances or ERP record IDs. This console is operator-only.
