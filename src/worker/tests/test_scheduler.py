from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.modules.reference.erp_instances.domain.models import (
    ErpInstance,
    ErpInstanceStatus,
    PollingConfig,
)
from src.shared.types import ErpInstanceId
from src.worker.scheduler import ReconcileScheduler

if TYPE_CHECKING:
    from collections.abc import Iterator

_NOW = datetime.now(UTC)


class _FakeLock:
    """Records every acquire attempt; a erp_instance_id in `held_by_other` simulates
    another worker replica already holding that erp_instance's lock."""

    def __init__(self, held_by_other: set[str] | None = None) -> None:
        self.attempts: list[str] = []
        self._held_by_other = held_by_other or set()

    @contextmanager
    def try_acquire(self, erp_instance_id: str) -> Iterator[bool]:
        self.attempts.append(erp_instance_id)
        yield erp_instance_id not in self._held_by_other


class _FakeSweeper:
    def __init__(self) -> None:
        self.ran_for: list[tuple[str, list[str]]] = []

    def run(self, erp_instance_id: str, erp_order_ids: list[str]) -> int:
        self.ran_for.append((erp_instance_id, list(erp_order_ids)))
        return 0


def _connection(cid: str, **polling_overrides: int) -> ErpInstance:
    return ErpInstance(
        erp_instance_id=ErpInstanceId(cid),
        erp_type="ODOO",
        label=cid,
        base_url="http://odoo",
        credentials={},
        secret_ref="",
        status=ErpInstanceStatus.ACTIVE,
        polling=PollingConfig(**polling_overrides),
    )


def _open_orders(*ids: str) -> list[tuple[str, datetime]]:
    return [(order_id, _NOW) for order_id in ids]


def _scheduler(
    sweeper: _FakeSweeper,
    connections: list[ErpInstance],
    lock: _FakeLock | None,
    open_orders: dict[str, list[tuple[str, datetime]]] | None = None,
    clock: list[float] | None = None,
) -> ReconcileScheduler:
    clock = clock if clock is not None else [0.0]
    open_orders = open_orders or {}
    return ReconcileScheduler(
        sweeper,  # type: ignore[arg-type]
        erp_instances_provider=lambda: connections,
        open_orders_provider=lambda cid: open_orders.get(str(cid), []),
        interval_seconds=900,
        lock=lock,
        clock=lambda: clock[0],
    )


def test_sweeps_every_erp_instance_when_no_lock_configured() -> None:
    sweeper = _FakeSweeper()
    connections = [_connection("conn_1"), _connection("conn_2")]
    _scheduler(sweeper, connections, lock=None).run_once()
    assert [cid for cid, _ in sweeper.ran_for] == ["conn_1", "conn_2"]


def test_sweeps_only_erp_instances_it_actually_acquires() -> None:
    sweeper = _FakeSweeper()
    connections = [_connection("conn_1"), _connection("conn_2")]
    lock = _FakeLock(held_by_other={"conn_1"})  # another replica is already sweeping conn_1
    _scheduler(sweeper, connections, lock=lock).run_once()

    assert lock.attempts == ["conn_1", "conn_2"]  # tried both
    assert [cid for cid, _ in sweeper.ran_for] == ["conn_2"]  # only the one it actually acquired


def test_one_erp_instances_exception_does_not_stop_the_sweep_for_others() -> None:
    class _FailingSweeper:
        def __init__(self) -> None:
            self.ran_for: list[str] = []

        def run(self, erp_instance_id: str, erp_order_ids: list[str]) -> int:
            if erp_instance_id == "conn_1":
                raise RuntimeError("bad secret")
            self.ran_for.append(erp_instance_id)
            return 0

    sweeper = _FailingSweeper()
    connections = [_connection("conn_1"), _connection("conn_2")]
    _scheduler(sweeper, connections, lock=None).run_once()  # type: ignore[arg-type]
    assert sweeper.ran_for == ["conn_2"]


def test_a_connections_own_interval_is_not_due_again_right_away() -> None:
    """BE-20: `polling.every_minutes` actually drives the cadence — a connection swept
    once isn't swept again until its own interval has passed, even though `run_once` is
    called every tick."""
    sweeper = _FakeSweeper()
    clock = [0.0]
    connections = [_connection("conn_1", every_minutes=15)]
    scheduler = _scheduler(
        sweeper, connections, lock=None, open_orders={"conn_1": _open_orders("o1")}, clock=clock
    )

    scheduler.run_once()
    assert len(sweeper.ran_for) == 1

    clock[0] += 60  # 1 minute later — well under the 15 minute interval
    scheduler.run_once()
    assert len(sweeper.ran_for) == 1  # still not due

    clock[0] += 15 * 60  # now 16 minutes after the first sweep
    scheduler.run_once()
    assert len(sweeper.ran_for) == 2


def test_batch_size_limits_how_many_orders_one_sweep_covers() -> None:
    sweeper = _FakeSweeper()
    connections = [_connection("conn_1", batch_size=2)]
    orders = {"conn_1": _open_orders("o1", "o2", "o3", "o4")}
    _scheduler(sweeper, connections, lock=None, open_orders=orders).run_once()

    assert sweeper.ran_for == [("conn_1", ["o1", "o2"])]


def test_stale_orders_are_swept_on_their_own_slower_cadence() -> None:
    """BE-20: an order open past `older_than_days` moves to the `older_every_hours`
    tier — read on its own schedule, separate from fresh orders, not dropped."""
    sweeper = _FakeSweeper()
    clock = [0.0]
    connections = [_connection("conn_1", older_than_days=14, older_every_hours=2)]
    stale_order = ("old_1", _NOW - timedelta(days=30))
    fresh_order = ("new_1", _NOW)
    orders = {"conn_1": [stale_order, fresh_order]}
    scheduler = _scheduler(sweeper, connections, lock=None, open_orders=orders, clock=clock)

    scheduler.run_once()
    assert sweeper.ran_for == [("conn_1", ["new_1", "old_1"])]

    sweeper.ran_for.clear()
    clock[0] += 16 * 60  # past the default 15-minute fresh interval, nowhere near 2 hours
    scheduler.run_once()
    assert sweeper.ran_for == [("conn_1", ["new_1"])]  # only the fresh tier is due again
