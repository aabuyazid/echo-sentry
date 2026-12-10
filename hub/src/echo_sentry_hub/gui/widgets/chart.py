"""Canvas-based trend line chart with real gaps where data is missing.

No charting dependency: a handful of simultaneous series at a time doesn't warrant
one, and most libraries assume evenly-spaced samples, fighting the "render gaps, don't
interpolate" requirement this chart exists to satisfy.
"""

from __future__ import annotations

from kivy.graphics import Color, Line
from kivy.uix.widget import Widget

Point = tuple[int, float]


def split_into_runs(points: list[Point], gap_threshold_s: float) -> list[list[Point]]:
    """Splits ascending-by-ts points into runs, breaking wherever consecutive
    timestamps are more than gap_threshold_s apart. Each run renders as one unbroken
    line segment; missing data between runs is a visual gap, not interpolated."""
    if not points:
        return []
    runs: list[list[Point]] = [[points[0]]]
    for prev, cur in zip(points, points[1:], strict=False):
        if cur[0] - prev[0] > gap_threshold_s:
            runs.append([])
        runs[-1].append(cur)
    return runs


class TrendChart(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._points: list[tuple[int, float]] = []
        self._gap_threshold_s: float = 20.0
        self.bind(size=self._redraw, pos=self._redraw)

    def set_series(self, points: list[tuple[int, float]], gap_threshold_s: float) -> None:
        self._points = points
        self._gap_threshold_s = gap_threshold_s
        self._redraw()

    def _redraw(self, *_args) -> None:
        self.canvas.clear()
        runs = split_into_runs(self._points, self._gap_threshold_s)
        if not runs:
            return
        all_ts = [p[0] for run in runs for p in run]
        all_v = [p[1] for run in runs for p in run]
        t_min, t_max = min(all_ts), max(all_ts)
        v_min, v_max = min(all_v), max(all_v)
        t_span = max(t_max - t_min, 1)
        v_span = max(v_max - v_min, 1e-9)

        x0, y0 = self.pos
        w, h = self.size
        with self.canvas:
            Color(0.2, 0.7, 0.9, 1)
            for run in runs:
                if len(run) < 2:
                    continue
                coords: list[float] = []
                for ts, value in run:
                    px = x0 + (ts - t_min) / t_span * w
                    py = y0 + (value - v_min) / v_span * h
                    coords.extend([px, py])
                Line(points=coords, width=1.2)
