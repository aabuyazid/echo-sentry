from __future__ import annotations

from echo_sentry_hub.config import DisplayConfig
from echo_sentry_hub.gui import data_access
from echo_sentry_hub.store import DetectorState, MachineState

DISPLAY = DisplayConfig()


def test_machine_status_is_hub_unavailable_when_no_heartbeat(store):
    status = data_access.get_machine_status(store, DISPLAY, now=1000)
    assert status.state == data_access.HUB_UNAVAILABLE
    assert status.hub_heartbeat_age_s is None


def test_machine_status_is_hub_unavailable_when_heartbeat_stale(store):
    store.touch_heartbeat(100)
    status = data_access.get_machine_status(store, DISPLAY, now=1000)  # 900s old
    assert status.state == data_access.HUB_UNAVAILABLE
    assert status.hub_heartbeat_age_s == 900


def test_machine_status_overrides_stale_machine_state_even_if_it_claims_normal(store):
    store.touch_heartbeat(100)  # stale
    store.save_machine_state(MachineState(
        state="NORMAL", state_entered=50, last_known_state="NORMAL", last_known_ts=50,
        alarm_enter_since=None, alarm_exit_since=None, watch_exit_since=None, last_eval_ts=90,
    ))
    status = data_access.get_machine_status(store, DISPLAY, now=1000)
    assert status.state == data_access.HUB_UNAVAILABLE


def test_machine_status_reflects_machine_state_when_heartbeat_fresh(store):
    store.touch_heartbeat(999)
    store.save_machine_state(MachineState(
        state="WATCH", state_entered=900, last_known_state="WATCH", last_known_ts=900,
        alarm_enter_since=None, alarm_exit_since=None, watch_exit_since=None, last_eval_ts=999,
    ))
    status = data_access.get_machine_status(store, DISPLAY, now=1000)
    assert status.state == "WATCH"
    assert status.hub_heartbeat_age_s == 1


def test_board_summary_bootstrapping_when_no_detector_state(store):
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.bootstrapping is True
    assert summary.latest is None
    assert summary.reporting is False


def test_board_summary_bootstrapping_when_no_baseline_yet(store):
    store.save_detector_state(DetectorState(
        node="es-01", baseline_median=None, baseline_mad=None, baseline_updated=None,
        ewma=0.0, cusum=0.0, state="NORMAL", state_entered=None, watch_exit_since=None,
        median_buf=[], hysteresis_buf=[], last_score_ts=None,
    ))
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.bootstrapping is True


def test_board_summary_not_bootstrapping_once_baseline_set(store):
    store.save_detector_state(DetectorState(
        node="es-01", baseline_median=1.0, baseline_mad=0.1, baseline_updated=500,
        ewma=0.5, cusum=0.0, state="NORMAL", state_entered=None, watch_exit_since=None,
        median_buf=[], hysteresis_buf=[], last_score_ts=990,
    ))
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.bootstrapping is False


def test_board_summary_reporting_uses_latest_score_freshness(store):
    store.insert_score(
        node="es-01", ts=990, seq=1, boot_id="b1", receipt_ts=995, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.reporting is True  # 5s old, within freshness_s=20

    summary_later = data_access.get_board_summary(store, "es-01", DISPLAY, now=1100)
    assert summary_later.reporting is False  # 105s old


def test_board_summary_health_stale_when_too_old(store):
    store.save_health(
        node="es-01", t=100, receipt_ts=100, boot_id="b1", heap_free_bytes=1,
        heap_min_free_bytes=1, rssi_dbm=-50, uptime_s=10, i2s_drops=0, clock_skew_ms=0,
    )
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)  # 900s old
    assert summary.health_stale is True


def test_board_summary_health_stale_when_boot_id_mismatches_latest_score(store):
    store.insert_score(
        node="es-01", ts=990, seq=1, boot_id="b2", receipt_ts=995, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    store.save_health(
        node="es-01", t=995, receipt_ts=995, boot_id="b1", heap_free_bytes=1,
        heap_min_free_bytes=1, rssi_dbm=-50, uptime_s=10, i2s_drops=0, clock_skew_ms=0,
    )
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.health_stale is True  # fresh by age, but boot_id b1 != b2


def test_board_summary_health_fresh_when_recent_and_boot_id_matches(store):
    store.insert_score(
        node="es-01", ts=990, seq=1, boot_id="b1", receipt_ts=995, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    store.save_health(
        node="es-01", t=995, receipt_ts=995, boot_id="b1", heap_free_bytes=1,
        heap_min_free_bytes=1, rssi_dbm=-50, uptime_s=10, i2s_drops=0, clock_skew_ms=0,
    )
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.health_stale is False


def test_board_summary_health_stale_when_no_health_recorded(store):
    summary = data_access.get_board_summary(store, "es-01", DISPLAY, now=1000)
    assert summary.health is None
    assert summary.health_stale is True


def test_get_board_history_returns_scores_since_window_start(store):
    store.insert_score(
        node="es-01", ts=50, seq=1, boot_id="b1", receipt_ts=50, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    store.insert_score(
        node="es-01", ts=150, seq=2, boot_id="b1", receipt_ts=150, err_mean=0.2,
        err_p95=0.2, err_max=0.2, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    rows = data_access.get_board_history(store, "es-01", window_start=100)
    assert [r["ts"] for r in rows] == [150]


def test_get_alert_history_delegates_to_store(store):
    alert_id = store.open_alert(
        node="es-01", condition="alarm", severity="high", opened_ts=100, peak_z=7.0
    )
    alerts = data_access.get_alert_history(store, "es-01", since_ts=0)
    assert [a.id for a in alerts] == [alert_id]
