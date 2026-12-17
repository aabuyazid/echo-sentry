"""Animated sonar-ripple logo: concentric rings expanding and fading outward
around the static Echo Sentry emblem, drawn on canvas rather than exported as a
flat image so the rings can move.
"""

from __future__ import annotations

from importlib.resources import files

from kivy.clock import Clock
from kivy.graphics import Color, Line
from kivy.uix.image import Image
from kivy.uix.widget import Widget

MARK_PATH = files("echo_sentry_hub.gui").joinpath("assets/logo_mark.png")

_MAIN = (236 / 255, 239 / 255, 246 / 255)
_SHADOW = (70 / 255, 100 / 255, 131 / 255)
_RING_COUNT = 4
_MIN_R_FRAC = 0.42  # inner radius as a fraction of the widget's half-size
_PERIOD_S = 3.2  # seconds for one ring to travel from min to max radius


class RippleLogo(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._phase = 0.0
        self.mark = Image(source=str(MARK_PATH), fit_mode="contain")
        self.add_widget(self.mark)
        self.bind(size=self._layout, pos=self._layout)
        self._layout()
        Clock.schedule_interval(self._tick, 1 / 30)

    def _layout(self, *_args) -> None:
        half = min(self.width, self.height) / 2
        mark_size = half * _MIN_R_FRAC * 2 * 0.82
        self.mark.size = (mark_size, mark_size)
        self.mark.pos = (
            self.center_x - mark_size / 2,
            self.center_y - mark_size / 2,
        )

    def _tick(self, dt: float) -> None:
        self._phase = (self._phase + dt / _PERIOD_S) % 1.0
        self._redraw()

    def _redraw(self) -> None:
        self.canvas.before.clear()
        half = min(self.width, self.height) / 2
        min_r = half * _MIN_R_FRAC
        max_r = half * 0.98
        with self.canvas.before:
            for i in range(_RING_COUNT):
                ring_phase = (self._phase + i / _RING_COUNT) % 1.0
                radius = min_r + ring_phase * (max_r - min_r)
                alpha = 0.9 * (1.0 - ring_phase)
                Color(*_SHADOW, alpha)
                Line(circle=(self.center_x + 2, self.center_y - 2, radius), width=2.2)
                Color(*_MAIN, alpha)
                Line(circle=(self.center_x, self.center_y, radius), width=2.2)
