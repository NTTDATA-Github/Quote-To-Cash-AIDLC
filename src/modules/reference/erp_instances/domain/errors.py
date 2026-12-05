"""ErpInstance domain errors."""

from __future__ import annotations


class ErpInstanceNotFound(Exception):
    """Raised when a referenced erp_instance does not exist."""
