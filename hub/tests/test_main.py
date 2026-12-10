from __future__ import annotations

import asyncio

import pytest
from echo_sentry_hub.__main__ import Hub
from echo_sentry_hub.config import Settings
from echo_sentry_hub.ingest import IngestMessage
from echo_sentry_hub.models import HealthPayload, StatusPayload


@pytest.fixture
def hub() -> Hub:
    settings = Settings(db_path=":memory:", node_ids=["es-01"])
    h = Hub(settings)
    h.store.connect()
    yield h
    h.store.close()


def test_handle_health_persists_to_store(hub):
    payload = HealthPayload(
        node="es-01", t=100, boot_id="b1", heap_free_bytes=50000,
        heap_min_free_bytes=40000, rssi_dbm=-60, uptime_s=3600, i2s_drops=0,
    )
    asyncio.run(hub._handle_health("es-01", payload))
    health = hub.store.get_health("es-01")
    assert health is not None
    assert health.heap_free_bytes == 50000
    assert health.rssi_dbm == -60


def test_handle_status_persists_to_store(hub):
    payload = StatusPayload(node="es-01", t=100, status="online")
    asyncio.run(hub._handle_status("es-01", payload))
    health = hub.store.get_health("es-01")
    assert health is not None
    assert health.status == "online"


def test_consume_loop_dispatches_health_and_status(hub):
    async def run_one_round():
        await hub.ingest.queue.put(
            IngestMessage(
                kind="health", node="es-01",
                payload=HealthPayload(
                    node="es-01", t=100, boot_id="b1", heap_free_bytes=1,
                    heap_min_free_bytes=1, rssi_dbm=-50, uptime_s=10, i2s_drops=0,
                ),
            )
        )
        await hub.ingest.queue.put(
            IngestMessage(
                kind="status", node="es-01",
                payload=StatusPayload(node="es-01", t=100, status="online"),
            )
        )
        task = asyncio.create_task(hub._consume_loop())
        await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run_one_round())
    health = hub.store.get_health("es-01")
    assert health is not None
    assert health.heap_free_bytes == 1
    assert health.status == "online"


def test_machine_loop_touches_heartbeat(hub):
    async def run_briefly():
        task = asyncio.create_task(hub._machine_loop())
        await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    assert hub.store.get_heartbeat() is None
    asyncio.run(run_briefly())
    assert hub.store.get_heartbeat() is not None
