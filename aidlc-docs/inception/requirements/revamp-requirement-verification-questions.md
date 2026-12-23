# Revamp — Requirement Verification Questions

Context: full revamp to the Admin console redesign (`~/Downloads/ERP connections portal redesign - Admin console (1).html`), with ERPs onboarded through versioned configuration and no per-ERP adapter code.

**Already decided from your instructions** (no answer needed):
- Complete revamp. No patches or workarounds on the old structure.
- Clean code organisation. Old code that doesn't earn its place is deleted, including `erp-agent-service`.
- I choose the libraries and justify each choice in the NFR Requirements stage, where you can override them.

Fill in each `[Answer]:` with a letter, or write your own answer after X. Where I mark an option **(recommended)**, that is the option I'd choose and why.

> **How these answers were given:** on 2026-12-17 the user wrote "Think like designing a data intensive application, Decide all best patterns and aechitect the whole system". The AI chose each answer below, normally the recommended option. Q7 and the resiliency decision points are facts or process choices only the user can give, so they are in `revamp-follow-up-questions.md`.

---

## Section A: Scope

## Question 1
Which screens are in the first release?

A) All 19 screens in the HTML, including Assistant analytics (charts and chat over order data)

B) Every screen except Assistant analytics, which comes in a later release. The assistant drafting features inside Setup (draft an ERP type from documents, "Draft it", "Propose change") are included **(recommended: analytics is a separate product area and does not block onboarding)**

C) Setup screens only (ERP types, connections, wizard, subsidiaries, resellers). Orders and Conflicts come later

X) Other (please describe after [Answer]: tag below)

[Answer]: A (all 19 screens; Assistant analytics built last)

## Question 2
Should resellers get their own way to send orders in this release? Today orders enter only through the operator `submit_order` mutation. The HTML shows an order API with keys and Excel or CSV file intake.

A) Yes: reseller order API (REST, API keys) and file intake (Excel and CSV with a per-reseller format)

B) Reseller order API only. File intake comes later **(recommended: the API is the core path; file formats need their own design)**

C) Neither. Operators keep entering orders in this release

X) Other (please describe after [Answer]: tag below)

[Answer]: A (order API with keys, plus Excel and CSV file intake)

## Question 3
Is there a reseller-facing portal UI (resellers signing in to see their orders), or only the operator Admin console?

A) Only the Admin console. Resellers use the API and receive webhooks **(recommended: the HTML designs only the Admin console)**

B) Both. A reseller portal is also in scope

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
Which ERPs must work at go-live?

A) Odoo and NetSuite (the ones running today), each as an ERP type profile

B) Odoo, NetSuite and SAP S/4HANA (OData v2), all as profiles **(recommended: SAP is the reference ERP in the HTML and proves the engine handles a third API style)**

C) B plus Microsoft Dynamics 365, drafted with the assistant

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 5
How should Odoo and NetSuite move off their code adapters?

A) Write their profiles, prove they produce the same requests and results as the adapters on recorded traffic, then delete the adapters within this revamp **(recommended: no long-lived dual path, but no blind switch either)**

B) Delete the adapters straight away and test the profiles only against the mock ERPs and the local Odoo

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
Do the MCP ERP server (`scripts/mcp_erp.py`, `Dockerfile.mcp`, ADR-0025/0026) and the ERP mocks earn their place?

A) Delete the MCP server. Keep the NetSuite and SAP mocks only as test fixtures for the engine **(recommended)**

B) Keep the MCP server, rebuilt on the new engine

C) Delete both the MCP server and the mocks

X) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section B: Data and cutover

## Question 7
Is there production data that must survive the revamp?

A) No. It's pre-production. We can start with a fresh database schema and a new baseline migration **(recommended if true: removes 29 migrations of history)**

B) Yes. Orders, resellers, connections and conflicts must be migrated into the new schema

C) Only reference data (resellers, subsidiaries, connections, bindings) must be migrated. Orders and conflicts can be dropped

X) Other (please describe after [Answer]: tag below)

[Answer]: PENDING (a fact only the user knows; see revamp-follow-up-questions.md)

## Question 8
How should the revamp be delivered?

A) Rebuilt in place on a revamp branch, unit by unit. Old code for an area is deleted in the same unit that replaces it. Merged to main once all units pass **(recommended)**

B) A new repository or a new top-level folder, with the old system deleted at the end

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
Can the operator GraphQL API break compatibility? The UI is rewritten at the same time.

A) Yes. Redesign the operator API around the new screens **(recommended)**

B) No. Other clients depend on it (please name them)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
Should orders stay event-sourced (full event history per order)?

A) Yes. Keep event sourcing for orders only. The order history screen is built from it **(recommended: the Orders screen "What happened" timeline needs exactly this)**

B) No. Use plain tables with an audit log

X) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section C: ERP configuration engine

## Question 11
Which language should mappings use to read and compute values?

A) Structured JSON transforms (copy, look up, translate, by condition, fixed, format, calculate), with a restricted JSONPath for reading response values and a short allow-list of functions (round, substring, min, max, concat, arithmetic) for "Calculate" **(recommended: safe for LLM-written and operator-written files, easy to show as a sentence in the UI)**

B) Full JSONata for every expression

C) JMESPath, as in the POC

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
Which API styles must the engine support in this release?

A) REST JSON and SAP OData v2

B) REST JSON, SAP OData v2 and JSON-RPC (Odoo) **(recommended: needed to retire the Odoo adapter)**

C) B plus SOAP/XML

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 13
Which sign-in methods must the engine support in this release? (Choose all that apply, for example "A, B, D".)

A) Username and password (HTTP Basic)

B) API key in a header, or bearer token

C) OAuth 2.0 client credentials, with the token cached until it expires

D) OAuth 1.0 HMAC-SHA256 (NetSuite token-based auth)

E) Client certificate (mutual TLS)

F) Odoo session login (`common.authenticate`)

X) Other (please describe after [Answer]: tag below)

[Answer]: A, B, C, D, E, F

## Question 14
Who may approve a new ERP type version or a connection's own changes before orders use it?

A) A different user with the ADMIN role from the one who made the change (four-eyes) **(recommended)**

B) Any ADMIN, including the author

C) Any user with the INTEGRATION role other than the author

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 15
Is the "Invite someone in IT" one-time link in scope? It lets a person without a portal account enter one connection's secret through a single-use link that expires after 72 hours.

A) Yes, in this release

B) Later. Only signed-in operators enter secrets in this release **(recommended: it is an unauthenticated entry point that needs its own threat review)**

X) Other (please describe after [Answer]: tag below)

[Answer]: A (the HTML shows it; built with its own threat model)

## Question 16
How long should redacted ERP request and response copies ("See the exact request") be kept?

A) 30 days

B) 90 days **(recommended: covers a quarter of disputes; secrets and personal data are redacted)**

C) As long as the order exists

X) Other (please describe after [Answer]: tag below)

[Answer]: B

---

## Section D: Assistant (LLM)

## Question 17
Which assistant features are in this release? The assistant only proposes, and a person always approves (ADR-0024 is kept).

A) Draft an ERP type from uploaded documents, propose JSON changes from a plain-language request, conflict hints

B) A without drafting a type from documents (only change proposals and conflict hints)

C) No assistant features in this release

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 18
Which LLM provider should the assistant use? Today the code supports Anthropic, OpenAI, Bedrock and Azure AI Foundry.

A) Azure AI Foundry only, matching the Azure deployment, behind one small provider interface **(recommended: one provider to secure and pay for; the interface keeps a switch possible)**

B) Keep all four providers

C) Anthropic direct API only

X) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section E: UI and wording

## Question 19
Is this HTML the new UI source of truth, replacing `design/screens/`?

A) Yes. It replaces `design/screens/`. Its colour tokens become the design system, and IBM Plex fonts are self-hosted instead of loaded from Google **(recommended)**

B) Yes, but keep the existing tokens and fonts from `design/screens/ds/` and restyle the HTML to them

C) No, it's a proposal. Keep `design/screens/` as the source of truth

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 20
The HTML uses status words that `design/README.md` doesn't list: "On hold at supplier", "Needs correction", "Invoiced in part", "No change", "Waiting", "Held". Which wording wins?

A) The HTML. Update `design/README.md` to match

B) `design/README.md`. Change the HTML wording to the existing list

C) I'll propose one merged list in Functional Design for you to approve **(recommended)**

X) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 21
Should these operator roles stay: ADMIN (everything), INTEGRATION (setup), ORDER_OPS (orders and conflicts)?

A) Yes, keep the three roles **(recommended)**

B) Change them (please describe)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section F: Platform and non-functional

## Question 22
Where does the revamped system run?

A) Azure, as today (Container Apps, PostgreSQL, Service Bus, Key Vault). Delete the AWS Odoo POC **(recommended)**

B) Move to AWS

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 23
Which identity provider?

A) Keep Keycloak

B) Microsoft Entra ID only, removing the Keycloak container and realm export **(recommended on Azure: one less service to run and patch)**

C) Support both, as today

X) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 24
What volume should the system handle at go-live?

A) Up to 10,000 orders a day, 20 ERP connections, 2,000 resellers

B) Up to 100,000 orders a day, 100 connections, 10,000 resellers

C) Higher than B (please give numbers)

X) Other (please describe after [Answer]: tag below)

[Answer]: B (design target)

## Question 25
May I upgrade the Python runtime as part of the revamp?

A) Yes, to Python 3.12 **(recommended: supported by every library I expect to choose, faster, longer support window)**

B) Stay on Python 3.11

X) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section G: Extensions

## Question 26: Security Extensions
Should security extension rules be enforced for this project?

A) Yes — enforce all SECURITY rules as blocking constraints (recommended for production-grade applications)

B) No — skip all SECURITY rules (suitable for PoCs, prototypes, and experimental projects)

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 27: Resiliency Extensions
Should the resiliency baseline be applied to this project?

**What this extension is.** Enabling it applies a set of **directional, design-time best practices** for building resilient systems, derived from the **AWS Well-Architected Framework (Reliability Pillar)** and resilience-review guidance. It steers requirements, design, and code toward fault tolerance, high availability, observability, and recoverability — covering 15 practice areas across business goals, change management, observability, high availability, disaster recovery, and continuous improvement.

**What this extension is NOT.** Enabling it does **not** make your workload production-ready, nor does it certify or guarantee any availability, RTO, or RPO target. It is a **starting point** that scaffolds good resiliency decisions early — it is not a substitute for a formal **AWS Well-Architected Review** of the built system.

Treat the output as a well-grounded **first draft of your resiliency posture** to build on and validate — not a finished, production-certified result.

A) Yes — apply the resiliency baseline as directional best practices and design-time guidance (recommended for business-critical workloads, as an informed starting point that you can validate and harden before go-live)

B) No — skip the resiliency baseline (suitable for PoCs, prototypes, and experimental projects where rapid iteration matters more than reliability)

X) Other (please describe after [Answer]: tag below)

[Answer]: A (decision points that the extension reserves for the user are in revamp-follow-up-questions.md)

## Question 28: Property-Based Testing Extension
Should property-based testing (PBT) rules be enforced for this project?

A) Yes — enforce all PBT rules as blocking constraints (recommended for projects with business logic, data transformations, serialization, or stateful components)

B) Partial — enforce PBT rules only for pure functions and serialization round-trips (suitable for projects with limited algorithmic complexity)

C) No — skip all PBT rules (suitable for simple CRUD applications, UI-only projects, or thin integration layers with no significant business logic)

X) Other (please describe after [Answer]: tag below)

[Answer]: A
