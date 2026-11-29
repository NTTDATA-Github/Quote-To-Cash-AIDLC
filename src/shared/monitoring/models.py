"""Plain data types shared across monitoring adapters - no cloud SDK imports here."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True)
class HealthPoint:
    """One bucket of API traffic signal - independent of any one dead letter or module.
    `total_count` is the request volume the errors sit within - a raw error count alone
    can't say whether 3 errors is a crisis (3 of 5 requests) or noise (3 of 3,000). A
    consuming module's UI correlates timing with its own data itself."""

    timestamp: datetime
    error_count: int
    total_count: int
