from __future__ import annotations

from echo_sentry_hub.gui.widgets.chart import split_into_runs


def test_empty_points_yields_no_runs():
    assert split_into_runs([], gap_threshold_s=20) == []


def test_contiguous_points_form_one_run():
    points = [(0, 1.0), (10, 2.0), (20, 3.0)]
    assert split_into_runs(points, gap_threshold_s=20) == [points]


def test_gap_exceeding_threshold_splits_into_separate_runs():
    points = [(0, 1.0), (10, 2.0), (200, 3.0), (210, 4.0)]
    runs = split_into_runs(points, gap_threshold_s=20)
    assert runs == [[(0, 1.0), (10, 2.0)], [(200, 3.0), (210, 4.0)]]


def test_single_point_is_its_own_run():
    assert split_into_runs([(0, 1.0)], gap_threshold_s=20) == [[(0, 1.0)]]
