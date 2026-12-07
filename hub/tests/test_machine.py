from __future__ import annotations

from echo_sentry_hub.alerting import AlertManager
from echo_sentry_hub.config import AlertingConfig, MachineConfig
from echo_sentry_hub.machine import MachineConsensus


def set_score(store, node, *, ts, z_ewma, eligible=True, quarantined=False, receipt_ts=None):
    """Seeds one row directly in `score`, bypassing Detector — machine.py only reads
    the score table, so these tests drive it at that boundary.
    """
    sid = store.insert_score(
        node=node, ts=ts, seq=ts, boot_id="b1", receipt_ts=receipt_ts or ts,
        err_mean=0.0, err_p95=0.0, err_max=0.0, rms_dbfs=-20.0,
        model="m", cfg="c", fw="1.0", raw="{}", quarantined=quarantined,
    )
    store.update_score_detector_outputs(
        sid, z=z_ewma, z_corrected=z_ewma, z_ewma=z_ewma, cusum=0.0, state="NORMAL",
        eligible=eligible,
    )


def test_insufficient_data_when_quorum_not_met(store):
    cfg = MachineConfig(quorum=3)
    mc = MachineConsensus(store, cfg)
    set_score(store, "esp-0", ts=100, z_ewma=7.0)
    set_score(store, "esp-1", ts=100, z_ewma=7.0)

    assessment = mc.evaluate(100)
    assert assessment.state == "INSUFFICIENT_DATA"
    assert assessment.result_for_alerting is None


def test_watch_enters_on_single_eligible_node_over_threshold(store):
    cfg = MachineConfig(quorum=3, watch_enter=3.0)
    mc = MachineConsensus(store, cfg)
    for i, node in enumerate(["esp-0", "esp-1", "esp-2"]):
        set_score(store, node, ts=100, z_ewma=3.5 if i == 0 else 0.0)

    assessment = mc.evaluate(100)
    assert assessment.state == "WATCH"
    assert assessment.result_for_alerting is not None
    assert assessment.result_for_alerting.state == "WATCH"


def test_alarm_requires_sustained_quorum_count(store):
    # Ticks every 1s, like the real _machine_loop — a wider gap would trip the
    # stall-reset logic and restart the sustain timer, which isn't what this test
    # is exercising.
    cfg = MachineConfig(quorum=3, alarm_enter=6.0, alarm_enter_n=3, alarm_sustain_s=30)
    mc = MachineConsensus(store, cfg)
    nodes = ["esp-0", "esp-1", "esp-2"]

    for ts in range(100, 130):
        for n in nodes:
            set_score(store, n, ts=ts, z_ewma=7.0)
        assessment = mc.evaluate(ts)
        assert assessment.state != "ALARM"  # sustain window (30s from ts=100) not yet met

    for n in nodes:
        set_score(store, n, ts=130, z_ewma=7.0)
    assessment = mc.evaluate(130)
    assert assessment.state == "ALARM"
    assert assessment.result_for_alerting is not None
    assert assessment.result_for_alerting.state == "ALARM"


def test_insufficient_data_does_not_resolve_open_alarm(store):
    cfg = MachineConfig(quorum=3, alarm_enter=6.0, alarm_enter_n=3, alarm_sustain_s=0)
    mc = MachineConsensus(store, cfg)
    alerting = AlertManager(store, AlertingConfig())
    nodes = ["esp-0", "esp-1", "esp-2"]

    for n in nodes:
        set_score(store, n, ts=100, z_ewma=7.0)
    assessment = mc.evaluate(100)
    assert assessment.result_for_alerting is not None
    alerting.handle_result(assessment.result_for_alerting)
    assert store.get_open_alert(node="@machine", condition="anomaly") is not None

    # Quorum lost (esp-2's last score ages past freshness_s=20) — must stay
    # INSUFFICIENT_DATA, must not close the open alert.
    set_score(store, "esp-0", ts=125, z_ewma=7.0)
    set_score(store, "esp-1", ts=125, z_ewma=7.0)
    assessment = mc.evaluate(125)
    assert assessment.state == "INSUFFICIENT_DATA"
    assert assessment.result_for_alerting is None
    assert store.get_open_alert(node="@machine", condition="anomaly") is not None


def test_coverage_gap_resets_sustain_timers(store):
    cfg = MachineConfig(quorum=3, alarm_enter=6.0, alarm_enter_n=3, alarm_sustain_s=30)
    mc = MachineConsensus(store, cfg)
    nodes = ["esp-0", "esp-1", "esp-2"]

    for n in nodes:
        set_score(store, n, ts=100, z_ewma=7.0)
    mc.evaluate(100)  # starts the alarm_enter_since timer

    # A huge gap (hub restart) before the next tick — the old timer must not count.
    for n in nodes:
        set_score(store, n, ts=1000, z_ewma=7.0)
    assessment = mc.evaluate(1000)
    assert assessment.state != "ALARM"  # timer restarted at 1000, 30s not yet elapsed
