# Configuration-driven ERP integration: product summary and technical write-up

**Status:** proposal, with a working proof of concept on branch `poc/config-engine` (`poc/`).
The POC configures ERPs and previews requests; it does not yet send anything to a real ERP.

---

## 1. Product summary

The order portal sends resellers' orders into suppliers' ERPs and keeps resellers informed of
status, deliveries and invoices. Today every new ERP needs a developer to write and release a
500 to 600 line adapter. This product replaces that with configuration. An operator describes an
ERP once as an **ERP type**: its API style, how to authenticate, which requests to send, how our
order fields map into them, how its statuses translate into ours, and which errors to retry.
Each real system the portal connects to is an **instance** of that type, with its own URL,
credentials, settings, product code mapping and any small differences. One shared, tested
engine reads this configuration and builds the exact request for every order. A live preview
shows, while the operator types, the request that will be sent and where every value in it
comes from. An AI agent will draft the configuration from the ERP's documentation, sample
responses or a sandbox; the operator reviews, corrects and publishes it. The AI proposes, a
person decides, and no code is written or deployed per ERP.

## 2. Technical summary

ERP types and instances are JSON documents validated against a strict schema (pydantic) and
stored in the database as versioned rows. An instance stores only its differences from its
ERP type, as a JSON Merge Patch (RFC 7386). No code is generated: the engine interprets the
configuration at run time. To submit an order it loads the published ERP type and the
instance, merges them into the effective configuration and records that version on the order,
fills the URL template, builds the body by walking mapping rules against our canonical order,
applies a built-in authentication method, sends the request, classifies any error as retryable
or permanent, reads response values with JMESPath and maps the ERP's status to ours with
ordered rules. The same engine runs in a preview mode that never fails (missing input becomes
a visible marker) and records the source of every value; the UI and the AI agent both use it.

## 3. How it differs from the orthodox approach

| | Orthodox: one adapter per ERP | This approach |
|---|---|---|
| Written per ERP | A code adapter, built and deployed | A JSON document, saved through the UI |
| Who does it | A developer | An operator, starting from an AI draft |
| Change goes live by | Code review, build, release | Validate, preview, publish |
| Where bugs live | In every adapter, each different | In one shared engine, plus configuration that is validated and previewed first |
| Per-customer differences | Branches or copied adapters | An instance override holding only the differences |
| Orders sent before a change | Run whatever is deployed now | Keep the configuration version they were sent with |
| Still needs code | Everything | Only a new authentication method or API style, written once and reused |

## 4. The configuration

### 4.1 ERP type

| Section | Contents |
|---|---|
| General | Name, permanent code, API type (REST/JSON, SAP OData V2) |
| Authentication | Methods instances may use, and the default |
| Instance settings | Values each system supplies (e.g. SAP sales organization), with label, default, required flag, and optional URL parameter (e.g. `sap-client`) |
| Operations | Duplicate check, Create sales order, Read status: method, path template, query parameters, response fields, not-found status, body mapping |
| Status mapping | Ordered rules from ERP status values to Confirmed, Closed, Cancelled or No change |
| Error handling | Retryable and non-retryable status codes, plus rules on response text |

### 4.2 Instance

Name, permanent ID, base URL, authentication method (one the type allows) with its non-secret
fields, settings, product mapping lists, and overrides. Secrets are held in the secret store;
the configuration holds only a reference.

### 4.3 Mapping rules (request body)

`from` (copy a field), `const`, `template`, `each` (repeat per order line), `lookup` (product
mapping; unknown product rejects the order), `value_map`, `default`, `required`, `multiply`,
`format` (text, number, upper, SAP date) and `max_length`. Template values are escaped for
their place (URL encoding, quote doubling in OData filters).

### 4.4 What an instance may override

Request body, query parameters, response fields and additional status rules, evaluated before
the type's rules. Paths, authentication and error handling stay on the ERP type, so a change
there is visible to, and tested for, every instance.

## 5. Run-time flow (one order)

1. Load the published ERP type and the instance; merge; record the version on the order.
2. Run the duplicate check if configured; stop if the order already exists.
3. Build the URL and body; any mapping error (e.g. unmapped product) rejects the order.
4. Authenticate (Basic, bearer token, OAuth 2.0 client credentials, OAuth 1.0a signing); for
   SAP OData V2, fetch a CSRF token first.
5. Send; classify errors as retryable or permanent.
6. Read the ERP order ID and, later, status values; map status with the rules.

## 6. Safeguards

| Safeguard | Where |
|---|---|
| Unknown or misspelt keys are rejected, not ignored | Schema validation |
| Every type needs Create sales order and Read status, and must say where the order ID is | Schema validation |
| Secrets cannot be stored in settings | Schema validation |
| Instance login method must be allowed; required settings and product lists must exist | Merge checks |
| An ERP type change that would break an existing instance cannot be saved | Store |
| Unknown products are rejected, never guessed | Mapping engine |
| Values in URLs and filters are escaped | Mapping engine |
| Orders keep the configuration version they were sent with | Order event |

## 7. User interface

| Page | Purpose |
|---|---|
| ERP types | Create from a template or by duplicating; edit every section in a form (JSON view for advanced rules); example request per operation; "Used in" for each setting |
| Instances | Form generated from the ERP type; product mapping; overrides; live request preview beside the form, colour-coded by source with the edited field highlighted |
| Dry run | Full request for an editable sample order, with a field-by-field source table |
| Status test | Enter ERP response values and see which rule matches |

## 8. AI agent (planned)

The agent reads the ERP's API documentation or OpenAPI spec and sample responses, and with
permission queries a sandbox. It produces a draft ERP type and instance in the same JSON
format, with a confidence level per field. The draft goes through the same validation,
preview, dry run and status test, and is saved only after an operator approves it. Credentials
are never sent to the AI model, and its output is treated as data to be validated, never as
instructions.

## 9. Credentials

Sending orders into a customer's ERP requires credentials. The customer enters them directly
into the secret store; operators and the database see only a reference. Use a dedicated
integration user with minimum rights, support rotation and revocation, and never pass secrets
to the AI. AI mapping itself does not need production credentials: documentation, sample
responses or a sandbox are enough. Where a customer will not share credentials, the options
are events pushed from their ERP (status only) or an agent installed inside their network.

## 10. Proof of concept

| Item | State |
|---|---|
| Engine: models, validation, merge, mapping, preview mode | Built, 44 tests |
| SAP S/4HANA and NetSuite configured with no ERP-specific code | Built |
| UI: ERP types, instances, dry run, status test, live preview | Built |
| Sending requests, authentication handshakes, polling | Not in the POC |
| Status rule operators beyond "is any of" with AND (none of, empty, contains, greater than; all/any) | In progress |
| AI agent | Planned |
| Database storage and versioning | Planned (POC uses JSON files) |

## 11. Limits and open decisions

- The engine supports only what its rules express. Multi-step creation flows, file-based
  integration (CSV/EDI), SAP RFC/IDoc, and ERPs behind a customer firewall need engine
  extensions or an on-premise agent, each built once.
- Which authentication methods and API styles the first release must include depends on the
  ERPs expected in the next one to two years.
- Approval roles for publishing configuration, and whether instances move to a new ERP type
  version automatically, are not yet decided.
