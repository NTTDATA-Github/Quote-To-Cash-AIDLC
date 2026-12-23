# Technology Stack

## Programming Languages
- Python - 3.11 - backend, worker, scripts, erp-agent-service, POC backend.
- TypeScript - 5.6 - operator UI and POC frontend.
- HCL - Terraform - infrastructure.

## Frameworks
- FastAPI - 0.115.0 - HTTP API.
- Strawberry GraphQL - operator schema.
- SQLAlchemy and Alembic 1.13.3 - persistence and migrations.
- Pydantic - settings and DTOs.
- httpx - 0.27.2 - outbound HTTP.
- React - 18.3 - UI, with react-router-dom 6.26 and TanStack Query 5.59.

## Infrastructure
- Azure Container Apps - API, worker, agent, mocks, Odoo, Keycloak, UI.
- Azure Database for PostgreSQL - single shared database.
- Azure Service Bus - async messaging.
- Azure Key Vault - ERP and webhook secrets.
- Azure Monitor and Application Insights - observability.
- Azure AI Foundry - LLM hosting option.
- Azure Container Registry - images.
- Keycloak (or Entra ID) - identity.

## Build Tools
- pip with lock files (`scripts/lock.sh`).
- npm and Vite 5.4.
- Docker.
- GitHub Actions.

## Testing Tools
- pytest, Hypothesis - unit, property, integration.
- ruff 0.6.9, import-linter 2.1, mypy 1.11.2 - quality gates.
