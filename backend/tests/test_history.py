"""Periods outside the limits, thinning and device intervals of the history view (UR-UX-04)."""

from datetime import datetime, timedelta

from app.twin import history
from app.twin.control import RoomLimits
from app.twin.history import Limits, Sample

T0 = datetime.fromisoformat("2026-11-09T09:00:00+03:00")
MIN = timedelta(minutes=1)


def at(step):
    return T0 + (step + 1) * MIN          # a sample carries the end of its step


def series(values, first=0):
    return [Sample(first + i, at(first + i), v) for i, v in enumerate(values) if v is not None]


BAND = Limits(20.0, 24.0, "comfort_band")
CO2 = Limits(None, 1000.0, "air_quality")


def test_limits_follow_the_room_settings_and_humidity_has_none():
    room = RoomLimits(21.0, 25.0, 900.0, 12.0)
    assert history.limits_for("temperature_c", room) == Limits(21.0, 25.0, "comfort_band")
    assert history.limits_for("co2_ppm", room) == Limits(None, 900.0, "air_quality")
    assert history.limits_for("pm25_ugm3", room) == Limits(None, 12.0, "air_quality")
    assert history.limits_for("relative_humidity_pct", room) is None


def test_the_band_edges_are_inside_and_the_air_quality_limit_is_outside():
    # As on the comparison page: min <= T <= max is comfortable, CO2 must stay below its limit.
    assert BAND.side(20.0) is None and BAND.side(24.0) is None
    assert BAND.side(19.9) == "below" and BAND.side(24.1) == "above"
    assert CO2.side(999.0) is None and CO2.side(1000.0) == "above"


def test_a_period_spans_the_minutes_outside_with_its_extreme():
    samples = series([22, 25, 26.5, 25.2, 22, 19, 18.4, 21])
    assert history.outside_periods(samples, BAND) == [
        {"from": at(0), "to": at(3), "minutes": 3, "side": "above", "extreme": 26.5},
        {"from": at(4), "to": at(6), "minutes": 2, "side": "below", "extreme": 18.4},
    ]


def test_a_period_ends_at_a_step_without_data():
    samples = series([1100, 1150, None, 1200, 900])            # step 2 missing (or implausible)
    periods = history.outside_periods(samples, CO2)
    assert [(p["minutes"], p["extreme"]) for p in periods] == [(2, 1150), (1, 1200)]
    assert periods[1]["from"] == at(2) and periods[1]["to"] == at(3)


def test_a_period_running_into_the_end_of_the_frame_is_kept():
    assert history.outside_periods(series([900, 1001, 1002]), CO2)[-1]["minutes"] == 2


def test_no_limits_no_periods():
    assert history.outside_periods(series([10, 90]), None) == []


def test_bucket_size_keeps_a_week_within_the_point_budget():
    assert history.bucket_minutes(60) == 1
    assert history.bucket_minutes(1440) == 1
    assert history.bucket_minutes(1441) == 2
    week = history.bucket_minutes(7 * 1440)
    assert week == 10 and 7 * 1440 / week <= history.MAX_POINTS


def test_thinning_keeps_mean_min_and_max_per_bucket():
    samples = series([1, 2, 3, 4, 5, None, None, None, None, None, 7])   # steps 5-9 missing
    points = history.thin(samples, T0, 5)
    assert [p["simulated_at"] for p in points] == [T0 + 5 * MIN, T0 + 15 * MIN]      # no point for the gap
    assert points[0] == {"simulated_at": T0 + 5 * MIN, "value": 3.0, "min": 1, "max": 5}
    assert points[1]["value"] == points[1]["min"] == points[1]["max"] == 7


def test_one_minute_buckets_are_the_samples():
    samples = series([400.0, 410.0])
    assert history.thin(samples, T0, 1) == [{"simulated_at": at(i), "value": v, "min": v, "max": v}
                                             for i, v in enumerate((400.0, 410.0))]


def test_device_on_intervals_merge_consecutive_steps():
    reports = [(0, at(0), "on"), (1, at(1), "on"), (2, at(2), "standby"), (3, at(3), "on"),
               (5, at(5), "on")]                                    # step 4 missing: a new interval
    assert history.on_intervals(reports) == [{"from": T0, "to": at(1)}, {"from": at(2), "to": at(3)},
                                             {"from": at(4), "to": at(5)}]


def test_window_intervals_are_clipped_to_the_frame():
    start, end = T0 + 10 * MIN, T0 + 60 * MIN
    changes = [(T0, "open"), (T0 + 20 * MIN, "closed"), (T0 + 30 * MIN + timedelta(seconds=5), "open"),
               (T0 + 40 * MIN, "closed"), (T0 + 50 * MIN, "open")]
    assert history.window_intervals(changes, start, end) == [
        {"from": start, "to": T0 + 20 * MIN},
        {"from": T0 + 30 * MIN + timedelta(seconds=5), "to": T0 + 40 * MIN},
        {"from": T0 + 50 * MIN, "to": end},
    ]
    assert history.window_intervals([(T0, "open"), (T0 + MIN, "closed")], start, end) == []
