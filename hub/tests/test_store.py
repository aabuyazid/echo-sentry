from __future__ import annotations


def test_insert_score_dedups_on_node_boot_id_seq(store):
    id1 = store.insert_score(
        node="es-01", ts=1000, seq=1, boot_id="b1", receipt_ts=1000, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    id2 = store.insert_score(
        node="es-01", ts=1005, seq=1, boot_id="b1", receipt_ts=1005, err_mean=0.9,
        err_p95=0.9, err_max=0.9, rms_dbfs=-10.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    assert id1 is not None
    assert id2 is None  # duplicate (node, boot_id, seq) — QoS1 redelivery is a no-op


def test_insert_score_with_null_boot_id_does_not_dedup(store):
    """Old firmware (no boot_id) can reuse seq after a restart — SQLite's NULL != NULL
    means these never collide, a known, accepted limitation (docs/pi-setup.md).
    """
    id1 = store.insert_score(
        node="es-01", ts=1000, seq=1, boot_id=None, receipt_ts=1000, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    id2 = store.insert_score(
        node="es-01", ts=2000, seq=1, boot_id=None, receipt_ts=2000, err_mean=0.2,
        err_p95=0.2, err_max=0.2, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    assert id1 is not None
    assert id2 is not None
    assert id1 != id2


def test_latest_eligible_scores_filters_stale_ineligible_and_quarantined(store):
    def seed(node, ts, receipt_ts, eligible, quarantined, z_ewma):
        sid = store.insert_score(
            node=node, ts=ts, seq=1, boot_id="b1", receipt_ts=receipt_ts, err_mean=0.1,
            err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
            quarantined=quarantined,
        )
        store.update_score_detector_outputs(
            sid, z=z_ewma, z_corrected=z_ewma, z_ewma=z_ewma, cusum=0.0, state="NORMAL",
            eligible=eligible,
        )

    seed("fresh", ts=100, receipt_ts=100, eligible=True, quarantined=False, z_ewma=5.0)
    seed("stale", ts=50, receipt_ts=50, eligible=True, quarantined=False, z_ewma=5.0)
    seed("ineligible", ts=100, receipt_ts=100, eligible=False, quarantined=False, z_ewma=5.0)
    seed("quarantined", ts=100, receipt_ts=100, eligible=True, quarantined=True, z_ewma=5.0)

    latest = store.latest_eligible_scores(as_of_ts=100, max_age_s=20)
    assert latest == {"fresh": 5.0}


def test_machine_state_roundtrip(store):
    from echo_sentry_hub.store import MachineState

    default = store.get_machine_state()
    assert default.state == "INSUFFICIENT_DATA"
    assert default.last_known_state is None

    state = MachineState(
        state="ALARM", state_entered=100, last_known_state="ALARM", last_known_ts=100,
        alarm_enter_since=70, alarm_exit_since=None, watch_exit_since=None, last_eval_ts=100,
    )
    store.save_machine_state(state)
    loaded = store.get_machine_state()
    assert loaded.state == "ALARM"
    assert loaded.last_known_state == "ALARM"
    assert loaded.alarm_enter_since == 70
    assert loaded.last_eval_ts == 100


def test_score_table_migration_preserves_rows_and_ids(tmp_path):
    import sqlite3

    from echo_sentry_hub.store import Store

    db_path = tmp_path / "old.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE score (
            id INTEGER PRIMARY KEY, node TEXT NOT NULL, ts INTEGER NOT NULL,
            seq INTEGER NOT NULL, err_mean REAL NOT NULL, err_p95 REAL NOT NULL,
            err_max REAL NOT NULL, rms_dbfs REAL NOT NULL, z REAL, z_corrected REAL,
            z_ewma REAL, cusum REAL, state TEXT, model TEXT, cfg TEXT, fw TEXT,
            quarantined INTEGER NOT NULL DEFAULT 0, quarantine_reason TEXT, raw TEXT,
            UNIQUE(node, seq)
        );
        INSERT INTO score (id, node, ts, seq, err_mean, err_p95, err_max, rms_dbfs,
                            model, cfg, fw, raw)
          VALUES (42, 'es-01', 1000, 7, 0.1, 0.2, 0.3, -40.0, 'm', 'c', '1.0', '{}');
        """
    )
    conn.commit()
    conn.close()

    store = Store(db_path)
    store.connect()
    try:
        cols = {row["name"] for row in store.conn.execute("PRAGMA table_info(score)")}
        assert {"boot_id", "receipt_ts", "eligible"} <= cols

        row = store.conn.execute("SELECT * FROM score WHERE id = 42").fetchone()
        assert row is not None
        assert row["node"] == "es-01"
        assert row["seq"] == 7
        assert row["boot_id"] is None

        # New schema's unique key is (node, boot_id, seq) — a boot_id-bearing insert
        # with the same seq doesn't collide with the migrated NULL-boot_id row.
        new_id = store.insert_score(
            node="es-01", ts=2000, seq=7, boot_id="b1", receipt_ts=2000, err_mean=0.5,
            err_p95=0.5, err_max=0.5, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
        )
        assert new_id is not None
    finally:
        store.close()


def test_baseline_sample_excludes_open_alert_window(store):
    for i in range(5):
        store.insert_score(
            node="es-01", ts=1000 + i, seq=i, boot_id="b1", receipt_ts=1000 + i,
            err_mean=0.1, err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c",
            fw="1.0", raw="{}",
        )
    store.open_alert(node="es-01", condition="anomaly", severity="alarm", opened_ts=1002,
                      peak_z=7.0)
    sample = store.baseline_sample(node="es-01", since_ts=1000, until_ts=1010)
    # ts 1002, 1003, 1004 fall inside the still-open alert window and must be excluded
    assert len(sample) == 2


def test_outbox_roundtrip(store):
    outbox_id = store.enqueue_outbox(sink="console", payload='{"x":1}', created_ts=100)
    pending = store.pending_outbox()
    assert len(pending) == 1
    assert pending[0].id == outbox_id

    store.mark_outbox_sent(outbox_id, sent_ts=200)
    assert store.pending_outbox() == []


def test_detector_state_persists_roundtrip(store):
    from echo_sentry_hub.store import DetectorState

    state = DetectorState(
        node="es-01", baseline_median=1.0, baseline_mad=0.5, baseline_updated=100,
        ewma=2.0, cusum=0.3, state="WATCH", state_entered=90, watch_exit_since=None,
        median_buf=[1.0, 2.0], hysteresis_buf=[0, 1],
        last_score_ts=100,
    )
    store.save_detector_state(state)
    loaded = store.get_detector_state("es-01")
    assert loaded is not None
    assert loaded.state == "WATCH"
    assert loaded.median_buf == [1.0, 2.0]
    assert loaded.hysteresis_buf == [0, 1]


def test_save_health_upserts_by_node(store):
    store.save_health(
        node="es-01", t=100, receipt_ts=101, boot_id="b1", heap_free_bytes=50000,
        heap_min_free_bytes=40000, rssi_dbm=-60, uptime_s=3600, i2s_drops=0,
        clock_skew_ms=5,
    )
    store.save_health(
        node="es-01", t=200, receipt_ts=201, boot_id="b1", heap_free_bytes=49000,
        heap_min_free_bytes=39000, rssi_dbm=-62, uptime_s=3700, i2s_drops=1,
        clock_skew_ms=6,
    )
    health = store.get_health("es-01")
    assert health is not None
    assert health.t == 200
    assert health.heap_free_bytes == 49000
    assert health.status == "offline"  # default, never set by save_health


def test_save_status_preserves_existing_health_fields(store):
    store.save_health(
        node="es-01", t=100, receipt_ts=101, boot_id="b1", heap_free_bytes=50000,
        heap_min_free_bytes=40000, rssi_dbm=-60, uptime_s=3600, i2s_drops=0,
        clock_skew_ms=5,
    )
    store.save_status(node="es-01", status="online", status_ts=150)
    health = store.get_health("es-01")
    assert health is not None
    assert health.status == "online"
    assert health.status_ts == 150
    assert health.heap_free_bytes == 50000  # untouched by save_status


def test_save_status_works_with_no_prior_health_row(store):
    store.save_status(node="es-02", status="online", status_ts=150)
    health = store.get_health("es-02")
    assert health is not None
    assert health.status == "online"
    assert health.heap_free_bytes is None


def test_get_health_missing_node_returns_none(store):
    assert store.get_health("nope") is None


def test_all_health_returns_every_node(store):
    store.save_status(node="es-01", status="online", status_ts=100)
    store.save_status(node="es-02", status="offline", status_ts=100)
    nodes = {h.node for h in store.all_health()}
    assert nodes == {"es-01", "es-02"}


def test_heartbeat_roundtrip(store):
    assert store.get_heartbeat() is None
    store.touch_heartbeat(1000)
    assert store.get_heartbeat() == 1000
    store.touch_heartbeat(2000)
    assert store.get_heartbeat() == 2000


def test_latest_score_row_returns_most_recent(store):
    store.insert_score(
        node="es-01", ts=100, seq=1, boot_id="b1", receipt_ts=100, err_mean=0.1,
        err_p95=0.2, err_max=0.3, rms_dbfs=-40.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    store.insert_score(
        node="es-01", ts=200, seq=2, boot_id="b1", receipt_ts=200, err_mean=0.9,
        err_p95=0.9, err_max=0.9, rms_dbfs=-10.0, model="m", cfg="c", fw="1.0", raw="{}",
    )
    row = store.latest_score_row("es-01")
    assert row is not None
    assert row["ts"] == 200
    assert row["err_mean"] == 0.9


def test_latest_score_row_missing_node_returns_none(store):
    assert store.latest_score_row("nope") is None


def test_all_open_alerts_excludes_closed(store):
    open_id = store.open_alert(
        node="es-01", condition="alarm", severity="high", opened_ts=100, peak_z=7.0
    )
    closed_id = store.open_alert(
        node="es-02", condition="alarm", severity="high", opened_ts=100, peak_z=7.0
    )
    store.close_alert(closed_id, closed_ts=200)

    open_alerts = store.all_open_alerts()
    assert [a.id for a in open_alerts] == [open_id]


def test_alerts_since_filters_by_node_and_time(store):
    store.open_alert(node="es-01", condition="alarm", severity="high", opened_ts=50, peak_z=7.0)
    recent_id = store.open_alert(
        node="es-01", condition="alarm", severity="high", opened_ts=150, peak_z=7.0
    )
    store.open_alert(node="es-02", condition="alarm", severity="high", opened_ts=150, peak_z=7.0)

    alerts = store.alerts_since(node="es-01", since_ts=100)
    assert [a.id for a in alerts] == [recent_id]
