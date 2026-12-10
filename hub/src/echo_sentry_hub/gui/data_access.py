"""Read-only facade over Store for the touchscreen GUI.

Every function here is pure (Store, args) -> plain data, with no Kivy import, so it's
fully unit-testable without a display. Screens should contain no logic beyond calling
these and rendering the result — see the plan's "data_access.py is the key seam".
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from echo_sentry_hub.config import DisplayConfig
from echo_sentry_hub.store import Alert, NodeHealth, Store

HUB_UNAVAILABLE = "HUB_UNAVAILABLE"


@dataclass
class MachineStatus:
    state: str  # NORMAL | WATCH | ALARM | INSUFFICIENT_DATA | HUB_UNAVAILABLE
    state_entered: int | None
    hub_heartbeat_age_s: float | None  # None if no heartbeat row has ever been written


@dataclass
class BoardSummary:
    node: str
    bootstrapping: bool
    latest: sqlite3.Row | None
    health: NodeHealth | None
    health_stale: bool
    reporting: bool


def get_machine_status(store: Store, display_cfg: DisplayConfig, now: int) -> MachineStatus:
    heartbeat = store.get_heartbeat()
    if heartbeat is None:
        return MachineStatus(state=HUB_UNAVAILABLE, state_entered=None, hub_heartbeat_age_s=None)
    age = now - heartbeat
    if age > display_cfg.hub_heartbeat_stale_s:
        return MachineStatus(state=HUB_UNAVAILABLE, state_entered=None, hub_heartbeat_age_s=age)
    machine_state = store.get_machine_state()
    return MachineStatus(
        state=machine_state.state,
        state_entered=machine_state.state_entered,
        hub_heartbeat_age_s=age,
    )


def get_board_summary(
    store: Store, node: str, display_cfg: DisplayConfig, now: int
) -> BoardSummary:
    detector_state = store.get_detector_state(node)
    bootstrapping = detector_state is None or detector_state.baseline_median is None

    latest = store.latest_score_row(node)
    health = store.get_health(node)

    health_stale = True
    if health is not None and health.receipt_ts is not None:
        age_stale = (now - health.receipt_ts) > display_cfg.health_stale_s
        boot_mismatch = (
            latest is not None
            and latest["boot_id"] is not None
            and health.boot_id is not None
            and health.boot_id != latest["boot_id"]
        )
        health_stale = age_stale or boot_mismatch

    reporting = latest is not None and (now - latest["receipt_ts"]) <= display_cfg.freshness_s

    return BoardSummary(
        node=node, bootstrapping=bootstrapping, latest=latest, health=health,
        health_stale=health_stale, reporting=reporting,
    )


def get_board_history(store: Store, node: str, window_start: int) -> list[sqlite3.Row]:
    return store.scores_since(node=node, since_ts=window_start)


def get_alert_history(store: Store, node: str, since_ts: int) -> list[Alert]:
    return store.alerts_since(node=node, since_ts=since_ts)
