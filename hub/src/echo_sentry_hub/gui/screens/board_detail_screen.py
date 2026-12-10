from __future__ import annotations

import time

from kivy.clock import Clock
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

from echo_sentry_hub.gui import data_access
from echo_sentry_hub.gui.widgets.chart import TrendChart
from echo_sentry_hub.gui.widgets.window_controls import WindowControls


class BoardDetailScreen(Screen):
    node = StringProperty("")

    def __init__(self, *, store, settings, **kwargs):
        super().__init__(**kwargs)
        self.store = store
        self.settings = settings

        root = BoxLayout(orientation="vertical")
        self.header = Label(text="", size_hint_y=None, height="60dp", font_size="24sp")
        root.add_widget(self.header)
        self.identity_label = Label(text="", size_hint_y=None, height="40dp")
        root.add_widget(self.identity_label)
        self.health_label = Label(text="", size_hint_y=None, height="40dp")
        root.add_widget(self.health_label)

        self.z_chart = TrendChart()
        root.add_widget(self.z_chart)

        self.alert_label = Label(text="", size_hint_y=None, height="40dp")
        root.add_widget(self.alert_label)

        self.window_controls = WindowControls(on_change=self._on_window_change)
        root.add_widget(self.window_controls)

        back_btn_row = BoxLayout(size_hint_y=None, height="60dp")
        back_btn = Button(text="< Back")
        back_btn.bind(on_release=lambda _b: self._go_back())
        back_btn_row.add_widget(back_btn)
        root.add_widget(back_btn_row)

        self.add_widget(root)
        self._refresh_event = None

    def on_pre_enter(self, *_args) -> None:
        self.refresh()
        self._refresh_event = Clock.schedule_interval(
            lambda _dt: self.refresh(), self.settings.display.poll_interval_s
        )

    def on_leave(self, *_args) -> None:
        if self._refresh_event is not None:
            self._refresh_event.cancel()
            self._refresh_event = None

    def _on_window_change(self, window_s: int, offset_windows: int, live: bool) -> None:
        self.refresh()

    def refresh(self) -> None:
        if not self.node:
            return
        now = int(time.time())
        wc = self.window_controls
        window_end = now - wc.offset_windows * wc.window_s
        window_start = window_end - wc.window_s

        summary = data_access.get_board_summary(self.store, self.node, self.settings.display, now)
        if summary.bootstrapping:
            self.header.text = f"{self.node} — Learning baseline"
        else:
            state = summary.latest["state"] if summary.latest is not None else "—"
            self.header.text = f"{self.node} — {state}"

        if summary.latest is not None:
            self.identity_label.text = (
                f"boot_id={summary.latest['boot_id']} fw={summary.latest['fw']} "
                f"model={summary.latest['model']} cfg={summary.latest['cfg']}"
            )
        else:
            self.identity_label.text = "no data"

        if summary.health is not None:
            stale_marker = " (STALE)" if summary.health_stale else ""
            self.health_label.text = (
                f"heap={summary.health.heap_free_bytes} rssi={summary.health.rssi_dbm}dBm "
                f"uptime={summary.health.uptime_s}s{stale_marker}"
            )
        else:
            self.health_label.text = "no health data"

        rows = data_access.get_board_history(self.store, self.node, window_start)
        points = [(r["ts"], r["z_ewma"]) for r in rows if r["z_ewma"] is not None]
        self.z_chart.set_series(points, gap_threshold_s=2 * self.settings.detector.score_interval_s)

        alerts = data_access.get_alert_history(self.store, self.node, since_ts=window_start)
        machine_alerts = data_access.get_alert_history(
            self.store, "@machine", since_ts=window_start
        )
        self.alert_label.text = f"alerts: {len(alerts)} board, {len(machine_alerts)} machine"

    def _go_back(self) -> None:
        self.manager.current = "main"
