from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import ListProperty, StringProperty
from kivy.uix.label import Label

_COLORS = {
    "NORMAL": (0.1, 0.6, 0.2, 1),
    "WATCH": (0.85, 0.6, 0.1, 1),
    "ALARM": (0.75, 0.1, 0.1, 1),
    "INSUFFICIENT_DATA": (0.4, 0.4, 0.4, 1),
    "HUB_UNAVAILABLE": (0.35, 0.05, 0.05, 1),
}

Builder.load_string("""
<StatusBadge>:
    canvas.before:
        Color:
            rgba: self.bg_color
        Rectangle:
            pos: self.pos
            size: self.size
    font_size: '32sp'
    bold: True
""")


class StatusBadge(Label):
    state = StringProperty("INSUFFICIENT_DATA")
    bg_color = ListProperty(_COLORS["INSUFFICIENT_DATA"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(state=self._on_state)

    def _on_state(self, *_args) -> None:
        self.bg_color = _COLORS.get(self.state, _COLORS["INSUFFICIENT_DATA"])
        self.text = self.state.replace("_", " ")
