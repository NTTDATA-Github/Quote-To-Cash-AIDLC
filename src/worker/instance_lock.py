"""Per-erp_instance advisory lock so two `worker` replicas never sweep the same ERP
erp_instance concurrently — closes the known gap in ADR-0007/ADR-0010 (today, N replicas
each sweep every erp_instance on the same timer, multiplying real ERP API load by N).

Session-scoped: `pg_advisory_lock` ties the lock to the DB session that acquired it, so
the lock is held for exactly the duration of one erp_instance's sweep, on a dedicated
short-lived session, then explicitly released — never left to an implicit session-close.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy import text

if TYPE_CHECKING:
    from collections.abc import Iterator


class ErpInstanceLock(Protocol):
    def try_acquire(self, erp_instance_id: str) -> Any: ...  # context manager yielding bool


class PostgresErpInstanceLock:
    _NAMESPACE = "reconcile"

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    @contextmanager
    def try_acquire(self, erp_instance_id: str) -> Iterator[bool]:
        session = self._session_factory()
        try:
            acquired = bool(
                session.execute(
                    text("SELECT pg_try_advisory_lock(hashtext(:ns), hashtext(:key))"),
                    {"ns": self._NAMESPACE, "key": erp_instance_id},
                ).scalar()
            )
            try:
                yield acquired
            finally:
                if acquired:
                    session.execute(
                        text("SELECT pg_advisory_unlock(hashtext(:ns), hashtext(:key))"),
                        {"ns": self._NAMESPACE, "key": erp_instance_id},
                    )
                    session.commit()
        finally:
            session.close()
