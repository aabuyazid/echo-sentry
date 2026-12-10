from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import BooleanProperty, ListProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

Builder.load_string("""
<BoardTile>:
    orientation: 'vertical'
    size_hint: None, None
    size: dp(160), dp(90)
    canvas.before:
        Color:
            rgba: self.bg_color
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: root.node
        font_size: '20sp'
        bold: True
    Label:
        text: root.subtitle
        font_size: '14sp'
""")

_COLORS = {
    "NORMAL": (0.1, 0.5, 0.2, 1),
    "WATCH": (0.75, 0.55, 0.1, 1),
    "ALARM": (0.7, 0.1, 0.1, 1),
    "BOOTSTRAPPING": (0.3, 0.3, 0.55, 1),
    "OFFLINE": (0.3, 0.3, 0.3, 1),
}


class BoardTile(ButtonBehavior, BoxLayout):
    node = StringProperty("")
    subtitle = StringProperty("")
    bg_color = ListProperty(_COLORS["OFFLINE"])
    bootstrapping = BooleanProperty(False)
    reporting = BooleanProperty(False)

    def set_summary(self, *, bootstrapping: bool, reporting: bool, state: str | None) -> None:
        self.bootstrapping = bootstrapping
        self.reporting = reporting
        if not reporting:
            self.bg_color = _COLORS["OFFLINE"]
            self.subtitle = "OFFLINE"
        elif bootstrapping:
            self.bg_color = _COLORS["BOOTSTRAPPING"]
            self.subtitle = "Learning baseline"
        else:
            self.bg_color = _COLORS.get(state or "", _COLORS["OFFLINE"])
            self.subtitle = state or ""


class BoardTileRow(BoxLayout):
    pass
