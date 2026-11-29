"""Cross-cutting operational health signal (e.g. Azure Monitor's API error count),
independent of any one module - lives here, not inside the module that consumes it
(dead-letter viewer today), because the real implementation needs a cloud SDK, which a
module may never import directly (see the "domain is framework-free" import-linter
contract).

Implementations: `AzureMonitorIntegrationHealth` (Azure, in `.azure`, imported by the
composition root). Adapters that pull in a cloud SDK stay out of this package's public
surface, same convention as `shared.secrets`.
"""

from __future__ import annotations

from .models import HealthPoint

__all__ = ["HealthPoint"]
