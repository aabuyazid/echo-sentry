from __future__ import annotations

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.screenmanager import ScreenManager

from echo_sentry_hub.config import Settings
from echo_sentry_hub.gui.screens.board_detail_screen import BoardDetailScreen
from echo_sentry_hub.gui.screens.main_screen import MainScreen
from echo_sentry_hub.store import Store


class EchoSentryApp(App):
    def __init__(self, settings: Settings, store: Store, **kwargs):
        super().__init__(**kwargs)
        self.settings = settings
        self.store = store

    def build(self):
        if self.settings.display.fullscreen:
            Window.fullscreen = "auto"
        else:
            Window.size = self.settings.display.window_size

        sm = ScreenManager()
        sm.add_widget(MainScreen(name="main", store=self.store, settings=self.settings))
        sm.add_widget(
            BoardDetailScreen(name="board_detail", store=self.store, settings=self.settings)
        )
        return sm
