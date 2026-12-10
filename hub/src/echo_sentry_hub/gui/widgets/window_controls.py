from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button

WINDOW_OPTIONS_S = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "24h": 24 * 60 * 60,
    "7d": 7 * 24 * 60 * 60,
}

Builder.load_string("""
<WindowControls>:
    size_hint_y: None
    height: dp(90)
    spacing: dp(8)
""")


class WindowControls(BoxLayout):
    """History window state: window_s (15m/1h/24h/7d), offset_windows (0 = current
    window, >0 = that many windows back), live (True = auto-refresh to present).

    Browsing a past window pauses live refresh so the chart doesn't jump underfoot;
    LIVE resets offset_windows to 0 and re-arms it.
    """

    window_s = NumericProperty(WINDOW_OPTIONS_S["15m"])
    offset_windows = NumericProperty(0)
    live = BooleanProperty(True)
    on_change = ObjectProperty(None)  # callback(window_s, offset_windows, live)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        for label, seconds in WINDOW_OPTIONS_S.items():
            btn = Button(text=label, size_hint_x=None, width="90dp")
            btn.bind(on_release=lambda _b, s=seconds: self._set_window(s))
            self.add_widget(btn)
        prev_btn = Button(text="<", size_hint_x=None, width="90dp")
        prev_btn.bind(on_release=lambda _b: self._step(1))
        self.add_widget(prev_btn)
        next_btn = Button(text=">", size_hint_x=None, width="90dp")
        next_btn.bind(on_release=lambda _b: self._step(-1))
        self.add_widget(next_btn)
        live_btn = Button(text="LIVE", size_hint_x=None, width="90dp")
        live_btn.bind(on_release=lambda _b: self._go_live())
        self.add_widget(live_btn)

    def _set_window(self, seconds: int) -> None:
        self.window_s = seconds
        self._notify()

    def _step(self, direction: int) -> None:
        self.offset_windows = max(0, self.offset_windows + direction)
        self.live = self.offset_windows == 0
        self._notify()

    def _go_live(self) -> None:
        self.offset_windows = 0
        self.live = True
        self._notify()

    def _notify(self) -> None:
        if self.on_change is not None:
            self.on_change(self.window_s, self.offset_windows, self.live)
