# ADR-0025: An MCP server over the mock NetSuite — one shared fake, agent-callable

| | |
|---|---|
| Status | **Superseded by [0026](0026-mcp-over-erp-adapter-port.md)** — the `/demo`-forwarding demo driver was replaced by an adapter-backed server that drives NetSuite *and* SAP through the real `ErpAdapter` port (mock↔real config-only). This ADR is kept for the history of why the demo-driver approach existed and why it was dropped. |
| Affects | (superseded) `scripts/mcp_netsuite.py`, `tests/integration/test_mcp_netsuite_ops.py` — both removed in 0026; `requirements-mcp.txt`, `Dockerfile.mcp`, `infra/azure/modules/mocks/`, `scripts/deploy_azure.sh`, `.github/workflows/support-images.yml` — all carried forward and generalized |

## In one sentence

Expose the existing mock NetSuite ([`scripts/mock_netsuite.py`](../../scripts/mock_netsuite.py))
to AI agents through a thin, stateless **Model Context Protocol** server over Streamable
HTTP, whose tools forward to the mock's unauthenticated `/demo` endpoints — so there is
one fake NetSuite with two front doors (the platform's `NetSuiteAdapter` over SuiteTalk
REST, and the agent over MCP), and nothing new to keep in sync.

## Why this needed a decision

We have no real NetSuite account; the mock *is* our NetSuite. We want an agent (Kiro, or
any MCP client) to drive it, and we want that demo to be deployable — not trapped on one
laptop. MCP is how agents reach tools, so the questions were: one fake or two, which MCP
transport, how it authenticates, and where its dependencies live.

| Problem | Detail |
|---|---|
| An agent needs an action surface, not an HTTP API | The mock speaks SuiteTalk REST for the adapter and has a `/demo` surface for humans. An agent needs *tools* with names and typed arguments it can pick and fill — that is exactly what an MCP server provides. |
| The demo must be shareable | A local stdio MCP server is launched per-client on one machine and cannot be deployed. The point here is a NetSuite an agent can drive from anywhere, so the transport has to be a networked one. |
| The MCP SDK does not fit inside the app's pinned environment | The v2 SDK requires `pydantic>=2.14`, `starlette>=1.10`, `pyjwt>=2.15` and `uvicorn>=0.54`. The app pins `pydantic==2.9.2`, `PyJWT==2.9.0`, `uvicorn==0.30.6`, and `fastapi 0.115` needs `starlette<0.39`. Installing the SDK into the app `.venv` forcibly upgrades all of those and breaks the app — confirmed live. It cannot share the app environment. |
| The SDK is young and carries an unusual transitive surface | The v2 SDK depends on `httpx2`/`httpcore2` (Pydantic's maintained fork of `httpx`, per the official SDK's own migration — not a typosquat) and `mcp-types`. The names look alarming at a glance, so the SDK must be pinned from a trusted index and its tree verified before trusting it — ordinary hygiene for a fast-moving, young SDK, not a reason for alarm once the fork is recognised. |

## The decision

**1. One fake, two front doors — forward to `/demo`, don't re-sign OAuth.** The MCP
server holds no NetSuite state of its own. Each tool is an HTTP call to the *same running*
`mock_netsuite.py` the platform already talks to, against its **unauthenticated `/demo`
endpoints** — the seam the mock was built to let external drivers use. Those endpoints
already push the SuiteScript-style webhook to the platform, so an agent that creates or
fulfils an order through MCP produces an order the platform genuinely sees (webhook now,
poll within ~30s). We deliberately do **not** forward over the authenticated SuiteTalk
REST surface: re-implementing OAuth 1.0a signing in the MCP server would add credential
handling and duplicate what the mock already verifies, for no demo benefit.

**2. Streamable HTTP, stateless.** The server uses the MCP **Streamable HTTP** transport
(a single `/mcp` endpoint), the recommended transport for anything remote or shared since
the 2025-06-18 spec, and it keeps no per-client session state — any instance can serve any
request. This is the piece that makes it deployable the same way the other mocks are.

**3. A dev aid in `scripts/`, never in `src/`.** It lives beside `mock_netsuite.py` and
`dev_webhook_receiver.py`, is not imported by `src/`, and is not in the product image.
Putting it in `src/` would violate the framework-free / layered `import-linter` contracts
(it imports a web framework) and it is not product code — it is a testing and demo aid.

**4. Isolated dependencies.** The SDK is declared in a standalone `requirements-mcp.txt`,
installed into its **own venv or container**, and is **not** added to `pyproject.toml`.
This is forced by the version conflict above and keeps the SDK's transitive surface out of
what the platform ships. The file pins the v2 SDK (`mcp>=2.3,<3`) from a trusted index with
a note to verify the resolved tree and lock hashes for a real deployment.

**5. Optional static bearer token.** When `MCP_AUTH_TOKEN` is set, the HTTP endpoint
requires `Authorization: Bearer <token>`; omit it and the endpoint is open — the same
"credentials optional" convention `mock_netsuite.py` uses for its OAuth verification. TLS
is terminated by the Container Apps ingress when deployed (Kiro allows plain HTTP only for
localhost), and a client connects with a `url` + `headers` entry in `.kiro/settings/mcp.json`.

**6. Deployed like the other mocks.** It ships as its own image (`Dockerfile.mcp` — a
separate image from the stdlib-only `Dockerfile.mocks`, because it needs the SDK) and its
own Azure Container App (`mock_netsuite_mcp` in `infra/azure/modules/mocks`), pointed at the
mock NetSuite Container App's ingress FQDN. `scripts/deploy_azure.sh` builds/pushes/rolls
it and `support-images.yml` builds it in CI, exactly as the other mocks are handled. The
server also runs locally against the mock on `127.0.0.1:8075` with no infra at all.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Give the MCP server its own copy of `MockNetSuiteState` (two fakes) | The whole payoff is an agent's action rippling through the real platform — that needs the *shared* mock. Two fakes would make the agent's NetSuite invisible to the platform, and the brief was explicitly one fake. |
| Forward over the authenticated SuiteTalk REST surface (re-sign OAuth 1.0a) | Re-implements signing the mock already verifies and adds credential handling to a demo tool, for no benefit. `/demo` is the purpose-built external-driver seam and already fires the platform webhook. |
| stdio transport | Local-only, launched per client, not deployable — the opposite of the "shareable, runs in Azure" requirement. |
| Add the MCP SDK to `pyproject.toml` dependencies | Empirically impossible without breaking the app's pins (pydantic `2.9.2` → `2.14.x`), and it would pull a large SDK surface the product never imports into the shipped image. |
| Put the server in `src/` | Breaks the framework-free and layered `import-linter` contracts (it imports a web framework and an SDK), and it is a dev aid, not product code. |

## Consequences

| | |
|---|---|
| ✅ | One fake, shared: an order an agent creates/fulfils over MCP is really adopted by the platform (webhook + reconcile poll), reusing every behaviour already in `mock_netsuite.py`. |
| ✅ | Deployable with no new concept — same image/Container App/URL pattern as the existing mocks; a teammate points their Kiro at the URL and gets the same tools. |
| ✅ | Thin and credential-free (no OAuth re-signing): a small surface to maintain, and it can't leak account secrets it never holds. |
| ✅ | The product image and its pinned environment are untouched; an SDK supply-chain issue cannot reach the platform because the SDK lives only in the isolated MCP runtime. |
| ⚠️ | The MCP server is useless without the mock running (local or its Container App) — acceptable; it is a front door by design, not a standalone service. |
| ⚠️ | When deployed as one shared instance, everyone drives the same seeded NetSuite — fine for a demo, not isolated per user. Per-session isolation would mean a mock+MCP pair per session. |
| ⚠️ | The tool surface is limited to what `/demo` exposes (list / create / fulfil / invoice / bill / cancel), not arbitrary SuiteQL or record reads — sufficient for the demo, extensible later over the authenticated surface. |
| ⚠️ | The SDK is young and moves fast (spec revisions, a v2 that already swaps `httpx` for Pydantic's `httpx2` fork); pin it from a trusted index and lock exact versions + hashes for a real deployment. The unusual fork names warrant a verification pass, not alarm. |

## Revisit when

- A real NetSuite sandbox is wired — point the same tools at the authenticated SuiteTalk
  REST surface instead of `/demo`, reusing the adapter's existing signing.
- The demo needs per-user isolated state — run a mock + MCP pair per session rather than
  one shared instance.
- Tools need reads beyond `/demo` (SuiteQL, record fetches) — add them over the
  authenticated surface, gated by `ErpCapabilities` the same way the adapter is.
