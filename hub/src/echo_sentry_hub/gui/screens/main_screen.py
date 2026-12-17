from __future__ import annotations

import time

from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen

from echo_sentry_hub.gui import data_access
from echo_sentry_hub.gui.widgets.board_tile import BoardTile
from echo_sentry_hub.gui.widgets.ripple_logo import RippleLogo
from echo_sentry_hub.gui.widgets.status_badge import StatusBadge


class MainScreen(Screen):
    def __init__(self, *, store, settings, **kwargs):
        super().__init__(**kwargs)
        self.store = store
        self.settings = settings

        root = BoxLayout(orientation="vertical")
        root.add_widget(RippleLogo())
        self.badge = StatusBadge(size_hint_y=None, height="120dp")
        root.add_widget(self.badge)

        tile_row = BoxLayout(size_hint_y=None, height="90dp", spacing="8dp")
        self.tiles: dict[str, BoardTile] = {}
        for node in settings.node_ids:
            tile = BoardTile(node=node)
            tile.bind(on_release=lambda _t, n=node: self._open_board(n))
            self.tiles[node] = tile
            tile_row.add_widget(tile)
        root.add_widget(tile_row)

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

    def refresh(self) -> None:
        now = int(time.time())
        status = data_access.get_machine_status(self.store, self.settings.display, now)
        self.badge.state = status.state

        for node, tile in self.tiles.items():
            summary = data_access.get_board_summary(self.store, node, self.settings.display, now)
            state = summary.latest["state"] if summary.latest is not None else None
            tile.set_summary(
                bootstrapping=summary.bootstrapping, reporting=summary.reporting, state=state,
            )

    def _open_board(self, node: str) -> None:
        self.manager.get_screen("board_detail").node = node
        self.manager.current = "board_detail"
