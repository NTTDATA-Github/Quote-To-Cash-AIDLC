"""Fact event types this domain publishes (see `src/shared/messaging/facts.py`).
`erp_instances` is plain CRUD (ADR-0002) — these are notifications, not a replayable log."""

from __future__ import annotations

ERP_INSTANCE_REGISTERED = "ErpInstanceRegistered"
ERP_INSTANCE_PAUSED = "ErpInstancePaused"
ERP_INSTANCE_RESUMED = "ErpInstanceResumed"
ERP_INSTANCE_RENAMED = "ErpInstanceRenamed"
ERP_INSTANCE_UPDATED = "ErpInstanceUpdated"
ERP_INSTANCE_REMOVED = "ErpInstanceRemoved"
