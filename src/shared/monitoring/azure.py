"""Azure Monitor (Log Analytics) implementation of the dead-letter module's
`IntegrationHealth` port - queries recent API error signal, correlated with dead-letter
timing in the UI, never joined server-side to any one message.

Deliberately in its own module (not `models.py`), same reason as `secrets/azure.py`: it
imports the `azure-*` SDKs, so only the composition root ever imports this file - and it
lives under `shared`, not inside the `deadletters` module, because a module may never
import a cloud SDK directly (see the "domain is framework-free" import-linter contract).

ponytail: the KQL below assumes Container Apps' default `ContainerAppConsoleLogs_CL`
table and a plain substring match on the api container's own error log lines - this
hasn't been validated against a real deployed workspace (local dev has none to test
against; the memory profile uses `InMemoryIntegrationHealth` instead). Revisit the exact
query once this runs against staging - the port/adapter boundary means only this file
changes.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from .models import HealthPoint

log = logging.getLogger("monitoring")

_WINDOW = timedelta(hours=4)
_BUCKET = timedelta(minutes=10)
_BUCKET_SECONDS = int(_BUCKET.total_seconds())
_QUERY = f"""
ContainerAppConsoleLogs_CL
| where ContainerName_s == "api"
| summarize total_count = count(),
            error_count = countif(Log_s contains "ERROR" or Log_s contains " 500 ")
            by bin(TimeGenerated, {_BUCKET_SECONDS}s)
| order by TimeGenerated asc
""".strip()


class AzureMonitorIntegrationHealth:
    """Auth: `DefaultAzureCredential` by default (the Container App's managed identity in
    Azure); pass `managed_identity_client_id` to pin a specific user-assigned identity,
    same convention as `KeyVaultSecretStore`."""

    def __init__(
        self,
        workspace_id: str,
        client: Any | None = None,
        managed_identity_client_id: str | None = None,
    ) -> None:
        self._workspace_id = workspace_id
        self._client = client
        self._managed_identity_client_id = managed_identity_client_id

    def _get_client(self) -> Any:
        if self._client is None:
            from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
            from azure.monitor.query import LogsQueryClient

            credential = (
                ManagedIdentityCredential(client_id=self._managed_identity_client_id)
                if self._managed_identity_client_id
                else DefaultAzureCredential()
            )
            self._client = LogsQueryClient(credential)
        return self._client

    def recent_error_rate(self) -> list[HealthPoint]:
        try:
            client = self._get_client()
            response = client.query_workspace(self._workspace_id, _QUERY, timespan=_WINDOW)
            table = response.tables[0]
            return [
                HealthPoint(timestamp=row[0], total_count=int(row[1]), error_count=int(row[2]))
                for row in table.rows
            ]
        except Exception:
            log.warning("Azure Monitor query failed, returning no health signal")
            return []

    def source_name(self) -> str:
        return f"Azure Monitor (workspace {self._workspace_id})"
