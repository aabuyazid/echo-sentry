"""Shared-machine consensus — docs/pi-setup.md's single-machine deployment variant.

Five mics monitor one machine, so detector.py's per-node ALARM no longer pages on its
own (see alerting.py's handle_degradation_only). Instead this module combines each
node's latest fresh, eligible, calibrated z_ewma into one "@machine" decision, run as
its own ~1s periodic task (__main__.py's _machine_loop) independent of any single
node's ~10s score cadence — quorum/freshness must be reassessed even if a node stops
publishing entirely.

Only an actual state transition is handed to the existing AlertManager/outbox/sinks
pipeline (via a synthetic DetectorResult(node="@machine", ...)) — not every tick.
alerting.AlertManager._handle_anomaly emits an event on every call while ALARM stays
open, which is fine at the old ~10s per-node cadence but would spam every sink once a
second at 1Hz.
shortcut: the machine alert's peak stops live-updating while ALARM persists (no
per-tick bump); call handle_result every tick with the current max eligible z_ewma if
operators want a live-updating peak later.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from echo_sentry_hub.config import MachineConfig
from echo_sentry_hub.detector import DetectorResult, DetectorStateName
from echo_sentry_hub.store import Store

MACHINE_NODE = "@machine"
MachineStateName = Literal["NORMAL", "WATCH", "ALARM", "INSUFFICIENT_DATA"]

# A tick-to-tick gap this many seconds (hub restart, event-loop stall) invalidates every
# "continuously true since" sustain timer — a gap we didn't observe can't count toward it.
_STALL_GAP_S = 5


@dataclass
class MachineAssessment:
    state: MachineStateName
    prev_state: MachineStateName
    eligible_count: int
    eligible_z: dict[str, float]
    result_for_alerting: DetectorResult | None  # set only on an actual state transition


class MachineConsensus:
    def __init__(self, store: Store, config: MachineConfig) -> None:
        self.store = store
        self.config = config

    def evaluate(self, now_ts: int) -> MachineAssessment:
        cfg = self.config
        ms = self.store.get_machine_state()

        stalled = ms.last_eval_ts is not None and now_ts - ms.last_eval_ts > _STALL_GAP_S
        alarm_enter_since = None if stalled else ms.alarm_enter_since
        alarm_exit_since = None if stalled else ms.alarm_exit_since
        watch_exit_since = None if stalled else ms.watch_exit_since

        eligible_z = self.store.latest_eligible_scores(
            as_of_ts=now_ts, max_age_s=cfg.freshness_s
        )
        current: DetectorStateName = ms.last_known_state or "NORMAL"  # type: ignore[assignment]
        prev_reported = ms.state

        if len(eligible_z) >= cfg.quorum:
            new_state, alarm_enter_since, alarm_exit_since, watch_exit_since = self._transition(
                current, eligible_z, now_ts, alarm_enter_since, alarm_exit_since, watch_exit_since,
            )
        else:
            # Missing quorum never resolves an open alert and never resets the last
            # known decision — disconnects don't shrink the quorum requirement, and
            # loss of coverage isn't itself a recovery.
            new_state = "INSUFFICIENT_DATA"
            alarm_enter_since = alarm_exit_since = watch_exit_since = None

        result_for_alerting: DetectorResult | None = None
        if new_state != "INSUFFICIENT_DATA" and new_state != prev_reported:
            result_for_alerting = DetectorResult(
                node=MACHINE_NODE, ts=now_ts, bootstrapping=False,
                z=0.0, z_corrected=0.0, ewma=max(eligible_z.values(), default=0.0), cusum=0.0,
                state=new_state, prev_state=current, common_mode_applied=False,
                degradation_trend=False, reporting_nodes=len(eligible_z),
            )

        ms.state = new_state
        ms.state_entered = now_ts if new_state != prev_reported else ms.state_entered
        if new_state != "INSUFFICIENT_DATA":
            ms.last_known_state = new_state
            ms.last_known_ts = now_ts
        ms.alarm_enter_since = alarm_enter_since
        ms.alarm_exit_since = alarm_exit_since
        ms.watch_exit_since = watch_exit_since
        ms.last_eval_ts = now_ts
        self.store.save_machine_state(ms)

        return MachineAssessment(
            state=new_state, prev_state=prev_reported, eligible_count=len(eligible_z),
            eligible_z=eligible_z, result_for_alerting=result_for_alerting,
        )

    def _transition(
        self, current: DetectorStateName, eligible_z: dict[str, float], ts: int,
        alarm_enter_since: int | None, alarm_exit_since: int | None,
        watch_exit_since: int | None,
    ) -> tuple[DetectorStateName, int | None, int | None, int | None]:
        """Mirrors detector.py's _transition shape: sustain timers mark "continuously
        true since ts", reset to None the instant the underlying condition goes false,
        and only trip a transition once ts - since >= sustain_s.
        """
        cfg = self.config
        values = list(eligible_z.values())
        n_alarm_enter = sum(1 for v in values if v >= cfg.alarm_enter)
        n_alarm_exit = sum(1 for v in values if v >= cfg.alarm_exit)
        any_watch_enter = any(v >= cfg.watch_enter for v in values)
        all_watch_exit = all(v < cfg.watch_exit for v in values)
        new_state: DetectorStateName = current

        if current == "NORMAL":
            watch_exit_since = None
            alarm_exit_since = None
            if n_alarm_enter >= cfg.alarm_enter_n:
                alarm_enter_since = alarm_enter_since or ts
                if ts - alarm_enter_since >= cfg.alarm_sustain_s:
                    new_state = "ALARM"
            else:
                alarm_enter_since = None
            if new_state == "NORMAL" and any_watch_enter:
                new_state = "WATCH"

        elif current == "WATCH":
            alarm_exit_since = None
            if n_alarm_enter >= cfg.alarm_enter_n:
                alarm_enter_since = alarm_enter_since or ts
                if ts - alarm_enter_since >= cfg.alarm_sustain_s:
                    new_state = "ALARM"
                    alarm_enter_since = None
            else:
                alarm_enter_since = None
            if new_state == "WATCH":
                if all_watch_exit:
                    watch_exit_since = watch_exit_since or ts
                    if ts - watch_exit_since >= cfg.watch_exit_sustain_s:
                        new_state = "NORMAL"
                        watch_exit_since = None
                else:
                    watch_exit_since = None

        elif current == "ALARM":
            alarm_enter_since = None
            watch_exit_since = None
            if n_alarm_exit < cfg.alarm_enter_n:
                alarm_exit_since = alarm_exit_since or ts
                if ts - alarm_exit_since >= cfg.alarm_exit_sustain_s:
                    new_state = "WATCH"
                    alarm_exit_since = None
            else:
                alarm_exit_since = None

        return new_state, alarm_enter_since, alarm_exit_since, watch_exit_since
